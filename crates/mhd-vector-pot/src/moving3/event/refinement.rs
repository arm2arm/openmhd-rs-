//! Compare complete coupled trials in the registered three nested dyadic levels.
use super::{CertifiedEventPlan3, EventStep3, FrozenEventBranch3, PeriodicMhd3, Result};
use crate::moving3::ledger::EventFaceBin3;
use moving_mesh::three_d::kinetic::clock::HeunInterval3;

const LEVELS: [u8; 3] = [8, 9, 10];
const PAIR_TOLERANCE: f64 = 1e-4;
const FINEST_SWEEP_TOLERANCE: f64 = 1e-4;

/// All exchange differences are scaled sums of per-bin, per-face absolute
/// differences. The eight rate channels exclude area, which has its own gate.
#[derive(Debug, Default)]
pub struct EventExchangeDifference3 {
    pub face_bins: usize,
    pub signed: [f64; 8],
    pub absolute_net: [f64; 8],
    pub flux_clock_bound: [f64; 8],
    pub tag_weighted_signed: [f64; 8],
    pub tag_weighted_absolute_net: [f64; 8],
    pub gcl: [f64; 8],
    pub area_time: f64,
    pub tag_weighted_area_time: f64,
    pub area_clock_bound: f64,
}

#[derive(Debug, Default)]
pub struct EventEndpointDifference3 {
    pub gas_l1: [f64; 5],
    pub gas_max: [f64; 5],
    pub field_l1: [f64; 3],
    pub field_max: [f64; 3],
    pub field_vector_l1: f64,
    pub field_vector_max: f64,
}

#[derive(Debug)]
pub struct EventRefinementPair3 {
    pub exchange: EventExchangeDifference3,
    pub endpoint: EventEndpointDifference3,
    pub within_tolerance: bool,
}

#[derive(Debug)]
pub struct EventBranchSummary3 {
    pub level: u8,
    pub intervals: usize,
    pub end_tick: u32,
    pub min_density: f64,
    pub min_pressure: f64,
    pub max_gcl_residual: f64,
    pub max_relative_corrector_sweep: f64,
    pub max_solve_residual: f64,
    pub max_mean_error: f64,
}

#[derive(Debug)]
pub struct EventRefinementReport3 {
    pub branches: [EventBranchSummary3; 3],
    pub pairs: [EventRefinementPair3; 2],
    /// Local candidate consistency. Reference, area and energy partition
    /// gates are decided separately against the recorded physical histories.
    pub within_candidate_tolerance: bool,
}

impl EventRefinementReport3 {
    /// Only this branch can supply committed face transfers after review.
    pub const FINEST_LEVEL: u8 = LEVELS[2];
}

/// Completed native trials that failed a gate before independent review.
#[derive(Debug)]
pub struct EventRefinementRejection3 {
    pub report: EventRefinementReport3,
}

impl std::fmt::Display for EventRefinementRejection3 {
    fn fmt(&self, out: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            out,
            "event refinement failed its native gate (pair and stage pass {}, finest sweep {})",
            self.report.within_candidate_tolerance,
            self.report.branches[2].max_relative_corrector_sweep
        )
    }
}

impl std::error::Error for EventRefinementRejection3 {}

struct Scales {
    gas: [f64; 5],
    field: f64,
    volume: f64,
    induction: f64,
    area_time: f64,
}

impl Scales {
    fn new(base: &PeriodicMhd3, duration: f64) -> Result<Self> {
        let volume: f64 = base.geometry().domain().width.into_iter().product();
        let gas = base.conservation_scales();
        let field = base.model.field_scale;
        let induction = field * volume;
        let area_time = volume.powf(2. / 3.) * duration;
        if gas
            .into_iter()
            .chain([field, volume, induction, area_time])
            .any(|value| !value.is_finite() || value <= 0.)
        {
            return Err("invalid fixed event comparison scales".into());
        }
        Ok(Self {
            gas,
            field,
            volume,
            induction,
            area_time,
        })
    }
}

