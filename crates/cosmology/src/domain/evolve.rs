//! Synchronized and block KDK on rank-owned particles.
use super::{Result, cells::*, forest::*, law::Law, text, walk::*};
use crate::{
    BlockStepReport, ComovingParticle, FlatLambdaCdm, ParticleMesh, SlabWork, Vec3, block::BinRule,
    finite_vector, mesh::joined, positive, wrap,
};
use mhd_io::Encoder;
use mhd_parallel::reduction::Reductions;
use std::{ops::AddAssign, time::Instant};

/// Wall time of this rank by phase since construction.
#[derive(Clone, Copy, Debug, Default)]
pub struct TreePmSeconds {
    /// Sorting, directory, ownership and migration.
    pub decompose: f64,
    /// Local octrees, shared moments and import.
    pub build: f64,
    pub walk: f64,
    /// Time spent waiting for the slowest rank after a walk.
    pub wait: f64,
    pub mesh: f64,
}

/// Load of this rank in the present decomposition.
#[derive(Clone, Copy, Debug)]
pub struct TreePmLoad {
    pub particles: usize,
    pub cells: usize,
    pub all_cells: usize,
    /// Copies of particles owned by other ranks.
    pub imported: usize,
    pub exported: usize,
    /// Particles sent to a new owner by the last decomposition.
    pub moved: usize,
    /// Work units of the last complete step, scaled by the measured pace of
    /// the rank that did the work if its walk was long enough.
    pub cost: u64,
    pub mesh: SlabWork,
}

/// What rank boundaries equalise. Forces and trajectories are the same.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum TreePmBalance {
    /// Counted work scaled by the measured pace of each rank.
    #[default]
    Measured,
    /// Counted work alone. Boundaries then repeat exactly from run to run.
    Counted,
}

/// Periodic TreePM on particles owned along a Peano–Hilbert curve. All ranks
/// enter construction and every step together. After an error the state is
/// incomplete and later calls fail: continue from the last snapshot.
pub struct DistributedTreePm<'a, L: Reductions> {
    layout: &'a L,
    background: FlatLambdaCdm,
    mesh: ParticleMesh,
    law: Law,
    scale: f64,
    count: u64,
    bodies: Vec<Body>,
    forest: Option<Forest>,
    long: Vec<Vec3>,
    /// Complete short force at the present positions.
    short: Option<Pull>,
    slabs: SlabWork,
    seconds: TreePmSeconds,
    balance: TreePmBalance,
    /// Walk seconds already used for the rank boundaries.
    charged: f64,
    failed: bool,
}

// Fixed work per particle and step outside the tree walk, in walk units.
const BASE_COST: u64 = 400;

/// Mean walk per rank from which its measured time counts for the balance.
const SHORTEST_WALK_MICROS: i64 = 50_000;

fn timed<T>(slot: &mut f64, work: impl FnOnce() -> T) -> T {
    let start = Instant::now();
    let value = work();
    slot.add_assign(start.elapsed().as_secs_f64());
    value
}

/// Time per work unit of one rank relative to all ranks. The bounds keep a
/// disturbed measurement from moving many particles.
fn pace(time: f64, work: f64, all_time: f64, all_work: f64) -> f64 {
    let pace = (time * all_work) / (work * all_time);
    if pace.is_finite() {
        pace.clamp(0.5, 2.)
    } else {
        1.
    }
}

