//! Geometry work before the new velocity-dependent timestep bins exist.
//! Only the invoking thread enters MPI. The parent can reside on its closing cut.
mod reduced;
mod search;
mod sparse;
use super::*;
use mhd_io::digest;
use parallel::{
    layout::Exchange,
    partition::{Partition, Site},
};
pub(super) use sparse::{Attempt, Local, Reuse};

pub(super) struct Plan<'a> {
    layout: &'a dyn Exchange,
    owners: Vec<usize>,
    rank: usize,
    compact: bool,
    owner_proofs: bool,
    local_lloyd: bool,
    previous: Option<Previous<'a>>,
}

struct Previous<'a> {
    transport: &'a dyn stage::routing::Transport,
    cells: &'a [usize],
    ids: Vec<usize>,
    faces: stage::routing::Incident,
}

impl<'a> Previous<'a> {
    fn new(
        parent: &SupportedGeometry3,
        cells: &'a [usize],
        transport: &'a dyn stage::routing::Transport,
    ) -> Result<Self> {
        let rank = transport.local_rank();
        let geometry = parent.geometry();
        if cells.len() != geometry.cells().len()
            || cells.iter().any(|&r| r >= transport.rank_count().get())
        {
            return Err("invalid previous Lloyd ownership".into());
        }
        let ends = geometry.faces().iter().map(|f| {
            Ok([
                f.left as usize,
                f.right.ok_or("incomplete Lloyd face")? as usize,
            ])
        });
        let faces = stage::routing::Incident::from_faces(ends, cells, rank)?;
        if parent.support_ordinals() != Some(&faces.ordinals[..]) {
            return Err("Lloyd opening lost an incident face".into());
        }
        let ids = cells
            .iter()
            .enumerate()
            .filter_map(|(i, &r)| (r == rank).then_some(i))
            .collect();
        Ok(Self {
            transport,
            cells,
            ids,
            faces,
        })
    }
}

impl<'a> Plan<'a> {
    pub(super) fn new(
        parent: &SupportedGeometry3,
        motion: MeshMotion3,
        ranks: Option<&'a dyn Exchange>,
        placement: Option<&owned::Placement>,
        previous: Option<&'a [usize]>,
        transport: Option<&'a dyn stage::routing::Transport>,
    ) -> Result<Option<Self>> {
        let Some(state) = placement.filter(|p| {
            matches!(
                p.delivery,
                Delivery::Window
                    | Delivery::Fitted
                    | Delivery::Linear
                    | Delivery::Potential
                    | Delivery::Synchronized
                    | Delivery::CompactLloyd
                    | Delivery::OwnerProofs
                    | Delivery::LocalLloyd
            )
        }) else {
            return Ok(None);
        };
        // Plane-constrained motion already has a separable proof. A
        // prescribed product can still deform into an irregular grid.
        if matches!(motion, MeshMotion3::Planes(_)) {
            return Ok(None);
        }
        let layout = ranks.ok_or("missing opening layout")?;
        let g = parent.geometry();
        let domain = g.domain();
        let sites = g
            .cells()
            .iter()
            .map(|c| Site {
                id: c.generator.id.entity(),
                position: c.generator.position,
                weight: 1,
            })
            .collect::<Vec<_>>();
        let cut = Partition::with_curve(
            &sites,
            domain.anchor,
            domain.width,
            layout.rank_count(),
            layout.rank_curve(),
        )?;
        let owners = sites
            .iter()
            .map(|s| cut.owner(s.id))
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let previous = if let Some(cells) = previous {
            let input = Previous::new(parent, cells, transport.ok_or("no previous Lloyd route")?);
            layout.agree_bytes(&[u8::from(input.is_ok())])?;
            Some(input?)
        } else {
            None
        };
        Ok(Some(Self {
            layout,
            previous,
            owners,
            rank: state.rank,
            compact: matches!(
                state.delivery,
                Delivery::CompactLloyd | Delivery::OwnerProofs | Delivery::LocalLloyd
            ),
            owner_proofs: matches!(state.delivery, Delivery::OwnerProofs | Delivery::LocalLloyd),
            local_lloyd: state.delivery == Delivery::LocalLloyd,
        }))
    }

