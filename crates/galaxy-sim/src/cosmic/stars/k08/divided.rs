//! One replicated K08 sink. Only owners nominate and supply donors.
//! A reduction tree discards everything beyond the enclosing shell at
//! every level. The source never needs to know where a star is stored.

use super::{
    Conserved, CosmicError, Donor, Gas, K08, Kernel, NEIGHBOURS, Source, Star, StarConfig, Vec3,
    dot, sub,
};
use crate::{cosmic::GAMMA, voronoi::Domain};
use mhd_parallel::peers::{self, Peers};
use std::collections::BinaryHeap;

const SHELL: usize = NEIGHBOURS + 1;
const LOST: CosmicError = CosmicError::BlackHole("lost contact during K08 reduction");

impl K08 {
    /// Advance the standalone, replicated sink on a divided periodic box.
    /// All peers enter together with the same sink, epoch, interval, units
    /// and optional seed site. Supply local stars once each, without ghosts.
    /// The caller selects the potential minimum, integrates the orbit and
    /// refreshes gravity when the return value is true. Gas and sink remain
    /// unchanged on a rejected transfer.
    pub fn advance_divided(
        &mut self,
        gas: &mut Gas,
        stars: &[Star],
        units: StarConfig,
        a: f64,
        seconds: f64,
        seed_site: Option<Vec3>,
    ) -> Result<bool, CosmicError> {
        let p = peers::current().ok_or(CosmicError::Setup("divided K08 needs peers"))?;
        let width = gas.domain.width[0];
        let count = gas.count();
        let config = self.config;
        let mut common = vec![
            width,
            count as f64,
            units.h,
            a,
            seconds,
            config.seed_a,
            f64::from_bits(config.anchor as u64),
            config.radius_kpc_h,
            f64::from(seed_site.is_some()),
            f64::from(self.hole.is_some()),
        ];
        common.extend(seed_site.unwrap_or_default());
        common.extend(self.total.values());
        if let Some(hole) = self.hole {
            common.extend(hole.position);
            common.extend(hole.velocity);
            common.extend([
                hole.mass,
                hole.metals,
                hole.active_since.unwrap_or_default(),
            ]);
        }
        let layout = gas.part().is_some_and(|part| {
            let b = part.bounds();
            b.len() == p.size() + 1
                && part.own().len() == b[p.rank() + 1] - b[p.rank()]
                && (part.own().is_empty() || part.name(part.own().start) == b[p.rank()])
        });
        let valid = layout
            && p.size() <= i32::MAX as usize
            && count >= SHELL
            && width > 0.0
            && gas.domain == Domain::cube(width, true)
            && gas.gamma == GAMMA
            && units.h > 0.0
            && a > 0.0
            && a <= 1.0
            && seconds > 0.0
            && config.seed_a > 0.0
            && config.seed_a <= 1.0
            && config.radius_kpc_h > 0.0
            && config.radius(config.seed_a) <= width * 0.5
            && common.iter().all(|v| v.is_finite())
            && self.hole.is_none_or(|h| {
                a >= config.seed_a
                    && h.mass >= 0.0
                    && h.metals >= 0.0
                    && h.active_since
                        .is_none_or(|t| t >= config.seed_a && t <= a && h.mass >= Self::SEED_MASS)
            })
            && stars.iter().all(|s| {
                s.mass.is_finite() && s.mass >= 0.0 && s.position.iter().all(|x| x.is_finite())
            });
        // No process may branch on its own idea of the current epoch,
        // activation or sink until the peers have agreed.
        if !peers::agree(valid) || !peers::alike(&common) {
            return Err(CosmicError::BlackHole(
                "invalid or inconsistent divided K08 input",
            ));
        }
        let mut next = self.clone();
        let changed = next.update(
            Source {
                gas,
                stars,
                peers: Some(&*p),
            },
            units,
            a,
            seconds,
            seed_site,
        )?;
        *self = next;
        Ok(changed)
    }
}

pub(super) fn host_mass(
    p: Option<&dyn Peers>,
    masses: impl Iterator<Item = f64>,
) -> Result<f64, CosmicError> {
    super::super::sum::nonnegative(
        p,
        masses,
        LOST,
        CosmicError::BlackHole("stellar aperture mass overflow"),
    )
}

// Squared distances are nonnegative finite binary64. Their bit order
// coincides with total_cmp, followed by the global (u32) gas index.
type Near = BinaryHeap<(u64, usize)>;

fn offer(heap: &mut Near, key: (u64, usize)) {
    if heap.len() < SHELL {
        heap.push(key);
    } else if key < *heap.peek().unwrap() {
        *heap.peek_mut().unwrap() = key;
    }
}