/// Count, mass and unique IDs without a global list.
fn census(l: &impl Reductions, local: &[ComovingParticle], expected: f64) -> Result<u64> {
    let (rank, ranks) = (l.rank(), l.ranks().get());
    let mut out = vec![Vec::new(); ranks];
    let mut mine = Vec::new();
    for p in local {
        let id = p.id.entity();
        let to = (id.counter() ^ id.namespace().rotate_left(17)) % ranks as u64;
        if to as usize == rank {
            mine.push((id.namespace(), id.counter()));
        } else {
            out[to as usize].extend_from_slice(&id.namespace().to_le_bytes());
            out[to as usize].extend_from_slice(&id.counter().to_le_bytes());
        }
    }
    let incoming = l.peer_messages(&out);
    let unique = (|| {
        for bytes in incoming? {
            for row in bytes.chunks_exact(16) {
                let word = |i: usize| u64::from_le_bytes(std::array::from_fn(|k| row[i + k]));
                mine.push((word(0), word(8)));
            }
        }
        mine.sort_unstable();
        match mine.windows(2).find(|w| w[0] == w[1]) {
            Some(w) => Err(format!("duplicate particle {}:{}", w[0].0, w[0].1)),
            None => Ok(()),
        }
    })();
    joined(l, unique)?;
    // Exact in fixed point, hence independent of the initial slices.
    let unit = expected / (1u64 << 40) as f64;
    let mass = local.iter().map(|p| (p.mass / unit) as i64).sum::<i64>();
    let [count, mass] = l.sum_words([local.len() as i64, mass]);
    let slack = count as f64 / (1u64 << 40) as f64;
    if count == 0 || (mass as f64 / (1u64 << 40) as f64 - 1.).abs() > 1e-6 + slack {
        return Err("particle mass sum for the declared cosmology".into());
    }
    Ok(count as u64)
}

fn kick(bodies: &mut [Body], force: &[Vec3], factor: f64) -> Result<()> {
    if bodies.len() != force.len() {
        return Err("inconsistent TreePM force length".into());
    }
    for (b, a) in bodies.iter_mut().zip(force) {
        for (q, g) in b.p.canonical_momentum.iter_mut().zip(a) {
            *q += factor * g;
        }
        finite_vector(b.p.canonical_momentum, "TreePM momentum").map_err(text)?;
    }
    Ok(())
}

impl<'a, L: Reductions> DistributedTreePm<'a, L> {
    /// `particles` is any disjoint local part of the catalogue, in any order.
    /// The mesh needs a Gaussian split and an octree. Positions are comoving
    /// and momenta are q = a v_pec.
    pub fn new(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
    ) -> Result<Self> {
        let balance = TreePmBalance::default();
        Self::with_balance(layout, background, mesh, scale_factor, particles, balance)
    }

    /// As `new`, with an explicit choice for the rank boundaries.
    pub fn with_balance(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
        balance: TreePmBalance,
    ) -> Result<Self> {
        let opening = mesh.opening.ok_or("distributed TreePM needs an octree")?;
        let kernel = mesh.short_kernel().ok_or("missing Gaussian split")?;
        let length = mesh.box_length();
        let mut key = Encoder::new();
        key.string("rank-owned-treepm-v1");
        key.floats(&background.parameters());
        key.usize(mesh.cells_per_axis());
        key.floats(&[length, kernel.cutoff, kernel.spline_radius, opening.theta]);
        key.boolean(opening.order == crate::Multipole::Quadrupole);
        key.float(scale_factor);
        key.boolean(balance == TreePmBalance::Measured);
        layout.agree(&key.finish())?;
        background.hubble(scale_factor).map_err(text)?;
        let expected = positive(
            background.mean_density_today() * length.powi(3),
            "comoving box mass",
        )
        .map_err(text)?;
        let count = census(layout, &particles, expected)?;
        let bodies = particles
            .into_iter()
            .map(|mut p| {
                p.position = p.position.map(|x| wrap(x, length));
                Body::new(p, length)
            })
            .collect();
        let mut state = Self {
            layout,
            background,
            law: Law::new(kernel, opening, background.gravitational_constant()),
            mesh,
            scale: scale_factor,
            count,
            bodies,
            forest: None,
            long: Vec::new(),
            short: None,
            slabs: SlabWork::default(),
            seconds: TreePmSeconds::default(),
            balance,
            charged: 0.,
            failed: false,
        };
        // Start from equal particle counts, then balance the measured work.
        state.place()?;
        state.complete_short()?;
        state.charge();
        state.place()?;
        state.complete_short()?;
        state.charge();
        state.solve_mesh()?;
        Ok(state)
    }

    pub fn particles(&self) -> impl ExactSizeIterator<Item = &ComovingParticle> {
        self.bodies.iter().map(|b| &b.p)
    }

    pub fn scale_factor(&self) -> f64 {
        self.scale
    }

    pub fn global_count(&self) -> u64 {
        self.count
    }

