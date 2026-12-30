//! Correction on a rank's plane cut. The caller has already checked
//! persistent IDs and stage history. Ordinals here are never CellId bits.
use super::*;

#[derive(Clone, Debug)]
pub(in crate::moving3) struct OwnedStage {
    pub rows: Range<usize>,
    pub generation: u64,
    pub step: u64,
    pub trial: u64,
    pub stage: u32,
}

impl ScreenedCurl {
    /// Collective, including empty cuts. None disables reuse, whereas an
    /// empty history retains the reference second-solve residual floor.
    /// The caller commits both returned increments or neither.
    #[allow(dead_code, reason = "owner stage call site belongs to #557")]
    pub(in crate::moving3) fn owned_parts(
        &self,
        cut: OwnedStage,
        defect: &[Vec3],
        interval: f64,
        earlier: Option<&Earlier>,
    ) -> Result<(Parts, SolveReport)> {
        let peers = peers::current().filter(|p| p.size() > 1);
        let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
        let count = self.rows.len();
        let finite =
            |v: &[Vec3]| v.len() == cut.rows.len() && v.iter().flatten().all(|x| x.is_finite());
        let valid = own_cells(count, self.method, rank, size).as_ref() == Some(&cut.rows)
            && self.divided.as_ref().is_none_or(|own| own == &cut.rows)
            && self.restricted.is_none()
            && self.pending.is_none()
            && self.periodic.is_none()
            && interval.is_finite()
            && finite(defect)
            && earlier.is_none_or(|old| {
                old.0.len() <= Earlier::DEPTH
                    && old.0.iter().all(|pair| pair.iter().all(|v| finite(v)))
            });
        // Compare both 32-bit halves exactly. Check presence as well as depth:
        // a different number of earlier vectors changes collective order.
        let tag = [
            count as u64,
            cut.generation,
            cut.step,
            cut.trial,
            u64::from(cut.stage),
            interval.to_bits(),
            earlier.map_or(0, |h| 1 + h.0.len() as u64),
            u64::from(self.divided.is_some()),
        ];
        let mut check = vec![f64::from(!valid)];
        for word in tag {
            for half in [word as u32, (word >> 32) as u32] {
                let x = f64::from(half);
                check.extend([x, -x]);
            }
        }
        if let Some(p) = &peers {
            p.most(&mut check)?;
        }
        if check[0] != 0. || check[1..].as_chunks::<2>().0.iter().any(|p| p[0] != -p[1]) {
            return Err("incompatible owner projection stage, plane cut or history".into());
        }

        // A plan lives for both solves and all their products, never across
        // changes of operator, generation, trial, partition or restart.
        let share = Share::new(self, peers.as_deref(), Schedule::Owned)
            .ok_or("cannot build owner projection")?;
        let team = Team {
            screen: self,
            share: Arc::new(share),
            peers,
        };
        peers::timed(team.peers.as_deref(), "solve", || {
            team.parts(defect, interval, earlier.map(|old| (old, 0..defect.len())))
        })
    }
}

/// Owned values first, then unique imports in rank and ordinal order.
/// Cᵀ generally needs a different set of rows than C needs columns.
pub(super) struct Compact {
    pub(super) forward: Halo,
    pub(super) adjoint: Halo,
    pub(super) adjoint_exports: Vec<Vec<u32>>,
}

pub(super) struct Halo {
    own: Range<usize>,
    ghosts: Vec<u32>,
    offsets: Vec<usize>,
}

impl Halo {
    fn new(own: Range<usize>, cells: &[Range<usize>], ghosts: Vec<u32>) -> Self {
        let mut offsets: Vec<_> = cells.iter().map(|c| within(&ghosts, c).start).collect();
        offsets.push(ghosts.len());
        Self {
            own,
            ghosts,
            offsets,
        }
    }

    pub(super) fn len(&self) -> usize {
        self.own.len() + self.ghosts.len()
    }

    pub(super) fn slot(&self, i: usize) -> usize {
        if self.own.contains(&i) {
            i - self.own.start
        } else {
            self.own.len()
                + self
                    .ghosts
                    .binary_search(&(i as u32))
                    .expect("subscribed column")
        }
    }

    pub(super) fn unpack<T: Triple>(&self, x: &mut [T], received: &[Vec<f64>]) {
        let mut rest = x;
        let mut chunks = Vec::with_capacity(received.len());
        for (row, span) in received.iter().zip(self.offsets.windows(2)) {
            let (chunk, tail) = rest.split_at_mut(span[1] - span[0]);
            chunks.push((row, chunk));
            rest = tail;
        }
        parallel::update_indexed(&mut chunks, NonZeroUsize::MIN, |_, (message, chunk)| {
            for (at, v) in chunk.iter_mut().enumerate() {
                *v = T::read(message, at);
            }
        });
    }
}

impl Compact {
    pub(super) fn new(
        screen: &ScreenedCurl,
        own: Range<usize>,
        cells: &[Range<usize>],
        imports: &[Vec<u32>],
    ) -> Self {
        let forward = Halo::new(own.clone(), cells, imports.concat());
        let mut ghosts = one_pass::columns(&screen.transpose[own.clone()]);
        ghosts.retain(|&i| !own.contains(&(i as usize)));
        let adjoint = Halo::new(own.clone(), cells, ghosts);
        // Row i is requested exactly once by each remote rank owning a
        // column of i. Rows and their columns are already sorted.
        let mut adjoint_exports = vec![Vec::new(); cells.len()];
        for i in own.clone() {
            for &(j, _) in &screen.rows[i] {
                if !own.contains(&j) {
                    let r = cells.partition_point(|c| c.end <= j);
                    let list = &mut adjoint_exports[r];
                    if list.last() != Some(&(i as u32)) {
                        list.push(i as u32);
                    }
                }
            }
        }
        Self {
            forward,
            adjoint,
            adjoint_exports,
        }
    }
}

impl Team<'_> {
    /// Evaluate a single factor without gathering a whole field. Keep the
    /// original sparse fold order, including structural zero coefficients.
    pub(super) fn sparse_action(
        &self,
        x: &[Vec3],
        halo: &Halo,
        exports: &[Vec<u32>],
        transpose: bool,
    ) -> Result<Vec<Vec3>> {
        let sent = parallel::map_indexed(exports.len(), NonZeroUsize::MIN, |r| {
            Vec3::write(exports[r].iter().map(|&i| x[i as usize - halo.own.start]))
        });
        let counts: Vec<_> = halo
            .offsets
            .windows(2)
            .map(|p| Vec3::words(p[1] - p[0]))
            .collect();
        let received = self.swap("factor halo", sent, &counts)?;
        let mut values = vec![[0.; 3]; halo.ghosts.len()];
        halo.unpack(&mut values, &received);
        let matrix = if transpose {
            &self.screen.transpose
        } else {
            &self.screen.rows
        };
        Ok(parallel::map_indexed(x.len(), CELL_GRAIN, |k| {
            matrix[k + halo.own.start]
                .iter()
                .fold([0.; 3], |sum, &(j, g)| {
                    let slot = halo.slot(j);
                    let value = if slot < x.len() {
                        x[slot]
                    } else {
                        values[slot - x.len()]
                    };
                    add(
                        sum,
                        if transpose {
                            cross(value, g)
                        } else {
                            cross(g, value)
                        },
                    )
                })
        }))
    }
}
