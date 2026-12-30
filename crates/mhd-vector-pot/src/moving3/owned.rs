//! Opt-in synchronized, sampled C02 branch. The current geometry adapter
//! still uses Epoch and SharedSweeps3. All evolving fields and both Heun
//! reports are in owner order, with only incident faces in the ledgers.
use super::*;
use crate::auxiliary3::{DepositBlock3, SmoothVelocity3, VelocitySample3};
use kinetic::{clock::DyadicClock3, sampled_periodic_cloud3};
use mhd_io::Encoder;
use parallel::{
    layout::Layout,
    peers::{self, PeerLayout, Peers},
};
use std::{collections::BTreeSet, ops::Range};
use wire::{Cut, Stamp, vote};
mod inventory;
mod ledger;
mod patch;
mod restart;
#[cfg(test)]
mod tests;
pub use restart::WaveRestart3;
pub(super) mod wire;

pub(super) struct WaveRates {
    pub raw: Vec<Vec3>,
    pub chi: Vec<f64>,
    pub defect: Vec<Vec3>,
    pub averages: Vec<[f64; 8]>,
    pub face_flux: BTreeMap<FaceKey3, [f64; 8]>,
    pub counts: [usize; 2],
    pub limit: f64,
}

/// All scalar extrema, counts, means and solve reports are global. Arrays
/// contain only owned rows and incident faces, in persistent order.
pub struct OwnedStep3 {
    pub report: StepReport3,
    pub predictor: PredictorState3,
    /// Exposure queries are local to the incident union. Use the lower-ID
    /// owner for reductions that count each global face only once.
    pub ledger: super::ledger::HeunFaceLedger3,
}

struct Accepted {
    epoch: Epoch,
    state: Vec<CellState3>,
    closure: Closure,
    rates: WaveRates,
    earlier: Option<projection::Earlier>,
    origin: AuxiliaryOrigin3,
    gauge: Vec3,
    step: usize,
    generation: u64,
}

struct Path {
    identity: [u8; 32],
    base: GeneratorPath3,
    parent: GeometryEpoch3,
    velocity: BTreeMap<CellId, Vec3>,
    model: Model3,
    initial: Conservative,
    scales: Conservative,
    clock: DyadicClock3,
    knots: Vec<u32>,
}

/// One sampled macro trajectory. Restart and migration occur only at
/// synchronized knots. A failed trial consumes its stamp, never its parent.
pub struct OwnedWave3 {
    path: Arc<Path>,
    rank: usize,
    bounds: Vec<usize>,
    accepted: Accepted,
    last_trial: u64,
}

const METHODS: CoupledMethods3 = CoupledMethods3 {
    induction: InductionTransport3::LinearUpwind,
    magnetic: MagneticReconstruction3::PeriodicMetricCompact,
    face: FaceReconstruction3::CompactCellAverages,
    correction: InductionCorrection3::MeshScaledResidualLattice,
};

fn bounds(n: usize, size: usize) -> Result<Vec<usize>> {
    // Whole-plane ordinals. owned_parts rechecks the cut against the
    // projection team's independent operator and peer layout.
    let side = (n as f64).cbrt().round() as usize;
    if size == 0 || side == 0 || side.checked_pow(3) != Some(n) || u32::try_from(n).is_err() {
        return Err("wave needs whole lattice planes".into());
    }
    Ok((0..=size)
        .map(|r| (r * side / size) * side * side)
        .collect())
}

fn agree(
    p: &Arc<dyn Peers>,
    stamp: Stamp,
    interval: f64,
    history: &Option<projection::Earlier>,
) -> Result<()> {
    let mut w = Encoder::new();
    stamp.write(&mut w);
    w.float(interval);
    w.boolean(history.is_some());
    w.usize(history.as_ref().map_or(0, |h| h.0.len()));
    PeerLayout::new(p.clone()).agree(&w.finish())?;
    Ok(())
}

