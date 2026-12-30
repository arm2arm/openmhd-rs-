//! Coupled physical trials on a single immutable, prescribed periodic trajectory.
mod clocks;
mod refinement;
use super::{Epoch, PeriodicMhd3, PredictorState3, Result, StepReport3, ledger::HeunFaceLedger3};
pub(super) use clocks::EventRegisters;
pub use clocks::{CellHandover3, EventClockStep3};
use moving_mesh::parallel::peers::noted;
use moving_mesh::three_d::{
    Domain3, FaceKey3, Generator3, GeneratorPath3, GeometryEpoch3, GeometryError3,
    HalfSpaceOracle3, IndexedPeriodicFaces3, LeftOwner3, ValidatedGeometry3, Vec3,
    kinetic::{
        TrajectoryStart3,
        clock::{DyadicClock3, HeunInterval3, StageTime3},
        contact::{KineticPeriodicIndex3, PeriodicFaceWitness3, topology::FaceTopologyLimits3},
        frozen_periodic_cloud3, frozen_translated_periodic_cloud3, sampled_periodic_cloud3,
    },
    operator_mesh::CellId,
};
pub use refinement::{
    EventBranchSummary3, EventEndpointDifference3, EventExchangeDifference3, EventRefinementPair3,
    EventRefinementRejection3, EventRefinementReport3,
};
use std::collections::{BTreeMap, BTreeSet, btree_map::Entry};
use std::sync::{Arc, Mutex};

/// An isolated branch of the S-EVENT experiment. Each returned ledger comes
/// from the two Riemann stages that actually advance the branch state.
///
/// A branch keeps only the start of its path. The accepted state it came from
/// can be dropped while the branch runs.
pub struct FrozenEventBranch3<'a> {
    base: EventOrigin,
    trial: PeriodicMhd3,
    clock: DyadicClock3,
    knots: Vec<u32>,
    cursor: usize,
    registers: Option<EventRegisters>,
    required: Option<&'a BTreeMap<u32, BTreeSet<FaceKey3>>>,
    /// No contact is certified, so a seam crossing may be rounded.
    sampled: bool,
}

/// The immutable start of a prescribed trajectory.
struct EventOrigin {
    path: GeneratorPath3,
    velocity: BTreeMap<CellId, Vec3>,
    translation: Option<Vec3>,
    epoch: GeometryEpoch3,
}

impl EventOrigin {
    fn new(state: &PeriodicMhd3) -> Self {
        Self {
            path: GeneratorPath3::new(state.geometry()),
            velocity: state.velocity.clone(),
            translation: state.epoch.translation,
            epoch: state.geometry().epoch(),
        }
    }

    /// Both origins give every cell the same place at every time.
    fn same_path(&self, other: &Self) -> bool {
        let bits = |v: Vec3| v.map(f64::to_bits);
        self.epoch == other.epoch
            && self.translation.map(bits) == other.translation.map(bits)
            && self.velocity.len() == other.velocity.len()
            && self
                .velocity
                .iter()
                .zip(&other.velocity)
                .all(|((i, v), (j, w))| i == j && bits(*v) == bits(*w))
    }
}

/// A synchronized state after one interval of individual cell clocks.
pub struct SampledClocks3 {
    pub state: PeriodicMhd3,
    /// The accepted steps and what each cell did in them.
    pub steps: Vec<(StepReport3, EventClockStep3)>,
    /// Trials given up because cells met with clocks too far apart.
    pub restarts: usize,
    /// Cells that changed ranks on the way, as seen by this rank.
    pub handover: CellHandover3,
}

#[derive(Clone, Copy, Debug)]
pub struct CertifiedEventLimits3 {
    pub max_owner_images: usize,
    pub topology: FaceTopologyLimits3,
    pub max_candidate_clouds: usize,
}

/// The exact phase proof and rounded geometry determine these knots before
/// the first physical stage. The accepted geometry epoch binds the lift.
pub struct CertifiedEventPlan3 {
    epoch: GeometryEpoch3,
    velocity_words: Vec<[u64; 3]>,
    translation: Option<Vec3>,
    clock: DyadicClock3,
    witnesses: Vec<PeriodicFaceWitness3>,
    required: BTreeMap<u32, BTreeSet<FaceKey3>>,
    candidate_clouds: usize,
}

