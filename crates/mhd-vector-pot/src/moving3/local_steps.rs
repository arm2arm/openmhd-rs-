//! Conservative dyadic midpoint subcycling on stationary or certified moving metrics.
mod catalogue;
use catalogue::ClockFaces;
mod metric;
mod moving;
mod restart;
mod window;
mod work;
use moving::CellMap;
pub use moving::{
    AdaptiveSteps3, BalancePolicy3, BalanceReport3, DistributedMovingSteps3, Migration3,
    MovingAdvance3, MovingEvent3, MovingKdk3, MovingKick3, MovingRestartProfile3, MovingSteps3,
    OwnerTick3,
};
pub use work::MovingProfile3;
use work::{ClosingSamples, Work};
#[cfg(test)]
mod moving_tests;
use metric::MovingMetric;
#[cfg(test)]
mod tests;

use super::*;
use crate::dual_energy::{Branch, select};
use moving_mesh::three_d::kinetic::clock::DyadicClock3;
use stage::routing::Delivery;

const MAX_BIN: u8 = 3;
// A bin stays fixed for a whole macro interval, while its signal speed
// can grow at the intermediate stages. Reserve one eighth at scheduling
// only. The actual stage CFL and the physical endpoint remain unchanged.
const CFL_RESERVE_FACTOR: f64 = 7. / 8.;
const MAX_RETRIES: u8 = 16;
const BUDGET_LIMIT: f64 = 1e-10;
const GCL_LIMIT: f64 = 1e-12;

/// Time quadrature for stationary-metric, total-energy subcycles.
/// The experimental rules apply only to mixed bins 0 and 1. Deeper
/// hierarchies retain midpoint sampling, and equal bins use Heun.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum LocalQuadrature3 {
    #[default]
    Midpoint,
    /// Evaluate slow rows at the start and the second fine midpoint.
    SharedStages,
    /// As above, proposing a wider macro interval before bin assignment.
    SharedStagesWide,
}

/// Linear-exact quadrature at relative times 0 and 3/4. The time
/// centroid is 1/2, just as for one ordinary midpoint sample.
fn slow_average(start: f64, late: f64) -> f64 {
    start + (2. / 3.) * (late - start)
}

/// One complete synchronized gravity window on a certified moving mesh.
/// Each face is keyed by both permanent owners and its trajectory image.
pub type MovingTransfers3 = BTreeMap<FaceKey3, MovingTransfer3>;

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct MovingTransfer3 {
    /// Number of accepted face intervals, excluding extrapolated predictors.
    pub posts: usize,
    /// Mass, momentum and energy from left to right, including mesh corrections.
    pub conserved: Conservative,
    /// Signed volume swept outward from the left cell (positive enlarges it).
    pub swept_volume: f64,
}