    fn generation(
        &self,
        g: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        dt: f64,
        budget: usize,
    ) -> [u8; 32] {
        let mut e = Encoder::new();
        e.floats(&g.domain().anchor);
        e.floats(&g.domain().width);
        e.float(dt);
        e.usize(budget);
        mhd_io::digest_rows(
            &[b"fixed-support-v1", &e.finish()],
            g.cells().iter().zip(&self.owners),
            |e, (c, &rank)| {
                let site = c.generator;
                e.usize(rank);
                e.u64(site.id.entity().namespace());
                e.u64(site.id.entity().counter());
                e.floats(&site.position);
                for n in site.winding.0 {
                    e.u64(n as u64);
                }
                e.floats(&velocity[&site.id]);
            },
        )
    }

    fn check(
        &self,
        sim: &PeriodicMhd3,
        dt: f64,
        budget: usize,
        work: &mut Work<'_>,
    ) -> Result<bool> {
        if sim.epoch.translation.is_some() {
            return Err("unsupported translated path".into());
        }
        self.check_path(sim.geometry(), &sim.velocity, dt, budget, work)
    }
    fn check_path(
        &self,
        g: &ValidatedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        dt: f64,
        budget: usize,
        work: &mut Work<'_>,
    ) -> Result<bool> {
        let cells = g.cells();
        if self.owners.len() != cells.len() {
            return Err("path owner count changed".into());
        }
        let mut epoch = self.generation(g, velocity, dt, budget);
        if work.tight_path {
            epoch = digest(&[b"fixed-support-tight-v1", &epoch]);
        }
        if work.path_halo {
            epoch = digest(&[b"fixed-support-trajectory-patch-v1", &epoch]);
        }
        self.layout.agree_bytes(&epoch)?;
        let Some(index) = self.search(g, velocity, dt, budget, epoch, work)? else {
            return Ok(false);
        };
        const TILE: usize = 4096;
        for (tile, owners) in self.owners.chunks(TILE).enumerate() {
            let start = tile * TILE;
            use std::sync::atomic::{AtomicUsize, Ordering};
            let census = [AtomicUsize::new(0), AtomicUsize::new(0)];
            let tight = work.tight_path;
            let profile = work.profile.is_some();
            let check = |i: usize| {
                let owner = cells[i].generator.id;
                let (fixed, counts) = index.check(owner, budget, tight)?;
                if profile && tight {
                    for (total, count) in census.iter().zip(counts) {
                        total.fetch_add(count, Ordering::Relaxed);
                    }
                }
                Ok(fixed)
            };
            let (event, bytes) = if self.owner_proofs {
                reduced::exchange(self.layout, &epoch, start, owners, check)?
            } else {
                let rows = unanimous(
                    self.layout,
                    self.layout.exchange(owners, &|j| {
                        let i = start + j;
                        Ok(packet(&epoch, i, check(i)))
                    }),
                )?;
                if rows.len() != owners.len() {
                    return Err("incomplete opening proof".into());
                }
                let mut first = None;
                for (j, row) in rows.iter().enumerate() {
                    let i = start + j;
                    if !verify(&epoch, i, row)? {
                        first = Some(i);
                        break;
                    }
                }
                (first, rows.iter().map(Vec::len).sum())
            };
            if let Some(i) = event {
                return Err(NeedsEvent {
                    owner: cells[i].generator.id,
                    width: dt,
                }
                .into());
            }
            if let Some(p) = &mut work.profile {
                p.local_proofs += owners.iter().filter(|&&r| r == self.rank).count();
                p.path_checks += owners.len();
                p.path_bytes += bytes;
                for (sum, total) in p.path_sites.iter_mut().zip(census) {
                    *sum += total.into_inner();
                }
            }
        }
        Ok(true)
    }
}

// A receiver-local error must stop all ranks before the next exchange.
fn unanimous(
    layout: &dyn Exchange,
    rows: std::result::Result<Vec<Vec<u8>>, String>,
) -> Result<Vec<Vec<u8>>> {
    let mut witness = Encoder::new();
    if let Ok(rows) = &rows {
        witness.usize(rows.len());
        for row in rows {
            witness.bytes(row);
        }
    }
    layout.agree_bytes(&digest(&[&witness.finish()]))?;
    Ok(rows?)
}

// Encode geometric errors as data. A later cell's failure must not mask
// an earlier cell's negative certificate or trigger an event by itself.
fn packet(
    epoch: &[u8; 32],
    i: usize,
    result: std::result::Result<bool, GeometryError3>,
) -> Vec<u8> {
    let mut row = match result {
        Ok(fixed) => vec![u8::from(fixed)],
        Err(e) => {
            let mut body = vec![2];
            body.extend_from_slice(e.to_string().as_bytes());
            body
        }
    };
    let hash = digest(&[epoch, &(i as u64).to_le_bytes(), &row]);
    row.extend_from_slice(&hash);
    row
}