impl CertifiedEventPlan3 {
    pub fn witnesses(&self) -> &[PeriodicFaceWitness3] {
        &self.witnesses
    }

    pub fn candidate_clouds(&self) -> usize {
        self.candidate_clouds
    }

    pub fn translation(&self) -> Option<Vec3> {
        self.translation
    }

    fn refinement_ticks(&self, level: u8) -> Result<Vec<u32>> {
        self.distinct_ticks(|w| Ok(w.refinement_knots(self.clock, level)?))
    }

    fn distinct_ticks(
        &self,
        knots: impl Fn(&PeriodicFaceWitness3) -> Result<Vec<u32>>,
    ) -> Result<Vec<u32>> {
        let mut components = BTreeSet::new();
        let mut ticks = BTreeSet::new();
        for witness in &self.witnesses {
            // Every face retains its compulsory sample. Components with
            // identical brackets and sample ticks generate identical guards.
            if components.insert((
                witness.root_bounds,
                witness.root_fraction_bits,
                witness.stage.tick,
            )) {
                ticks.extend(knots(witness)?);
            }
        }
        Ok(ticks.into_iter().collect())
    }

    pub fn refinement_intervals(&self, level: u8) -> Result<usize> {
        Ok(self
            .clock
            .branch(level, &self.refinement_ticks(level)?)?
            .len()
            - 1)
    }

    /// Knots of the opt-in schedule: a base grid of 2^base intervals plus the
    /// birth, death and compulsory node of every certified face component.
    pub fn coarse_knots(&self, base: u8) -> Result<Vec<u32>> {
        let ticks = self.distinct_ticks(|w| Ok(w.coarse_knots(self.clock, base)?))?;
        Ok(self.clock.coarse_branch(base, &ticks)?)
    }
}

pub struct EventStep3 {
    /// Present only on the opt-in locally clocked trajectory.
    pub clocks: Option<EventClockStep3>,
    pub interval: HeunInterval3,
    pub report: StepReport3,
    pub ledger: HeunFaceLedger3,
    pub predictor: PredictorState3,
}

fn event_cloud(
    base: &impl TrajectoryStart3,
    velocity: &BTreeMap<CellId, Vec3>,
    elapsed: f64,
    translation: Option<Vec3>,
) -> std::result::Result<Vec<Generator3>, GeometryError3> {
    match translation {
        Some(shift) => frozen_translated_periodic_cloud3(base, velocity, shift, elapsed),
        None => frozen_periodic_cloud3(base, velocity, elapsed),
    }
}

impl PeriodicMhd3 {
    /// Find a compulsory physical node for every paired positive face component.
    /// Search uses geometry and the immutable clock before any fluid trial.
    pub fn plan_certified_event(
        &self,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
    ) -> Result<CertifiedEventPlan3> {
        self.check_event_start(clock)?;
        Self::plan_event_geometry_using(
            self.geometry(),
            &self.velocity,
            self.epoch.translation,
            clock,
            limits,
            |domain, sites| {
                let support = Epoch::support_at(domain, sites)?;
                Ok(support
                    .geometry()
                    .faces()
                    .iter()
                    .map(|face| face.key)
                    .collect::<BTreeSet<_>>())
            },
            |faces, _, key| Ok(faces.contains(&key)),
        )
    }

    /// Certify the same continuous components, then check each rounded
    /// witness on its exact two owner polygons.
    pub fn plan_certified_event_indexed_witnesses(
        &self,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
    ) -> Result<CertifiedEventPlan3> {
        self.check_event_start(clock)?;
        match self.epoch.translation {
            Some(shift) => Self::plan_translated_indexed_event_geometry(
                self.geometry(),
                &self.velocity,
                shift,
                clock,
                limits,
            ),
            None => {
                Self::plan_indexed_event_geometry(self.geometry(), &self.velocity, clock, limits)
            }
        }
    }

    fn check_event_start(&self, clock: DyadicClock3) -> Result<()> {
        if clock.stage(0)?.time_arg.to_bits() != self.time.to_bits() {
            return Err("initial event clock differs from accepted state".into());
        }
        Ok(())
    }

