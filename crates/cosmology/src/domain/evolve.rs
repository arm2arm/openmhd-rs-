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
    /// Work units of all walks of this rank in the last complete step.
    pub cost: u64,
    pub mesh: SlabWork,
}

/// What rank boundaries equalise, separately for every kind of substep. Forces
/// and trajectories are the same.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum TreePmBalance {
    /// Counted work scaled by the measured pace of each rank.
    #[default]
    Measured,
    /// Counted work alone, also for the shortest walks. Boundaries then
    /// repeat exactly from run to run.
    Counted,
    /// Like `Counted`, but when no prior workload is available, keep
    /// the first particle-count partition for the force solve. The first
    /// walk supplies work estimates for the next decomposition. On
    /// clustered inputs that first partition can be poorly balanced.
    CountedSinglePass,
}

thread_local! {
    static BALANCE: std::cell::Cell<TreePmBalance> = const {
        std::cell::Cell::new(TreePmBalance::Measured)
    };
}

impl TreePmBalance {
    fn current() -> Self {
        BALANCE.get()
    }

    /// Construct fields in `run` using this execution policy on the calling thread.
    /// Use the same policy on all ranks. Explicit `with_balance` arguments still win.
    /// Existing fields and other threads (including worker threads) are unaffected.
    /// This lets a driver profile repeatable partitions across multiple short-lived
    /// fields without adding execution options to physical checkpoint data.
    pub fn scope<T>(self, run: impl FnOnce() -> T) -> T {
        struct Restore(TreePmBalance);
        impl Drop for Restore {
            fn drop(&mut self) {
                BALANCE.set(self.0);
            }
        }
        let _restore = Restore(BALANCE.replace(self));
        run()
    }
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
    /// Particle rows received and sent at nonsynchronized drift endpoints.
    interior: [u64; 2],
    seconds: TreePmSeconds,
    balance: TreePmBalance,
    /// Slowest clock with a kick at the present positions. The next walk
    /// covers the pairs of this and all faster clocks.
    level: usize,
    /// Level whose work set the present rank boundaries.
    cut: usize,
    /// Work of the last walk of each level on all ranks.
    known: [Option<u64>; LEVELS],
    /// Work of this rank in the present and in the last complete step.
    work: [u64; 2],
    /// Whether walks find the potential too.
    weigh: bool,
    failed: bool,
}

/// Work per rank, about 0.1 s, from which a walk gets its own rank boundaries.
/// Below it, moving the particles costs more than the balance saves.
const WORTH_MOVING: u64 = 16_000_000;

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