enum Verdict {
    Fixed,
    Event,
    Error(String),
}

impl Verdict {
    fn fixed(self) -> Result<bool> {
        match self {
            Self::Fixed => Ok(true),
            Self::Event => Ok(false),
            Self::Error(error) => Err(error.into()),
        }
    }
}

fn verify(epoch: &[u8; 32], i: usize, row: &[u8]) -> Result<bool> {
    decode(epoch, i, row)?.fixed()
}

fn decode(epoch: &[u8; 32], i: usize, row: &[u8]) -> Result<Verdict> {
    if row.len() < 33 {
        return Err("truncated path verdict".into());
    }
    let (body, hash) = row.split_at(row.len() - 32);
    if digest(&[epoch, &(i as u64).to_le_bytes(), body]) != hash {
        return Err("incorrect path verdict identity or checksum".into());
    }
    match body {
        [0] => Ok(Verdict::Event),
        [1] => Ok(Verdict::Fixed),
        [2, error @ ..] if !error.is_empty() => {
            Ok(Verdict::Error(std::str::from_utf8(error)?.to_owned()))
        }
        _ => Err("invalid path verdict".into()),
    }
}

/// Bind the optional static reuse to the parent itself. A future drift,
/// different partition or reconstructed checkpoint cannot supply an
/// unrelated geometry or sample table here.
fn full_opening(parent: &PeriodicMhd3, velocity: &BTreeMap<CellId, Vec3>) -> Result<Epoch> {
    let source = &parent.epoch;
    let methods = parent.methods;
    let fixed = methods.magnetic == MagneticReconstruction3::Topological
        && methods.face == FaceReconstruction3::LimitedLinear
        && source.translation.is_none()
        && source.incoming.is_none()
        && source.support.support_ordinals().is_none()
        && source.magnetic.restricted_rows().is_none()
        && !source.fits.restricted();
    if let Some(screen) = fixed
        .then(|| source.screen.share_complete(methods.correction))
        .flatten()
    {
        return Ok(Epoch {
            support: Arc::clone(&source.support),
            translation: None,
            magnetic: source.magnetic.refresh_full(&source.support, velocity)?,
            incoming: None,
            screen,
            fits: Arc::clone(&source.fits),
            face_fits: None,
            lines: None,
            gas_limiter_faces: None,
            limit_potential_on_resolved_faces: false,
        });
    }
    Epoch::from_shared_support(
        Arc::clone(&source.support),
        velocity,
        methods,
        None,
        None,
        None,
    )
}

fn restage(parent: &PeriodicMhd3, velocity: BTreeMap<CellId, Vec3>) -> Result<PeriodicMhd3> {
    // motion_trial_with already required unsplit periodic total energy.
    // Evaluate the current state even when the spatial coefficients survive.
    let epoch = Arc::new(full_opening(parent, &velocity)?);
    let field = epoch.magnetic_field(
        parent.model.mean_field,
        parent.state.iter().map(|q| q.potential),
    )?;
    PeriodicMhd3::finish_assembly(
        epoch,
        velocity,
        parent.model,
        parent.methods,
        Some(Continuation {
            time: parent.time,
            origin: parent.origin,
            gauge_offset: parent.gauge_offset,
            initial_totals: parent.initial_totals,
            injected_energy: 0.,
        }),
        parent.state.clone(),
        field,
    )
}