    /// Certify an affine geometry clock before constructing any fluid state.
    /// This also supports geometric inspection when a coupled stage is unresolved.
    pub fn plan_indexed_event_geometry(
        base: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
    ) -> Result<CertifiedEventPlan3> {
        Self::plan_event_geometry_using(
            base,
            velocity,
            None,
            clock,
            limits,
            IndexedPeriodicFaces3::new,
            IndexedPeriodicFaces3::positive_face_reusing_left,
        )
    }

    /// Certify the continuous relative path using the deformation velocities.
    /// Test each witness in the once-rounded translated world cloud, with
    /// its own exact wrapped positions and lifted face keys.
    pub fn plan_translated_indexed_event_geometry(
        base: &ValidatedGeometry3,
        deformation: &BTreeMap<CellId, Vec3>,
        translation: Vec3,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
    ) -> Result<CertifiedEventPlan3> {
        if !translation.into_iter().all(f64::is_finite) {
            return Err(GeometryError3::Unrepresentable("event cloud translation").into());
        }
        Self::plan_event_geometry_using(
            base,
            deformation,
            Some(translation),
            clock,
            limits,
            IndexedPeriodicFaces3::new,
            // Keep the translated B01 path on the query it was validated with.
            |faces: &IndexedPeriodicFaces3, _, key| faces.positive_face(key),
        )
    }

    fn plan_event_geometry_using<T: Send + Sync>(
        base: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        translation: Option<Vec3>,
        clock: DyadicClock3,
        limits: CertifiedEventLimits3,
        build: impl Fn(Domain3, &[Generator3]) -> std::result::Result<T, GeometryError3> + Send + Sync,
        positive: impl Fn(&T, &mut LeftOwner3, FaceKey3) -> std::result::Result<bool, GeometryError3>
        + Send
        + Sync,
    ) -> Result<CertifiedEventPlan3> {
        let cloud: Vec<_> = base.cells().iter().map(|cell| cell.generator).collect();
        let duration = clock.stage(clock.ticks())?.elapsed_arg;
        let index = KineticPeriodicIndex3::new(base.domain(), &cloud, velocity, duration)?;
        let topology = index.paired_face_topology(limits.max_owner_images, limits.topology)?;
        let candidate_clouds = Mutex::new(BTreeMap::<u32, Arc<T>>::new());
        let lock = || {
            candidate_clouds
                .lock()
                .map_err(|_| GeometryError3::InvalidTopology("event cloud worker stopped"))
        };
        let cloud_at = |t: StageTime3| {
            if let Some(faces) = lock()?.get(&t.tick) {
                return Ok(Arc::clone(faces));
            }
            // Build outside the lock. Workers that miss together build equal
            // clouds, and the first one is kept.
            let catalog = event_cloud(base, velocity, t.elapsed_arg, translation)?;
            let faces = Arc::new(build(base.domain(), &catalog)?);
            let mut clouds = lock()?;
            let below_limit = clouds.len() < limits.max_candidate_clouds;
            match clouds.entry(t.tick) {
                Entry::Occupied(entry) => Ok(Arc::clone(entry.get())),
                Entry::Vacant(_) if !below_limit => {
                    Err(GeometryError3::ResourceLimit("materialized event clouds"))
                }
                Entry::Vacant(entry) => Ok(Arc::clone(entry.insert(faces))),
            }
        };
        let witnesses = topology.shared_witnesses(
            clock,
            |near: &mut BTreeMap<u32, (Arc<T>, LeftOwner3)>, t, key| {
                let (faces, last) = match near.entry(t.tick) {
                    Entry::Occupied(entry) => entry.into_mut(),
                    Entry::Vacant(entry) => entry.insert((cloud_at(t)?, LeftOwner3::default())),
                };
                positive(faces, last, key)
            },
        )?;
        let candidate_clouds = lock()?.len();
        let mut required = BTreeMap::<_, BTreeSet<_>>::new();
        for witness in &witnesses {
            required
                .entry(witness.stage.tick)
                .or_default()
                .insert(witness.face);
        }
        Ok(CertifiedEventPlan3 {
            epoch: base.epoch(),
            velocity_words: velocity.values().map(|v| v.map(f64::to_bits)).collect(),
            translation,
            clock,
            witnesses,
            required,
            candidate_clouds,
        })
    }