    pub fn seconds(&self) -> TreePmSeconds {
        self.seconds
    }

    /// Total force on the local particles, in the order of `particles`.
    pub fn forces(&self) -> Result<Vec<Vec3>> {
        let short = self.short.as_ref().ok_or("incomplete TreePM state")?;
        ParticleMesh::combine_tree(&short.acceleration, &self.long).map_err(text)
    }

    /// Local short acceleration and global exact, accepted and covered pairs.
    pub fn short_forces(&self) -> Result<(&[Vec3], [u64; 3])> {
        let short = self.short.as_ref().ok_or("incomplete TreePM state")?;
        let c = &short.counts;
        let sums = self
            .layout
            .sum_words([c.exact, c.accepted, c.covered[0]].map(|n| n as i64));
        Ok((&short.acceleration, sums.map(|n| n as u64)))
    }

    /// Short-range interaction energy, with the potential of this rank.
    pub fn short_potential(&self) -> Result<Vec<f64>> {
        let forest = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        Ok(forest
            .pull(self.layout, &self.law, Weights::One, true)?
            .potential)
    }

    pub fn load(&self) -> Result<TreePmLoad> {
        let f = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        Ok(TreePmLoad {
            particles: self.bodies.len(),
            cells: f.domain.owned[self.layout.rank()].len(),
            all_cells: f.domain.cells.len(),
            imported: f.imported,
            exported: f.sent,
            moved: f.domain.moved,
            cost: self.bodies.iter().map(|b| u64::from(b.cost)).sum(),
            mesh: self.slabs,
        })
    }

    /// Give every particle to the owner of its cell and rebuild the trees.
    fn place(&mut self) -> Result<()> {
        let (l, length) = (self.layout, self.mesh.box_length());
        self.forest = None;
        self.short = None;
        let bodies = std::mem::take(&mut self.bodies);
        let (domain, bodies) = timed(&mut self.seconds.decompose, || {
            decompose(l, bodies, length, self.count)
        })?;
        self.bodies = bodies;
        self.grow(domain)
    }

    /// Trees and imports for the same ownership, after a change of bins.
    fn grow(&mut self, domain: Domain) -> Result<()> {
        let cutoff = self.law.kernel.cutoff;
        let length = self.mesh.box_length();
        self.forest = Some(timed(&mut self.seconds.build, || {
            Forest::new(self.layout, domain, &self.bodies, length, cutoff)
        })?);
        Ok(())
    }

    fn pull(&mut self, weights: Weights<'_>) -> Result<Pull> {
        let l = self.layout;
        let forest = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        let pull = timed(&mut self.seconds.walk, || {
            forest.pull(l, &self.law, weights, false)
        });
        let pull = timed(&mut self.seconds.wait, || joined(l, pull))?;
        for (i, &cost) in pull.cost.iter().enumerate() {
            let part = &mut self.bodies[forest.domain.starts[i]..forest.domain.starts[i + 1]];
            let each = u32::try_from(cost / part.len() as u64).unwrap_or(u32::MAX);
            for b in part {
                b.spent = b.spent.saturating_add(each);
            }
        }
        Ok(pull)
    }

    fn complete_short(&mut self) -> Result<()> {
        if self.short.is_none() {
            self.short = Some(self.pull(Weights::One)?);
        }
        Ok(())
    }

    /// Use the work since the last call for the next rank boundaries. Work
    /// units ignore caches and the speed of a core, so each rank scales them by
    /// its measured walk time per unit, relative to all ranks. Forces do not
    /// depend on the boundaries, hence not on this measurement.
    fn charge(&mut self) {
        let spent: u64 = self.bodies.iter().map(|b| u64::from(b.spent)).sum();
        let micros = 1e6 * (self.seconds.walk - self.charged);
        self.charged = self.seconds.walk;
        let [all_micros, all_spent] = self.layout.sum_words([micros as i64, spent as i64]);
        // Milliseconds are mostly noise, and then the balance does not matter.
        let enough = self.balance == TreePmBalance::Measured
            && all_micros > SHORTEST_WALK_MICROS * self.layout.ranks().get() as i64;
        let factor = if enough {
            pace(micros, spent as f64, all_micros as f64, all_spent as f64)
        } else {
            1.
        };
        for b in &mut self.bodies {
            b.cost = ((f64::from(b.spent) * factor) as u32).saturating_add(BASE_COST as u32);
            b.spent = 0;
        }
    }