// No geometry or flux gather is required for a change of window. The
// previous cell owners differentiate their incident polygons at the new
// velocities. Only common cell rates are published for scheduling.
fn refresh_incident(
    parent: &Seed,
    state: &[CellState3],
    velocity: BTreeMap<CellId, Vec3>,
    previous: &Previous<'_>,
    layout: &dyn Exchange,
    team: Option<&parallel::RankTeam>,
) -> Result<PeriodicMhd3> {
    let ids = &previous.ids;
    let prepared = super::super::work::on_team(team, || -> Result<_> {
        let epoch = Arc::new(Epoch::from_shared_support(
            Arc::clone(&parent.support),
            &velocity,
            parent.params.methods,
            None,
            Some(MetricOwners {
                ids,
                parent: None,
                assembly: None,
                local_linear: false,
                owner_columns: false,
                synchronized: true,
            }),
            None,
        )?);
        let field = epoch.magnetic_field(
            parent.params.model.mean_field,
            state.iter().map(|q| q.potential),
        )?;
        let closure =
            epoch.close_with_field(&parent.params.model, state, parent.origin.position, field)?;
        Ok((epoch, closure))
    });
    layout.agree_bytes(&[u8::from(prepared.is_ok())])?;
    let (epoch, closure) = prepared?;
    let route = stage::routing::Route {
        transport: previous.transport,
        cells: previous.cells,
        incident: &previous.faces,
        tick: 0,
        lloyd_close: true,
        writer_cells: None,
        stencil: None,
        screen: None,
    };
    let staged = epoch
        .stage_geometry(DepartureSide3::Future)
        .rates_scheduled::<true>(
            state,
            &closure,
            &parent.params.model,
            &velocity,
            parent.params.methods.induction,
            None,
            Some(layout),
            None,
            Some(route),
            None,
            |_, _| {},
        );
    layout.agree_bytes(&[u8::from(staged.is_ok())])?;
    let staged = staged?;
    let valid =
        staged.face_rows.len() == previous.faces.ordinals.len() && staged.face_flux.is_empty();
    layout.agree_bytes(&[u8::from(valid)])?;
    if !valid {
        return Err("unexpected Lloyd opening flux map".into());
    }
    // Position, conserved state, budget and clock were accepted at the close.
    // motion_trial_using already checked the total-energy, unsplit chart.
    Ok(PeriodicMhd3 {
        model: parent.params.model,
        methods: parent.params.methods,
        epoch,
        velocity,
        state: state.to_vec(),
        closure,
        staged,
        initial_totals: parent.params.initial_totals,
        budget_scales: parent.params.scales,
        time: parent.time,
        origin: parent.origin,
        gauge_offset: parent.params.gauge,
        dual: None,
        stationary_sweeps: None,
    })
}

fn count_prediction(p: &mut MovingProfile3, cost: LloydCensus3) {
    p.local_predictions += cost.local_cells;
    p.prediction_clips += cost.global_cells;
    p.prediction_bytes += cost.moment_bytes;
    p.lloyd_cells += cost.local_cells;
    p.lloyd_faces += cost.incident_faces;
    p.lloyd_global_faces += cost.global_faces;
    p.lloyd_imports += cost.imported;
    p.lloyd_received += cost.received;
}

fn predict_owned(
    plan: &Plan<'_>,
    g: &ValidatedGeometry3,
    gas: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    work: &mut Work<'_>,
) -> std::result::Result<BTreeMap<CellId, Vec3>, LloydError3> {
    run_prediction(
        &plan.owners,
        g,
        metric::LloydFlow::Replicated(gas),
        dt,
        config,
        work,
    )
}

fn run_prediction(
    owners: &[usize],
    g: &ValidatedGeometry3,
    gas: metric::LloydFlow<'_>,
    dt: f64,
    config: LloydConfig3,
    work: &mut Work<'_>,
) -> std::result::Result<BTreeMap<CellId, Vec3>, LloydError3> {
    let result = work
        .sweeps
        .ok_or_else(|| LloydError3::Layout("missing Lloyd transport".into()))?
        .lloyd(g, gas, dt, config, owners, work.team)?;
    if let Some(p) = work.profile.as_mut() {
        p.owner_rebuilds += result.rebuilds.len();
        p.peak_prediction_sites = p.peak_prediction_sites.max(result.peak_sites);
        p.prediction_retries += result.retries;
        for cost in result.rebuilds {
            count_prediction(p, cost);
        }
    }
    Ok(result.velocities)
}

/// Position, geometry and physical constants that survive a change of path.
pub(super) struct Seed {
    params: window::Parameters,
    pub support: Arc<SupportedGeometry3>,
    pub time: f64,
    origin: AuxiliaryOrigin3,
}

impl From<&PeriodicMhd3> for Seed {
    fn from(s: &PeriodicMhd3) -> Self {
        Self {
            params: s.into(),
            support: Arc::clone(&s.epoch.support),
            time: s.time,
            origin: s.origin,
        }
    }
}

