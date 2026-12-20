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

/// Per-rank work of an accepted tick in an owner-partitioned gravity window.
/// Commits count actual ledger writes. Pending counts precede any migration.
#[derive(Clone, Debug, PartialEq)]
pub struct OwnerTick3 {
    pub tick: MovingEvent3,
    pub local_commits: usize,
    pub local_pending: usize,
    pub migration: Option<Migration3>,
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

    /// Equal-clock reference for plane subcycling. Select the plane velocities
    /// once, after the opening kick, over the whole force interval. Require
    /// exactly 2^depth synchronized gas steps on that path. The usual CFL,
    /// per-owner and geometry checks still apply. Stage callback side effects
    /// privately until both kicks and all gas steps have succeeded.
    pub fn advance_kdk_on_plane_path(
        &mut self,
        width: f64,
        depth: u8,
        force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3> {
        self.check_window(width)?;
        if !matches!(self.motion, MeshMotion3::Planes(_)) || depth > MAX_BIN {
            return Err("expected plane motion and a supported gas depth".into());
        }
        let n = 1u32 << depth;
        let start = self.synchronized().time;
        let dt = Self::dyadic_duration(start, width, n)?;
        if dt > self.cap || self.cell_caps.iter().any(|&cap| dt > cap) {
            return Err("plane reference exceeds a gas ceiling".into());
        }
        let mut i = 0;
        self.advance_kdk_on(width, force, None, |inner| {
            let mut opening = 0;
            if i == 0 {
                let trial = inner.synchronized().motion_trial(inner.motion, width)?;
                opening = trial.staged.riemann_solves;
                inner.parent = trial.into();
                inner.motion = MeshMotion3::Prescribed;
                inner.cap = dt;
            }
            let mut tick = inner.advance()?;
            i += 1;
            if !tick.event.synchronized
                || tick.event.rejected_trials != 0
                || tick.event.committed_cells != inner.cell_caps.len()
                || tick.event.time != start + f64::from(i) * dt
                || (i == n) != inner.is_finished()
            {
                return Err("plane reference left the requested gas clock".into());
            }
            tick.restaging_solves += opening;
            tick.event.riemann_solves += opening;
            Ok(tick)
        })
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

    /// Partition the mixed-clock gas ledger and route face histories to
    /// incident owners. With migration enabled, switch to dyadic work
    /// weights at the midpoint of each mixed window. All ranks
    /// still supply the same synchronized parent and endpoint forces.
    /// Keep external particle updates private until this call succeeds.
    pub fn advance_kdk_with_owners<L: parallel::layout::Layout>(
        &mut self,
        dt: f64,
        layout: &L,
        migrate: bool,
        mut force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
    ) -> Result<MovingKdk3<OwnerTick3>> {
        self.advance_kdk_block_with_owners(dt, 0, layout, migrate, |s, _| force(s))?
            .pop()
            .ok_or_else(|| "empty owner gravity window".into())
    }

    /// Keep a full dyadic force block private across successive changes of
    /// gas ownership. Each interior boundary is evaluated only once, on
    /// the actual synchronized gas. A failure discards every subinterval.
    pub fn advance_kdk_block_with_owners<L: parallel::layout::Layout>(
        &mut self,
        width: f64,
        depth: u8,
        layout: &L,
        migrate: bool,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
    ) -> Result<Vec<MovingKdk3<OwnerTick3>>> {
        let start = self.checkpoint_bytes(&width.to_le_bytes())?;
        layout.agree(&mhd_io::digest(&[&start, &[depth, u8::from(migrate)]]))?;
        self.kdk_block_evolve(width, depth, force, Some(layout), |inner| {
            let cost_route = std::time::Instant::now();
            let mut distributed = inner.distribute_routed(layout, None)?;
            eprintln!("CYCLE route {}", cost_route.elapsed().as_nanos());
            let mut events = Vec::new();
            while !distributed.is_finished() {
                let cost_tick = std::time::Instant::now();
                let (tick, cost) = distributed.advance_profiled(None)?;
                eprintln!("CYCLE tick {}", cost_tick.elapsed().as_nanos());
                eprintln!(
                    "PHASE {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                    cost.opening.as_nanos(),
                    cost.motion.as_nanos(),
                    cost.restaging.as_nanos(),
                    cost.path_proof.as_nanos(),
                    cost.geometry.as_nanos(),
                    cost.tessellation.as_nanos(),
                    cost.prediction.as_nanos(),
                    cost.potential_plan.as_nanos(),
                    cost.projection_setup.as_nanos(),
                    cost.rates.as_nanos(),
                    cost.flux.as_nanos(),
                    cost.induction.as_nanos(),
                    cost.correction.as_nanos(),
                    cost.sweep_time.as_nanos()
                );
                let local_commits = distributed.local_commits();
                let local_pending = distributed.local_pending_cells();
                let cost_moveowners = std::time::Instant::now();
                let migration = if migrate
                    && tick.event.tick * 2 == tick.event.ticks
                    && !tick.event.synchronized
                {
                    Some(distributed.rebalance()?)
                } else {
                    None
                };
                eprintln!("CYCLE moveowners {}", cost_moveowners.elapsed().as_nanos());
                events.push(OwnerTick3 {
                    tick,
                    local_commits,
                    local_pending,
                    migration,
                });
            }
            Ok((distributed.into_synchronized()?, events))
        })
    }

    /// One force evaluation per dyadic boundary. The callback returns
    /// effective accelerations for a half finest interval, depending on
    /// mass and position only. The two half kicks at an interior boundary
    /// share that field. Stage external species privately until success.
    pub fn advance_kdk_block(
        &mut self,
        width: f64,
        depth: u8,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
    ) -> Result<Vec<MovingKdk3>> {
        self.kdk_block(width, depth, force, Self::advance)
    }

    /// The same gravity schedule with the certified changing-face path.
    /// No intermediate state is published if review or a later kick fails.
    pub fn advance_kdk_block_resolving_events(
        &mut self,
        width: f64,
        depth: u8,
        limits: CertifiedEventLimits3,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
        mut record: impl FnMut(u8, &EventStep3, &PeriodicMhd3) -> Result<()>,
        mut review: impl FnMut(&EventRefinementReport3, &PeriodicMhd3) -> Result<()>,
    ) -> Result<Vec<MovingKdk3<MovingAdvance3>>> {
        self.kdk_block(width, depth, force, |inner| {
            inner.advance_resolving_events(limits, &mut record, &mut review)
        })
    }

    fn dyadic_duration(start: f64, width: f64, n: u32) -> Result<f64> {
        let dt = width / f64::from(n);
        // A rounded-away substep or a drifting block endpoint would attach
        // a pair impulse to the wrong gas epoch. Check before any callbacks.
        let mut time = start;
        for i in 1..=n {
            let end = time + dt;
            if 0.5 * dt <= 0. || !end.is_finite() || end <= time || end != start + f64::from(i) * dt
            {
                return Err("unrepresentable dyadic gravity boundary".into());
            }
            time = end;
        }
        if time != start + width {
            return Err("unrepresentable dyadic endpoint".into());
        }
        Ok(dt)
    }

    fn kdk_block<E>(
        &mut self,
        width: f64,
        depth: u8,
        force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
        mut advance: impl FnMut(&mut Self) -> Result<E>,
    ) -> Result<Vec<MovingKdk3<E>>> {
        self.kdk_block_evolve(width, depth, force, None, |inner| {
            inner.integrate_ticks(&mut advance)
        })
    }

    fn kdk_block_evolve<E>(
        &mut self,
        width: f64,
        depth: u8,
        mut force: impl FnMut(&PeriodicMhd3, u32) -> Result<Vec<Vec3>>,
        layout: Option<&dyn parallel::layout::Exchange>,
        mut evolve: impl FnMut(Self) -> Result<(PeriodicMhd3, Vec<E>)>,
    ) -> Result<Vec<MovingKdk3<E>>> {
        self.check_window(width)?;
        if depth > 16 {
            return Err("gravity block depth above sixteen".into());
        }
        let n = 1u32 << depth;
        let dt = Self::dyadic_duration(self.synchronized().time, width, n)?;
        let mut staged = None;
        let mut cached = None;
        let mut reports = Vec::with_capacity(n as usize);
        for i in 0..n {
            let from = staged.as_ref().unwrap_or_else(|| self.synchronized());
            let (next, report) = self.kdk_evolve(
                from,
                dt,
                |s, opening| {
                    if opening {
                        return if i == 0 {
                            force(s, 0)
                        } else {
                            cached
                                .take()
                                .ok_or_else(|| "missing interior gravity field".into())
                        };
                    }
                    let field = force(s, i + 1)?;
                    if i + 1 < n {
                        cached = Some(field.clone());
                    }
                    Ok(field)
                },
                layout,
                &mut evolve,
            )?;
            staged = Some(next);
            reports.push(report);
        }
        self.parent = staged.ok_or("empty gravity block")?.into();
        Ok(reports)
    }

    fn advance_kdk_on<E>(
        &mut self,
        dt: f64,
        mut force: impl FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>>,
        layout: Option<&dyn parallel::layout::Exchange>,
        advance: impl FnMut(&mut Self) -> Result<E>,
    ) -> Result<MovingKdk3<E>> {
        self.check_window(dt)?;
        let (sim, report) = self.kdk_evolve(
            self.synchronized(),
            dt,
            |sim, _| force(sim),
            layout,
            |inner| inner.integrate_ticks(advance),
        )?;
        self.parent = sim.into();
        Ok(report)
    }

    fn integrate_ticks<E>(
        mut self,
        mut advance: impl FnMut(&mut Self) -> Result<E>,
    ) -> Result<(PeriodicMhd3, Vec<E>)> {
        let mut events = Vec::new();
        while !self.is_finished() {
            events.push(advance(&mut self)?);
        }
        Ok((self.into_synchronized()?, events))
    }

    fn kdk_evolve<E>(
        &self,
        start: &PeriodicMhd3,
        dt: f64,
        mut force: impl FnMut(&PeriodicMhd3, bool) -> Result<Vec<Vec3>>,
        layout: Option<&dyn parallel::layout::Exchange>,
        evolve: impl FnOnce(Self) -> Result<(PeriodicMhd3, Vec<E>)>,
    ) -> Result<(PeriodicMhd3, MovingKdk3<E>)> {
        let mut evaluate = |sim: &PeriodicMhd3, opening: bool| -> Result<Vec<Vec3>> {
            let result = force(sim, opening);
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
        let cost_trial = std::time::Instant::now();
        let mut sim = start.motion_trial(MeshMotion3::Prescribed, dt)?;
        eprintln!("CYCLE trial {}", cost_trial.elapsed().as_nanos());
        let end = sim.time + dt;
        let g = evaluate(&sim, true)?;
        let cost_openkick = std::time::Instant::now();
        let opening = kick(&mut sim, &g, 0.5 * dt)?;
        eprintln!("CYCLE openkick {}", cost_openkick.elapsed().as_nanos());
        let cost_build = std::time::Instant::now();
        let inner = Self::new(sim, self.motion, end, self.cap, self.budget)?
            .with_cell_step_caps(self.cell_caps.clone())?;
        eprintln!("CYCLE build {}", cost_build.elapsed().as_nanos());
        let cost_advance = std::time::Instant::now();
        let (mut sim, events) = evolve(inner)?;
        eprintln!("CYCLE advance {}", cost_advance.elapsed().as_nanos());
        if sim.time != end {
            return Err("gravity window missed the closing epoch".into());
        }
        let g = evaluate(&sim, false)?;
        let cost_closekick = std::time::Instant::now();
        let closing = kick(&mut sim, &g, 0.5 * dt)?;
        eprintln!("CYCLE closekick {}", cost_closekick.elapsed().as_nanos());
        if let Some(l) = layout {
            l.agree_bytes(&mhd_io::digest(&[&sim.checkpoint_bytes(&[])?]))?;
        }
        Ok((
            sim,
            MovingKdk3 {
                opening,
                events,
                closing,
            },
        ))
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