    fn solve_mesh(&mut self) -> Result<()> {
        let l = self.layout;
        let particles: Vec<_> = self.bodies.iter().map(|b| b.p).collect();
        let forest = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        let (long, slabs) = timed(&mut self.seconds.mesh, || {
            self.mesh
                .grouped_mesh_forces(l, &particles, &forest.domain.starts, self.law.gravity)
        })?;
        (self.long, self.slabs) = (long, slabs);
        Ok(())
    }

    fn drift(&mut self, factor: f64) -> Result<()> {
        let length = self.mesh.box_length();
        let bodies = std::mem::take(&mut self.bodies);
        let moved = self
            .layout
            .with_local_team(|| {
                mhd_parallel::try_map(bodies.len(), |i| {
                    let mut b = bodies[i];
                    let x = std::array::from_fn(|k| {
                        b.p.position[k] + factor * b.p.canonical_momentum[k]
                    });
                    b.p.position = finite_vector(x, "TreePM drift")
                        .map_err(text)?
                        .map(|x| wrap(x, length));
                    b.key = locate(b.p.position, length);
                    Ok(b)
                })
            })
            .and_then(|r| r);
        self.bodies = joined(self.layout, moved)?;
        self.place()
    }

    fn guarded<T>(&mut self, work: impl FnOnce(&mut Self) -> Result<T>) -> Result<T> {
        if self.failed {
            return Err("TreePM state failed earlier: restart from a snapshot".into());
        }
        self.failed = true;
        let value = work(self)?;
        self.failed = false;
        Ok(value)
    }

    /// Reject bad arguments on all ranks before the state changes.
    fn epoch(&self, label: &str, end: f64, more: &[f64]) -> Result<()> {
        let mut key = Encoder::new();
        key.string(label);
        key.float(self.scale);
        key.float(end);
        for &x in more {
            key.float(x);
        }
        self.layout.agree(&key.finish())?;
        self.background
            .step_factors(self.scale, end)
            .map(|_| ())
            .map_err(text)
    }

    /// Symmetric KDK with one shared step.
    pub fn step_to(&mut self, end: f64) -> Result<()> {
        self.epoch("rank-owned-treepm-step", end, &[])?;
        let (first, drift, last) = self
            .background
            .step_factors(self.scale, end)
            .map_err(text)?;
        self.guarded(|s| {
            let force = s.forces()?;
            let kicked = kick(&mut s.bodies, &force, first);
            joined(s.layout, kicked)?;
            s.drift(drift)?;
            s.complete_short()?;
            s.solve_mesh()?;
            let force = joined(s.layout, s.forces())?;
            let kicked = kick(&mut s.bodies, &force, last);
            joined(s.layout, kicked)?;
            s.charge();
            s.scale = end;
            Ok(())
        })
    }