/// The transient replicated state is reused for every CFL retry and
/// released before the first tick. It never replaces the rollback rows.
pub(super) enum Source<'a> {
    Dense(&'a PeriodicMhd3),
    Rows(&'a Seed, std::borrow::Cow<'a, [Vec3]>, f64, Vec<CellState3>),
    Local(Local<'a>),
}

impl Source<'_> {
    pub(super) fn support(&self) -> &SupportedGeometry3 {
        match self {
            Self::Dense(sim) => &sim.epoch.support,
            Self::Rows(seed, ..) => &seed.support,
            Self::Local(input) => &input.seed.support,
        }
    }
    pub(super) fn time(&self) -> f64 {
        match self {
            Self::Dense(sim) => sim.time,
            Self::Rows(seed, ..) => seed.time,
            Self::Local(input) => input.seed.time,
        }
    }
    pub(super) fn cfl(&self) -> f64 {
        match self {
            Self::Dense(sim) => macro_cfl_limit(sim.staged.cell_timestep_limits.iter().copied()),
            Self::Rows(_, _, limit, _) => *limit,
            Self::Local(input) => input.limit,
        }
    }

    // On a transition from sparse face tensors to a common clock, the
    // opening has already predicted a velocity and certified the CFL bin.
    // Rebuild once from the accepted sites without applying a global curl
    // to geometry that intentionally lacks unrelated face covariances.
    pub(super) fn rebuild_common(&self, velocity: BTreeMap<CellId, Vec3>) -> Result<PeriodicMhd3> {
        let Self::Rows(seed, field, _, state) = self else {
            return Err("common transition needs the restored owner rows".into());
        };
        let g = seed.support.geometry();
        let sites = g.cells().iter().map(|c| c.generator).collect::<Vec<_>>();
        let saved = Continuation {
            time: seed.time,
            origin: seed.origin,
            gauge_offset: seed.params.gauge,
            initial_totals: seed.params.initial_totals,
            injected_energy: 0.,
        };
        PeriodicMhd3::assemble_catalog(
            g.domain(),
            &sites,
            (velocity, None),
            seed.params.model,
            seed.params.methods,
            Some(saved),
            |epoch| {
                let cells = epoch.support.geometry().cells();
                if cells.len() != state.len()
                    || cells
                        .iter()
                        .map(|c| c.generator.id)
                        .ne(sites.iter().map(|s| s.id))
                {
                    return Err("common transition changed the cell catalogue".into());
                }
                let b = epoch.magnetic_field(
                    seed.params.model.mean_field,
                    state.iter().map(|s| s.potential),
                )?;
                if b.iter()
                    .map(|v| v.map(f64::to_bits))
                    .ne(field.iter().map(|v| v.map(f64::to_bits)))
                {
                    return Err("common transition changed the magnetic field".into());
                }
                Ok((state.clone(), b))
            },
        )
    }

    pub(super) fn trial(
        &self,
        motion: MeshMotion3,
        dt: f64,
        plan: Option<&Plan<'_>>,
        work: &mut Work<'_>,
    ) -> Result<PeriodicMhd3> {
        let (seed, field, state) = match self {
            Self::Dense(sim) => return trial(sim, motion, dt, plan, work),
            Self::Rows(seed, field, _, state) => (*seed, field.as_ref(), state),
            Self::Local(_) => return Err("distributed opening requires its original cut".into()),
        };
        let start = work.start();
        let plan = plan.ok_or("owner parent requires distributed opening")?;
        let previous = plan.previous.as_ref().ok_or("missing closing cut")?;
        let g = seed.support.geometry();
        let inputs = (|| -> Result<_> {
            motion.check_interval(seed.time, dt)?;
            let MeshMotion3::Fluid(config) = motion else {
                return Err("owner parent requires fluid motion".into());
            };
            if !work.owner_lloyd
                || !plan.local_lloyd
                || seed.support.is_cartesian_product()
                || state.len() != g.cells().len()
                || field.len() != state.len()
            {
                return Err("incompatible distributed Lloyd input".into());
            }
            let eos = seed.params.model.eos;
            let mut gas = BTreeMap::new();
            for ((c, s), &b) in g.cells().iter().zip(state).zip(field) {
                let q = eos.recover(s.conserved.map(|x| x / c.volume), b)?;
                gas.insert(c.generator.id, fluid_motion::gas_motion(eos, &q));
            }
            Ok((gas, config))
        })();
        plan.layout.agree_bytes(&[u8::from(inputs.is_ok())])?;
        let (gas, config) = inputs?;
        let velocity = predict_owned(plan, g, &gas, dt, config, work)?;
        drop(gas);
        work.finish(start, |p, t| p.motion += t);
        let stage = work.start();
        let result = refresh_incident(seed, state, velocity, previous, plan.layout, work.team);
        work.finish(stage, |p, t| p.restaging += t);
        result
    }
}

