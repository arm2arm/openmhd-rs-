//! Moving subcycles are private until the common clock closes. A failed
//! certificate or a failed substep drops the complete trial, including
//! generator winding, samples and the partial flux ledger.
use super::*;
mod adaptive;
mod coupling;
mod opening;
mod owned;
pub use adaptive::AdaptiveSteps3;
pub use coupling::{MovingAdvance3, MovingKdk3, MovingKick3};
use mhd_io::{Decoder, Encoder, seal, unseal};
pub(super) use owned::CellMap;
use owned::Parent;
pub use owned::{BalancePolicy3, BalanceReport3, DistributedMovingSteps3, Migration3};

pub(super) const FORMAT: u64 = 0x4d34_4d56_0000_0001;

struct Trial {
    start: window::Start,
    h: Hierarchy,
    metric: MovingMetric,
    map: Option<CellMap>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct MovingEvent3 {
    pub event: LocalEvent3,
    /// Maximum relative volume closure defect since the last synchronization.
    pub max_gcl: f64,
    /// Number of Riemann solves for the refreshed mesh velocities, included
    /// in event.riemann_solves.
    pub restaging_solves: usize,
}

/// Dyadic subcycling of a periodic total-energy state on a certified affine
/// path. Velocities and CFL bins are reselected at every synchronization.
/// A topology change requires a separate event decision at the parent.
pub struct MovingSteps3 {
    parent: Parent,
    active: Option<Trial>,
    motion: MeshMotion3,
    end: f64,
    cap: f64,
    budget: usize,
    cell_caps: Vec<f64>,
}

impl MovingSteps3 {
    pub fn new(
        parent: PeriodicMhd3,
        motion: MeshMotion3,
        end: f64,
        cap: f64,
        max_owner_images: usize,
    ) -> Result<Self> {
        motion.check()?;
        if parent.dual.is_some() || parent.epoch.translation.is_some() {
            return Err("moving local steps require total energy and an unsplit chart".into());
        }
        if !(end.is_finite()
            && end >= parent.time
            && cap.is_finite()
            && cap > 0.
            && max_owner_images > 0)
        {
            return Err("invalid moving endpoint, duration or image budget".into());
        }
        let cell_caps = vec![f64::INFINITY; parent.state.len()];
        Ok(Self {
            parent: parent.into(),
            active: None,
            motion,
            end,
            cap,
            budget: max_owner_images,
            cell_caps,
        })
    }

    pub fn with_cell_step_caps(mut self, caps: Vec<f64>) -> Result<Self> {
        self.set_cell_step_caps(caps)?;
        Ok(self)
    }

    fn set_cell_step_caps(&mut self, caps: Vec<f64>) -> Result<()> {
        if self.active.is_some()
            || self.parent.time().is_none()
            || caps.len() != self.cell_caps.len()
            || caps.iter().any(|&v| v.is_nan() || v <= 0.)
        {
            return Err("moving ceilings require one positive value per synchronized owner".into());
        }
        self.cell_caps = caps;
        Ok(())
    }

    pub fn synchronized(&self) -> &PeriodicMhd3 {
        // Only a distributed session with owner rollback can evict
        // the parent. It owns this run and exposes resident_parent instead.
        self.parent.resident().expect("serial or replicated parent")
    }

    pub fn into_synchronized(self) -> Result<PeriodicMhd3> {
        if self.active.is_some() {
            return Err("cannot release a parent during subcycling".into());
        }
        match self.parent {
            Parent::Resident(p) => Ok(*p),
            Parent::Local(_) | Parent::Restage(..) => {
                Err("recover the local parent before releasing it".into())
            }
        }
    }

    pub fn is_finished(&self) -> bool {
        self.active.is_none() && self.parent.time() == Some(self.end)
    }

    pub fn pending_cells(&self) -> usize {
        self.active.as_ref().map_or(0, |t| {
            t.h.pending
                .iter()
                .filter(|row| row.iter().any(|&v| v != 0.))
                .count()
        })
    }

    /// The caller can shorten the next attempt after an explicit rejection.
    /// No in-flight ledger is ever retimed.
    pub fn set_step_cap(&mut self, cap: f64) -> Result<()> {
        if self.active.is_some() || !cap.is_finite() || cap <= 0. {
            return Err("a positive moving cap can only be set at synchronization".into());
        }
        self.cap = cap;
        Ok(())
    }