impl Path {
    fn epoch(&self, own: Range<usize>, p: &Arc<dyn Peers>, step: usize) -> Result<Epoch> {
        let elapsed = self.clock.stage(self.knots[step])?.elapsed_arg;
        let sites = sampled_periodic_cloud3(&self.base, &self.velocity, elapsed)?;
        let domain = self.base.domain();
        if METHODS.near_faces(sites.len(), p.size()) {
            return Epoch::new(domain, &sites, &self.velocity, METHODS);
        }
        // A nonintegral plane cut differs from peers::range. Ask for the
        // actual motion rows of this owner, also on an idle process.
        let support = Epoch::support_with(domain, &sites, Some(&**p), Faces::Complete)?;
        let ids = own.collect::<Vec<_>>();
        let owner = MetricOwners {
            ids: &ids,
            assembly: None,
            parent: None,
            owner_columns: false,
            local_linear: false,
            synchronized: false,
        };
        Epoch::from_support_for(support, &self.velocity, METHODS, None, Some(owner), None)
    }
}

fn project(
    cut: &Cut<'_>,
    screen: &ScreenedCurl,
    rates: &WaveRates,
    dt: f64,
    earlier: &mut Option<projection::Earlier>,
) -> Result<(Vec<Vec3>, SolveReport)> {
    let stage = projection::OwnedStage {
        rows: cut.own.clone(),
        generation: cut.stamp.generation,
        step: cut.stamp.step,
        trial: cut.stamp.trial,
        stage: cut.stamp.stage,
    };
    let (parts, report) = screen.owned_parts(stage, &rates.defect, dt, earlier.as_ref())?;
    let sum = projection::sum_of(&parts);
    parallel::profile::metric("trial.increment", parallel::profile::capacity(&sum));
    if let Some(h) = earlier {
        h.add(Arc::new(parts));
    }
    Ok((sum, report))
}

struct Closed {
    closure: Closure,
    mean: Vec3,
    minima: [f64; 2],
}

impl Cut<'_> {
    fn close(
        &self,
        path: &Path,
        state: &[CellState3],
        b: Vec<Vec3>,
        origin: Vec3,
    ) -> Result<Closed> {
        let gas = self.vote(
            state
                .iter()
                .zip(&b)
                .zip(&self.cells[self.own.clone()])
                .map(|((s, &field), c)| -> Result<_> {
                    if !s.phi.is_finite() || !s.potential.iter().all(|v| v.is_finite()) {
                        return Err("nonfinite wave gauge".into());
                    }
                    Ok(path
                        .model
                        .eos
                        .recover(s.conserved.map(|x| x / c.volume), field)?)
                })
                .collect::<Result<Vec<_>>>(),
        )?;
        let mut minima = [f64::NEG_INFINITY; 2];
        let mut samples = Vec::with_capacity(state.len());
        for (c, q) in self.cells[self.own.clone()].iter().zip(&gas) {
            minima[0] = minima[0].max(-q.pressure);
            minima[1] = minima[1].max(-q.density);
            samples.push(VelocitySample3 {
                id: c.generator.id,
                position: add(c.generator.position, c.centroid_offset),
                volume: c.volume,
                velocity: q.velocity,
            });
        }
        self.peers.most(&mut minima)?;
        let sums = peers::ordered(&**self.peers, [0.; 12], |mut v| {
            for ((s, c), field) in state.iter().zip(&samples).zip(&b) {
                v[0] += c.volume;
                for k in 0..3 {
                    v[1 + k] += c.volume * c.velocity[k];
                    v[4 + k] += c.volume * field[k];
                }
                for k in 0..5 {
                    v[7 + k] += s.conserved[k];
                }
            }
            v
        })?;
        let total = sums[0];
        let bulk = std::array::from_fn(|k| sums[1 + k] / total);
        let weighted: Vec3 = std::array::from_fn(|k| sums[4 + k]);
        Epoch::check_mean_sum(&path.model, total, weighted)?;
        if (0..5).any(|k| {
            !sums[7 + k].is_finite()
                || (sums[7 + k] - path.initial[k]).abs() > 1e-10 * path.scales[k]
        }) {
            return Err("periodic gas budget exceeded".into());
        }
        parallel::profile::metric("tmp.samples", parallel::profile::capacity(&samples));
        let lengths = path.base.domain().width;
        let sites: Vec<_> = samples.iter().collect();
        // The reference deposits at most 4³ corners. Carry their running
        // sums, not rank partials, across the ordered owner cuts.
        for n in [4usize, 2, 1] {
            let block = self
                .vote(DepositBlock3::new(&sites, lengths, origin, n, total).map_err(Into::into))?;
            let sums = peers::ordered(&**self.peers, [0.; 256], |mut sums| {
                for (i, prefix) in sums
                    .as_chunks_mut::<4>()
                    .0
                    .iter_mut()
                    .take(n.pow(3))
                    .enumerate()
                {
                    *prefix = block.corner(i, *prefix).2;
                }
                sums
            })?;
            let corners = &sums.as_chunks::<4>().0[..n.pow(3)];
            if corners.iter().all(|r| r[0].is_finite() && r[0] > 0.) {
                let values: Vec<_> = corners
                    .iter()
                    .map(|&[w, x, y, z]| [x / w, y / w, z / w])
                    .collect();
                let auxiliary = SmoothVelocity3::from_deposit(lengths, origin, n, &values)?;
                return Ok(Closed {
                    closure: Closure {
                        b,
                        gas,
                        bulk,
                        auxiliary,
                    },
                    mean: weighted.map(|x| x / total),
                    minima: minima.map(|v| -v),
                });
            }
        }
        Err("unresolved wave auxiliary grid".into())
    }
}