fn trial(
    parent: &PeriodicMhd3,
    motion: MeshMotion3,
    dt: f64,
    plan: Option<&Plan<'_>>,
    work: &mut Work<'_>,
) -> Result<PeriodicMhd3> {
    let start = work.start();
    let mut refresh = Duration::ZERO;
    let team = work.team;
    let next = if let Some(plan) = plan {
        let local = plan.owners.iter().filter(|&&r| r == plan.rank).count();
        let owner_lloyd =
            work.owner_lloyd && plan.local_lloyd && !parent.epoch.support.is_cartesian_product();
        parent.motion_trial_using(
            motion,
            dt,
            |g, gas, config| {
                if owner_lloyd {
                    return predict_owned(plan, g, gas, dt, config, work);
                }
                let profile = &mut work.profile;
                predict_lloyd_velocities3(g, gas, dt, config, |domain, sites| {
                    if plan.local_lloyd {
                        let (centroids, cost) = HalfSpaceOracle3::predict_local_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.rank,
                            plan.layout,
                            team,
                        )
                        .map_err(LloydError3::Layout)?;
                        if let Some(p) = profile.as_mut() {
                            count_prediction(p, cost);
                        }
                        return Ok(centroids);
                    }
                    let (geometry, cost) = if plan.compact {
                        HalfSpaceOracle3::predict_owned_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.layout,
                            team,
                        )
                    } else {
                        HalfSpaceOracle3::build_supported_owned_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.layout,
                            team,
                        )
                        .map(|(support, cost)| (support.geometry().clone(), cost))
                    }
                    .map_err(LloydError3::Layout)?;
                    if let Some(p) = profile.as_mut() {
                        if cost.owners > 0 {
                            p.local_predictions += local;
                            p.prediction_clips += cost.owners;
                            p.prediction_bytes += cost.bytes;
                            p.lloyd_cells += geometry.cells().len();
                            p.lloyd_faces += geometry.faces().len();
                            p.lloyd_global_faces += geometry.faces().len();
                        }
                    }
                    Ok(LloydCentroids3::from(&geometry))
                })
            },
            |velocity| {
                let stamp = start.map(|_| Instant::now());
                let state = match &plan.previous {
                    Some(cut) => refresh_incident(
                        &Seed::from(parent),
                        &parent.state,
                        velocity,
                        cut,
                        plan.layout,
                        team,
                    ),
                    None => super::super::work::on_team(team, || restage(parent, velocity)),
                };
                if let Some(stamp) = stamp {
                    refresh = stamp.elapsed();
                }
                state
            },
        )
    } else if start.is_some() {
        work.compute(|| {
            parent.motion_trial_with(
                motion,
                dt,
                |domain, sites| Ok(Epoch::support_at(domain, sites)?.geometry().into()),
                |velocity| {
                    let stamp = Instant::now();
                    let state = parent.restage_motion(velocity);
                    refresh = stamp.elapsed();
                    state
                },
            )
        })
    } else {
        work.compute(|| parent.motion_trial(motion, dt))
    };
    work.finish(start, |p, t| {
        p.motion += t - refresh;
        p.restaging += refresh;
    });
    next
}

pub(super) fn certify(
    sim: &PeriodicMhd3,
    dt: f64,
    budget: usize,
    plan: Option<&Plan<'_>>,
    work: &mut Work<'_>,
) -> Result<bool> {
    let start = work.start();
    let indexed = match plan {
        Some(plan) => plan.check(sim, dt, budget, work),
        None => work.compute(|| sim.check_smooth_interval(dt, Some(budget))),
    };
    work.finish(start, |p, t| p.path_proof += t);
    indexed
}

#[cfg(test)]
mod tests {
    use super::super::super::moving_tests::cloud;
    use super::*;
    use parallel::layout::LocalLayout;