    /// Advance one common tick. When all bins coincide, use the certified
    /// Heun path at that bin width, with a matching Lloyd prediction.
    pub fn advance(&mut self) -> Result<MovingEvent3> {
        self.advance_on(None, None)
    }

    /// Collective face sweeps with replicated gas and geometry. All ranks
    /// must hold the same native parent and pending ledger. A new weighted
    /// curve partition is constructed from the moving centroids at each
    /// common-time sweep. No communicator or owner rank is checkpointed.
    pub fn advance_with_distributed_faces(
        &mut self,
        layout: &dyn parallel::layout::Exchange,
    ) -> Result<MovingEvent3> {
        let state = self.checkpoint_bytes(&[])?;
        layout.agree_bytes(&mhd_io::digest(&[&state]))?;
        self.advance_on(Some(layout), None)
    }

    fn advance_on(
        &mut self,
        ranks: Option<&dyn parallel::layout::Exchange>,
        transfers: Option<&mut MovingTransfers3>,
    ) -> Result<MovingEvent3> {
        self.advance_inner(ranks, transfers, None, None, &mut Work::default())
    }

    fn advance_inner(
        &mut self,
        ranks: Option<&dyn parallel::layout::Exchange>,
        transfers: Option<&mut MovingTransfers3>,
        placement: Option<&mut owned::Placement>,
        transport: Option<&dyn stage::routing::Transport>,
        work: &mut Work<'_>,
    ) -> Result<MovingEvent3> {
        if self.is_finished() {
            return Err("moving steps reached their endpoint".into());
        }
        let opening = work.start();
        let mut restaging_solves = 0;
        let mut startup = 0.;
        let mut trial = if let Some(t) = self.active.take() {
            t
        } else {
            let mut parent = self
                .parent
                .open(ranks, work, placement.as_ref().map(|p| p.rank))?;
            if self.motion == MeshMotion3::Prescribed && self.parent.resident().is_none() {
                return Err("prescribed motion requires reusable face fluxes".into());
            }
            let plan = opening::Plan::new(
                parent.support(),
                self.motion,
                ranks,
                placement.as_deref(),
                self.parent.incident_owners(),
                transport,
            )?;
            let mut width = parent.cfl().min(self.cap).min(self.end - parent.time());
            let mut reduced = 0;
            loop {
                let mut common = None;
                if let opening::Source::Local(input) = &parent {
                    let (result, solves) = input.attempt(
                        plan.as_ref().ok_or("missing stencil opening plan")?,
                        self,
                        width,
                        placement.as_deref().ok_or("missing stencil placement")?,
                        work,
                    )?;
                    restaging_solves += solves;
                    match result {
                        opening::Attempt::Mixed(t, residual) => {
                            startup = residual;
                            break *t;
                        }
                        opening::Attempt::Retry(smaller) => {
                            width = smaller;
                            reduced += 1;
                            if reduced > MAX_RETRIES {
                                return Err("moving bin depth exhausted".into());
                            }
                            continue;
                        }
                        opening::Attempt::Common(velocity) => {
                            common = velocity;
                            // The common Heun path still requires a full parent.
                            parent = self.parent.open(ranks, work, None)?;
                        }
                    }
                }
                let rebuilt = common.is_some();
                let mut sim = if let Some(velocity) = common {
                    let start = work.start();
                    let full = work.compute(|| parent.rebuild_common(velocity));
                    ranks
                        .ok_or("missing common transition layout")?
                        .agree_bytes(&[u8::from(full.is_ok())])?;
                    work.finish(start, |p, t| p.restaging += t);
                    full?
                } else {
                    parent.trial(self.motion, width, plan.as_ref(), work)?
                };
                if self.motion != MeshMotion3::Prescribed {
                    restaging_solves += sim.staged.riemann_solves;
                }
                let schedule = Schedule::new(&sim, &self.cell_caps, width);
                if rebuilt {
                    let valid = schedule.as_ref().is_some_and(|s| s.finest == 0);
                    ranks
                        .ok_or("missing common transition layout")?
                        .agree_bytes(&[u8::from(valid)])?;
                    if !valid {
                        return Err("dense rebuild disagrees with the common clock".into());
                    }
                }
                if let Some(schedule) = schedule {
                    if schedule.mixed() {
                        let indexed =
                            opening::certify(&sim, width, self.budget, plan.as_ref(), work)?;
                        let metric = work.compute(|| {
                            MovingMetric::new(
                                &sim,
                                indexed,
                                matches!(self.motion, MeshMotion3::Planes(_)),
                            )
                        })?;
                        let (h, residual) =
                            work.compute(|| Hierarchy::new(&sim, width, schedule))?;
                        startup = residual;
                        break Trial {
                            start: window::Start::take(
                                sim,
                                work.closing_samples == ClosingSamples::FirstRingKeys,
                            )?,
                            h,
                            metric,
                            map: None,
                        };
                    }
                    if schedule.finest == 0 {
                        // A common Heun step has no incident ledger. Rebuild only
                        // on this transition, using the already selected velocity.
                        if !rebuilt && self.parent.incident_owners().is_some() {
                            let velocity = std::mem::take(&mut sim.velocity);
                            let full = work.compute(|| sim.restage_motion(velocity));
                            drop(sim);
                            ranks
                                .ok_or("missing Lloyd transition layout")?
                                .agree_bytes(&[u8::from(full.is_ok())])?;
                            sim = full?;
                            restaging_solves += sim.staged.riemann_solves;
                        }
                        let (mut event, max_gcl) = synchronized_step(
                            &mut sim,
                            width,
                            self.budget,
                            schedule.counts,
                            ranks,
                            transfers,
                        )?;
                        enforce_budget(&event.budget)?;
                        if !max_gcl.is_finite() || max_gcl > GCL_LIMIT {
                            return Err("synchronized moving geometric conservation failure".into());
                        }
                        event.riemann_solves += restaging_solves;
                        self.parent = sim.into();
                        return Ok(MovingEvent3 {
                            event,
                            max_gcl,
                            restaging_solves,
                        });
                    }
                    width /= f64::from(1u32 << schedule.finest);
                } else {
                    width *= 0.5;
                }
                reduced += 1;
                if reduced > MAX_RETRIES {
                    return Err("moving bin depth exhausted".into());
                }
            }
        };
        if let Some(state) = placement.as_deref() {
            if trial.map.is_none() {
                trial.distribute(
                    state,
                    ranks.ok_or("missing distributed layout")?,
                    self.parent.incident_owners(),
                    work,
                )?;
            }
        }
        work.finish(opening, |p, t| p.opening = t);
        let (mut event, closed) = trial.h.advance_on(
            &trial.start.input(),
            Some(&mut trial.metric),
            ranks,
            transfers,
            trial.map.as_mut(),
            transport.map(|layout| {
                (
                    layout,
                    placement
                        .as_ref()
                        .map_or(Delivery::Faces, |p| match p.delivery {
                            Delivery::Window => Delivery::Clipped,
                            d => d,
                        }),
                )
            }),
            work,
        )?;
        if work.incident_supports && closed.is_none() {
            let layout = ranks.ok_or("no retained sweep layout")?;
            let owners = &trial.map.as_ref().ok_or("no sweep owners")?.owner;
            let rank = placement.as_ref().ok_or("no sweep placement")?.rank;
            let saved = work.compute(|| trial.metric.retire(owners, rank));
            layout.agree_bytes(&[u8::from(saved.is_ok())])?;
            saved?;
        }
        let rank = placement.as_ref().map(|p| p.rank);
        event.projection_residual = event.projection_residual.max(startup);
        event.riemann_solves += restaging_solves;
        let max_gcl = trial.metric.max_gcl;
        if let Some(end) = closed {
            let sim = trial.start.finish(end);
            self.parent = if work.lloyd_close {
                Parent::close_lloyd(
                    sim,
                    trial.map.as_ref().ok_or("missing Lloyd cut")?,
                    ranks.ok_or("missing Lloyd layout")?,
                    rank.ok_or("missing Lloyd rank")?,
                    event.tick,
                    work,
                )?
            } else {
                sim.into()
            };
            // Only a verified close may replace the previous ownership cut.
            if let (Some(state), Some(map)) = (placement, trial.map.as_mut()) {
                state.accept(map, true);
            }
        } else {
            if let (Some(state), Some(map)) = (placement, trial.map.as_mut()) {
                state.accept(map, false);
            }
            self.active = Some(trial);
        }
        Ok(MovingEvent3 {
            event,
            max_gcl,
            restaging_solves,
        })
    }

