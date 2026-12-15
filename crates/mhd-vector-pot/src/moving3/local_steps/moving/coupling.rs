//! Operations which may only straddle complete synchronized windows.
use super::*;
use crate::moving3::event::{CertifiedEventLimits3, EventRefinementReport3, EventStep3};

/// The ordinary path advances one common tick. An event resolves one
/// complete candidate window, including all of its internal guard knots.
#[derive(Debug)]
pub enum MovingAdvance3 {
    Tick(Box<MovingEvent3>),
    Topology(Box<EventRefinementReport3>),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MovingKick3 {
    pub impulse: Vec3,
    /// Independent mechanical work from the average velocity during the kick.
    pub work: f64,
    /// Sum over cells of |delta E - m dt g . (v_before+v_after)/2|.
    pub work_residual: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct MovingKdk3<E = MovingEvent3> {
    pub opening: MovingKick3,
    pub events: Vec<E>,
    pub closing: MovingKick3,
}

fn kick(sim: &mut PeriodicMhd3, acceleration: &[Vec3], duration: f64) -> Result<MovingKick3> {
    let before = sim.state.clone();
    sim.kick_instantaneous(acceleration, duration, None)?;
    let mut result = MovingKick3 {
        impulse: [0.; 3],
        work: 0.,
        work_residual: 0.,
    };
    for ((a, b), &g) in before.iter().zip(&sim.state).zip(acceleration) {
        if a.conserved[0] != b.conserved[0] || a.potential != b.potential || a.phi != b.phi {
            return Err("body force altered mass, potential or cleaning state".into());
        }
        let m = a.conserved[0];
        let mean = std::array::from_fn(|k| (a.conserved[k + 1] + b.conserved[k + 1]) / (2. * m));
        let work = m * duration * dot(g, mean);
        result.work += work;
        result.work_residual += (b.conserved[4] - a.conserved[4] - work).abs();
        result.impulse = axpy(result.impulse, m * duration, g);
    }
    if !result.work.is_finite() || !result.impulse.into_iter().all(f64::is_finite) {
        return Err("nonfinite impulse or work".into());
    }
    enforce_budget(&[result.work_residual / sim.budget_scales[4]])?;
    enforce_budget(&normalized_budget(sim, totals(&sim.state), 0.))?;
    Ok(result)
}

fn post_event(book: &mut MovingTransfers3, step: &EventStep3) -> Result<()> {
    // A born or retired face can be absent at either endpoint. Walk
    // the sweep union, using the exact flux applied to the cell ledger.
    let rows = &step.report.corrector.exchanges;
    if rows.len() != step.ledger.faces().len() {
        return Err("event corrector and sweep inventory differ".into());
    }
    for (&key, face) in step.ledger.faces() {
        let row = rows.get(&key).ok_or("missing event corrector transfer")?;
        book.entry(key).or_default().post(
            std::array::from_fn(|k| row[k]),
            face.raw_swept_volume + face.swept_volume_correction,
        )?;
    }
    Ok(())
}

impl MovingSteps3 {
    /// Attempt the ordinary moving step first. Only the kinetic certificate
    /// can select the changing-neighbour path, before the first local tick.
    /// Keep the exact scheduled duration, including any CFL or depth reduction.
    pub fn advance_resolving_events(
        &mut self,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MovingAdvance3> {
        self.resolve_on(limits, record, review, None)
    }

    fn resolve_on(
        &mut self,
        limits: CertifiedEventLimits3,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
        mut transfers: Option<&mut MovingTransfers3>,
    ) -> Result<MovingAdvance3> {
        let fresh = self.active.is_none();
        match self.advance_on(None, transfers.as_deref_mut()) {
            Ok(tick) => Ok(MovingAdvance3::Tick(Box::new(tick))),
            Err(error) => {
                let Some(event) = error.downcast_ref::<NeedsEvent>().filter(|_| fresh) else {
                    return Err(error);
                };
                // The opening certificate fails before any ordinary face
                // is posted. The book is private to the outer KDK trial.
                let report = self.advance_reviewed_local_event(
                    event.width,
                    limits,
                    |level, step, state| {
                        if level == EventRefinementReport3::FINEST_LEVEL {
                            if let Some(book) = transfers.as_deref_mut() {
                                post_event(book, step)?;
                            }
                        }
                        record(level, step, state)
                    },
                    review,
                )?;
                Ok(MovingAdvance3::Topology(Box::new(report)))
            }
        }
    }

    fn check_window(&self, dt: f64) -> Result<()> {
        if self.active.is_some()
            || !dt.is_finite()
            || dt <= 0.
            || dt > self.end - self.synchronized().time
            || self.synchronized().time + dt <= self.synchronized().time
            || self.synchronized().time + dt > self.end
        {
            return Err("window must start at synchronization and fit the remaining time".into());
        }
        Ok(())
    }

    /// Synchronized force update around one or more moving hydro intervals.
    /// The callback sees actual endpoint volumes and masses in owner order.
    /// The force clock is shared. Only the hydro clocks are local. Any
    /// failure, even in the final force evaluation, drops the entire window.
    pub fn advance_kdk(
        &mut self,
        dt: f64,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        self.advance_kdk_on(dt, force, None, Self::advance)
    }

    /// Capture the actual corrected transfers, keyed by periodic image.
    /// Only accepted posts count, including those deferred to a slower cell.
    /// A rejected hydro step or closing force discards the entire record.
    pub fn advance_kdk_with_transfers(
        &mut self,
        dt: f64,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<(MovingKdk3, MovingTransfers3)> {
        let mut book = MovingTransfers3::new();
        let report = self.advance_kdk_on(dt, force, None, |inner| {
            inner.advance_on(None, Some(&mut book))
        })?;
        Ok((report, book))
    }

    /// Apply two synchronized kicks around local gas steps, allowing
    /// certified contact changes inside the hydro interval. Each event
    /// has three recorded levels and a separate review before continuation.
    /// Only the final accepted hydro state supplies the closing force.
    /// Stage external particle changes and audit records privately until
    /// this entire call succeeds, including the closing kick.
    pub fn advance_kdk_resolving_events(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        mut review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<MovingKdk3<MovingAdvance3>> {
        self.advance_kdk_on(dt, force, None, |inner| {
            inner.advance_resolving_events(limits, &mut record, &mut review)
        })
    }

    /// As in [Self::advance_kdk_resolving_events], including an accepted
    /// transfer record for the entire force window. Count every corrected
    /// face once, including exchanges deferred on the slower owner's clock.
    /// Predictors and the two coarser event trials never enter the book.
    /// No state or book is published on review or closing kick failure.
    pub fn advance_kdk_with_event_transfers(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        mut review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<(MovingKdk3<MovingAdvance3>, MovingTransfers3)> {
        let mut book = MovingTransfers3::new();
        let report = self.advance_kdk_on(dt, force, None, |inner| {
            inner.resolve_on(limits, &mut record, &mut review, Some(&mut book))
        })?;
        Ok((report, book))
    }

    /// Collective KDK over replicated gas. Distribute the hydro face work.
    /// Each rank evaluates both forces in owner order. Disagreement or a
    /// failed evaluation rejects the entire window before publication.
    /// Keep any external particle updates private until this call succeeds.
    pub fn advance_kdk_with_distributed_faces(
        &mut self,
        dt: f64,
        layout: &dyn parallel::layout::Exchange,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        let start = self.checkpoint_bytes(&dt.to_le_bytes())?;
        layout.agree_bytes(&mhd_io::digest(&[&start]))?;
        self.advance_kdk_on(dt, force, Some(layout), |inner| {
            inner.advance_with_distributed_faces(layout)
        })
    }

    fn advance_kdk_on<E>(
        &mut self,
        dt: f64,
        mut force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        layout: Option<&dyn parallel::layout::Exchange>,
        mut advance: impl FnMut(&mut Self) -> Result<E>,
    ) -> Result<MovingKdk3<E>> {
        self.check_window(dt)?;
        let mut evaluate = |sim: &PeriodicMhd3| -> Result<Vec<Vec3>> {
            let result = force(sim);
            if let Some(l) = layout {
                // Reach the same collective even on a rank-local error.
                let mut packet = Encoder::new();
                packet.boolean(result.is_ok());
                if let Ok(rows) = &result {
                    for row in rows {
                        packet.floats(row);
                    }
                }
                l.agree_bytes(&mhd_io::digest(&[&packet.finish()]))?;
            }
            result
        };
        let mut sim = self
            .synchronized()
            .motion_trial(MeshMotion3::Prescribed, dt)?;
        let end = sim.time + dt;
        let g = evaluate(&sim)?;
        let opening = kick(&mut sim, &g, 0.5 * dt)?;
        let mut inner = Self::new(sim, self.motion, end, self.cap, self.budget)?
            .with_cell_step_caps(self.cell_caps.clone())?;
        let mut events = Vec::new();
        while !inner.is_finished() {
            events.push(advance(&mut inner)?);
        }
        let mut sim = inner.into_synchronized()?;
        let g = evaluate(&sim)?;
        let closing = kick(&mut sim, &g, 0.5 * dt)?;
        if let Some(l) = layout {
            l.agree_bytes(&mhd_io::digest(&[&sim.checkpoint_bytes(&[])?]))?;
        }
        self.parent = sim.into();
        Ok(MovingKdk3 {
            opening,
            events,
            closing,
        })
    }

    /// Resolve a topology interval with the existing three-level certified
    /// event solver. This is a separate, synchronous decision. It never
    /// reinterprets a pending face on a changed contact graph. Both native
    /// acceptance and the caller's independent history review must succeed.
    pub fn advance_reviewed_event(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.review_event_window(dt, limits, false, record, review)
    }

    /// Keep individual cell clocks through a certified change of neighbours.
    /// Every event face uses the guarded quadrature. The recorded states
    /// include predictions for inactive cells. Only the closed fine branch
    /// is published, and only after both native gates and external review.
    pub fn advance_reviewed_local_event(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.review_event_window(dt, limits, true, record, review)
    }

    fn review_event_window(
        &mut self,
        dt: f64,
        limits: CertifiedEventLimits3,
        local: bool,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        review: impl FnOnce(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<EventRefinementReport3> {
        self.check_window(dt)?;
        if dt > self.cap || limits.max_owner_images > self.budget {
            return Err("moving event exceeds duration or image budget".into());
        }
        let mut sim = self.synchronized().motion_trial(self.motion, dt)?;
        let clock = DyadicClock3::new(sim.time, dt, 1.)?;
        let plan = sim.plan_certified_event_indexed_witnesses(clock, limits)?;
        let cell_limit = self.cell_caps.iter().copied().fold(self.cap, f64::min);
        let report = sim.commit_event_clocks(
            &plan,
            local.then_some(self.cell_caps.as_slice()),
            |level, step, state| {
                if step.interval.step_arg > cell_limit {
                    return Err("event interval exceeds a cell step ceiling".into());
                }
                record(level, step, state)
            },
            review,
        )?;
        if sim.time != self.synchronized().time + dt {
            return Err("event solver reached a different endpoint".into());
        }
        enforce_budget(&normalized_budget(&sim, totals(&sim.state), 0.))?;
        self.parent = sim.into();
        Ok(report)
    }
}