    #[test]
    fn path_packets_bind_generation_ordinal_and_outcome() {
        let epoch = [4; 32];
        let mut bytes = packet(&epoch, 0, Ok(true));
        assert_eq!(bytes.len(), 33);
        assert!(verify(&epoch, 0, &bytes).unwrap());
        assert!(verify(&epoch, 1, &bytes).is_err());
        assert!(verify(&[5; 32], 0, &bytes).is_err());
        assert!(verify(&epoch, 0, &bytes[..32]).is_err());
        bytes[0] = 0;
        assert!(verify(&epoch, 0, &bytes).is_err());
        assert!(!verify(&epoch, 0, &packet(&epoch, 0, Ok(false))).unwrap());
        let error = packet(&epoch, 0, Err(GeometryError3::ResourceLimit("test")));
        assert!(!verify(&epoch, 0, &error).unwrap_err().is::<NeedsEvent>());
    }

    #[test]
    fn streamed_directory_opening_matches_dense_path_identity() -> Result<()> {
        let sim = cloud(true, true)?;
        let g = sim.geometry();
        let dt = 2_f64.powi(-20);
        let budget = 100_000;
        let layout = LocalLayout(NonZeroUsize::new(4).unwrap());
        let plan = Plan {
            layout: &layout,
            owners: (0..64).map(|i| i % 4).collect(),
            rank: 0,
            compact: false,
            local_lloyd: false,
            previous: None,
            owner_proofs: true,
        };
        let mut w = Encoder::new();
        w.floats(&g.domain().anchor);
        w.floats(&g.domain().width);
        w.float(dt);
        w.usize(budget);
        for (i, c) in g.cells().iter().enumerate() {
            let site = c.generator;
            w.usize(i % 4);
            w.u64(site.id.entity().namespace());
            w.u64(site.id.entity().counter());
            w.floats(&site.position);
            for x in site.winding.0 {
                w.u64(x as u64);
            }
            w.floats(&sim.velocity[&site.id]);
        }
        let old = digest(&[b"fixed-support-v1", &w.finish()]);
        assert_eq!(plan.generation(g, &sim.velocity, dt, budget), old);
        let mut changed = sim.velocity.clone();
        changed.get_mut(&g.cells()[63].generator.id).unwrap()[2] += 0.125;
        assert_ne!(plan.generation(g, &changed, dt, budget), old);
        Ok(())
    }

    #[test]
    fn first_event_and_inadequate_image_budget_match_the_serial_proof() -> Result<()> {
        // Break a degenerate Cartesian support at t=0. Only the path
        // predicates consume this probe velocity, never a fluid stage.
        let mut sim = cloud(false, false)?;
        let first = sim.geometry().cells()[0].generator.id;
        sim.velocity.get_mut(&first).unwrap()[0] += 0.125;
        let dt = 2_f64.powi(-20);
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        for (owner_proofs, tight_path, path_halo) in [
            (false, false, false),
            (true, false, false),
            (false, true, false),
            (true, true, false),
            (true, true, true),
        ] {
            let plan = Plan {
                layout: &layout,
                owners: vec![0; 64],
                rank: 0,
                compact: false,
                local_lloyd: false,
                previous: None,
                owner_proofs,
            };
            for budget in [0, 100_000] {
                let a = sim.check_smooth_interval(dt, Some(budget)).unwrap_err();
                let b = plan
                    .check(
                        &sim,
                        dt,
                        budget,
                        &mut Work {
                            tight_path,
                            path_halo,
                            ..Work::default()
                        },
                    )
                    .unwrap_err();
                assert_eq!(a.to_string(), b.to_string());
                assert_eq!(b.is::<NeedsEvent>(), budget != 0);
                if let Some(event) = b.downcast_ref::<NeedsEvent>() {
                    assert_eq!((event.owner, event.width), (first, dt));
                }
            }
        }
        Ok(())
    }

    fn check_static(parent: &PeriodicMhd3, trial: &PeriodicMhd3) {
        let (a, b) = (&parent.epoch, &trial.epoch);
        assert!(Arc::ptr_eq(&a.support, &b.support));
        assert!(Arc::ptr_eq(
            a.magnetic.shared_samples(),
            b.magnetic.shared_samples()
        ));
        assert!(Arc::ptr_eq(&a.fits, &b.fits));
        assert!(a.screen.shares_coefficients(&b.screen));
        assert!(!Arc::ptr_eq(a, b));
        assert_ne!(
            a.magnetic.rates.cells_and_faces().trajectory_digest(),
            b.magnetic.rates.cells_and_faces().trajectory_digest()
        );
    }