    /// Store the exact native parent plus the pending ledger and geometric
    /// quadrature witness. No triangulations or solver caches are serialized.
    pub fn checkpoint_bytes(&self, metadata: &[u8]) -> Result<Vec<u8>> {
        self.checkpoint_inner(metadata, None)
    }

    fn checkpoint_inner(
        &self,
        metadata: &[u8],
        ranks: Option<&dyn parallel::layout::Exchange>,
    ) -> Result<Vec<u8>> {
        let parent = self.parent.image(metadata, ranks)?;
        self.encode_checkpoint(&parent, |t, witness| {
            if let Some(map) = &t.map {
                map.checkpoint(
                    ranks.ok_or("missing checkpoint layout")?,
                    &t.h,
                    &t.metric,
                    witness,
                )?;
            } else {
                t.h.encode(witness);
                t.metric.encode(witness);
            }

            Ok(())
        })
    }

    fn encode_checkpoint(
        &self,
        parent: &[u8],
        write_pending: impl FnOnce(&Trial, &mut Encoder) -> Result<()>,
    ) -> Result<Vec<u8>> {
        let mut w = Encoder::new();
        w.bytes(parent);
        w.float(self.end);
        w.float(self.cap);
        w.usize(self.budget);
        w.u64(match self.motion {
            MeshMotion3::Prescribed => 0,
            MeshMotion3::Fluid(_) => 1,
            MeshMotion3::Planes(_) => 2,
        });
        if let MeshMotion3::Fluid(c) | MeshMotion3::Planes(c) = self.motion {
            w.usize(c.iterations);
            w.boolean(c.sound_speed_fraction.is_some());
            if let Some(f) = c.sound_speed_fraction {
                w.float(f);
            }
        }
        for &cap in &self.cell_caps {
            w.float(cap);
        }
        w.boolean(self.active.is_some());
        if let Some(t) = &self.active {
            w.u64(u64::from(
                t.h.tick / (t.h.clock.ticks() >> (t.h.schedule.finest + 1)),
            ));
            let mut witness = Encoder::new();
            write_pending(t, &mut witness)?;
            w.bytes(&witness.finish());
        }
        Ok(seal(FORMAT, &w.finish()))
    }