struct Update<'a> {
    dt: f64,
    next: Option<&'a WaveRates>,
    sweep: &'a SharedSweeps3,
    bg: &'a [Vec3],
    origin: AuxiliaryOrigin3,
    increment: &'a (Vec<Vec3>, SolveReport),
}
struct Trial {
    state: Vec<CellState3>,
    closure: Closure,
    report: StageReport3,
    correction: BTreeMap<FaceKey3, [f64; 8]>,
}

impl OwnedWave3 {
    /// Start from an existing synchronized reference (including a native
    /// restart). The caller can drop that full control immediately afterward.
    /// Unsupported profiles return an explicit error and leave it untouched.
    pub fn start(
        reference: &PeriodicMhd3,
        clock: DyadicClock3,
        level: u8,
        generation: u64,
    ) -> Result<Self> {
        let p = peers::current().ok_or("owned wave needs a peer scope")?;
        let mut h = Encoder::new();
        h.u64(generation);
        h.usize(level as usize);
        h.float(reference.time);
        h.usize(reference.cells().len());
        h.boolean(reference.earlier.is_some());
        h.float(clock.stage(0)?.time_arg);
        h.float(clock.stage(clock.ticks())?.elapsed_arg);
        let domain = reference.geometry().domain();
        h.floats(&domain.anchor);
        h.floats(&domain.width);
        h.float(reference.model.eos.gamma());
        h.floats(&reference.model.mean_field);
        h.floats(&reference.model.reference_velocity);
        h.float(reference.model.field_scale);
        h.floats(&reference.initial_totals);
        h.floats(&reference.origin.position);
        for x in reference.origin.winding.0 {
            h.u64(x as u64);
        }
        h.floats(&reference.gauge_offset);
        h.u64(clock.ticks() as u64);
        h.usize(reference.earlier.as_ref().map_or(0, |h| h.0.len()));
        let identity = mhd_io::digest_rows(
            &[&h.finish()],
            reference.geometry().cells().iter().enumerate(),
            |w, (i, c)| {
                wire::put_id(w, c.generator.id);
                w.floats(&c.generator.position);
                for x in c.generator.winding.0 {
                    w.u64(x as u64);
                }
                w.floats(&reference.velocity[&c.generator.id]);
                let s = reference.state[i];
                w.floats(&s.conserved);
                w.floats(&s.potential);
                w.float(s.phi);
                if let Some(history) = &reference.earlier {
                    for parts in &history.0 {
                        for part in parts.iter() {
                            w.floats(&part[i]);
                        }
                    }
                }
            },
        );
        PeerLayout::new(p.clone()).agree(&identity)?;
        let supported = reference.methods == METHODS
            && reference.dual.is_none()
            && reference.epoch.translation.is_none()
            && !reference.epoch.screen.uses_fourier()
            && reference.time.to_bits() == clock.stage(0)?.time_arg.to_bits();
        vote(
            &*p,
            supported
                .then_some(())
                .ok_or_else(|| "unsupported owned wave profile, use sampled_coarse_branch".into()),
        )?;
        let bounds = bounds(reference.state.len(), p.size())?;
        let own = bounds[p.rank()]..bounds[p.rank() + 1];
        let path = Arc::new(Path {
            identity,
            base: GeneratorPath3::new(reference.geometry()),
            parent: reference.geometry().epoch(),
            velocity: reference.velocity.clone(),
            model: reference.model,
            initial: reference.initial_totals,
            scales: reference.budget_scales,
            clock,
            knots: clock.coarse_branch(level, &[])?,
        });
        let state = reference.state[own.clone()].to_vec();
        let earlier = reference.earlier.as_ref().map(|h| {
            projection::Earlier(
                h.0.iter()
                    .map(|parts| Arc::new(std::array::from_fn(|m| parts[m][own.clone()].to_vec())))
                    .collect(),
            )
        });
        let stamp = Stamp {
            generation,
            step: 0,
            trial: 0,
            stage: 0,
        };
        let accepted = Self::open(
            &path,
            &p,
            &bounds,
            stamp,
            state,
            earlier,
            reference.origin,
            reference.gauge_offset,
        )?;
        Ok(Self {
            rank: p.rank(),
            path,
            bounds,
            accepted,
            last_trial: generation,
        })
    }