    #[test]
    fn fixed_support_refresh_matches_an_independent_nonuniform_motion() -> Result<()> {
        let parent = cloud(true, true)?;
        let before = parent.checkpoint_bytes(b"fixed")?;
        let mut velocity = parent.velocity.clone();
        let id = parent.geometry().cells()[5].generator.id;
        let mut broken = velocity.clone();
        broken.remove(&id);
        assert!(restage(&parent, broken).is_err());
        velocity.get_mut(&id).unwrap()[0] += 0.125;
        let mut reference = parent.restage_motion(velocity.clone())?;
        let mut trial = restage(&parent, velocity)?;
        check_static(&parent, &trial);
        assert!(!Arc::ptr_eq(
            reference.epoch.magnetic.shared_samples(),
            trial.epoch.magnetic.shared_samples()
        ));
        let potential: Vec<Vec3> = (0..64)
            .map(|i| [1, 3, 7].map(|m| f64::from((i * m + 13) % 17) / 256.))
            .collect();
        let probe = |sim: &PeriodicMhd3| -> Result<_> {
            let epoch = &sim.epoch;
            let rate = epoch
                .magnetic
                .rate(&epoch.support, &sim.velocity, &potential)?;
            let field = epoch.magnetic.field(&epoch.support, &potential)?;
            let bits = |v: Vec<Vec3>| {
                v.into_iter()
                    .map(|u| u.map(f64::to_bits))
                    .collect::<Vec<_>>()
            };
            Ok((bits(field), bits(rate)))
        };
        let observed = probe(&trial)?;
        assert_eq!(observed, probe(&reference)?);
        let old = probe(&parent)?;
        assert_eq!(observed.0, old.0);
        assert_ne!(observed.1, old.1);
        assert_eq!(
            trial.checkpoint_bytes(b"fresh")?,
            reference.checkpoint_bytes(b"fresh")?
        );
        for sim in [&mut trial, &mut reference] {
            // The product-grid guard must reject this irregular path without
            // changing the accepted state. Advance with a vertex-support proof.
            let dt = 2_f64.powi(-22);
            let accepted = sim.checkpoint_bytes(b"before")?;
            assert!(sim.step(dt).is_err());
            assert_eq!(sim.checkpoint_bytes(b"before")?, accepted);
            sim.step_with_certified_predictor(dt, 100_000)?;
        }
        assert_eq!(
            trial.checkpoint_bytes(b"step")?,
            reference.checkpoint_bytes(b"step")?
        );
        assert_eq!(parent.checkpoint_bytes(b"fixed")?, before);
        Ok(())
    }

    #[test]
    fn fixed_support_refresh_rejects_changed_geometry_and_partial_rows() -> Result<()> {
        use crate::operators3::MovingSharedFaceCurl3;
        let a = cloud(false, true)?;
        let b = cloud(true, true)?;
        let support = &a.epoch.support;
        let rates = &a.epoch.magnetic.rates;
        let full = MovingSharedFaceCurl3::assemble(support, rates)?;
        assert!(
            full.redifferentiate(&b.epoch.support, &b.epoch.magnetic.rates)
                .is_err()
        );
        assert!(
            full.redifferentiate(support, &b.epoch.magnetic.rates)
                .is_err()
        );
        let subset = MovingSharedFaceCurl3::assemble_for(support, rates, None, None, Some(&[0]))?;
        assert!(subset.redifferentiate(support, rates).is_err());
        let other = InductionCorrection3::RefineResidual;
        assert!(a.epoch.screen.share_complete(other).is_none());
        let cut =
            ScreenedCurl::assemble(a.epoch.magnetic.samples(), a.methods.correction, Some(&[0]))?;
        assert!(cut.share_complete(a.methods.correction).is_none());
        Ok(())
    }

    #[test]
    fn fixed_support_refresh_preserves_the_cartesian_parent() -> Result<()> {
        let parent = cloud(false, true)?;
        let input = parent.checkpoint_bytes(&[])?;
        let mut velocity = parent.velocity.clone();
        for v in velocity.values_mut() {
            v[2] += 0.125;
        }
        let reference = parent.restage_motion(velocity.clone())?;
        let trial = restage(&parent, velocity)?;
        check_static(&parent, &trial);
        assert_eq!(
            trial.checkpoint_bytes(&[])?,
            reference.checkpoint_bytes(&[])?
        );
        assert_eq!(parent.checkpoint_bytes(&[])?, input);
        Ok(())
    }
}
