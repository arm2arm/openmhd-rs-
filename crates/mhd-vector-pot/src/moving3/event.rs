//! Coupled physical trials on a single immutable, prescribed periodic trajectory.
use super::{
    Continuation, Epoch, PeriodicMhd3, PredictorState3, Result, StepReport3,
    ledger::HeunFaceLedger3,
};
use moving_mesh::three_d::kinetic::{
    clock::{DyadicClock3, HeunInterval3},
    frozen_periodic_cloud3,
};

/// An isolated branch of the S-EVENT experiment. Each returned ledger comes
/// from the two Riemann stages that actually advance the branch state.
pub struct FrozenEventBranch3<'a> {
    base: &'a PeriodicMhd3,
    trial: PeriodicMhd3,
    clock: DyadicClock3,
    knots: Vec<u32>,
    cursor: usize,
}

pub struct EventStep3 {
    pub interval: HeunInterval3,
    pub report: StepReport3,
    pub ledger: HeunFaceLedger3,
    pub predictor: PredictorState3,
}

impl PeriodicMhd3 {
    /// Start a private dyadic trial from this accepted state. The finest-branch
    /// decision needs separate coverage, physical exchange and convergence checks.
    pub fn event_branch(
        &self,
        clock: DyadicClock3,
        level: u8,
        witnesses: &[u32],
    ) -> Result<FrozenEventBranch3<'_>> {
        let original = self.geometry();
        if original.cells().len() > 512 || clock.stage(0)?.time_arg.to_bits() != self.time.to_bits()
        {
            return Err("event branch owner limit or initial clock mismatch".into());
        }
        let knots = clock.branch(level, witnesses)?;
        let sites = frozen_periodic_cloud3(original, &self.velocity, 0.)?;
        if !original.cells().iter().zip(&sites).all(|(c, s)| {
            c.generator.id == s.id
                && c.generator.winding == s.winding
                && c.generator.position.map(f64::to_bits) == s.position.map(f64::to_bits)
        }) {
            return Err("materialized initial cloud differs from accepted owners".into());
        }
        let saved = Continuation {
            time: self.time,
            origin: self.origin,
            gauge_offset: self.gauge_offset,
            initial_totals: self.initial_totals,
        };
        let trial = Self::assemble(
            original.domain(),
            &sites,
            self.velocity.clone(),
            self.model,
            |c| {
                let i = original
                    .cells()
                    .binary_search_by_key(&c.generator.id, |v| v.generator.id)
                    .map_err(|_| "event branch lost its original owner")?;
                Ok(self.state[i])
            },
            Some(saved),
        )?;
        Ok(FrozenEventBranch3 {
            base: self,
            trial,
            clock,
            knots,
            cursor: 0,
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

    /// Advance one exact clock interval. A rejection preserves the trial at its
    /// previous knot. Each endpoint cloud is evaluated from the macro origin.
    pub fn advance(&mut self) -> Result<Option<EventStep3>> {
        let Some(&next) = self.knots.get(self.cursor + 1) else {
            return Ok(None);
        };
        let interval = self.clock.interval(self.knots[self.cursor], next)?;
        if interval.begin.time_arg.to_bits() != self.trial.time.to_bits() {
            return Err("event branch clock discontinuity".into());
        }
        self.trial
            .check_interval(interval.step_arg, interval.end.time_arg)?;
        let sites = frozen_periodic_cloud3(
            self.base.geometry(),
            &self.base.velocity,
            interval.end.elapsed_arg,
        )?;
        let end = Epoch::new(self.base.geometry().domain(), &sites, &self.base.velocity)?;
        let parent_epoch = self.base.geometry().epoch();
        let clock = self.clock;
        let (report, (ledger, predictor)) = self.trial.advance_to::<false, _>(
            interval.step_arg,
            interval.end.time_arg,
            end,
            |s| {
                let ledger =
                    HeunFaceLedger3::capture(s)?.on_clock(clock, interval, parent_epoch)?;
                Ok((ledger, PredictorState3::capture(s)?))
            },
        )?;
        self.cursor += 1;
        Ok(Some(EventStep3 {
            interval,
            report,
            ledger,
            predictor,
        }))
    }
}