    #[allow(clippy::too_many_arguments)]
    fn open(
        path: &Path,
        p: &Arc<dyn Peers>,
        bounds: &[usize],
        stamp: Stamp,
        state: Vec<CellState3>,
        earlier: Option<projection::Earlier>,
        origin: AuxiliaryOrigin3,
        gauge: Vec3,
    ) -> Result<Accepted> {
        agree(p, stamp, 0., &earlier)?;
        let own = bounds[p.rank()]..bounds[p.rank() + 1];
        let step = stamp.step as usize;
        let epoch = vote(&**p, path.epoch(own.clone(), p, step))?;
        let mut cut = Cut {
            peers: p,
            own,
            bounds,
            cells: epoch.support.geometry().cells(),
            stamp,
        };
        cut.certify(epoch.support.geometry())?;
        let stage = epoch.stage_geometry(DepartureSide3::Future);
        let a: Vec<_> = state.iter().map(|s| s.potential).collect();
        let mut b = stage.wave_curl(&cut, &a, 11)?;
        for v in &mut b {
            *v = add(*v, path.model.mean_field)
        }
        let closure = cut.close(path, &state, b, origin.position)?.closure;
        let rates = stage.wave_rates(&cut, &path.model, &path.velocity, &state, &closure)?;
        let generation = cut.stamp.generation;
        let opened = Accepted {
            epoch,
            state,
            closure,
            rates,
            earlier,
            origin,
            gauge,
            step,
            generation,
        };
        inventory::accepted(&opened);
        Ok(opened)
    }