impl EventExchangeDifference3 {
    fn add_face(&mut self, [coarse, fine]: [EventFaceBin3; 2], scales: &Scales) {
        self.face_bins += 1;
        for (i, scale) in scales
            .gas
            .into_iter()
            .chain([scales.induction; 3])
            .enumerate()
        {
            self.signed[i] += (coarse.physical.signed[i] - fine.physical.signed[i]).abs() / scale;
            self.absolute_net[i] +=
                (coarse.physical.absolute_net[i] - fine.physical.absolute_net[i]).abs() / scale;
            self.flux_clock_bound[i] +=
                (coarse.flux_clock_bound[i] + fine.flux_clock_bound[i]) / scale;
            self.tag_weighted_signed[i] +=
                (coarse.tag_weighted.signed[i] - fine.tag_weighted.signed[i]).abs() / scale;
            self.tag_weighted_absolute_net[i] +=
                (coarse.tag_weighted.absolute_net[i] - fine.tag_weighted.absolute_net[i]).abs()
                    / scale;
            self.gcl[i] += (coarse.gcl_exchange[i] - fine.gcl_exchange[i]).abs() / scale;
        }
        self.area_time +=
            (coarse.physical.area_time - fine.physical.area_time).abs() / scales.area_time;
        self.tag_weighted_area_time +=
            (coarse.tag_weighted.area_time - fine.tag_weighted.area_time).abs() / scales.area_time;
        self.area_clock_bound +=
            (coarse.area_clock_bound + fine.area_clock_bound) / scales.area_time;
    }

    fn add_bin(&mut self, coarse: &EventStep3, fine: &EventStep3, scales: &Scales) -> Result<()> {
        let coarse_keys = coarse.ledger.faces();
        let fine_keys = fine.ledger.faces();
        // Both ledgers use full canonical periodic keys. A face present in
        // either geometry contributes once, including a face absent in one branch.
        for &face in coarse_keys.keys().chain(
            fine_keys
                .keys()
                .filter(|key| !coarse_keys.contains_key(*key)),
        ) {
            self.add_face(
                coarse.ledger.on_finer_event_bin(&fine.ledger, face)?,
                scales,
            );
        }
        Ok(())
    }

    fn within_tolerance(&self) -> Result<bool> {
        if self
            .signed
            .into_iter()
            .chain(self.absolute_net)
            .chain(self.flux_clock_bound)
            .chain(self.tag_weighted_signed)
            .chain(self.tag_weighted_absolute_net)
            .chain(self.gcl)
            .chain([
                self.area_time,
                self.tag_weighted_area_time,
                self.area_clock_bound,
            ])
            .any(|value| !value.is_finite())
        {
            return Err("nonfinite event exchange comparison".into());
        }
        Ok(self
            .signed
            .into_iter()
            .zip(self.absolute_net)
            .zip(self.flux_clock_bound)
            .all(|((signed, absolute), clock)| {
                signed + clock <= PAIR_TOLERANCE && absolute + clock <= PAIR_TOLERANCE
            }))
    }
}