    /// At most 15 ticks are replayed. Compare every stored register and
    /// measure before exposing an in-flight state, even for a resealed file.
    pub fn from_checkpoint(bytes: &[u8]) -> Result<(Self, Vec<u8>)> {
        let mut r = Decoder::new(unseal(bytes, FORMAT)?);
        let (sim, metadata) = PeriodicMhd3::from_checkpoint(r.bytes()?)?;
        let end = r.float()?;
        let cap = r.float()?;
        let budget = r.usize()?;
        let motion = match r.u64()? {
            0 => MeshMotion3::Prescribed,
            tag @ (1 | 2) => {
                let config = LloydConfig3 {
                    iterations: r.usize()?,
                    sound_speed_fraction: if r.boolean()? { Some(r.float()?) } else { None },
                };
                if tag == 1 {
                    MeshMotion3::Fluid(config)
                } else {
                    MeshMotion3::Planes(config)
                }
            }
            _ => return Err("unknown moving checkpoint rule".into()),
        };
        let mut local = Self::new(sim, motion, end, cap, budget)?;
        let caps = (0..local.cell_caps.len())
            .map(|_| r.float())
            .collect::<std::result::Result<_, _>>()?;
        local = local.with_cell_step_caps(caps)?;
        let ticks = if r.boolean()? {
            let count = r.u64()?;
            if !(1..(1 << (MAX_BIN + 1))).contains(&count) {
                return Err("invalid moving checkpoint tick".into());
            }
            r.bytes()?;
            count
        } else {
            0
        };
        r.finish()?;
        for _ in 0..ticks {
            if local.advance()?.event.synchronized {
                return Err("moving replay crossed synchronization".into());
            }
        }
        if local.checkpoint_bytes(&metadata)? != bytes {
            return Err("moving checkpoint disagrees with replay".into());
        }
        Ok((local, metadata))
    }
}