    pub fn cells(&self) -> &[CellState3] {
        &self.accepted.state
    }
    pub fn field(&self) -> &[Vec3] {
        &self.accepted.closure.b
    }
    pub fn generation(&self) -> u64 {
        self.accepted.generation
    }
    pub fn time(&self) -> f64 {
        self.path
            .clock
            .stage(self.path.knots[self.accepted.step])
            .expect("checked knot")
            .time_arg
    }
    pub fn timestep_limit(&self) -> f64 {
        self.accepted.rates.limit
    }
    pub fn origin(&self) -> AuxiliaryOrigin3 {
        self.accepted.origin
    }
    pub fn gauge_offset(&self) -> Vec3 {
        self.accepted.gauge
    }

    fn update(&self, end: &Epoch, cut: &Cut<'_>, u: Update<'_>) -> Result<Trial> {
        let old = &self.accepted;
        let balance = cut.balance(u.sweep, &old.rates, u.next, u.dt)?;
        let mut state = Vec::with_capacity(old.state.len());
        let mut target = Vec::with_capacity(old.state.len());
        let start = old.epoch.support.geometry();
        for (k, i) in cut.own.clone().enumerate() {
            let s = old.state[k];
            let delta = balance.delta[k];
            let (r, chi) = match u.next {
                None => (old.rates.raw[k], old.rates.chi[k]),
                Some(next) => (
                    add(old.rates.raw[k], next.raw[k]).map(|v| 0.5 * v),
                    0.5 * (old.rates.chi[k] + next.chi[k]),
                ),
            };
            state.push(CellState3 {
                conserved: std::array::from_fn(|m| s.conserved[m] + delta[m]),
                potential: axpy(s.potential, u.dt, r),
                phi: s.phi + u.dt * chi,
            });
            target.push(std::array::from_fn(|m| {
                (start.cells()[i].volume * old.closure.b[k][m] + delta[m + 5]) / cut.cells[i].volume
            }));
        }
        let mut a: Vec<_> = state.iter().map(|s| s.potential).collect();
        let stage = end.stage_geometry(DepartureSide3::Future);
        let braw = stage.wave_curl(cut, &a, 12)?;
        for (k, s) in state.iter_mut().enumerate() {
            s.potential = add(s.potential, u.increment.0[k]);
            a[k] = s.potential;
        }
        let mut b = stage.wave_curl(cut, &a, 13)?;
        for v in &mut b {
            *v = add(*v, self.path.model.mean_field)
        }
        let closed = cut.close(&self.path, &state, b, u.origin.position)?;
        if closed.closure.auxiliary.intervals() != old.closure.auxiliary.intervals() {
            return Err("auxiliary root changed on wave step".into());
        }
        let energy = |v: Vec3| 0.5 * dot(v, v);
        let transfers: Vec<_> = cut
            .own
            .clone()
            .enumerate()
            .map(|(k, i)| {
                let v = cut.cells[i].volume;
                let raw = add(braw[k], self.path.model.mean_field);
                [
                    v * energy(u.bg[k]) - start.cells()[i].volume * energy(old.closure.b[k]),
                    v * (energy(raw) - energy(u.bg[k])),
                    v * (energy(closed.closure.b[k]) - energy(raw)),
                ]
            })
            .collect();
        let finite = transfers
            .iter()
            .flatten()
            .chain(target.iter().flatten())
            .all(|v| v.is_finite());
        cut.vote(
            finite
                .then_some(())
                .ok_or_else(|| "nonfinite wave ledger".into()),
        )?;
        let report = StageReport3 {
            solve: u.increment.1,
            max_gcl_residual: u.sweep.max_corrected_relative_defect,
            max_relative_sweep_correction: u.sweep.max_relative_face_correction,
            auxiliary_intervals: closed.closure.auxiliary.intervals(),
            mean_field: closed.mean,
            min_pressure: closed.minima[0],
            min_density: closed.minima[1],
            magnetic_transfers: transfers,
            target_field: target,
            exchanges: balance.exchanges,
            dual: None,
        };
        Ok(Trial {
            state,
            closure: closed.closure,
            report,
            correction: balance.correction,
        })
    }