impl EventEndpointDifference3 {
    fn compare(coarse: &PeriodicMhd3, fine: &PeriodicMhd3, scales: &Scales) -> Result<Self> {
        let a = coarse.geometry();
        let b = fine.geometry();
        if a.near().is_some() || b.near().is_some() {
            return Err("the event refinement check requires all faces".into());
        }
        if coarse.time().to_bits() != fine.time().to_bits()
            || a.cells().len() != b.cells().len()
            || !a
                .faces()
                .iter()
                .map(|f| f.key)
                .eq(b.faces().iter().map(|f| f.key))
        {
            return Err("event refinement endpoints differ in time or geometry".into());
        }
        let mut result = Self::default();
        for (i, (ca, cb)) in a.cells().iter().zip(b.cells()).enumerate() {
            if ca.generator.id != cb.generator.id
                || ca.generator.winding != cb.generator.winding
                || ca.generator.position.map(f64::to_bits)
                    != cb.generator.position.map(f64::to_bits)
                || ca.centroid_offset.map(f64::to_bits) != cb.centroid_offset.map(f64::to_bits)
                || ca.volume.to_bits() != cb.volume.to_bits()
            {
                return Err("event refinement final cell words disagree".into());
            }
            let weight = cb.volume / scales.volume;
            if !weight.is_finite() || weight <= 0. {
                return Err("invalid normalized final volume".into());
            }
            let qa = coarse.cells()[i].conserved;
            let qb = fine.cells()[i].conserved;
            for (k, scale) in scales.gas.into_iter().enumerate() {
                let difference = (qa[k] - qb[k]).abs() / scale;
                result.gas_l1[k] += difference;
                result.gas_max[k] = result.gas_max[k].max(difference / weight);
            }
            let ba = coarse.field()[i];
            let bb = fine.field()[i];
            let difference =
                std::array::from_fn::<_, 3, _>(|k| (ba[k] - bb[k]).abs() / scales.field);
            for (k, value) in difference.into_iter().enumerate() {
                result.field_l1[k] += weight * value;
                result.field_max[k] = result.field_max[k].max(value);
            }
            let magnitude = mhd_core::magnitude(difference);
            result.field_vector_l1 += weight * magnitude;
            result.field_vector_max = result.field_vector_max.max(magnitude);
        }
        Ok(result)
    }

    fn within_tolerance(&self) -> bool {
        self.gas_l1
            .into_iter()
            .chain(self.gas_max)
            .chain(self.field_l1)
            .chain(self.field_max)
            .chain([self.field_vector_l1, self.field_vector_max])
            .all(|value| value.is_finite() && value <= PAIR_TOLERANCE)
    }
}

impl EventBranchSummary3 {
    fn new(level: u8) -> Self {
        Self {
            level,
            intervals: 0,
            end_tick: 0,
            min_density: f64::INFINITY,
            min_pressure: f64::INFINITY,
            max_gcl_residual: 0.,
            max_relative_corrector_sweep: 0.,
            max_solve_residual: 0.,
            max_mean_error: 0.,
        }
    }

    fn observe(&mut self, step: &EventStep3, trial: &PeriodicMhd3) -> Result<()> {
        if self.end_tick != step.interval.begin.tick {
            return Err("noncontiguous event refinement branch".into());
        }
        self.end_tick = step.interval.end.tick;
        self.intervals += 1;
        let correction = step.report.corrector.max_relative_sweep_correction;
        if !correction.is_finite() {
            return Err("nonfinite corrector swept-volume correction".into());
        }
        self.max_relative_corrector_sweep = self.max_relative_corrector_sweep.max(correction);
        for stage in [&step.report.predictor, &step.report.corrector] {
            if [
                stage.min_density,
                stage.min_pressure,
                stage.max_gcl_residual,
                stage.solve.true_residual,
            ]
            .into_iter()
            .chain(stage.mean_field)
            .any(|value| !value.is_finite())
            {
                return Err("nonfinite event refinement stage diagnostic".into());
            }
            self.min_density = self.min_density.min(stage.min_density);
            self.min_pressure = self.min_pressure.min(stage.min_pressure);
            self.max_gcl_residual = self.max_gcl_residual.max(stage.max_gcl_residual);
            self.max_solve_residual = self.max_solve_residual.max(stage.solve.true_residual);
            for (value, configured) in stage.mean_field.into_iter().zip(trial.model.mean_field) {
                self.max_mean_error = self
                    .max_mean_error
                    .max((value - configured).abs() / trial.model.field_scale);
            }
        }
        Ok(())
    }