/// Level whose work should set the boundaries before a walk of `level`.
/// `least` is the work of all ranks from which a walk gets its own.
fn choose(level: usize, cut: usize, known: &[Option<u64>; LEVELS], least: u64) -> usize {
    let worth = |k: &usize| known[*k].is_some_and(|w| w >= least);
    match known[level] {
        Some(_) if worth(&level) => level,
        Some(_) => cut,
        // Not measured yet. The nearest slower clock comes closest.
        None => (0..level).rev().find(worth).unwrap_or(cut),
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
            for row in bytes.as_chunks::<16>().0 {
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

/// A component drift lies between two full kicks supplied by the mixed solver.
#[derive(Clone, Copy, PartialEq)]
enum Kicks {
    Full,
    ShortCorrection,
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
        let balance = TreePmBalance::current();
        Self::with_balance(layout, background, mesh, scale_factor, particles, balance)
    }

    /// As `new`, with the work of each particle from an earlier [`Self::works`],
    /// level 0. The first walk is then balanced already and not repeated.
    /// Forces do not depend on it.
    pub fn with_work(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
        work: &[f64],
    ) -> Result<Self> {
        let balance = TreePmBalance::current();
        let work = Some(work);
        Self::start(
            layout,
            background,
            mesh,
            scale_factor,
            particles,
            balance,
            work,
            false,
            None,
        )
    }

    /// As `new`, or `with_work` with the work of each particle. The walk for the
    /// forces then also finds [`Self::short_potential`], which else takes another.
    pub fn weighed(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
        work: Option<&[f64]>,
    ) -> Result<Self> {
        let balance = TreePmBalance::current();
        Self::start(
            layout,
            background,
            mesh,
            scale_factor,
            particles,
            balance,
            work,
            true,
            None,
        )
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
        Self::start(
            layout,
            background,
            mesh,
            scale_factor,
            particles,
            balance,
            None,
            false,
            None,
        )
    }

    #[expect(clippy::too_many_arguments)]
    fn start(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        particles: Vec<ComovingParticle>,
        balance: TreePmBalance,
        work: Option<&[f64]>,
        weigh: bool,
        other_mass: Option<f64>,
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
        key.boolean(balance == TreePmBalance::CountedSinglePass);
        key.boolean(work.is_some());
        if let Some(mass) = other_mass {
            key.string("component-drift-v1");
            key.float(mass);
        }
        layout.agree(&key.finish())?;
        background.hubble(scale_factor).map_err(text)?;
        let expected = positive(
            background.mean_density_today() * length.powi(3),
            "comoving box mass",
        )
        .map_err(text)?;
        let expected = match other_mass {
            Some(mass) if mass > 0. && mass < expected => expected - mass,
            Some(_) => return Err("invalid mass outside the TreePM component".into()),
            None => expected,
        };
        let count = census(layout, &particles, expected)?;
        let known = match work {
            Some(work) if work.len() != particles.len() => {
                Err("one value of work for each particle".into())
            }
            Some(work) if work.iter().any(|w| !(0.0..1e18).contains(w)) => {
                Err("invalid work of a particle".into())
            }
            _ => Ok(()),
        };
        joined(layout, known)?;
        let mut bodies: Vec<Body> = particles
            .into_iter()
            .map(|mut p| {
                p.position = p.position.map(|x| wrap(x, length));
                Body::new(p, length)
            })
            .collect();
        for (body, work) in bodies.iter_mut().zip(work.unwrap_or_default()) {
            body.cost[0] = compact(*work);
        }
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
            interior: [0; 2],
            seconds: TreePmSeconds::default(),
            balance,
            level: 0,
            cut: 0,
            known: [None; LEVELS],
            work: [0; 2],
            weigh: false,
            failed: false,
        };
        // A provisional walk only estimates cost. All other first walks
        // supply the actual forces and any requested potential together.
        let repartition = layout.ranks().get() > 1
            && work.is_none()
            && balance != TreePmBalance::CountedSinglePass;
        state.weigh = weigh && !repartition;
        state.place(0)?;
        state.complete_short()?;
        // Forces do not depend on the boundaries, and one rank has none.
        if repartition {
            state.weigh = weigh;
            state.work[0] = 0;
            state.place(0)?;
            state.complete_short()?;
        }
        state.close();
        state.weigh = false;
        state.solve_mesh()?;
        Ok(state)
    }

    pub fn particles(&self) -> impl ExactSizeIterator<Item = &ComovingParticle> {
        self.bodies.iter().map(|b| &b.p)
    }

    /// Measured tree work of every particle in the last walk of each level, in
    /// the order of `particles`. Level 0 moves all particles, and level k those
    /// on clocks of at least k. The particles of one cell share its work.
    pub fn works(&self) -> impl ExactSizeIterator<Item = [f64; LEVELS]> {
        self.bodies.iter().map(|b| b.works())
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
        if let Some(short) = self.short.as_ref().filter(|s| !s.potential.is_empty()) {
            return Ok(short.potential.clone());
        }
        let forest = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        Ok(forest
            .pull(self.layout, &self.law, Weights::One, true)?
            .potential)
    }

    /// Cumulative imported and exported particle rows on this rank at interior
    /// drifts of the last step. Excludes ownership migration and shared moments.
    /// The full synchronized endpoint is accounted for separately by [Self::load].
    pub fn interior_exchange(&self) -> [u64; 2] {
        self.interior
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
            cost: self.work[1],
            mesh: self.slabs,
        })
    }

    /// Give every particle to the owner of its cell and rebuild the trees.
    fn place(&mut self, first_bin: usize) -> Result<()> {
        let (l, length) = (self.layout, self.mesh.box_length());
        self.forest = None;
        self.short = None;
        let bodies = std::mem::take(&mut self.bodies);
        let least = match self.balance {
            TreePmBalance::Measured => WORTH_MOVING * l.ranks().get() as u64,
            TreePmBalance::Counted | TreePmBalance::CountedSinglePass => 1,
        };
        self.cut = choose(self.level, self.cut, &self.known, least);
        let (domain, bodies) = timed(&mut self.seconds.decompose, || {
            decompose(l, bodies, length, self.count, self.cut)
        })?;
        self.bodies = bodies;
        self.grow(domain, first_bin)
    }

    /// Trees and imports for the same ownership, after a change of bins.
    fn grow(&mut self, domain: Domain, first_bin: usize) -> Result<()> {
        let cutoff = self.law.kernel.cutoff;
        let length = self.mesh.box_length();
        self.forest = Some(timed(&mut self.seconds.build, || {
            Forest::new(self.layout, domain, &self.bodies, length, cutoff, first_bin)
        })?);
        Ok(())
    }

    fn pull(&mut self, weights: Weights<'_>) -> Result<Pull> {
        let l = self.layout;
        let forest = self.forest.as_ref().ok_or("incomplete TreePM state")?;
        let before = self.seconds.walk;
        let pull = timed(&mut self.seconds.walk, || {
            forest.pull(l, &self.law, weights, self.weigh)
        });
        let pull = timed(&mut self.seconds.wait, || joined(l, pull))?;
        // The next walk of this level gets boundaries from this one. Work units
        // ignore caches and the speed of a core, so each rank scales them by
        // its measured time per unit, relative to all ranks. Forces do not
        // depend on the boundaries, hence not on this measurement.
        let work: u64 = pull.cost.iter().sum();
        let micros = 1e6 * (self.seconds.walk - before);
        let [all_micros, all_work] = l.sum_words([micros as i64, work as i64]);
        // Milliseconds are mostly noise, and then the balance does not matter.
        let enough = self.balance == TreePmBalance::Measured
            && all_micros > SHORTEST_WALK_MICROS * l.ranks().get() as i64;
        let factor = if enough {
            pace(micros, work as f64, all_micros as f64, all_work as f64)
        } else {
            1.
        };
        for (i, &cost) in pull.cost.iter().enumerate() {
            let part = &mut self.bodies[forest.domain.starts[i]..forest.domain.starts[i + 1]];
            let each = compact(factor * cost as f64 / part.len() as f64);
            for b in part {
                b.cost[self.level] = each;
            }
        }
        self.known[self.level] = Some(all_work as u64);
        self.work[0] += work;
        Ok(pull)
    }

    fn complete_short(&mut self) -> Result<()> {
        if self.short.is_none() {
            self.short = Some(self.pull(Weights::One)?);
        }
        Ok(())
    }

    /// End the work account of a step.
    fn close(&mut self) {
        self.work = [0, self.work[0]];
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

    fn drift(&mut self, factor: f64, first_bin: usize) -> Result<()> {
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
        self.place(first_bin)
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
            s.level = 0;
            s.interior = [0; 2];
            s.drift(drift, 0)?;
            s.complete_short()?;
            s.solve_mesh()?;
            let force = joined(s.layout, s.forces())?;
            let kicked = kick(&mut s.bodies, &force, last);
            joined(s.layout, kicked)?;
            s.close();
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
        self.block_step(end, eta, maximum_bin, false)
    }

    /// The same block step as [Self::block_step_to], importing a remote cell
    /// at an interior drift only if it can have a pair on an active clock.
    /// All ranks must choose the same method. Endpoints keep the full force
    /// and need no extra restart state.
    pub fn block_step_with_active_imports(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport> {
        self.block_step(end, eta, maximum_bin, true)
    }

    /// Replace the shared drift of one component in a mixed KDK step.
    ///
    /// The caller has already applied the joint opening kick and must apply
    /// the joint closing kick at the returned positions. Only the difference
    /// between the fine and coarse *short* impulses within this component is
    /// applied here. Its own initial TreePM force sets the bins. The mixed
    /// mesh and all cross-component interactions stay on the outer clock.
    ///
    /// Supply the total mass in the other components on every rank. The
    /// returned disjoint slices keep particle IDs but can change owners.
    #[expect(clippy::too_many_arguments)]
    pub fn drift_component(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        interval: std::ops::Range<f64>,
        particles: Vec<ComovingParticle>,
        other_mass: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<(Vec<ComovingParticle>, BlockStepReport)> {
        Self::drift_component_observed(
            layout,
            background,
            mesh,
            interval,
            particles,
            other_mass,
            eta,
            maximum_bin,
            |_, _| {},
        )
    }

    /// As [Self::drift_component], visiting each returned local particle
    /// with the bin carried through the drift. Use this to count species
    /// without gathering IDs or repeating the initial TreePM evaluation.
    /// The callback runs after the successful final correction. It must
    /// not perform collectives since the number of local particles varies.
    #[expect(clippy::too_many_arguments)]
    pub fn drift_component_observed(
        layout: &'a L,
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        interval: std::ops::Range<f64>,
        particles: Vec<ComovingParticle>,
        other_mass: f64,
        eta: f64,
        maximum_bin: u8,
        mut observe: impl FnMut(&ComovingParticle, u8),
    ) -> Result<(Vec<ComovingParticle>, BlockStepReport)> {
        let mut field = Self::start(
            layout,
            background,
            mesh,
            interval.start,
            particles,
            TreePmBalance::current(),
            None,
            false,
            Some(other_mass),
        )?;
        let end = interval.end;
        field.epoch("component-drift-v1", end, &[eta, f64::from(maximum_bin)])?;
        let bins = field.bins(end, eta, maximum_bin)?;
        let report = field.block(end, bins, true, Kicks::ShortCorrection)?;
        let particles = field
            .bodies
            .into_iter()
            .map(|b| {
                observe(&b.p, b.bin);
                b.p
            })
            .collect();
        Ok((particles, report))
    }

    fn block_step(
        &mut self,
        end: f64,
        eta: f64,
        maximum_bin: u8,
        active_imports: bool,
    ) -> Result<BlockStepReport> {
        let label = if active_imports {
            "rank-owned-treepm-active-imports-v1"
        } else {
            "rank-owned-treepm-block"
        };
        self.epoch(label, end, &[eta, f64::from(maximum_bin)])?;
        let bins = self.bins(end, eta, maximum_bin)?;
        self.guarded(|s| s.block(end, bins, active_imports, Kicks::Full))
    }

    fn bins(&self, end: f64, eta: f64, maximum_bin: u8) -> Result<Vec<u8>> {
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
        joined(
            self.layout,
            force
                .iter()
                .map(|&g| rule.bin(g).map_err(text))
                .collect::<Result<Vec<_>>>(),
        )
    }

    fn block(
        &mut self,
        end: f64,
        bins: Vec<u8>,
        active_imports: bool,
        kicks: Kicks,
    ) -> Result<BlockStepReport> {
        self.interior = [0; 2];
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
            self.grow(forest.domain, 0)?;
        }
        let (start, stop) = (self.scale.ln(), end.ln());
        let (first, _, last) = self
            .background
            .log_step_factors(start, stop)
            .map_err(text)?;
        let mut clock = Clock {
            finest,
            single,
            active_imports,
            pending: [(0., 0); CLOCKS],
            pairs: [0; CLOCKS],
            drifts: 0,
        };
        if kicks == Kicks::Full {
            let kicked = kick(&mut self.bodies, &self.long, first);
            joined(self.layout, kicked)?;
        } else {
            clock.subtract_outer(first);
        }
        self.level = 0;
        self.advance(&mut clock, 0, start, stop)?;
        if kicks == Kicks::ShortCorrection {
            clock.subtract_outer(last);
        }
        self.flush(&mut clock)?;
        if kicks == Kicks::Full {
            self.complete_short()?;
            self.solve_mesh()?;
            let kicked = kick(&mut self.bodies, &self.long, last);
            joined(self.layout, kicked)?;
        }
        self.close();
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
            // The work estimate has fewer slots than there are physical bins.
            // Use the untruncated clock for the next pair walk.
            let first = clock.drifted();
            self.level = first.min(LEVELS - 1);
            self.drift(drift, if clock.active_imports { first } else { 0 })?;
            if clock.drifts < 1 << clock.finest {
                let f = self.forest.as_ref().ok_or("incomplete TreePM state")?;
                self.interior[0] += f.imported as u64;
                self.interior[1] += f.sent as u64;
            }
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
            if count > 0 && factor != 0. {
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
    active_imports: bool,
    pending: [(f64, u64); CLOCKS],
    pairs: [u64; CLOCKS],
    drifts: u64,
}

impl Clock {
    /// Each pair already receives both outer half kicks from the mixed
    /// solver. Subtract their coefficients before the walk, so bin zero
    /// cancels exactly, including in the presence of faster neighbours.
    fn subtract_outer(&mut self, factor: f64) {
        for (sum, _) in &mut self.pending[..=self.finest] {
            *sum -= factor;
        }
    }

    /// Count one more finest interval and find the slowest clock that ends
    /// with it. The end of the step is on all clocks.
    fn drifted(&mut self) -> usize {
        self.drifts += 1;
        if self.single {
            0
        } else {
            self.finest
                .saturating_sub(self.drifts.trailing_zeros() as usize)
        }
    }

    fn queue(&mut self, bin: usize, factor: f64) {
        let (sum, count) = &mut self.pending[bin];
        *sum += factor;
        *count += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::{CLOCKS, Clock, LEVELS, TreePmBalance, choose, pace};

    #[test]
    fn balance_scope_is_rank_thread_local() {
        use TreePmBalance::{Counted, Measured};
        assert_eq!(TreePmBalance::current(), TreePmBalance::default());
        let chosen = Counted.scope(|| {
            assert_eq!(
                std::thread::spawn(TreePmBalance::current).join().unwrap(),
                Measured
            );
            assert_eq!(Measured.scope(TreePmBalance::current), Measured);
            TreePmBalance::current()
        });
        assert_eq!(chosen, Counted);
        assert_eq!(TreePmBalance::current(), Measured);
    }

    #[test]
    fn balance_scope_restores_on_unwind() {
        let failed = std::panic::catch_unwind(|| {
            TreePmBalance::Counted.scope(|| panic!("interrupted walk"));
        });
        assert!(failed.is_err());
        assert_eq!(TreePmBalance::current(), TreePmBalance::Measured);
    }

    #[test]
    fn levels_follow_the_dyadic_clocks() {
        let levels = |finest: usize, single| {
            let mut clock = Clock {
                finest,
                single,
                active_imports: false,
                pending: [(0., 0); CLOCKS],
                pairs: [0; CLOCKS],
                drifts: 0,
            };
            (0..1 << finest)
                .map(|_| clock.drifted())
                .collect::<Vec<_>>()
        };
        assert_eq!(levels(3, false), [3, 2, 3, 1, 3, 2, 3, 0]);
        assert_eq!(levels(2, true), [0; 4]);
        assert_eq!(levels(0, false), [0]);
    }

    #[test]
    fn short_walks_keep_the_boundaries() {
        let mut known = [None; LEVELS];
        assert_eq!(choose(0, 0, &known, 40), 0);
        known[0] = Some(400);
        known[2] = Some(40);
        known[4] = Some(39);
        assert_eq!(choose(2, 0, &known, 40), 2);
        assert_eq!(choose(4, 2, &known, 40), 2, "little work");
        assert_eq!(choose(1, 2, &known, 40), 0, "not measured");
        assert_eq!(choose(5, 0, &known, 40), 2, "not measured");
        assert_eq!(choose(0, 2, &known, 40), 0);
    }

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