    /// The scheme of `ComovingSystem::block_step_to`: dyadic bins in ln(a),
    /// reciprocal pair kicks on the faster clock, one mesh kick at each end.
    pub fn block_step_to(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport> {
        self.epoch(
            "rank-owned-treepm-block",
            end,
            &[eta, f64::from(maximum_bin)],
        )?;
        let softening = self.mesh.comoving_softening().ok_or("missing softening")?;
        let rule = BinRule::new(
            self.background,
            self.scale,
            end,
            eta,
            softening,
            maximum_bin,
        )
        .map_err(text)?;
        let force = self.forces()?;
        let bins = joined(
            self.layout,
            force
                .iter()
                .map(|&g| rule.bin(g).map_err(text))
                .collect::<Result<Vec<_>>>(),
        )?;
        self.guarded(|s| s.block(end, bins))
    }

    fn block(&mut self, end: f64, bins: Vec<u8>) -> Result<BlockStepReport> {
        let mut population = [0i64; CLOCKS];
        let mut changed = false;
        for (b, bin) in self.bodies.iter_mut().zip(bins) {
            changed |= b.bin != bin;
            b.bin = bin;
            population[usize::from(bin)] += 1;
        }
        let population = self.layout.sum_words(population);
        let finest = population.iter().rposition(|&n| n > 0).unwrap_or(0);
        let single = population.iter().filter(|&&n| n > 0).count() == 1;
        if self.layout.sum_words([i64::from(changed)])[0] > 0 && !single {
            let forest = self.forest.take().ok_or("incomplete TreePM state")?;
            self.grow(forest.domain)?;
        }
        let (start, stop) = (self.scale.ln(), end.ln());
        let (first, _, last) = self
            .background
            .log_step_factors(start, stop)
            .map_err(text)?;
        let kicked = kick(&mut self.bodies, &self.long, first);
        joined(self.layout, kicked)?;
        let mut clock = Clock {
            finest,
            single,
            pending: [(0., 0); CLOCKS],
            pairs: [0; CLOCKS],
        };
        self.advance(&mut clock, 0, start, stop)?;
        self.flush(&mut clock)?;
        self.complete_short()?;
        self.solve_mesh()?;
        let kicked = kick(&mut self.bodies, &self.long, last);
        joined(self.layout, kicked)?;
        self.charge();
        self.scale = end;
        let pairs = self.layout.sum_words(clock.pairs.map(|n| n as i64));
        Ok(BlockStepReport {
            particles_per_bin: population[..=finest].iter().map(|&n| n as usize).collect(),
            pair_kicks_per_bin: pairs[..=finest].iter().map(|&n| n as u64).collect(),
            finest_intervals: 1 << finest,
            mesh_evaluations: 1,
        })
    }

    fn advance(&mut self, clock: &mut Clock, bin: usize, start: f64, end: f64) -> Result<()> {
        let (first, drift, last) = self.background.log_step_factors(start, end).map_err(text)?;
        clock.queue(bin, first);
        if bin == clock.finest {
            self.flush(clock)?;
            self.drift(drift)?;
        } else {
            let middle = (start + end) / 2.;
            self.advance(clock, bin + 1, start, middle)?;
            self.advance(clock, bin + 1, middle, end)?;
        }
        clock.queue(bin, last);
        Ok(())
    }

    /// Apply all kicks waiting for the present positions in one walk.
    fn flush(&mut self, clock: &mut Clock) -> Result<()> {
        let pending = std::mem::replace(&mut clock.pending, [(0., 0); CLOCKS]);
        if clock.single {
            // Every pair is on the only occupied clock.
            let (factor, count) = pending[clock.finest];
            if count > 0 {
                self.complete_short()?;
                let short = self.short.as_ref().ok_or("incomplete TreePM state")?;
                clock.pairs[clock.finest] += short.counts.covered[0] * count;
                let kicked = kick(&mut self.bodies, &short.acceleration, factor);
                joined(self.layout, kicked)?;
            }
            return Ok(());
        }
        let factors = pending.map(|(f, _)| f);
        if factors.iter().all(|&f| f == 0.) {
            return Ok(());
        }
        let pull = self.pull(Weights::Clocks(&factors))?;
        for ((sum, n), (_, count)) in clock.pairs.iter_mut().zip(pull.counts.covered).zip(pending) {
            *sum += n * count;
        }
        let kicked = kick(&mut self.bodies, &pull.acceleration, 1.);
        joined(self.layout, kicked)?;
        Ok(())
    }
}

struct Clock {
    finest: usize,
    single: bool,
    pending: [(f64, u64); CLOCKS],
    pairs: [u64; CLOCKS],
}

impl Clock {
    fn queue(&mut self, bin: usize, factor: f64) {
        let (sum, count) = &mut self.pending[bin];
        *sum += factor;
        *count += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::pace;

    #[test]
    fn pace_is_relative_and_bounded() {
        assert_eq!(pace(3., 10., 12., 40.), 1.);
        assert_eq!(pace(3., 10., 8., 40.), 1.5);
        assert_eq!(pace(30., 10., 12., 40.), 2.);
        assert_eq!(pace(0., 10., 12., 40.), 0.5);
        for idle in [pace(0., 0., 12., 40.), pace(0., 0., 0., 0.)] {
            assert_eq!(idle, 1.);
        }
    }
}