impl MovingTransfer3 {
    fn post(&mut self, flux: Conservative, volume: f64) -> Result<()> {
        self.posts = self.posts.checked_add(1).ok_or("face count overflow")?;
        self.conserved = add(self.conserved, flux);
        self.swept_volume += volume;
        if !self.swept_volume.is_finite() || self.conserved.iter().any(|x| !x.is_finite()) {
            return Err("nonfinite moving face transfer".into());
        }
        Ok(())
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
struct FaceSample {
    flux: [f64; 6],
    post_shock_right: Option<bool>,
    /// Time centroid of the completed quadrature, or zero at startup.
    midpoint_tick: u32,
}

impl FaceSample {
    fn at(rates: &Rates, j: usize, midpoint_tick: u32) -> Self {
        Self {
            flux: std::array::from_fn(|k| {
                if k < 5 {
                    rates.face_rows[j][k]
                } else {
                    rates.dual.as_ref().map_or(0., |r| r.entropy_rows[j][0])
                }
            }),
            post_shock_right: rates.dual.as_ref().and_then(|r| r.face_shock_sides[j]),
            midpoint_tick,
        }
    }

    fn scatter(self, owners: [Option<usize>; 2], width: f64, registers: &mut [[f64; 6]]) {
        let [left, right] = owners;
        if left != right {
            let exchange = self.flux.map(|x| width * x);
            if let Some(i) = left {
                registers[i] = sub(registers[i], exchange);
            }
            if let Some(i) = right {
                registers[i] = add(registers[i], exchange);
            }
        }
    }

    fn post(
        self,
        owners: [Option<usize>; 2],
        interval: (u32, u32, f64),
        cursor: &mut u32,
        registers: &mut [[f64; 6]],
    ) -> Result<()> {
        let (tick, stride, width) = interval;
        if cursor.checked_add(stride) != Some(tick) || self.midpoint_tick != tick - stride / 2 {
            return Err("MHD local face interval was omitted or posted twice".into());
        }
        self.scatter(owners, width, registers);
        *cursor = tick;
        Ok(())
    }
}

/// Immutable while the schedule is active. The common event reports
/// global counts even on a rank that subscribes to no physical faces.
#[derive(Clone, Debug, Default)]
struct FaceBins {
    // All faces, then the subset with different endpoint clocks.
    counts: [[usize; 2]; MAX_BIN as usize + 1],
}

impl FaceBins {
    fn new(bins: &[u8], faces: impl Iterator<Item = [usize; 2]>) -> Self {
        let mut result = Self::default();
        for [l, r] in faces {
            let bin = usize::from(bins[l].max(bins[r]));
            result.counts[bin][0] += 1;
            result.counts[bin][1] += usize::from(bins[l] != bins[r]);
        }
        result
    }
}

#[derive(Clone, Debug)]
struct Schedule {
    bins: Vec<u8>,
    faces: ClockFaces,
    face_bins: FaceBins,
    counts: [usize; MAX_BIN as usize + 1],
    finest: u8,
    shared_stages: bool,
}

impl Schedule {
    fn new(sim: &PeriodicMhd3, caps: &[f64], width: f64) -> Option<Self> {
        Self::from_limits(
            &sim.epoch,
            &sim.staged.cell_timestep_limits,
            caps,
            width,
            ClockFaces::dense(&sim.epoch),
        )
    }

    fn from_limits(
        epoch: &Epoch,
        limits: &[f64],
        caps: &[f64],
        width: f64,
        faces: ClockFaces,
    ) -> Option<Self> {
        let bounds = limits
            .iter()
            .zip(caps)
            .map(|(&cfl, &cap)| (CFL_RESERVE_FACTOR * cfl).min(cap));
        Self::from_bounds(epoch, bounds, width, faces)
    }

    fn from_bounds(
        epoch: &Epoch,
        bounds: impl Iterator<Item = f64>,
        width: f64,
        faces: ClockFaces,
    ) -> Option<Self> {
        // Share the limiter and face catalogue with the MPI work forecast.
        // Clipping an unbounded ceiling to width leaves its bin at zero.
        let cells = epoch
            .support
            .geometry()
            .cells()
            .iter()
            .zip(bounds)
            .map(|(cell, bound)| (cell.generator.id.entity(), bound.min(width)))
            .collect::<Vec<_>>();
        let work = parallel::time_bins::dyadic_work_streamed(width, MAX_BIN, &cells, faces.pairs())
            .ok()?;
        let bins = work.iter().map(|plan| plan.bin()).collect::<Vec<_>>();
        let mut counts = [0; MAX_BIN as usize + 1];
        for &bin in &bins {
            counts[usize::from(bin)] += 1;
        }
        let finest = *bins.iter().max()?;
        Some(Self {
            face_bins: FaceBins::new(&bins, faces.pairs()),
            bins,
            faces,
            counts,
            finest,
            shared_stages: false,
        })
    }

    fn with_quadrature(mut self, rule: LocalQuadrature3) -> Self {
        self.shared_stages =
            rule != LocalQuadrature3::Midpoint && self.finest == 1 && self.counts[0] != 0;
        self
    }

    fn sample_offset(&self, stride: u32, ticks: u32) -> u32 {
        if self.shared_stages && stride == ticks {
            3 * (ticks / 4)
        } else {
            stride / 2
        }
    }

    fn face_stride(&self, [l, r]: [usize; 2], ticks: u32, planes: bool) -> u32 {
        // A plane shares its axial displacement. Opposing pressure forces
        // use the fine quadrature even when both endpoint cells are slow.
        ticks
            >> if planes {
                self.finest
            } else {
                self.bins[l].max(self.bins[r])
            }
    }

    fn face_counts(&self, tick: u32, ticks: u32, planes: bool) -> [usize; 3] {
        let mut result = [0; 3];
        for (bin, &[all, mixed]) in self.face_bins.counts.iter().enumerate() {
            if all == 0 {
                continue;
            }
            let stride = ticks
                >> if planes {
                    usize::from(self.finest)
                } else {
                    bin
                };
            if tick % stride == 0 {
                result[0] += all;
                result[1] += mixed;
            }
            if tick % stride == self.sample_offset(stride, ticks) {
                result[2] += all;
            }
        }
        result
    }

    fn mixed(&self) -> bool {
        self.counts[usize::from(self.finest)] != self.bins.len()
    }
}

/// Bound the macro width independently of the requested cap. The midpoint
/// allows a split across differing CFL limits, and the depth bound ensures
/// the smallest bin can accommodate the fastest cell.
fn macro_cfl_limit(bounds: impl Iterator<Item = f64>) -> f64 {
    macro_limit(bounds, 0.5)
}

fn macro_limit(bounds: impl Iterator<Item = f64>, fraction: f64) -> f64 {
    let (low, high) = bounds.fold((f64::INFINITY, 0_f64), |(low, high), limit| {
        (low.min(limit), high.max(limit))
    });
    CFL_RESERVE_FACTOR * (low + fraction * (high - low)).min(f64::from(1u32 << MAX_BIN) * low)
}

#[derive(Clone, Debug)]
struct Hierarchy {
    width: f64,
    clock: DyadicClock3,
    tick: u32,
    schedule: Schedule,
    cells: Vec<CellState3>,
    /// Mass, momentum, total energy and advected entropy, in that order.
    pending: Vec<[f64; 6]>,
    entropy: Vec<f64>,
    shocked: Vec<bool>,
    injected: f64,
    source_entropy: f64,
    /// Parallel to face_sample, in the same canonical subscriber order.
    face_cursor: Vec<u32>,
    face_sample: Vec<FaceSample>,
    potential_rate: Vec<Vec3>,
    cleaning_rate: Vec<f64>,
    origin: AuxiliaryOrigin3,
    bulk: Vec3,
}

/// One local event. A synchronized event publishes a new scientific state.
#[derive(Clone, Debug, PartialEq)]
pub struct LocalEvent3 {
    pub time: f64,
    pub synchronized: bool,
    pub tick: u32,
    pub ticks: u32,
    pub cells_per_bin: [usize; MAX_BIN as usize + 1],
    pub committed_cells: usize,
    pub committed_faces: usize,
    pub committed_mixed_faces: usize,
    pub sampled_faces: usize,
    pub riemann_solves: usize,
    pub projections: usize,
    pub rejected_trials: usize,
    pub min_density: f64,
    pub min_pressure: f64,
    pub budget: Conservative,
    pub entropy_budget: f64,
    pub injected: f64,
    pub projection_residual: f64,
}

/// Local integration and its synchronized parent. Ownership prevents a caller
/// from modifying the mesh, refinement or parallel layout during subcycling.
pub struct LocalSteps3 {
    synchronized: PeriodicMhd3,
    hierarchy: Option<Hierarchy>,
    quadrature: LocalQuadrature3,
    end: f64,
    cap: f64,
    cell_caps: Vec<f64>,
}

impl LocalSteps3 {
    /// Uses the fixed-metric chart of the supplied periodic solver. A rigid
    /// laboratory trajectory must first be represented in its mesh-rest chart.
    pub fn new(sim: PeriodicMhd3, end: f64, cap: f64) -> Result<Self> {
        if sim.epoch.translation.is_some() || sim.velocity.values().any(|&v| v != [0.; 3]) {
            return Err(
                "MHD local steps require a stationary mesh metric in its rest chart".into(),
            );
        }
        if !(end.is_finite() && end >= sim.time && cap.is_finite() && cap > 0.) {
            return Err("invalid MHD local step endpoint or cap".into());
        }
        let cell_caps = vec![f64::INFINITY; sim.state.len()];
        Ok(Self {
            synchronized: sim,
            hierarchy: None,
            quadrature: LocalQuadrature3::Midpoint,
            end,
            cap,
            cell_caps,
        })
    }

    /// Change the fixed-metric integration rule only at synchronization.
    /// Entropy and shock flags require a separate quadrature prescription.
    pub fn with_quadrature(mut self, rule: LocalQuadrature3) -> Result<Self> {
        if self.hierarchy.is_some()
            || (rule != LocalQuadrature3::Midpoint && self.synchronized.dual.is_some())
        {
            return Err("unsupported local quadrature for pending or dual-energy state".into());
        }
        self.quadrature = rule;
        Ok(self)
    }

    pub fn quadrature(&self) -> LocalQuadrature3 {
        self.quadrature
    }

    /// A fixed, owner-ordered ceiling can force different time resolutions in
    /// a controlled comparison. It is measured in the solver's time units.
    pub fn with_cell_step_caps(mut self, caps: Vec<f64>) -> Result<Self> {
        if self.hierarchy.is_some()
            || caps.len() != self.cell_caps.len()
            || caps.iter().any(|&cap| cap.is_nan() || cap <= 0.)
        {
            return Err(
                "MHD local step ceilings need one positive value per synchronized owner".into(),
            );
        }
        self.cell_caps = caps;
        Ok(self)
    }

    pub fn endpoint(&self) -> f64 {
        self.end
    }

    pub fn step_cap(&self) -> f64 {
        self.cap
    }

    pub fn cell_step_caps(&self) -> &[f64] {
        &self.cell_caps
    }

    pub fn synchronized(&self) -> &PeriodicMhd3 {
        &self.synchronized
    }

    pub fn is_finished(&self) -> bool {
        self.hierarchy.is_none() && self.synchronized.time.to_bits() == self.end.to_bits()
    }

    pub fn pending_cells(&self) -> usize {
        self.hierarchy.as_ref().map_or(0, |h| {
            h.pending
                .iter()
                .filter(|row| row.iter().any(|&x| x != 0.))
                .count()
        })
    }

    /// Advance through the next aligned event, or through an ordinary Heun
    /// step when all cells fit the same bin. Failed trials restart at the
    /// unchanged synchronized parent, with a smaller macro duration.
    pub fn advance(&mut self, path_image_budget: usize) -> Result<LocalEvent3> {
        if self.is_finished() {
            return Err("MHD local stepping has reached its endpoint".into());
        }
        let sim = &mut self.synchronized;
        let mut width = self.hierarchy.as_ref().map_or_else(
            || {
                let limits = sim.staged.cell_timestep_limits.iter().copied();
                let proposal = if self.quadrature == LocalQuadrature3::SharedStagesWide {
                    macro_limit(limits, 2. / 3.)
                } else {
                    macro_cfl_limit(limits)
                };
                proposal.min(self.cap).min(self.end - sim.time)
            },
            |h| h.width,
        );
        let mut last_error = None;
        for rejected in 0..=MAX_RETRIES {
            let schedule = self.hierarchy.is_none().then(|| {
                Schedule::new(sim, &self.cell_caps, width)
                    .map(|s| s.with_quadrature(self.quadrature))
            });
            let result = match schedule {
                Some(None) => Err("MHD local subcycle needs a finer bin".into()),
                Some(Some(schedule)) if !schedule.mixed() => {
                    let dt = width / f64::from(1u32 << schedule.finest);
                    synchronized_step(sim, dt, path_image_budget, schedule.counts, None, None)
                        .map(|(event, _)| event)
                }
                Some(Some(schedule)) => {
                    Hierarchy::new(sim, width, schedule).and_then(|(h, startup)| {
                        let mut first = self.hierarchy.insert(h).advance(sim)?;
                        first.projection_residual = first.projection_residual.max(startup);
                        Ok(first)
                    })
                }
                None => self
                    .hierarchy
                    .as_mut()
                    .expect("existing hierarchy")
                    .advance(sim),
            };
            match result {
                Ok(mut event) => {
                    if event.synchronized {
                        self.hierarchy = None;
                    }
                    event.rejected_trials = usize::from(rejected);
                    return Ok(event);
                }
                Err(error) => {
                    self.hierarchy = None;
                    width *= 0.5;
                    last_error = Some(error);
                }
            }
        }
        Err(format!(
            "MHD local interval retries exhausted: {}",
            last_error.unwrap()
        )
        .into())
    }
}

fn normalized_budget(sim: &PeriodicMhd3, totals: Conservative, injected: f64) -> Conservative {
    budget_errors(sim.initial_totals, sim.budget_scales, totals, injected)
}

fn budget_errors(
    initial: Conservative,
    scales: Conservative,
    totals: Conservative,
    injected: f64,
) -> Conservative {
    std::array::from_fn(|k| {
        let injection = if k == 4 { injected } else { 0. };
        (totals[k] - (initial[k] + injection)) / scales[k]
    })
}

fn synchronized_step(
    sim: &mut PeriodicMhd3,
    dt: f64,
    path_image_budget: usize,
    counts: [usize; MAX_BIN as usize + 1],
    ranks: Option<&dyn parallel::layout::Exchange>,
    transfers: Option<&mut MovingTransfers3>,
) -> Result<(LocalEvent3, f64)> {
    let (report, volumes) = sim.step_observing_on::<false, _>(
        dt,
        Some(path_image_budget),
        ranks,
        |_| {},
        |s| {
            Ok(transfers.is_some().then(|| {
                s.sweep
                    .faces()
                    .iter()
                    .map(|(&key, row)| (key, row.raw + row.correction))
                    .collect::<Vec<_>>()
            }))
        },
    )?;
    if let (Some(book), Some(volumes)) = (transfers, volumes) {
        for (key, volume) in volumes {
            let row = report
                .corrector
                .exchanges
                .get(&key)
                .ok_or("missing Heun exchange")?;
            book.entry(key)
                .or_default()
                .post(std::array::from_fn(|k| row[k]), volume)?;
        }
    }
    let injected = sim.dual.as_ref().map_or(0., |d| d.injected);
    let faces = sim.geometry().faces().len();
    Ok((
        LocalEvent3 {
            time: sim.time,
            synchronized: true,
            tick: 1,
            ticks: 1,
            cells_per_bin: counts,
            committed_cells: sim.state.len(),
            committed_faces: faces,
            committed_mixed_faces: 0,
            sampled_faces: 2 * faces,
            riemann_solves: report.riemann_solves,
            projections: 2,
            rejected_trials: 0,
            min_density: report
                .predictor
                .min_density
                .min(report.corrector.min_density),
            min_pressure: report
                .predictor
                .min_pressure
                .min(report.corrector.min_pressure),
            budget: normalized_budget(sim, totals(&sim.state), injected),
            entropy_budget: 0.,
            injected,
            projection_residual: report
                .predictor
                .solve
                .true_residual
                .max(report.corrector.solve.true_residual),
        },
        report
            .predictor
            .max_gcl_residual
            .max(report.corrector.max_gcl_residual),
    ))
}

impl Hierarchy {
    fn new(sim: &PeriodicMhd3, width: f64, schedule: Schedule) -> Result<(Self, f64)> {
        let clock = DyadicClock3::new(sim.time, width, 1.)?;
        let size = sim.state.len();
        let samples = sim
            .epoch
            .support
            .support_ordinals()
            .map_or(schedule.faces.len(), <[usize]>::len);
        if sim.staged.face_rows.len() != samples {
            return Err("wrong number of initial moving flux samples".into());
        }
        let (projected, solve) = sim.epoch.screen.correction(&sim.staged.defect, 1.)?;
        Ok((
            Self {
                width,
                clock,
                tick: 0,
                face_cursor: vec![0; samples],
                face_sample: (0..samples)
                    .map(|j| FaceSample::at(&sim.staged, j, 0))
                    .collect(),
                schedule,
                cells: sim.state.clone(),
                pending: vec![[0.; 6]; size],
                entropy: sim
                    .dual
                    .as_ref()
                    .map(|d| d.entropy.clone())
                    .unwrap_or_default(),
                shocked: vec![false; size],
                injected: sim.dual.as_ref().map_or(0., |d| d.injected),
                source_entropy: 0.,
                potential_rate: sim
                    .staged
                    .raw
                    .iter()
                    .zip(projected)
                    .map(|(&a, p)| add(a, p))
                    .collect(),
                cleaning_rate: sim.staged.chi.clone(),
                origin: sim.origin,
                bulk: sim.closure.bulk,
            },
            solve.true_residual,
        ))
    }

    fn elapsed(&self, ticks: u32) -> Result<f64> {
        Ok(self.clock.stage(ticks)?.elapsed_arg)
    }

    fn advance(&mut self, sim: &mut PeriodicMhd3) -> Result<LocalEvent3> {
        let (event, closed) = self.advance_on(
            &window::Input::from(&*sim),
            None,
            None,
            None,
            None,
            None,
            &mut Work::default(),
        )?;
        if let Some(end) = closed {
            sim.state = end.state;
            sim.closure = end.closure;
            parallel::discard(std::mem::replace(&mut sim.staged, end.staged));
            sim.time = end.time;
            sim.origin = end.origin;
            sim.gauge_offset = end.gauge;
            if let Some(dual) = &mut sim.dual {
                dual.entropy = std::mem::take(&mut self.entropy);
                dual.injected = self.injected;
            }
        }
        Ok(event)
    }

    #[allow(clippy::too_many_arguments)]
    fn advance_on(
        &mut self,
        sim: &window::Input<'_>,
        mut moving: Option<&mut MovingMetric>,
        ranks: Option<&dyn parallel::layout::Exchange>,
        mut transfers: Option<&mut MovingTransfers3>,
        mapping: Option<&mut CellMap>,
        transport: Option<(&dyn stage::routing::Transport, Delivery)>,
        work: &mut Work<'_>,
    ) -> Result<(LocalEvent3, Option<window::Close>)> {
        let local = mapping.as_deref();
        let ticks = self.clock.ticks();
        let tick = self.tick + (ticks >> (self.schedule.finest + 1));
        let synchronized = tick == ticks;
        let incident = local.and_then(|m| m.incident.as_ref());
        let sync_rows = synchronized
            && matches!(
                transport,
                Some((
                    _,
                    Delivery::Synchronized
                        | Delivery::CompactLloyd
                        | Delivery::OwnerProofs
                        | Delivery::LocalLloyd
                ))
            )
            && sim.params.methods.magnetic == MagneticReconstruction3::Topological;
        let local_potential = matches!(
            transport,
            Some((
                _,
                Delivery::Potential
                    | Delivery::Synchronized
                    | Delivery::CompactLloyd
                    | Delivery::OwnerProofs
                    | Delivery::LocalLloyd
            ))
        );
        let local_linear = local_potential || matches!(transport, Some((_, Delivery::Linear)));
        let local_fits = local_linear || matches!(transport, Some((_, Delivery::Fitted)));
        let transport =
            transport.map(|(l, mode)| (l, if local_fits { Delivery::Clipped } else { mode }));
        let planned = transport.is_some_and(|(_, s)| s != Delivery::Faces) && !synchronized;
        let mut route = match (incident, transport, local) {
            (Some(set), Some((layout, _)), Some(m)) if transfers.is_none() => {
                Some(stage::routing::Route {
                    transport: layout,
                    cells: &m.owner,
                    incident: set,
                    lloyd_close: sync_rows && work.lloyd_close,
                    writer_cells: None,
                    tick,
                    stencil: None,
                    screen: None,
                })
            }
            (None, None, _) => None,
            _ => return Err("inconsistent moving face routing".into()),
        };
        let resident = incident.map_or(self.schedule.faces.len(), |set| set.ordinals.len());
        let global_face = |s: usize| incident.map_or(s, |set| set.ordinals[s]);
        if self.face_cursor.len() != resident || self.face_sample.len() != resident {
            return Err("unmatched cursor and face sample coverage".into());
        }
        if let Some(p) = &mut work.profile {
            p.face_clocks = Some([self.schedule.faces.len(), self.face_cursor.len()]);
            p.clock_pairs = Some(self.schedule.faces.storage());
        }
        let time = self.clock.stage(tick)?.time_arg;
        let dt = self.clock.interval(self.tick, tick)?.step_arg;
        let owned_metric = planned
            && matches!(
                transport,
                Some((_, Delivery::Metric | Delivery::Assembly | Delivery::Clipped))
            );
        // Distributed cuts can retire rows or replace the derivative scope
        // even at fixed sites. Keep their complete collective protocol.
        let mut rebuild = moving.as_deref_mut();
        if let Some(path) = rebuild
            .as_deref_mut()
            .filter(|_| ranks.is_none() && local.is_none())
        {
            let start = work.start();
            let elapsed = self.elapsed(tick)?;
            if work.compute(|| path.drift_if_stationary(sim, elapsed, dt))? {
                let current = path.live()?;
                work.finish(start, |p, t| {
                    p.geometry = t;
                    p.cells = current.support.geometry().cells().len();
                    p.field_rows = p.cells;
                    p.workers = parallel::team_size();
                });
                rebuild = None;
            }
        }
        if let Some(path) = rebuild {
            let start = work.start();
            let elapsed = self.elapsed(tick)?;
            let origin = sim.origin()?;
            // Decide the producer cut before clipping. At a synchronized
            // endpoint it is usable only if the restricted geometry survives
            // the volume/FFT check below. A dense retry always ignores it.
            let closing_cut = if work.owner_close_matrix
                && sync_rows
                && work.owner_gas_close
                && work.compact_columns
                && work.lloyd_close
                && sim.dual.is_none()
            {
                let t = route
                    .as_ref()
                    .ok_or("missing closing matrix route")?
                    .transport;
                Some(FacePartition {
                    rank: t.local_rank(),
                    size: t.rank_count(),
                    curve: t.rank_curve(),
                })
            } else {
                None
            };
            let targets = if owned_metric {
                let assembly = match transport {
                    Some((layout, Delivery::Assembly | Delivery::Clipped)) => Some(FacePartition {
                        rank: layout.local_rank(),
                        size: layout.rank_count(),
                        curve: layout.rank_curve(),
                    }),
                    _ => None,
                };
                Some(MetricOwners {
                    ids: &local.ok_or("no moving owners")?.global,
                    parent: if local_fits { Some(&origin.keys) } else { None },
                    owner_columns: work.owner_columns,
                    local_linear,
                    assembly,
                    synchronized: false,
                })
            } else if sync_rows {
                Some(MetricOwners {
                    ids: &local.ok_or("no synchronized owners")?.global,
                    parent: None,
                    owner_columns: false,
                    local_linear: false,
                    assembly: None,
                    synchronized: true,
                })
            } else {
                None
            };
            // The common path is lifted from the original cloud at every
            // tick. The MPI transport must remain on the caller's thread.
            let clipped = matches!(transport, Some((_, Delivery::Clipped)));
            let geometry_start = work.start();
            let domain = origin.path.domain();
            let endpoints = || work.compute(|| origin.path.endpoints(sim.velocity, elapsed));
            let mut drift_sites = None;
            let mut drift_assembly = None;
            let mut flux_jobs = None;
            let (support, clipping) = if clipped {
                let layout = ranks.ok_or("missing clipping layout")?;
                let owners = &local.ok_or("missing clipping owners")?.owner;
                let topological =
                    sim.params.methods.magnetic == MagneticReconstruction3::Topological;
                let keep_close =
                    work.incident_close && sync_rows && work.owner_lloyd && !origin.cartesian;
                let incident_cut = work.incident_supports
                    && (owned_metric || keep_close)
                    && local_fits
                    && topological
                    && sim.params.methods.induction != InductionTransport3::LowDissipationPoint;
                // Keep the product shortcut. An irregular Lloyd path can
                // clip from the same directory as the prediction without
                // staging the full vector of endpoints on every rank.
                let distributed = work.owner_lloyd && !origin.cartesian && topological;
                // Only routed columns and motion avoid the remote tensors.
                // Keep the original metric path when a full motion table is needed.
                let producer = targets
                    .and_then(|m| m.assembly)
                    .or_else(|| closing_cut.filter(|_| work.closing_samples.local_tensors()));
                let flux = producer.filter(|_| {
                    incident_cut
                        && distributed
                        && work.owner_columns
                        && route.as_ref().is_some_and(|r| {
                            r.transport.peer_vectors() || r.transport.rank_count().get() == 1
                        })
                });
                let sites = (!distributed).then(endpoints).transpose();
                layout.agree_bytes(&[
                    u8::from(sites.is_ok()),
                    u8::from(distributed),
                    u8::from(incident_cut),
                    u8::from(flux.is_some()),
                ])?;
                let sites = sites?;
                let mut build = |cut: bool| -> Result<(SupportedGeometry3, ClipCensus3)> {
                    let Some(sites) = sites.as_ref() else {
                        let result = work
                            .sweeps
                            .ok_or("missing drift transport")?
                            .drift_supports(
                                &origin.path,
                                sim.velocity,
                                elapsed,
                                owners,
                                if cut && work.replay_planes {
                                    match flux {
                                        Some(part) if work.closing_samples.owner_incidences() => {
                                            if work.closing_samples == ClosingSamples::OwnerSlopes {
                                                metric::DriftCut::Streamed(
                                                    part,
                                                    sim.params.methods.face,
                                                    sync_rows && closing_cut.is_some(),
                                                )
                                            } else {
                                                metric::DriftCut::Owned(part)
                                            }
                                        }
                                        Some(part)
                                            if work.closing_samples
                                                == ClosingSamples::RankMetrics =>
                                        {
                                            metric::DriftCut::Grouped(part)
                                        }
                                        _ => metric::DriftCut::Replay(flux),
                                    }
                                } else if cut {
                                    flux.map_or(metric::DriftCut::Vertices, metric::DriftCut::Flux)
                                } else {
                                    metric::DriftCut::Full
                                },
                                work.team,
                            )?;
                        drift_sites = Some(result.sites);
                        drift_assembly = result.assembly;
                        // Also clear the first attempt's jobs on a dense retry.
                        flux_jobs = result.jobs;
                        return Ok((result.support, result.clipping));
                    };
                    if cut {
                        work.sweeps
                            .ok_or("missing support transport")?
                            .supports(domain, sites, owners, work.team)
                    } else {
                        HalfSpaceOracle3::build_supported_owned_periodic(
                            domain, sites, owners, layout, work.team,
                        )
                        .map_err(Into::into)
                    }
                };
                let mut candidate = build(incident_cut)?;
                if incident_cut {
                    // A uniform-volume FFT candidate still needs a complete
                    // derivative catalogue. All ranks take the same fallback.
                    let eligible = ScreenedCurl::can_restrict(
                        sim.params.methods.correction,
                        candidate.0.geometry().cells().iter().map(|c| c.volume),
                    );
                    if eligible {
                        let routed = match &flux_jobs {
                            Some(jobs)
                                if sync_rows
                                    && closing_cut.is_some()
                                    && work.closing_samples == ClosingSamples::OwnerSlopes =>
                            {
                                work.compute(|| jobs.route(&mut candidate.0))
                            }
                            _ => Ok(()),
                        };
                        // Keep the eligibility vote before operator assembly.
                        // A bad assignment must reject on all ranks.
                        layout.agree_bytes(&[1 + 2 * u8::from(routed.is_err())])?;
                        routed?;
                        candidate
                    } else {
                        layout.agree_bytes(&[0])?;
                        drop(candidate);
                        build(false)?
                    }
                } else {
                    candidate
                }
            } else {
                let sites = endpoints()?;
                (
                    work.compute(|| Epoch::support_at(domain, &sites))?,
                    ClipCensus3::default(),
                )
            };
            work.finish(geometry_start, |p, t| {
                p.tessellation = t;
                p.clipping = clipping;
                p.drift_sites = drift_sites;
                p.drift_assembly = drift_assembly;
                if clipping.owners > 0 {
                    p.local_clips = local.map_or(0, |m| m.global.len());
                }
            });
            let support = Arc::new(support);
            let mut targets = targets;
            let closing_cut = closing_cut.filter(|_| support.support_ordinals().is_some());
            if let Some(partition) = closing_cut {
                let cut = targets.as_mut().ok_or("missing closing matrix owners")?;
                cut.assembly = Some(partition);
                cut.local_linear = true;
            }
            let local_close = closing_cut.is_some();
            let local_curl = local_close && work.closing_samples.local_curl();
            let ready = if work.owner_columns && work.owner_lloyd && (!sync_rows || local_curl) {
                let route = route.as_ref().ok_or("missing motion route")?;
                let routed = support.support_ordinals().is_some()
                    && (route.transport.peer_vectors() || route.transport.rank_count().get() == 1);
                route.transport.agree_bytes(&[u8::from(routed)])?;
                if routed {
                    if local_curl {
                        let cut = targets.as_mut().ok_or("missing closing curl owners")?;
                        cut.parent = Some(&origin.keys);
                        cut.owner_columns = true;
                    }
                    Some(RoutedGeometry::prepare(
                        work,
                        &support,
                        sim.velocity,
                        sim.params.methods.correction,
                        targets.ok_or("missing motion owners")?,
                        route,
                        metric::Assembly::Drift(time, flux_jobs),
                    )?)
                } else {
                    None
                }
            } else {
                None
            };
            let exchanged = ready.is_some();
            let (workers, mut prepared) = work.compute(|| {
                (
                    parallel::team_size(),
                    path.prepare(sim, support, targets, incident, ready),
                )
            });
            let agree = |ok: bool| -> Result<()> {
                ranks
                    .ok_or("missing derivative layout")?
                    .agree_bytes(&[u8::from(ok)])?;
                Ok(())
            };
            let distributed = if let Some(layout) = work.sweeps {
                // No MPI calls on the team. A single owner's derivative
                // failure must stop every rank before the first graph halo.
                agree(prepared.is_ok())?;
                let end = prepared.as_mut().map_err(|e| e.to_string())?;
                if local_close {
                    let r = route.as_ref().ok_or("missing closing matrix route")?;
                    end.screen.check_closing_cut(r.transport, r.cells)?;
                }
                if work.owner_columns && !exchanged && !sync_rows {
                    let routed = end.support.support_ordinals().is_some();
                    let route = route.as_ref().ok_or("missing column transport")?;
                    route.transport.agree_bytes(&[u8::from(routed)])?;
                    if routed {
                        let columns = end.screen.exchange_columns(
                            end.magnetic.samples(),
                            route,
                            time,
                            end.magnetic.rates.cells_and_faces().trajectory_digest(),
                            work.compact_columns,
                        )?;
                        if let Some(p) = &mut work.profile {
                            p.column_exchange = columns.stats;
                        }
                    }
                }
                let started = work.start();
                let result = layout.heun(
                    path,
                    end,
                    dt,
                    &local.ok_or("missing sweep owners")?.owner,
                    incident.ok_or("missing sweep faces")?,
                );
                agree(result.is_ok())?;
                let ledger = result?;
                work.finish(started, |p, t| {
                    p.sweep_faces = ledger.volumes.len();
                    p.sweep_producers = ledger.producers;
                    p.sweep_global = end.support.geometry().face_count();
                    p.sweep_time = t;
                });
                Some(ledger)
            } else {
                None
            };
            let result = work
                .compute(|| path.drift(Arc::new(prepared?), dt, incident, distributed.as_ref()));
            if owned_metric || clipped {
                // All owners must reach the same predictor or roll back.
                agree(result.is_ok())?;
            }
            result?;
            let current = path.live()?;
            let inventory = work.incident_supports;
            work.finish(start, |p, t| {
                p.geometry = t;
                if inventory {
                    p.incident_supports = current.support.support_ordinals().is_some();
                    (p.support_faces, p.support_vertices, p.support_planes) =
                        current.support.support_counts();
                    p.polygon_rates = current.magnetic.rates.stored_polygon_rates();
                }
                p.workers = workers;
                p.cells = current.support.geometry().cells().len();
                p.derivative_rows = current.magnetic.restricted_rows().unwrap_or(p.cells);
                p.synchronized_rows = current.magnetic.synchronized_rows().is_some();
                p.field_rows = targets
                    .filter(|m| !m.synchronized || exchanged)
                    .map_or(p.cells, |m| m.ids.len());
                let field = current.magnetic.samples();
                p.quadratic_fits = field.fit_count();
                p.moment_faces = field.moment_count();
                p.sample_work = current.magnetic.sample_work();
                p.linear_fits = current.fits.len();
                p.local_linear = current.fits.restricted();
                p.local_fits = field.targets().is_some();
                (p.local_matrix, p.matrix_rows, p.matrix_columns) = current.screen.storage();
                p.gas_fits = current
                    .face_fits
                    .as_ref()
                    .map_or(0, CellAverageFaceFits::len);
            });
        }
        let epoch = sim.stage(moving.as_deref())?;
        // Drift and the Heun ledger checked face keys, incidence and
        // coverage before exposing this stage. Read only the active faces.
        let pair = |j| self.schedule.faces.at(epoch.support.geometry(), j);
        let cell_stride = |i: usize| ticks >> self.schedule.bins[i];
        let due = |i| tick % cell_stride(i) == 0;
        let sample_due = |stride| tick % stride == self.schedule.sample_offset(stride, ticks);
        let shared = self.schedule.shared_stages;
        // The schedule and the face quadratures use global ordinals. Only
        // the incident local endpoints have an address in the cell ledger.
        let slot = |i| local.map_or(Some(i), |m| m.slot.get(i));
        let global = |s| local.map_or(s, |m| m.global[s]);
        let planes = moving.as_ref().is_some_and(|p| p.synchronous_planes);
        let [committed_faces, committed_mixed_faces, sampled_faces] =
            self.schedule.face_counts(tick, ticks, planes);
        let mut sample_faces = Vec::new();
        let mut shadow_shocks = self.shocked.clone();
        // The global order restricted to this rank is the original posting
        // order for every owned cell. The two sides use the same common flux.
        for s in 0..resident {
            let j = global_face(s);
            let owners = pair(j);
            let stride = self.schedule.face_stride(owners, ticks, planes);
            if tick % stride == 0 {
                let width = self.elapsed(stride)?;
                self.face_sample[s].post(
                    owners.map(slot),
                    (tick, stride, width),
                    &mut self.face_cursor[s],
                    &mut self.pending,
                )?;
                if let Some(path) = moving.as_deref_mut() {
                    let (correction, volume) =
                        path.scatter(s, owners.map(slot), width, &mut self.pending, true);
                    if let Some(book) = transfers.as_deref_mut() {
                        let key = epoch.support.geometry().face_key_at(j);
                        let flux = std::array::from_fn(|k| {
                            width * self.face_sample[s].flux[k] + correction[k]
                        });
                        book.entry(key).or_default().post(flux, volume)?;
                    }
                }
                if let Some(right) = self.face_sample[s].post_shock_right {
                    self.shocked[owners[usize::from(right)]] = true;
                    shadow_shocks[owners[usize::from(right)]] = true;
                }
            } else if let Some(right) = self.face_sample[s].post_shock_right {
                shadow_shocks[owners[usize::from(right)]] = true;
            }
            if sample_due(stride) {
                sample_faces.push(s);
            }
        }
        let mut shadow_pending = self.pending.clone();
        for (s, &cursor) in self.face_cursor.iter().enumerate() {
            let elapsed = tick - cursor;
            if elapsed != 0 {
                let owners = pair(global_face(s));
                self.face_sample[s].scatter(
                    owners.map(slot),
                    self.elapsed(elapsed)?,
                    &mut shadow_pending,
                );
                if let Some(path) = moving.as_deref_mut() {
                    path.scatter(
                        s,
                        owners.map(slot),
                        self.elapsed(elapsed)?,
                        &mut shadow_pending,
                        false,
                    );
                }
            }
        }
        let prediction_start = work.start();
        let cells = parallel::map(self.cells.len(), |s| -> Result<_> {
            let i = global(s);
            let stride = cell_stride(i);
            let elapsed = self.elapsed(if due(i) { stride } else { tick % stride })?;
            Ok(CellState3 {
                conserved: std::array::from_fn(|k| {
                    self.cells[s].conserved[k] + shadow_pending[s][k]
                }),
                potential: axpy(self.cells[s].potential, elapsed, self.potential_rate[s]),
                phi: self.cells[s].phi + elapsed * self.cleaning_rate[s],
            })
        });
        let cells: Vec<_> = cells.into_iter().collect::<Result<_>>()?;
        let mut prediction = None;
        let owner_gas = if let Some(r) = route.filter(|r| r.lloyd_close && work.owner_gas_close) {
            let ready = work.writer_rates
                && work.partitioned_gas
                && work.stencil_open
                && work.owner_parent
                && sim.dual.is_none()
                && epoch.support.support_ordinals().is_some()
                && epoch.magnetic.synchronized_rows().is_some();
            r.transport.agree_bytes(&[u8::from(ready)])?;
            ready
        } else {
            false
        };
        let mut common_field = None;
        let (mut shadow, conserved) = if owner_gas {
            let map = local.ok_or("no closing gas cut")?;
            let layout = route.as_ref().ok_or("no closing gas transport")?.transport;
            let p = map.predict_close(
                layout,
                self,
                tick,
                &cells,
                &epoch,
                &sim.params.model,
                dt,
                time,
                work,
            )?;
            common_field = p.close_field;
            prediction = Some((p.stencil, p.closure, p.minima));
            (p.shadow, p.posted)
        } else if planned {
            let map = local.ok_or("no gas owners")?;
            if sim.dual.is_some() {
                return Err("mixed gas stencils require total energy".into());
            }
            let layout = route.as_ref().ok_or("no gas transport")?.transport;
            let p = map.predict_stencil(
                layout,
                self,
                tick,
                &cells,
                &epoch,
                &sim.params.model,
                dt,
                owned_metric,
                local_potential,
                work.partitioned_mean.then_some(time),
                work.partitioned_gas,
                work.team,
            )?;
            if let Some(profile) = &mut work.profile {
                profile.potential_plan = p.potential_plan;
                profile.mean_rows = p.mean_rows;
            }
            prediction = Some((p.stencil, p.closure, p.minima));
            (p.shadow, p.posted)
        } else if let Some(map) = local {
            if let Some((
                layout,
                Delivery::Stencil
                | Delivery::Projection
                | Delivery::Metric
                | Delivery::Assembly
                | Delivery::Clipped,
            )) = transport
            {
                map.publish(layout, self, tick, &cells)?
            } else {
                map.predict(
                    ranks.ok_or("local ledger requires a layout")?,
                    self,
                    tick,
                    &cells,
                )?
            }
        } else {
            (cells, self.conserved())
        };
        let preclosure_budget = budget_errors(
            sim.params.initial_totals,
            sim.params.scales,
            conserved,
            self.injected,
        );
        enforce_budget(&preclosure_budget)?;
        let stencil = prediction.as_ref().map(|(s, _, _)| s);
        if let (Some(p), Some(map), Some(set), Some(s)) =
            (&mut work.profile, local, incident, stencil)
        {
            let [gas, traces, gas_bytes, trace_bytes] = s.index_storage();
            p.inverse_indices = Some([
                map.global.len(),
                gas,
                traces,
                map.slot.bytes(),
                set.index_bytes(),
                gas_bytes,
                trace_bytes,
            ]);
        }
        if let Some(r) = &mut route {
            r.stencil = stencil;
            if r.lloyd_close && work.writer_rates {
                let ready = work.owner_parent
                    && epoch.support.support_ordinals().is_some()
                    && epoch.magnetic.synchronized_rows().is_some();
                r.transport.agree_bytes(&[u8::from(ready)])?;
                if ready {
                    r.writer_cells = Some(&local.ok_or("no Lloyd cell owners")?.global);
                }
            }
        }
        let field = if planned || owner_gas {
            None
        } else {
            Some(work.compute(|| {
                epoch.magnetic_field(
                    sim.params.model.mean_field,
                    shadow.iter().map(|c| c.potential),
                )
            })?)
        };
        let g = epoch.support.geometry();
        let gamma = sim.params.model.eos.gamma();
        let mut shadow_entropy = Vec::with_capacity(self.entropy.len());
        let mut committed_cells = 0;
        let mut local_commits = 0;
        // In the stencil path every owner has its own row. Remote gas
        // samples never count as local commits. Each rank knows all bins.
        for i in 0..self.schedule.bins.len() {
            if stencil.is_some() && slot(i).is_none() {
                committed_cells += usize::from(due(i));
                continue;
            }
            let c = &mut shadow[stage::stencil::slot(stencil, i)];
            if let Some(dual) = sim.dual {
                let volume = g.cells()[i].volume;
                let advected = self.entropy[i] + shadow_pending[i][5];
                let choice = select(
                    dual.params,
                    gamma,
                    c.conserved.map(|x| x / volume),
                    field.as_ref().ok_or("missing entropy field")?[i],
                    advected / volume,
                    [0.; 3],
                    shadow_shocks[i],
                );
                let entropy = choice.entropy * volume;
                if !entropy.is_finite() || entropy <= 0. {
                    return Err("MHD local closure has nonpositive entropy".into());
                }
                shadow_entropy.push(entropy);
                let before = c.conserved[4];
                if choice.branch == Branch::Entropy {
                    c.conserved[4] = choice.energy * volume;
                }
                if due(i) {
                    self.injected += c.conserved[4] - before;
                    self.source_entropy += entropy - advected;
                    self.entropy[i] = entropy;
                }
            }
            if due(i) {
                committed_cells += 1;
                if let Some(s) = slot(i) {
                    local_commits += 1;
                    self.cells[s] = *c;
                    self.pending[s] = [0.; 6];
                    self.shocked[s] = false;
                }
            }
        }
        // The bulk velocity is independent of the thermal switch and of the
        // auxiliary origin. Integrate it before depositing on the new origin.
        let bulk = if let Some((_, closure, _)) = &prediction {
            closure.bulk
        } else {
            let (weighted, volume) = shadow.iter().zip(g.cells()).try_fold(
                ([0.; 3], 0.),
                |(sum, volume), (c, geo)| -> Result<_> {
                    let u = c.conserved.map(|x| x / geo.volume);
                    if !u.iter().all(|x| x.is_finite()) || u[0] <= 0. {
                        return Err("MHD local predictor has nonpositive density".into());
                    }
                    let v = [u[1] / u[0], u[2] / u[0], u[3] / u[0]];
                    Ok((axpy(sum, geo.volume, v), volume + geo.volume))
                },
            )?;
            weighted.map(|x| x / volume)
        };
        let origin = self
            .origin
            .shifted(g.domain(), add(self.bulk, bulk).map(|x| 0.5 * x), dt)?;
        let dense;
        let (closed, minima) = if let Some((_, closed, minima)) = &prediction {
            dense = None;
            (closed, *minima)
        } else {
            let full = epoch.close_with_field(
                &sim.params.model,
                &shadow,
                origin.position,
                field.ok_or("missing closure field")?,
            )?;
            let minima = full.gas.iter().fold([f64::INFINITY; 2], |m, q| {
                [m[0].min(q.density), m[1].min(q.pressure)]
            });
            dense = Some(full);
            (dense.as_ref().unwrap(), minima)
        };
        if closed.auxiliary.intervals() != sim.params.intervals {
            return Err("auxiliary root changed on local MHD step".into());
        }
        work.finish(prediction_start, |p, t| p.prediction = t);
        let rates_start = work.start();
        let projection_due = self
            .schedule
            .counts
            .iter()
            .enumerate()
            .any(|(bin, &count)| count > 0 && sample_due(ticks >> bin));
        let sparse_hydro = moving.is_some()
            && ranks.is_none()
            && !synchronized
            && sim.dual.is_none()
            && sim.params.methods.face != FaceReconstruction3::CartesianDriftHlld
            && sim.params.model.mean_field == [0.; 3]
            && shadow.iter().all(|c| c.potential == [0.; 3] && c.phi == 0.)
            && closed.b.iter().all(|&b| b == [0.; 3]);
        let system = match (transport, local) {
            (
                Some((
                    layout,
                    Delivery::Projection
                    | Delivery::Metric
                    | Delivery::Assembly
                    | Delivery::Clipped,
                )),
                Some(m),
            ) if projection_due && planned && !epoch.screen.uses_fourier() => {
                let root = (tick / (ticks >> (self.schedule.finest + 1)) - 1) as usize
                    % layout.rank_count().get();
                let start = work.start();
                let system = projection::Partitioned::new(
                    &epoch.screen,
                    Some(epoch.magnetic.samples()),
                    layout,
                    &m.owner,
                    &m.global,
                    root,
                )?;
                work.finish(start, |p, t| p.projection_setup = t);
                Some(system)
            }
            _ => None,
        };
        if let Some(r) = &mut route {
            r.screen = system.as_ref();
        }
        if synchronized && work.lloyd_close && (!sync_rows || sampled_faces != 0 || projection_due)
        {
            return Err("invalid Lloyd synchronization schedule".into());
        }
        let rates = if projection_due || synchronized {
            let stage = epoch.stage_geometry(DepartureSide3::Future);
            let entropy = sim
                .dual
                .as_ref()
                .map(|d| (shadow_entropy.as_slice(), d.params));
            let start = work.start();
            let mut after_flux = start;
            let rates = if synchronized {
                stage.rates_scheduled::<true>(
                    &shadow,
                    closed,
                    &sim.params.model,
                    sim.velocity,
                    sim.params.methods.induction,
                    entropy,
                    ranks,
                    None,
                    route,
                    after_flux.as_mut(),
                    |_, _| {},
                )
            } else {
                stage.rates_scheduled::<false>(
                    &shadow,
                    closed,
                    &sim.params.model,
                    sim.velocity,
                    sim.params.methods.induction,
                    entropy,
                    ranks,
                    sparse_hydro.then_some(sample_faces.as_slice()),
                    route,
                    after_flux.as_mut(),
                    |_, _| {},
                )
            };
            if let (Some(p), Some(begin), Some(split)) = (&mut work.profile, start, after_flux) {
                p.flux = split - begin;
                p.induction = split.elapsed();
            }
            if let Some(r) = route.filter(|r| r.writer_cells.is_some()) {
                // A failed curl on the writer must also stop its peers.
                r.transport.agree_bytes(&[u8::from(rates.is_ok())])?;
            }
            Some(rates?)
        } else {
            None
        };
        work.finish(rates_start, |p, t| {
            p.rates = t;
            p.limited_slopes = rates.as_ref().and_then(|r| r.limited_slopes);
        });
        if let Some(p) = &mut work.profile {
            if p.local_fits && p.incident_supports {
                p.operator_incidences = Some(epoch.magnetic.samples().mesh().incidence_storage());
                p.operator_faces = Some(epoch.magnetic.samples().mesh().face_storage());
            }
        }
        let mut projection_residual = 0.;
        if let Some(rates) = &rates {
            let mut cfl = true;
            if let Some(closing) = &rates.closing {
                let r = route.ok_or("missing Lloyd rate route")?;
                let ids = r.writer_cells.ok_or("missing Lloyd rate owners")?;
                cfl = ids.len() == rates.cell_timestep_limits.len();
                for (&i, &bound) in ids.iter().zip(&rates.cell_timestep_limits) {
                    cfl &= self.elapsed(cell_stride(i)).is_ok_and(|dt| dt <= bound);
                }
                r.transport.agree_bytes(&[u8::from(cfl)])?;
                if let Some(p) = &mut work.profile {
                    p.close_rates = Some(closing.inventory);
                }
            } else {
                for (k, &bound) in rates.cell_timestep_limits.iter().enumerate() {
                    let i = system.as_ref().map_or(k, |p| p.global(k));
                    cfl &= self.elapsed(cell_stride(i))? <= bound;
                }
            }
            if let Some(system) = &system {
                system.check(cfl)?;
            }
            if !cfl {
                return Err("MHD local common-time CFL exceeded".into());
            }
            for &s in &sample_faces {
                let j = global_face(s);
                let [l, r] = pair(j);
                if let Some(path) = moving.as_deref_mut() {
                    path.sample(rates, closed, j, s, stencil)?;
                }
                let mut sample = FaceSample::at(rates, if synchronized { j } else { s }, tick);
                if shared && cell_stride(l) == ticks && cell_stride(r) == ticks {
                    // This face retains the initial rate until the second
                    // fine midpoint. Mixed faces always use the faster rule.
                    let start = self.face_sample[s];
                    if start.midpoint_tick != 0 || tick != 3 * (ticks / 4) {
                        return Err("invalid slow face quadrature".into());
                    }
                    sample.flux =
                        std::array::from_fn(|k| slow_average(start.flux[k], sample.flux[k]));
                    sample.midpoint_tick = ticks / 2;
                }
                self.face_sample[s] = sample;
            }
            if projection_due && sparse_hydro {
                if rates.defect.iter().chain(&rates.raw).any(|&v| v != [0.; 3])
                    || rates.chi.iter().any(|&x| x != 0.)
                {
                    return Err("zero-field midpoint generated induction".into());
                }
                for i in 0..shadow.len() {
                    if sample_due(cell_stride(i)) {
                        self.potential_rate[i] = add(rates.raw[i], [0.; 3]);
                        self.cleaning_rate[i] = rates.chi[i];
                    }
                }
            } else if projection_due {
                let correction_start = work.start();
                let (corrected, solve) = match &system {
                    Some(p) => p.correction(&rates.defect, 1.)?,
                    None => work.compute(|| epoch.screen.correction(&rates.defect, 1.))?,
                };
                work.finish(correction_start, |p, t| p.correction = t);
                projection_residual = solve.true_residual;
                for (k, p) in corrected.into_iter().enumerate() {
                    let i = system.as_ref().map_or(k, |op| op.global(k));
                    let Some(s) = slot(i) else { continue };
                    if sample_due(cell_stride(i)) {
                        let rate = add(rates.raw[k], p);
                        if shared && cell_stride(i) == ticks {
                            let start = self.potential_rate[s];
                            self.potential_rate[s] =
                                std::array::from_fn(|k| slow_average(start[k], rate[k]));
                            self.cleaning_rate[s] =
                                slow_average(self.cleaning_rate[s], rates.chi[k]);
                        } else {
                            self.potential_rate[s] = rate;
                            self.cleaning_rate[s] = rates.chi[k];
                        }
                    }
                }
            }
        }
        drop(system);
        if let Some(p) = &mut work.profile {
            if p.local_fits && p.incident_supports {
                p.operator_cells = Some(epoch.magnetic.samples().mesh().cell_storage());
            }
        }
        // Total-energy moving steps have no thermal switch. For a due
        // owner every incident face has closed, so its predictor must be
        // the posted sum (checked in predict). Passive owners retain it.
        let accepted = if local.is_some() {
            conserved
        } else {
            self.conserved()
        };
        let budget = budget_errors(
            sim.params.initial_totals,
            sim.params.scales,
            accepted,
            self.injected,
        );
        enforce_budget(&budget)?;
        let entropy_budget = sim.dual.as_ref().map_or(0., |d| {
            let start: f64 = d.entropy.iter().sum();
            let current: f64 = self
                .entropy
                .iter()
                .zip(&self.pending)
                .map(|(s, p)| s + p[5])
                .sum();
            (current - (start + self.source_entropy)) / start
        });
        enforce_budget(&[entropy_budget])?;
        let event = LocalEvent3 {
            time,
            synchronized,
            tick,
            ticks,
            cells_per_bin: self.schedule.counts,
            committed_cells,
            committed_faces,
            committed_mixed_faces,
            // Count the initial slow-face samples alongside the first
            // fast samples. All are used in the committed quadrature.
            sampled_faces: if shared && self.tick == 0 {
                self.schedule.faces.len()
            } else {
                sampled_faces
            },
            riemann_solves: rates.as_ref().map_or(0, |r| r.riemann_solves),
            projections: usize::from(projection_due && !sparse_hydro) + usize::from(self.tick == 0),
            rejected_trials: 0,
            min_density: minima[0],
            min_pressure: minima[1],
            budget,
            entropy_budget,
            injected: self.injected,
            projection_residual,
        };
        let end = if synchronized {
            let open = self.pending.iter().flatten().any(|&x| x != 0.)
                || self.face_cursor.iter().any(|&cursor| cursor != ticks);
            if let Some(layout) = ranks {
                if local.is_some() {
                    layout.agree_bytes(&[u8::from(open)])?;
                }
            }
            if open {
                return Err("MHD local synchronization left a pending exchange".into());
            }
            let gauge = sim
                .params
                .model
                .advanced_gauge(sim.params.gauge, self.width)?;
            let (state, closure) = if owner_gas {
                // Only the private Lloyd close consumes this owner-sized
                // state. For a distributed field only the writer needs
                // all rows until the checkpoint witness is complete.
                let (s, mut closure, _) = prediction.ok_or("missing closing gas prediction")?;
                closure.b = common_field.ok_or("missing synchronized magnetic rows")?;
                let ids = &local.ok_or("missing closing cut")?.global;
                closure.gas = ids.iter().map(|&i| closure.gas[s.slot(i)]).collect();
                (std::mem::take(&mut self.cells), closure)
            } else {
                let state = if local.is_some() {
                    shadow
                } else {
                    std::mem::take(&mut self.cells)
                };
                (state, dense.ok_or("cannot synchronize partial closure")?)
            };
            Some(window::Close {
                state,
                closure,
                epoch,
                staged: rates.expect("synchronized rates"),
                time,
                origin,
                gauge,
            })
        } else {
            None
        };
        self.tick = tick;
        self.origin = origin;
        self.bulk = bulk;
        if let Some(map) = mapping {
            map.committed = local_commits;
        }
        Ok((event, end))
    }

    fn conserved(&self) -> Conservative {
        std::array::from_fn(|k| {
            self.cells
                .iter()
                .zip(&self.pending)
                .map(|(c, p)| c.conserved[k] + p[k])
                .sum()
        })
    }
}

fn enforce_budget(values: &[f64]) -> Result<()> {
    if values
        .iter()
        .any(|v| !v.is_finite() || v.abs() > BUDGET_LIMIT)
    {
        return Err("MHD local periodic budget exceeded".into());
    }
    Ok(())
}