    /// The branch validates the actual positive-area weighted Riemann rates
    /// at every compulsory stage before publishing each private microstep.
    pub fn certified_event_branch<'a>(
        &self,
        level: u8,
        plan: &'a CertifiedEventPlan3,
    ) -> Result<FrozenEventBranch3<'a>> {
        self.check_plan(plan)?;
        let ticks = plan.refinement_ticks(level)?;
        let knots = plan.clock.branch(level, &ticks)?;
        self.start_certified(plan, knots)
    }

    /// Follow the same certified plan on a base grid below level 8. Every
    /// interval still has to satisfy the CFL limit of its own old stage, and
    /// every compulsory face sample is still checked. This is not one of the
    /// registered refinement levels.
    pub fn certified_coarse_branch<'a>(
        &self,
        base: u8,
        plan: &'a CertifiedEventPlan3,
    ) -> Result<FrozenEventBranch3<'a>> {
        self.check_plan(plan)?;
        let knots = plan.coarse_knots(base)?;
        self.start_certified(plan, knots)
    }

    /// Follow the prescribed path on 2^base uniform intervals without locating
    /// contacts. Both stages of an interval use exact cells, and the volume
    /// correction closes each cell when faces change in between. A face that
    /// lives inside one interval is not sampled, so this branch certifies no
    /// contact exposure. Compare it with a certified branch before use. A site
    /// that crosses the lower seam of a unit box is rounded once there.
    pub fn sampled_coarse_branch(
        &self,
        base: u8,
        clock: DyadicClock3,
    ) -> Result<FrozenEventBranch3<'static>> {
        let mut branch = self.start_event_branch(clock, clock.coarse_branch(base, &[])?)?;
        branch.sampled = true;
        Ok(branch)
    }

    /// The path of [`Self::sampled_coarse_branch`] with a clock for each cell.
    /// `caps` bounds the step of each cell. Fluxes over all faces are still
    /// evaluated on the 2^base intervals, and a slower cell collects them
    /// until its own step ends. All cells end together. Neighbours stay
    /// within a factor of two: if two cells meet that do not, the interval
    /// starts again with that pair in the schedule.
    ///
    /// Peers of the calling thread share the work. Each keeps the collected
    /// fluxes of its own cells only. Near the middle the cells are divided
    /// again by their number of steps, and move with what they have collected.
    /// The result does not depend on the number of peers.
    pub fn advance_sampled_clocks(
        &self,
        base: u8,
        clock: DyadicClock3,
        caps: &[f64],
    ) -> Result<SampledClocks3> {
        // An odd step near the middle, where slower cells hold fluxes.
        let turn = ((1usize << base) / 2) | 1;
        let mut met = BTreeSet::new();
        let mut restarts = 0;
        loop {
            let mut branch = self.sampled_coarse_branch(base, clock)?;
            branch.registers = Some(EventRegisters::new(
                self,
                clock,
                base,
                caps,
                met.iter().copied(),
            )?);
            let mut steps = Vec::new();
            let mut handover = CellHandover3::default();
            let result = loop {
                if steps.len() == turn && turn < 1 << base {
                    let registers = branch.registers.as_mut().ok_or("missing cell clocks")?;
                    handover = registers.rebalance(&branch.trial)?;
                }
                match branch.advance() {
                    Ok(None) => break Ok(()),
                    Ok(Some(step)) => {
                        let clocks = step.clocks.ok_or("missing cell clocks")?;
                        steps.push((step.report, clocks));
                    }
                    Err(error) => break Err(error),
                }
            };
            let Err(error) = result else {
                return Ok(SampledClocks3 {
                    state: branch.finish()?,
                    steps,
                    restarts,
                    handover,
                });
            };
            let Some(clocks::UnmatchedClocks(pairs)) = error.downcast_ref() else {
                return Err(error);
            };
            let known = met.len();
            met.extend(pairs);
            if met.len() == known {
                return Err("cell clocks repeat a known contact".into());
            }
            restarts += 1;
        }
    }

    fn start_certified<'a>(
        &self,
        plan: &'a CertifiedEventPlan3,
        knots: Vec<u32>,
    ) -> Result<FrozenEventBranch3<'a>> {
        let mut branch = self.start_event_branch(plan.clock, knots)?;
        branch.required = Some(&plan.required);
        Ok(branch)
    }

    fn check_plan(&self, plan: &CertifiedEventPlan3) -> Result<()> {
        if self.geometry().epoch() != plan.epoch {
            return Err("event plan belongs to a different geometry epoch".into());
        }
        if plan.translation.map(|v| v.map(f64::to_bits))
            != self.epoch.translation.map(|v| v.map(f64::to_bits))
        {
            return Err("event plan belongs to a different translation".into());
        }
        if !self
            .velocity
            .values()
            .map(|v| v.map(f64::to_bits))
            .eq(plan.velocity_words.iter().copied())
        {
            return Err("event plan belongs to a different prescribed velocity".into());
        }
        Ok(())
    }

    /// Start a private dyadic trial from this accepted state. The finest-branch
    /// decision needs separate coverage, physical exchange and convergence checks.
    pub fn event_branch(
        &self,
        clock: DyadicClock3,
        level: u8,
        witnesses: &[u32],
    ) -> Result<FrozenEventBranch3<'static>> {
        if self.epoch.translation.is_some() {
            return Err("split translation requires a certified event plan".into());
        }
        let knots = clock.branch(level, witnesses)?;
        self.start_event_branch(clock, knots)
    }

    fn start_event_branch(
        &self,
        clock: DyadicClock3,
        knots: Vec<u32>,
    ) -> Result<FrozenEventBranch3<'static>> {
        let original = self.geometry();
        if original.cells().len() > HalfSpaceOracle3::MAX_INDEXED_GENERATORS {
            return Err(GeometryError3::TooManyGenerators {
                count: original.cells().len(),
                limit: HalfSpaceOracle3::MAX_INDEXED_GENERATORS,
            }
            .into());
        }
        self.check_event_start(clock)?;
        let sites = event_cloud(original, &self.velocity, 0., self.epoch.translation)?;
        if !original.cells().iter().zip(&sites).all(|(c, s)| {
            c.generator.id == s.id
                && c.generator.winding == s.winding
                && c.generator.position.map(f64::to_bits) == s.position.map(f64::to_bits)
        }) {
            return Err("materialized initial cloud differs from accepted owners".into());
        }
        let trial = self.rebuild_for_velocity(&sites, self.velocity.clone())?;
        Ok(FrozenEventBranch3 {
            base: EventOrigin::new(self),
            trial,
            clock,
            knots,
            cursor: 0,
            registers: None,
            required: None,
            sampled: false,
        })
    }
}