fn shell(p: &dyn Peers, gas: &Gas, site: Vec3) -> Result<[[i64; 2]; SHELL], CosmicError> {
    let mut heap = Near::with_capacity(SHELL);
    let mut valid = true;
    for i in gas.own() {
        let d = gas.domain.nearest_image(sub(gas.home(i), site));
        let square = dot(d, d);
        valid &= square.is_finite();
        offer(&mut heap, (square.to_bits(), gas.name(i)));
    }
    if !peers::agree(valid) {
        return Err(CosmicError::BlackHole("non-finite donor distance"));
    }
    let (rank, size) = (p.rank(), p.size());
    let mut stride = 1;
    while stride < size {
        let mut out = vec![vec![]; size];
        let mut counts = vec![0; size];
        let side = rank % (2 * stride);
        if side == stride {
            let message = &mut out[rank - stride];
            for &(bits, name) in &heap {
                message.extend([f64::from_bits(bits), name as f64]);
            }
            message.resize(2 * SHELL, -1.0);
        } else if side == 0 && rank + stride < size {
            counts[rank + stride] = 2 * SHELL;
        }
        let incoming = p.exchange(out, &counts).map_err(|_| LOST)?;
        if side == 0 && rank + stride < size {
            for pair in incoming[rank + stride].as_chunks::<2>().0 {
                if pair[1] >= 0.0 {
                    offer(&mut heap, (pair[0].to_bits(), pair[1] as usize));
                }
            }
        }
        stride *= 2;
    }
    // A single writer broadcasts its ordered keys by integer all-reduce.
    let mut ordered = [[0_i64; 2]; SHELL];
    if rank == 0 {
        for (row, (bits, name)) in ordered.iter_mut().zip(heap.into_sorted_vec()) {
            *row = [bits as i64, name as i64 + 1];
        }
    }
    p.sum(ordered.as_flattened_mut()).map_err(|_| LOST)?;
    if ordered[SHELL - 1][1] == 0 {
        return Err(CosmicError::BlackHole("missing K08 donors"));
    }
    Ok(ordered)
}

pub(super) fn nearest(p: &dyn Peers, gas: &Gas, site: Vec3) -> Result<Kernel, CosmicError> {
    let keys = shell(p, gas, site)?;
    let radius = f64::from_bits(keys[NEIGHBOURS][0] as u64).sqrt().next_up();
    let part = gas.part().unwrap();
    // Exactly one contributor per row. Preserve all bits, including signed
    // zeros, without an order-dependent floating point reduction.
    let mut rows = [[0_i64; 11]; NEIGHBOURS];
    for (row, [_, id]) in rows.iter_mut().zip(keys) {
        if let Some(i) = part
            .place(id as usize - 1)
            .filter(|i| part.own().contains(i))
        {
            let q = gas.cells[i];
            let [x, y, z] = q.momentum;
            let [m, c, w, s] = q.tracers;
            row[0] = 1;
            row[1..].copy_from_slice(
                &[
                    gas.mesh.shapes[i].volume,
                    q.mass,
                    x,
                    y,
                    z,
                    q.energy,
                    m,
                    c,
                    w,
                    s,
                ]
                .map(|v| v.to_bits() as i64),
            );
        }
    }
    p.sum(rows.as_flattened_mut()).map_err(|_| LOST)?;
    let mut donors = Vec::with_capacity(NEIGHBOURS);
    for (row, [bits, id]) in rows.into_iter().zip(keys) {
        let [_, volume, mass, x, y, z, energy, m, c, w, s] = row.map(|v| f64::from_bits(v as u64));
        let cell = Conserved {
            mass,
            momentum: [x, y, z],
            energy,
            tracers: [m, c, w, s],
        };
        if !(row[0] == 1
            && volume > 0.0
            && volume.is_finite()
            && mass > c
            && c >= 0.0
            && cell.thermal() > 0.0
            && cell.tracers.iter().all(|v| v.is_finite()))
        {
            return Err(CosmicError::BlackHole("invalid K08 donor or ownership"));
        }
        donors.push(Donor {
            name: id as usize - 1,
            square: f64::from_bits(bits as u64),
            volume,
            cell,
            share: 0.0,
        });
    }
    Ok(Kernel { radius, donors })
}

#[test]
fn exact_host_mass_rounds_once_under_repartition() {
    use peers::local;
    let tiny = f64::from_bits(1);
    let half = f64::EPSILON / 2.0;
    for size in [1, 2, 3, 5] {
        let answers = local::run(size, |rank| {
            let peers = peers::current().unwrap();
            let mass = |parts: &[f64]| {
                host_mass(
                    Some(&*peers),
                    parts.iter().copied().skip(rank).step_by(size),
                )
            };
            [
                mass(&[]),
                mass(&[-0.0, -0.0]),
                mass(&[-0.0, 0.0]),
                mass(&[tiny, tiny]),
                mass(&[1.0, half]),
                mass(&[1.0, half, tiny]),
                mass(&[1.0_f64.next_up(), half]),
                mass(&[1.0, half / 2.0, half / 2.0, half / 2.0]),
                mass(&[f64::MIN_POSITIVE.next_down(), tiny]),
                mass(&[f64::MAX, tiny]),
                mass(&[f64::MAX, f64::MAX]),
            ]
        });
        for answers in answers {
            let expected = [
                -0.0,
                -0.0,
                0.0,
                2.0 * tiny,
                1.0,
                1.0_f64.next_up(),
                1.0_f64.next_up().next_up(),
                1.0_f64.next_up(),
                f64::MIN_POSITIVE,
                f64::MAX,
            ];
            for (answer, value) in answers.iter().zip(expected) {
                assert_eq!(answer.as_ref().unwrap().to_bits(), value.to_bits());
            }
            assert!(answers.last().unwrap().is_err());
        }
    }
}