    fn within_tolerance(&self) -> bool {
        self.min_density.is_finite()
            && self.min_density > 0.
            && self.min_pressure.is_finite()
            && self.min_pressure > 0.
            && self.max_gcl_residual <= 1e-12
            && self.max_solve_residual <= 1e-9
            && self.max_mean_error <= 1e-9
    }
}

fn next_nested<'a>(
    branch: &mut FrozenEventBranch3<'a>,
    parent: &FrozenEventBranch3<'a>,
    interval: HeunInterval3,
) -> Result<EventStep3> {
    let step = branch
        .advance_with_parent_endpoint(Some(parent))?
        .ok_or("nested branch ended before its parent")?;
    if step.interval.begin.tick < interval.begin.tick || step.interval.end.tick > interval.end.tick
    {
        return Err("event refinement bins are not nested".into());
    }
    Ok(step)
}

impl PeriodicMhd3 {
    /// Record one complete registered branch from the same accepted state.
    /// Each level can run in its own workflow before the cross-level review.
    pub fn review_event_refinement(
        &self,
        level: u8,
        plan: &CertifiedEventPlan3,
        mut record: impl FnMut(&EventStep3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventBranchSummary3> {
        if !LEVELS.contains(&level) {
            return Err("unregistered event refinement level".into());
        }
        let mut branch = self.certified_event_branch(level, plan)?;
        let mut summary = EventBranchSummary3::new(level);
        while let Some(step) = branch.advance()? {
            summary.observe(&step, branch.state())?;
            record(&step, branch.state())?;
        }
        if summary.end_tick != plan.clock.ticks() || !summary.within_tolerance() {
            return Err("incomplete or out-of-tolerance event refinement branch".into());
        }
        Ok(summary)
    }

    /// Integrate three private branches from the same accepted state and
    /// candidate-owned knots. Record every accepted step, including steps
    /// from discarded branches, before comparing the two adjacent pairs.
    pub fn review_event_refinements(
        &self,
        plan: &CertifiedEventPlan3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        let (report, _) = self.trial_event_refinements(plan, None, record)?;
        Ok(report)
    }

    /// Commit only the finest complete branch after the native pair, stage
    /// and sweep gates and the caller's independent review of the recorded
    /// histories. Any error leaves the original accepted state intact.
    pub fn review_and_commit_event_refinements(
        &mut self,
        plan: &CertifiedEventPlan3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.commit_event_clocks(plan, None, record, review)
    }

    pub(in crate::moving3) fn commit_event_clocks(
        &mut self,
        plan: &CertifiedEventPlan3,
        caps: Option<&[f64]>,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        let (report, finest) = self.trial_event_refinements(plan, caps, record)?;
        if !report.within_candidate_tolerance
            || report.branches[2].max_relative_corrector_sweep > FINEST_SWEEP_TOLERANCE
        {
            return Err(Box::new(EventRefinementRejection3 { report }));
        }
        review(&report, &finest)?;
        *self = finest;
        Ok(report)
    }

    fn trial_event_refinements(
        &self,
        plan: &CertifiedEventPlan3,
        caps: Option<&[f64]>,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<(EventRefinementReport3, PeriodicMhd3)> {
        let mut coarse = self.certified_event_branch(LEVELS[0], plan)?;
        let mut middle = self.certified_event_branch(LEVELS[1], plan)?;
        let mut fine = self.certified_event_branch(LEVELS[2], plan)?;
        if let Some(caps) = caps {
            let met = plan.witnesses().iter();
            let met = met
                .map(|w| super::clocks::owners(w.face))
                .collect::<Result<Vec<_>>>()?;
            for (branch, level) in [&mut coarse, &mut middle, &mut fine]
                .into_iter()
                .zip(LEVELS)
            {
                branch.registers = Some(super::EventRegisters::new(
                    self,
                    plan.clock,
                    level,
                    caps,
                    met.iter().copied(),
                )?);
            }
        }
        let scales = Scales::new(self, plan.clock.stage(plan.clock.ticks())?.elapsed_arg)?;
        let mut branches = LEVELS.map(EventBranchSummary3::new);
        let mut cm = EventExchangeDifference3::default();
        let mut mf = EventExchangeDifference3::default();
        while let Some(c) = coarse.advance()? {
            branches[0].observe(&c, coarse.state())?;
            record(LEVELS[0], &c, coarse.state())?;
            while branches[1].end_tick < branches[0].end_tick {
                let m = next_nested(&mut middle, &coarse, c.interval)?;
                branches[1].observe(&m, middle.state())?;
                record(LEVELS[1], &m, middle.state())?;
                cm.add_bin(&c, &m, &scales)?;
                while branches[2].end_tick < branches[1].end_tick {
                    let f = next_nested(&mut fine, &middle, m.interval)?;
                    branches[2].observe(&f, fine.state())?;
                    record(LEVELS[2], &f, fine.state())?;
                    mf.add_bin(&m, &f, &scales)?;
                }
            }
        }
        if branches.iter().any(|b| b.end_tick != plan.clock.ticks()) {
            return Err("event refinement did not cover the planned macro interval".into());
        }
        let pairs = [
            (
                cm,
                EventEndpointDifference3::compare(coarse.state(), middle.state(), &scales)?,
            ),
            (
                mf,
                EventEndpointDifference3::compare(middle.state(), fine.state(), &scales)?,
            ),
        ]
        .map(|(exchange, endpoint)| {
            let within_tolerance = exchange.within_tolerance()? && endpoint.within_tolerance();
            Ok(EventRefinementPair3 {
                exchange,
                endpoint,
                within_tolerance,
            })
        });
        let [a, b]: [Result<_>; 2] = pairs;
        let pairs = [a?, b?];
        let within_candidate_tolerance = pairs.iter().all(|p| p.within_tolerance)
            && branches.iter().all(EventBranchSummary3::within_tolerance);
        let report = EventRefinementReport3 {
            branches,
            pairs,
            within_candidate_tolerance,
        };
        Ok((report, fine.trial))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::ledger::FaceExposure3;

    #[test]
    fn sums_opposite_face_bin_errors_and_clock_bounds_before_applying_the_gate() {
        let mut comparison = EventExchangeDifference3::default();
        let scales = Scales {
            gas: [1.; 5],
            field: 1.,
            volume: 1.,
            induction: 1.,
            area_time: 1.,
        };
        for sign in [1., -1.] {
            comparison.add_face(
                [
                    EventFaceBin3 {
                        physical: FaceExposure3 {
                            signed: [sign * 4e-5; 8],
                            absolute_net: [4.5e-5; 8],
                            area_time: 0.25,
                        },
                        tag_weighted: FaceExposure3 {
                            signed: [sign * 3e-5; 8],
                            absolute_net: [3.5e-5; 8],
                            area_time: 0.2,
                        },
                        gcl_exchange: [sign * 8e-5; 8],
                        flux_clock_bound: [2e-5; 8],
                        area_clock_bound: 0.1,
                        ..EventFaceBin3::default()
                    },
                    EventFaceBin3::default(),
                ],
                &scales,
            );
        }
        assert_eq!(comparison.face_bins, 2);
        assert_eq!(comparison.signed, [8e-5; 8]);
        assert_eq!(comparison.absolute_net, [9e-5; 8]);
        assert_eq!(comparison.tag_weighted_signed, [6e-5; 8]);
        assert_eq!(comparison.gcl, [16e-5; 8]);
        assert_eq!(comparison.area_time, 0.5);
        assert_eq!(comparison.tag_weighted_area_time, 0.4);
        assert_eq!(comparison.area_clock_bound, 0.2);
        assert!(!comparison.within_tolerance().unwrap());
        comparison.flux_clock_bound = [0.; 8];
        assert!(comparison.within_tolerance().unwrap());
    }
}