    /// All owners enter with a fresh, strictly increasing attempt number.
    /// The acceptance callback is local. One rejection discards both stages
    /// and the new subscriptions and projection histories on every rank.
    pub fn advance(
        &mut self,
        trial: u64,
        accept: impl FnOnce(&OwnedStep3, &[CellState3]) -> Result<()>,
    ) -> Result<Option<OwnedStep3>> {
        let p = peers::current().ok_or("owned wave needs a peer scope")?;
        let old = &self.accepted;
        let mut stamp = Stamp {
            generation: old.generation,
            step: old.step as u64,
            trial,
            stage: 1,
        };
        agree(&p, stamp, self.time(), &old.earlier)?;
        let Some(&next) = self.path.knots.get(old.step + 1) else {
            return Ok(None);
        };
        let valid =
            self.rank == p.rank() && self.bounds.len() == p.size() + 1 && trial > self.last_trial;
        vote(
            &*p,
            valid
                .then_some(())
                .ok_or_else(|| "stale wave attempt or changed layout".into()),
        )?;
        self.last_trial = trial;
        inventory::accepted(old);
        parallel::profile::metric("full.generator_path", size_of_val(self.path.base.sites()));
        inventory::payload("full.velocity_payload", &self.path.velocity);
        let interval = self.path.clock.interval(self.path.knots[old.step], next)?;
        let dt = interval.step_arg;
        if !dt.is_finite()
            || dt <= 0.
            || !interval.end.time_arg.is_finite()
            || interval.end.time_arg <= self.time()
            || interval.begin.time_arg.to_bits() != self.time().to_bits()
        {
            return Err("invalid wave interval".into());
        }
        if dt > old.rates.limit {
            return Err("wave old CFL exceeded".into());
        }
        let own = self.bounds[p.rank()]..self.bounds[p.rank() + 1];
        let g = old.epoch.support.geometry();
        let start = Cut {
            peers: &p,
            own: own.clone(),
            bounds: &self.bounds,
            cells: g.cells(),
            stamp,
        };
        let end = vote(&*p, self.path.epoch(own.clone(), &p, old.step + 1))?;
        let new = end.support.geometry();
        let motion = old.epoch.magnetic.rates.cells_and_faces();
        let sweep = |rates| {
            noted("sweeps", || {
                SharedSweeps3::for_step(g, motion, new, rates, dt)
            })
        };
        let euler = start.vote(sweep(None).map_err(Into::into))?;
        let mut earlier = old.earlier.clone();
        let zp = project(&start, &old.epoch.screen, &old.rates, dt, &mut earlier)?;
        stamp.generation = trial;
        stamp.stage = 2;
        let mut cut = Cut {
            peers: &p,
            own,
            bounds: &self.bounds,
            cells: new.cells(),
            stamp,
        };
        cut.certify(new)?;
        let arrival = end.stage_geometry(DepartureSide3::Past);
        let outgoing = end.stage_geometry(DepartureSide3::Future);
        let a: Vec<_> = old.state.iter().map(|s| s.potential).collect();
        let mut bg = outgoing.wave_curl(&cut, &a, 14)?;
        for v in &mut bg {
            *v = add(*v, self.path.model.mean_field)
        }
        let op = old.origin.shifted(g.domain(), old.closure.bulk, dt)?;
        let predictor = noted("update", || {
            self.update(
                &end,
                &cut,
                Update {
                    dt,
                    next: None,
                    sweep: &euler,
                    bg: &bg,
                    origin: op,
                    increment: &zp,
                },
            )
        })?;
        let rates = |stage: &StageGeometry<'_>, cut: &Cut<'_>, trial: &Trial| {
            noted("rates", || {
                stage.wave_rates(
                    cut,
                    &self.path.model,
                    &self.path.velocity,
                    &trial.state,
                    &trial.closure,
                )
            })
        };
        cut.stamp.stage = 3;
        let predicted = rates(&arrival, &cut, &predictor)?;
        if dt > predicted.limit {
            return Err("wave predictor CFL exceeded".into());
        }
        let heun =
            cut.vote(sweep(Some(arrival.magnetic.rates.cells_and_faces())).map_err(Into::into))?;
        cut.stamp.stage = 4;
        let mut zh = project(&cut, &end.screen, &predicted, 0.5 * dt, &mut earlier)?;
        for (z, p) in zh.0.iter_mut().zip(zp.0) {
            *z = axpy(*z, 0.5, p)
        }
        let bulk = add(old.closure.bulk, predictor.closure.bulk).map(|v| 0.5 * v);
        let origin = old.origin.shifted(g.domain(), bulk, dt)?;
        let gauge = self.path.model.advanced_gauge(old.gauge, dt)?;
        let corrected = noted("update", || {
            self.update(
                &end,
                &cut,
                Update {
                    dt,
                    next: Some(&predicted),
                    sweep: &heun,
                    bg: &bg,
                    origin,
                    increment: &zh,
                },
            )
        })?;
        cut.stamp.stage = 5;
        let staged = rates(&outgoing, &cut, &corrected)?;
        if dt > staged.limit {
            return Err("wave accepted CFL exceeded".into());
        }
        let faces = cut.vote(noted("ledger", || {
            ledger::capture(
                (&old.epoch, &old.rates),
                (&end, &predicted),
                (&euler, predictor.correction),
                (&heun, corrected.correction),
            )
        }))?;
        let result = OwnedStep3 {
            report: StepReport3 {
                predictor: predictor.report,
                corrector: corrected.report,
                cartesian_departure_sides: [
                    old.epoch.magnetic.rates.departure_side(),
                    arrival.magnetic.rates.departure_side(),
                ],
                face_reconstruction_fallbacks: [old.rates.counts[1], predicted.counts[1]],
                riemann_solves: predicted.counts[0] + staged.counts[0],
            },
            predictor: PredictorState3 {
                cells: predictor.state,
                field: predictor.closure.b,
                origin: op,
                gauge_offset: gauge,
            },
            ledger: super::ledger::HeunFaceLedger3::incident(
                [g.epoch(), new.epoch()],
                faces,
                self.path.clock,
                interval,
                self.path.parent,
            )?,
        };
        inventory::report(&result);
        parallel::profile::metric(
            "trial.corrected",
            parallel::profile::capacity(&corrected.state),
        );
        cut.vote(accept(&result, &corrected.state))?;
        let generation = cut.stamp.generation;
        self.accepted = Accepted {
            epoch: end,
            state: corrected.state,
            closure: corrected.closure,
            rates: staged,
            earlier,
            origin,
            gauge,
            step: old.step + 1,
            generation,
        };
        inventory::accepted(&self.accepted);
        Ok(Some(result))
    }
}

impl OwnedWave3 {
    pub(super) fn diagnostic_cut<'a>(
        &'a self,
        p: &'a Arc<dyn Peers>,
    ) -> Result<(&'a Epoch, Cut<'a>)> {
        let epoch = &self.accepted.epoch;
        let stamp = Stamp {
            generation: self.generation(),
            step: self.accepted.step as u64,
            trial: self.last_trial,
            stage: 6,
        };
        agree(p, stamp, self.time(), &self.accepted.earlier)?;
        vote(
            &**p,
            (p.rank() == self.rank && p.size() + 1 == self.bounds.len())
                .then_some(())
                .ok_or_else(|| "changed wave diagnostic layout".into()),
        )?;
        Ok((
            epoch,
            Cut {
                peers: p,
                own: self.rows(),
                cells: epoch.support.geometry().cells(),
                bounds: &self.bounds,
                stamp,
            },
        ))
    }
}