impl FrozenEventBranch3<'_> {
    pub fn state(&self) -> &PeriodicMhd3 {
        &self.trial
    }
    pub fn knots(&self) -> &[u32] {
        &self.knots
    }

    /// Take the synchronized state at the end of the macro interval. A branch
    /// with intervals left cannot be published.
    pub fn finish(self) -> Result<PeriodicMhd3> {
        if self.cursor + 1 != self.knots.len() {
            return Err("event branch has unfinished intervals".into());
        }
        Ok(self.trial)
    }

    /// Advance one exact clock interval. A rejection preserves the trial at its
    /// previous knot. Each endpoint cloud is evaluated from the macro origin.
    pub fn advance(&mut self) -> Result<Option<EventStep3>> {
        self.advance_with_parent_endpoint(None)
    }

    fn advance_with_parent_endpoint(
        &mut self,
        parent: Option<&Self>,
    ) -> Result<Option<EventStep3>> {
        let Some(&next) = self.knots.get(self.cursor + 1) else {
            return Ok(None);
        };
        let interval = self.clock.interval(self.knots[self.cursor], next)?;
        if interval.begin.time_arg.to_bits() != self.trial.time.to_bits() {
            return Err("event branch clock discontinuity".into());
        }
        self.trial
            .check_interval(interval.step_arg, interval.end.time_arg)?;
        // A completed parent at the same tick used the same immutable
        // path, geometry and reconstruction. The child still evaluates
        // both physical stages from its own state.
        let shared = parent.filter(|parent| {
            self.base.same_path(&parent.base)
                && self.trial.methods == parent.trial.methods
                && self.clock == parent.clock
                && parent.knots[parent.cursor] == next
        });
        let end = if let Some(parent) = shared {
            Arc::clone(&parent.trial.epoch)
        } else {
            let (from, velocity) = (&self.base.path, &self.base.velocity);
            let elapsed = interval.end.elapsed_arg;
            let sites = match self.base.translation {
                None if self.sampled => sampled_periodic_cloud3(from, velocity, elapsed),
                shift => event_cloud(from, velocity, elapsed, shift),
            }?;
            Arc::new(Epoch::new_with_translation(
                from.domain(),
                &sites,
                velocity,
                self.trial.methods,
                self.base.translation,
            )?)
        };
        let parent_epoch = self.base.epoch;
        let clock = self.clock;
        let required = self.required;
        // A process with near faces checks those of its own cells.
        let own = |face: &FaceKey3, g: &ValidatedGeometry3| -> Result<bool> {
            let Some(near) = g.near() else {
                return Ok(true);
            };
            let ends = clocks::owners(*face)?;
            let cells = &g.cells()[near.own()];
            let held = |id| cells.binary_search_by_key(&id, |c| c.generator.id).is_ok();
            Ok(ends.into_iter().any(held))
        };
        if let Some(registers) = &mut self.registers {
            registers.begin(interval, &self.trial)?;
        }
        let (report, (ledger, predictor)) = self.trial.advance_on::<false, _>(
            interval.step_arg,
            interval.end.time_arg,
            Some(end),
            super::StepContext {
                ranks: None,
                clocks: self.registers.as_mut(),
            },
            |_| {},
            |s| {
                let ledger = noted("ledger", || HeunFaceLedger3::capture(s))?.on_clock(
                    clock,
                    interval,
                    parent_epoch,
                )?;
                if let Some(required) = required {
                    for (tick, predicted) in
                        [(interval.begin.tick, false), (interval.end.tick, true)]
                    {
                        if let Some(faces) = required.get(&tick) {
                            for face in faces {
                                if !own(face, s.endpoint)? {
                                    continue;
                                }
                                let row = ledger
                                    .faces()
                                    .get(face)
                                    .ok_or("missing compulsory face rate")?;
                                let sample = if predicted { row.predictor } else { row.old };
                                if !sample.area.is_finite()
                                    || sample.area <= 0.
                                    || !sample.rate.into_iter().all(f64::is_finite)
                                    || interval.endpoint_weight <= 0.
                                {
                                    return Err("invalid compulsory physical face sample".into());
                                }
                            }
                        }
                    }
                }
                Ok((ledger, PredictorState3::capture(s)?))
            },
        )?;
        self.cursor += 1;
        if moving_mesh::parallel::profile::active() {
            super::profile::accepted(&self.trial);
        }
        let mut step = EventStep3 {
            clocks: None,
            interval,
            report,
            ledger,
            predictor,
        };
        if let Some(registers) = &mut self.registers {
            step.clocks = Some(registers.finish(&self.trial, &step)?);
        }
        Ok(Some(step))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        benchmarks::oblique3::ObliqueWave3,
        moving3::{
            CoupledMethods3, SPLIT_COMPACT_METRIC, SPLIT_RESOLVED_FACES_METRIC,
            SPLIT_RESOLVED_LIMITERS_METRIC, SPLIT_TRANSLATED_METRIC,
        },
    };
    use moving_mesh::parallel::partition::EntityId;
    use moving_mesh::three_d::{Boundary3, Image3};

    fn limits() -> CertifiedEventLimits3 {
        CertifiedEventLimits3 {
            max_owner_images: 100_000,
            topology: FaceTopologyLimits3 {
                fraction_bits: 60,
                max_minors: 120_000,
                max_root_occurrences: 100_000,
                max_basis_checks: 50_000_000,
            },
            max_candidate_clouds: 64,
        }
    }

    #[test]
    fn split_translation_keeps_lifted_face_witnesses_across_a_seam() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..8)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i)),
                position: std::array::from_fn(|k| if i & (1 << k) == 0 { 0.25 } else { 0.75 }),
                winding: Image3::ZERO,
            })
            .collect();
        let geometry = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        let velocities = sites.iter().map(|site| (site.id, [0.; 3])).collect();
        let clock = DyadicClock3::new(0., 0.25, 1.).unwrap();
        let limits = limits();
        let fixed =
            PeriodicMhd3::plan_indexed_event_geometry(&geometry, &velocities, clock, limits)
                .unwrap();
        // The middle clock node translates each high-x owner from 0.75
        // to the exact periodic seam without changing its lifted faces.
        let shift = [2., -1., 0.5];
        let translated = PeriodicMhd3::plan_translated_indexed_event_geometry(
            &geometry,
            &velocities,
            shift,
            clock,
            limits,
        )
        .unwrap();
        assert_eq!(fixed.translation(), None);
        assert_eq!(translated.translation(), Some(shift));
        assert_eq!(fixed.required, translated.required);
        assert!(!translated.required.is_empty());
        assert_eq!(translated.refinement_intervals(8).unwrap(), 256);
        assert!(
            fixed
                .witnesses()
                .iter()
                .zip(translated.witnesses())
                .all(|(a, b)| a.face == b.face
                    && a.component == b.component
                    && a.root_bounds == b.root_bounds
                    && a.stage == b.stage)
        );
    }

    #[test]
    fn split_metric_event_restarts_its_accepted_first_step() {
        check_split_first_step_restart(SPLIT_TRANSLATED_METRIC);
    }

    #[test]
    fn split_metric_resolved_faces_restarts_its_accepted_first_step() {
        check_split_first_step_restart(SPLIT_RESOLVED_FACES_METRIC);
    }

    #[test]
    fn split_metric_resolved_limiters_restart_their_accepted_first_step() {
        check_split_first_step_restart(SPLIT_RESOLVED_LIMITERS_METRIC);
    }

    #[test]
    fn split_compact_quadratic_restarts_its_accepted_first_step() {
        check_split_first_step_restart(SPLIT_COMPACT_METRIC);
    }

    fn check_split_first_step_restart(methods: CoupledMethods3) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(1, i + 1)),
                position: [i % 4, i / 4 % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect();
        let velocity = sites
            .iter()
            .map(|site| (site.id, [0.125 * site.position[1], 0., 0.]))
            .collect();
        let translation = [2., -1., 0.5];
        let wave = ObliqueWave3::Travelling;
        let mut model = wave.model().unwrap();
        model.reference_velocity = translation;
        let sim = if methods == SPLIT_COMPACT_METRIC {
            PeriodicMhd3::from_projected_integrals_with_split_methods(
                domain,
                &sites,
                velocity,
                translation,
                model,
                methods,
                |geometry, owner| {
                    let sample = wave.sample_boosted(geometry, owner, 0., translation)?;
                    Ok((sample.state, sample.mean_field))
                },
            )
        } else {
            PeriodicMhd3::from_conserved_integrals_with_split_translation_and_faces(
                domain,
                &sites,
                velocity,
                translation,
                model,
                methods.face,
                |geometry, owner| Ok(wave.sample_boosted(geometry, owner, 0., translation)?.state),
            )
        }
        .unwrap();
        let clock = DyadicClock3::new(0., 1. / 1024., 1.).unwrap();
        assert!(sim.event_branch(clock, 8, &[]).is_err());
        let plan = sim
            .plan_certified_event_indexed_witnesses(clock, limits())
            .unwrap();
        assert_eq!(plan.translation(), Some(translation));
        let mut branch = sim.certified_event_branch(8, &plan).unwrap();
        let step = branch.advance().unwrap().unwrap();
        assert!(step.report.predictor.max_gcl_residual <= 1e-12);
        assert!(step.report.corrector.max_gcl_residual <= 1e-12);
        assert!(step.report.corrector.min_pressure > 0.);
        let accepted = branch.state();
        assert_eq!(
            accepted.time().to_bits(),
            step.interval.end.time_arg.to_bits()
        );
        let metadata = b"split metric first step";
        let bytes = accepted.checkpoint_bytes(metadata).unwrap();
        let (restored, got) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
        assert_eq!(got, metadata);
        assert_eq!(restored.prescribed_translation(), Some(translation));
        assert_eq!(restored.face_reconstruction(), methods.face);
        assert_eq!(restored.magnetic_reconstruction(), methods.magnetic);
        if methods == SPLIT_COMPACT_METRIC {
            // A valid envelope with the four-width tag must fail the rebuilt state witness.
            let payload = mhd_io::unseal(&bytes, 0x4d32_4333_0000_0019).unwrap();
            let wrong = mhd_io::seal(0x4d32_4333_0000_000e, payload);
            let error = PeriodicMhd3::from_checkpoint(&wrong).err().unwrap();
            assert!(
                error.to_string().contains("derived-state mismatch"),
                "{error}"
            );
        }
        assert_eq!(accepted.velocity, restored.velocity);
        assert_eq!(bytes, restored.checkpoint_bytes(metadata).unwrap());
    }
}
