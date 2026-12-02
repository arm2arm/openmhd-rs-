//! C02 on a supplied periodic mesh. Every snapshot retains its actual oriented polygons.
use mhd_vector_pot::benchmarks::oblique3::ObliqueWave3;
use mhd_vector_pot::moving3::{
    CoupledMethods3, FaceReconstruction3, InductionTransport3, MagneticReconstruction3,
    PeriodicMhd3, Result,
    event::{CertifiedEventLimits3, CertifiedEventPlan3, EventStep3},
};
use mhd_vector_pot::operators3::{MovingSharedFaceCurl3, independent_divergence};
use moving_mesh::three_d::{
    CartesianDeparture3, DepartureSide3, FaceKey3, HalfSpaceOracle3, PrescribedPolygonRates3,
    SupportedGeometry3, Vec3,
    fit::FitOrder3,
    kinetic::{clock::DyadicClock3, contact::topology::FaceTopologyLimits3},
    motion_io,
    operator_mesh::{CellId, OperatorMesh3},
};
use std::collections::BTreeMap;
use std::io::{self, Write};
use std::time::{Duration, Instant};

const PATH_IMAGE_BUDGET: usize = 100_000;

fn words(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for v in values {
        write!(out, " {:016x}", v.to_bits())?;
    }
    writeln!(out)
}

fn snapshot(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    step: usize,
    boost: Vec3,
) -> Result<()> {
    let g = sim.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, sim.field(), &fits)?;
    write!(
        out,
        "SNAPSHOT {step} {} {}",
        g.cells().len(),
        g.faces().len()
    )?;
    words(out, [sim.time()])?;
    for (i, cell) in g.cells().iter().enumerate() {
        let owner = g.cell_ref(i)?;
        let reference = wave.sample_boosted(g, owner, sim.time(), boost)?;
        let id = cell.generator.id.entity();
        let state = sim.cells()[i];
        let p = sim.primitives()[i];
        let [ix, iy, iz] = cell.generator.winding.0;
        write!(out, "CELL {id} {ix} {iy} {iz}")?;
        words(
            out,
            cell.generator
                .position
                .into_iter()
                .chain(cell.centroid_offset)
                .chain([cell.volume])
                .chain(state.conserved)
                .chain(state.potential)
                .chain([state.phi])
                .chain(sim.field()[i])
                .chain([p.density, p.pressure])
                .chain(reference.state.conserved)
                .chain(reference.mean_field)
                .chain(reference.state.potential)
                .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]]),
        )?;
        for face in g.oriented_faces(owner)? {
            let (peer, image) = face
                .incidence
                .neighbour
                .ok_or("wall face in periodic C02")?;
            let [jx, jy, jz] = image.0;
            let vertices = face.vertices();
            write!(
                out,
                "POLYGON {id} {} {} {} {jx} {jy} {jz} {}",
                face.handle.index(),
                face.incidence.sign,
                peer.entity(),
                vertices.len()
            )?;
            words(out, vertices.flatten())?;
        }
    }
    writeln!(out, "END_SNAPSHOT {step}")?;
    out.flush()?;
    Ok(())
}

enum Selection {
    Initial,
    Evolve(u32, CoupledMethods3),
    Boost(u32, Vec3),
    CalibrateCompact(u32, usize),
    Rates(FaceReconstruction3),
    DonorComparison,
    EventClock(u32),
    GeometryClock(u32),
    GeometryDeparture,
    MetricEvent(u32, u8, bool),
}

fn geometry_departure(
    out: &mut impl Write,
    wave: ObliqueWave3,
    support: &SupportedGeometry3,
    velocity: &BTreeMap<CellId, Vec3>,
) -> Result<()> {
    let g = support.geometry();
    let potential = (0..g.cells().len())
        .map(|i| {
            wave.sample(g, g.cell_ref(i)?, 0.)
                .map(|w| w.state.potential)
        })
        .collect::<Result<Vec<_>>>()?;
    writeln!(
        out,
        "m2c-oblique-cartesian-departure-v1 {wave:?} {}",
        g.cells().len()
    )?;
    for (name, side) in [
        ("future", DepartureSide3::Future),
        ("past", DepartureSide3::Past),
    ] {
        let departure = CartesianDeparture3::build(support, velocity, side)?;
        let polygons =
            PrescribedPolygonRates3::from_cartesian_departure(support, velocity, &departure)?;
        let map =
            MovingSharedFaceCurl3::assemble_cartesian_departure(support, &polygons, &departure)?;
        let b = map.field().apply(&potential)?;
        let bdot = map.apply(support, &polygons, &potential)?;
        writeln!(out, "DEPARTURE {name} {}", departure.faces().len())?;
        for (&key, f) in departure.faces() {
            let FaceKey3::Interior { lo, hi, hi_image } = key else {
                return Err("wall face in a Cartesian departure".into());
            };
            let [x, y, z] = hi_image.0;
            write!(
                out,
                "MOMENT_FACE {} {} {x} {y} {z} {}",
                lo.entity(),
                hi.entity(),
                u8::from(f.positive_at_epoch)
            )?;
            words(out, f.rates.into_iter().flatten())?;
        }
        for (i, c) in g.cells().iter().enumerate() {
            let id = c.generator.id;
            let rate = departure.motion().cell(g.cell_ref(i)?)?;
            let vd = rate.volume_rate;
            let moment: Vec3 = std::array::from_fn(|k| {
                vd * c.centroid_offset[k]
                    + c.volume * (rate.centroid_velocity[k] - velocity[&id][k])
            });
            write!(out, "MOMENT_CELL {}", id.entity())?;
            words(
                out,
                [c.volume, vd]
                    .into_iter()
                    .chain(moment)
                    .chain(b[i])
                    .chain(bdot[i]),
            )?;
        }
        writeln!(out, "END_DEPARTURE {name}")?;
    }
    out.flush()?;
    Ok(())
}

fn induction_rates(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    compare_donor: bool,
) -> Result<()> {
    let geometry = sim.geometry();
    let comparison = compare_donor
        .then(|| sim.induction_donor_diagnostics())
        .transpose()?;
    let baseline;
    let (schema, row_label, rate) = match &comparison {
        Some(row) => (
            "m2c-oblique-induction-donor-v1",
            "DONOR_CELL",
            &row.baseline,
        ),
        None => {
            baseline = sim.induction_rate_diagnostics()?;
            let schema = match sim.face_reconstruction() {
                FaceReconstruction3::LimitedLinear => "m2c-oblique-induction-rates-v1",
                FaceReconstruction3::QuadraticCellAverages => {
                    "m2c-oblique-induction-quadratic-cell-averages-v1"
                }
                FaceReconstruction3::CompactCellAverages => {
                    "m2c-oblique-induction-compact-cell-averages-v1"
                }
            };
            (schema, "RATE_CELL", &baseline)
        }
    };
    writeln!(
        out,
        "{schema} {wave:?} {} {}",
        geometry.cells().len(),
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "SCALES {}", rate.solve.iterations)?;
    words(
        out,
        [sim.time(), rate.solve.rhs_norm, rate.solve.true_residual],
    )?;
    if sim.face_reconstruction() != FaceReconstruction3::LimitedLinear {
        writeln!(
            out,
            "FACE_RECONSTRUCTION {}",
            sim.face_reconstruction_fallbacks()
        )?;
    }
    if let Some(other) = &comparison {
        let solve = other.low_dissipation_solve;
        write!(out, "LOW_DISSIPATION_SOLVE {}", solve.iterations)?;
        words(out, [solve.rhs_norm, solve.true_residual])?;
    }
    for (i, cell) in geometry.cells().iter().enumerate() {
        let exact = wave.sample(geometry, geometry.cell_ref(i)?, sim.time())?;
        write!(out, "{row_label} {}", cell.generator.id.entity())?;
        let baseline = [cell.volume]
            .into_iter()
            .chain(cell.generator.position)
            .chain(sim.field()[i])
            .chain(exact.mean_field)
            .chain(rate.geometry[i])
            .chain(rate.raw[i])
            .chain(rate.correction[i])
            .chain(rate.target[i]);
        let additional = comparison.as_ref().map(|row| {
            [
                row.guide_cleaning[i],
                row.electromotive[i],
                row.distortion[i],
                row.baseline_transport[i],
                row.low_dissipation_transport[i],
                row.low_dissipation_raw[i],
                row.low_dissipation_correction[i],
                row.finite_volume[i],
            ]
        });
        words(
            out,
            baseline.chain(additional.into_iter().flatten().flatten()),
        )?;
    }
    out.flush()?;
    Ok(())
}

const EVENT_LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 64,
};

fn event_clock(
    out: &mut impl Write,
    wave: ObliqueWave3,
    owners: usize,
    cap_count: u32,
    cfl: Option<f64>,
    plan: impl FnOnce(DyadicClock3, CertifiedEventLimits3) -> Result<CertifiedEventPlan3>,
) -> Result<()> {
    let cap = ObliqueWave3::end_time() / f64::from(cap_count);
    let duration = cfl.map_or(cap, |bound| cap.min(bound));
    let clock = DyadicClock3::new(0., duration, 1.)?;
    let schema = if cfl.is_some() {
        "m2c-oblique-indexed-event-clock-v1"
    } else {
        "m2c-oblique-indexed-geometry-clock-v1"
    };
    writeln!(
        out,
        "{schema} {wave:?} {owners} {} {cap_count}",
        moving_mesh::parallel::team_size()
    )?;
    write!(out, "CLOCK {} {}", clock.fraction_bits(), clock.ticks())?;
    words(
        out,
        [Some(0.), cfl, Some(cap), Some(duration)]
            .into_iter()
            .flatten(),
    )?;
    out.flush()?;
    let plan = plan(clock, EVENT_LIMITS)?;
    writeln!(
        out,
        "EVENT_PLAN {} {}",
        plan.witnesses().len(),
        plan.candidate_clouds()
    )?;
    for witness in plan.witnesses() {
        let FaceKey3::Interior { lo, hi, hi_image } = witness.face else {
            return Err("wall face in periodic wave clock".into());
        };
        let [x, y, z] = hi_image.0;
        let [[a, b], [c, d]] = witness.root_bounds;
        write!(
            out,
            "EVENT_FACE {} {} {x} {y} {z} {} {} {a} {b} {c} {d} {} {}",
            lo.entity(),
            hi.entity(),
            witness.component,
            witness.root_fraction_bits,
            witness.stage.tick,
            witness.rejected.len()
        )?;
        words(out, [witness.stage.elapsed_arg, witness.stage.time_arg])?;
    }
    for level in [8, 9, 10] {
        writeln!(
            out,
            "EVENT_LEVEL {level} {}",
            plan.refinement_intervals(level)?
        )?;
    }
    out.flush()?;
    Ok(())
}

fn metric_event(
    out: &mut impl Write,
    sim: &PeriodicMhd3,
    wave: ObliqueWave3,
    cap_count: u32,
    level: u8,
    full_window: bool,
) -> Result<()> {
    let cfl = sim.timestep_limit();
    let cap = ObliqueWave3::end_time() / f64::from(cap_count);
    let clock = DyadicClock3::new(sim.time(), cap.min(cfl), 1.)?;
    let profile = if full_window {
        "m2c-oblique-metric-event-window-v1"
    } else {
        "m2c-oblique-metric-event-step-v1"
    };
    writeln!(
        out,
        "{profile} {wave:?} {} {} {cap_count} {level}",
        sim.cells().len(),
        moving_mesh::parallel::team_size()
    )?;
    snapshot(out, sim, wave, 0, [0.; 3])?;
    let plan = sim.plan_certified_event_indexed_witnesses(clock, EVENT_LIMITS)?;
    let mut branch = sim.certified_event_branch(level, &plan)?;
    let intervals = plan.refinement_intervals(level)?;
    let steps = if full_window { intervals } else { 1 };
    let mut last_tick = 0;
    for index in 1..=steps {
        let step = branch
            .advance()?
            .ok_or("certified branch ended before its declared interval count")?;
        record_metric_event_step(out, &plan, clock, intervals, [cap, cfl], &step)?;
        last_tick = step.interval.end.tick;
        snapshot(out, branch.state(), wave, index, [0.; 3])?;
    }
    if full_window {
        if last_tick != clock.ticks() || branch.advance()?.is_some() {
            return Err("certified window did not end at its declared final tick".into());
        }
        write!(out, "EVENT_WINDOW_END {steps} {last_tick}")?;
        words(out, [branch.state().time()])?;
    }
    out.flush()?;
    Ok(())
}

fn record_metric_event_step(
    out: &mut impl Write,
    plan: &CertifiedEventPlan3,
    clock: DyadicClock3,
    intervals: usize,
    [cap, cfl]: [f64; 2],
    step: &EventStep3,
) -> Result<()> {
    let side = |value| match value {
        None => "smooth",
        Some(DepartureSide3::Future) => "outgoing",
        Some(DepartureSide3::Past) => "incoming",
    };
    write!(
        out,
        "EVENT_STEP {} {} {} {} {} {} {} {} {}",
        plan.witnesses().len(),
        plan.candidate_clouds(),
        intervals,
        clock.fraction_bits(),
        clock.ticks(),
        step.interval.begin.tick,
        step.interval.end.tick,
        side(step.report.cartesian_departure_sides[0]),
        side(step.report.cartesian_departure_sides[1])
    )?;
    words(
        out,
        [
            cap,
            cfl,
            step.interval.begin.time_arg,
            step.interval.end.time_arg,
            step.interval.step_arg,
            step.interval.endpoint_weight,
        ],
    )?;
    for (name, stage) in [
        ("predictor", &step.report.predictor),
        ("corrector", &step.report.corrector),
    ] {
        write!(
            out,
            "EVENT_STAGE {name} {} {} {}",
            stage.exchanges.len(),
            stage.solve.iterations,
            stage.auxiliary_intervals
        )?;
        words(
            out,
            [
                stage.solve.true_residual,
                stage.max_gcl_residual,
                stage.min_density,
                stage.min_pressure,
            ]
            .into_iter()
            .chain(stage.mean_field),
        )?;
    }
    for (key, row) in step.ledger.faces() {
        let FaceKey3::Interior { lo, hi, hi_image } = key else {
            return Err("wall face in periodic wave step".into());
        };
        let [x, y, z] = hi_image.0;
        write!(
            out,
            "EVENT_EXCHANGE {} {} {x} {y} {z}",
            lo.entity(),
            hi.entity()
        )?;
        words(
            out,
            [
                row.old.area,
                row.predictor.area,
                row.predictor_raw_swept_volume,
                row.predictor_swept_volume_correction,
                row.raw_swept_volume,
                row.swept_volume_correction,
            ]
            .into_iter()
            .chain(row.old.rate)
            .chain(row.predictor.rate)
            .chain(row.predictor_gcl_exchange)
            .chain(row.gcl_exchange)
            .chain(step.report.predictor.exchanges[key])
            .chain(step.report.corrector.exchanges[key]),
        )?;
    }
    Ok(())
}

fn calibrate_compact(
    out: &mut impl Write,
    mut sim: PeriodicMhd3,
    wave: ObliqueWave3,
    cap_count: u32,
    steps: usize,
    initialization: Duration,
) -> Result<()> {
    let end = ObliqueWave3::end_time();
    let cap = end / f64::from(cap_count);
    writeln!(
        out,
        "m2c-oblique-compact-calibration-v1 {wave:?} {} {} {} {cap_count} {steps}",
        sim.cells().len(),
        sim.geometry().faces().len(),
        moving_mesh::parallel::team_size(),
    )?;
    write!(out, "TIMING 0")?;
    words(out, [initialization.as_secs_f64()])?;
    for step in 1..=steps {
        let t0 = sim.time();
        let cfl = sim.timestep_limit();
        let dt = cap.min(cfl).min(end - t0);
        let start = Instant::now();
        let (report, _) = sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
        let elapsed = start.elapsed();
        write!(out, "TIMING {step}")?;
        words(out, [elapsed.as_secs_f64()])?;
        for (stage, report) in [
            ("predictor", &report.predictor),
            ("corrector", &report.corrector),
        ] {
            write!(
                out,
                "STEP {step} {stage} {} {}",
                report.exchanges.len(),
                report.solve.iterations
            )?;
            words(
                out,
                [
                    t0,
                    sim.time(),
                    dt,
                    cfl,
                    report.solve.true_residual,
                    report.max_gcl_residual,
                    report.min_density,
                    report.min_pressure,
                ]
                .into_iter()
                .chain(report.mean_field),
            )?;
        }
        let [old, predictor] = report.face_reconstruction_fallbacks;
        writeln!(out, "FACE_RECONSTRUCTION {step} {old} {predictor}")?;
    }
    let state = sim.checkpoint_bytes(b"C02 compact calibration v1")?;
    write!(out, "CHECKPOINT_SHA256 ")?;
    for byte in mhd_io::digest(&[&state]) {
        write!(out, "{byte:02x}")?;
    }
    writeln!(out)?;
    Ok(())
}

fn run(wave: ObliqueWave3, catalog_path: &str, selection: Selection) -> Result<()> {
    let catalog = motion_io::read_catalog(catalog_path).map_err(|e| e.to_string())?;
    if catalog
        .flow
        .values()
        .any(|p| p.sound_speed != 0. || p.velocity.iter().any(|v| !v.is_finite()))
    {
        return Err(
            "supply prescribed finite mesh velocities and zero sound-speed placeholders".into(),
        );
    }
    let boost = match selection {
        Selection::Boost(_, boost) => boost,
        _ => [0.; 3],
    };
    let velocity = catalog
        .flow
        .iter()
        .map(|(&id, p)| {
            let velocity = if boost == [0.; 3] {
                p.velocity
            } else {
                std::array::from_fn(|k| p.velocity[k] + boost[k])
            };
            (id, velocity)
        })
        .collect();
    let mut out = io::BufWriter::new(io::stdout().lock());
    if let Selection::GeometryClock(count) = selection {
        let geometry =
            HalfSpaceOracle3::build_indexed_periodic(catalog.domain, &catalog.generators)?;
        return event_clock(
            &mut out,
            wave,
            geometry.cells().len(),
            count,
            None,
            |clock, limits| {
                PeriodicMhd3::plan_indexed_event_geometry(&geometry, &velocity, clock, limits)
            },
        );
    }
    if matches!(selection, Selection::GeometryDeparture) {
        let support = HalfSpaceOracle3::try_supported_product(catalog.domain, &catalog.generators)?
            .ok_or("geometry departure requires a periodic Cartesian product")?;
        return geometry_departure(&mut out, wave, &support, &velocity);
    }
    let mut model = wave.model()?;
    if boost != [0.; 3] {
        for (reference, b) in model.reference_velocity.iter_mut().zip(boost) {
            *reference += b;
        }
    }
    let methods = match selection {
        Selection::Evolve(_, methods) => methods,
        Selection::Rates(face) => CoupledMethods3 {
            face,
            ..CoupledMethods3::default()
        },
        Selection::CalibrateCompact(_, _) | Selection::Boost(_, _) => CoupledMethods3 {
            face: FaceReconstruction3::CompactCellAverages,
            ..CoupledMethods3::default()
        },
        Selection::MetricEvent(_, _, _) => CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        },
        _ => CoupledMethods3::default(),
    };
    let start = Instant::now();
    let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        catalog.domain,
        &catalog.generators,
        velocity,
        model,
        methods,
        |g, owner| Ok(wave.sample_boosted(g, owner, 0., boost)?.state),
    )?;
    let caps = match selection {
        Selection::Initial => None,
        Selection::Evolve(count, _) | Selection::Boost(count, _) => Some(count),
        Selection::CalibrateCompact(cap, steps) => {
            return calibrate_compact(&mut out, sim, wave, cap, steps, start.elapsed());
        }
        Selection::Rates(_) => return induction_rates(&mut out, &sim, wave, false),
        Selection::DonorComparison => return induction_rates(&mut out, &sim, wave, true),
        Selection::EventClock(count) => {
            return event_clock(
                &mut out,
                wave,
                sim.cells().len(),
                count,
                Some(sim.timestep_limit()),
                |clock, limits| sim.plan_certified_event_indexed_witnesses(clock, limits),
            );
        }
        Selection::MetricEvent(cap, level, full_window) => {
            return metric_event(&mut out, &sim, wave, cap, level, full_window);
        }
        Selection::GeometryClock(_) | Selection::GeometryDeparture => {
            return Err("geometry clock must precede fluid construction".into());
        }
    };
    let end = ObliqueWave3::end_time();
    let header = match (sim.face_reconstruction(), sim.induction_transport()) {
        (FaceReconstruction3::QuadraticCellAverages, _) => {
            "m2c-oblique-alfven-quadratic-cell-averages-v1"
        }
        (FaceReconstruction3::CompactCellAverages, _) => {
            "m2c-oblique-alfven-compact-cell-averages-v1"
        }
        (_, InductionTransport3::LinearUpwind) => "m2c-oblique-alfven-v1",
        (_, InductionTransport3::LowDissipationPoint) => {
            "m2c-oblique-alfven-low-dissipation-point-v1"
        }
    };
    write!(
        out,
        "{header} {wave:?} {} {}",
        moving_mesh::parallel::team_size(),
        caps.unwrap_or(0)
    )?;
    words(
        &mut out,
        [end, model.eos.gamma(), model.field_scale]
            .into_iter()
            .chain(model.mean_field)
            .chain(model.reference_velocity)
            .chain(sim.conservation_scales()),
    )?;
    snapshot(&mut out, &sim, wave, 0, boost)?;
    let Some(count) = caps else {
        return Ok(());
    };
    let cap = end / f64::from(count);
    let mut step = 0_usize;
    while sim.time() < end {
        let t0 = sim.time();
        let limit = sim.timestep_limit();
        let dt = cap.min(limit).min(end - t0);
        let (report, predicted) = sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
        step += 1;
        for (label, stage, cells, origin, offset) in [
            (
                "predictor",
                &report.predictor,
                predicted.cells.as_slice(),
                predicted.origin,
                predicted.gauge_offset,
            ),
            (
                "corrector",
                &report.corrector,
                sim.cells(),
                sim.origin(),
                sim.gauge_offset(),
            ),
        ] {
            let totals: [f64; 5] =
                std::array::from_fn(|k| cells.iter().map(|c| c.conserved[k]).sum());
            let transfers: [f64; 3] =
                std::array::from_fn(|k| stage.magnetic_transfers.iter().map(|v| v[k]).sum());
            let absolute: [f64; 3] =
                std::array::from_fn(|k| stage.magnetic_transfers.iter().map(|v| v[k].abs()).sum());
            let [ix, iy, iz] = origin.winding.0;
            write!(
                out,
                "STAGE {step} {label} {} {} {} {ix} {iy} {iz}",
                stage.solve.iterations,
                stage.auxiliary_intervals,
                stage.exchanges.len()
            )?;
            words(
                &mut out,
                [
                    t0,
                    sim.time(),
                    dt,
                    limit,
                    stage.solve.rhs_norm,
                    stage.solve.true_residual,
                    stage.max_gcl_residual,
                    stage.min_density,
                    stage.min_pressure,
                ]
                .into_iter()
                .chain(totals)
                .chain(stage.mean_field)
                .chain(origin.position)
                .chain(offset)
                .chain(transfers)
                .chain(absolute),
            )?;
        }
        if sim.face_reconstruction() != FaceReconstruction3::LimitedLinear {
            let [old, predictor] = report.face_reconstruction_fallbacks;
            writeln!(out, "FACE_RECONSTRUCTION {step} {old} {predictor}")?;
        }
    }
    if sim.time().to_bits() != end.to_bits() {
        return Err("C02 did not reach the common represented final time".into());
    }
    snapshot(&mut out, &sim, wave, step, boost)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (wave, catalog, threads, selection) =
        match args.as_slice() {
            [mode, wave, catalog, threads] if mode == "initial" => {
                (wave, catalog, threads, Selection::Initial)
            }
            [mode, wave, catalog, threads] if mode == "induction-rates" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::LimitedLinear))
            }
            [mode, wave, catalog, threads] if mode == "induction-quadratic-cell-averages-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::QuadraticCellAverages))
            }
            [mode, wave, catalog, threads] if mode == "induction-compact-cell-averages-v1" => {
                (wave, catalog, threads, Selection::Rates(FaceReconstruction3::CompactCellAverages))
            }
            [mode, wave, catalog, threads] if mode == "induction-donor" => {
                (wave, catalog, threads, Selection::DonorComparison)
            }
            [mode, wave, catalog, threads] if mode == "geometry-departure" => {
                (wave, catalog, threads, Selection::GeometryDeparture)
            }
            [mode, wave, catalog, threads, count, level]
                if matches!(mode.as_str(), "metric-event-step" | "metric-event-window") =>
            {
                let cap: u32 = count.parse()?;
                let level: u8 = level.parse()?;
                if cap == 0 || !(8..=10).contains(&level) {
                    return Err("positive cap count and event refinement level 8 through 10 required".into());
                }
                (wave, catalog, threads, Selection::MetricEvent(cap, level, mode == "metric-event-window"))
            }
            [mode, wave, catalog, threads, count, steps] if mode == "calibrate-compact-cell-averages-v1" => {
                let cap: u32 = count.parse()?;
                let steps: usize = steps.parse()?;
                if steps == 0 || steps >= cap as usize {
                    return Err("calibration steps must be positive and below the cap count".into());
                }
                (wave, catalog, threads, Selection::CalibrateCompact(cap, steps))
            }
            [mode, wave, catalog, threads, count, boost]
                if mode == "evolve-compact-cell-averages-boost-v1" =>
            {
                let cap: u32 = count.parse()?;
                let speed = match boost.as_str() {
                    "1" => [2., -1., 0.5],
                    "2" => [10., 7., -3.],
                    _ => return Err("select B01 boost 1 or 2".into()),
                };
                if cap == 0 {
                    return Err("positive timestep cap count required".into());
                }
                (wave, catalog, threads, Selection::Boost(cap, speed))
            }
            [mode, wave, catalog, threads, count]
                if matches!(
                    mode.as_str(),
                    "evolve" | "evolve-low-dissipation-point-v1" | "evolve-quadratic-cell-averages-v1"
                        | "evolve-compact-cell-averages-v1" | "event-clock" | "geometry-clock"
                ) => {
                let n: u32 = count.parse()?;
                if n == 0 {
                    return Err("positive timestep cap count required".into());
                }
                let selection = match mode.as_str() {
                    "evolve" => Selection::Evolve(n, CoupledMethods3::default()),
                    "evolve-low-dissipation-point-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            induction: InductionTransport3::LowDissipationPoint,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-quadratic-cell-averages-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::QuadraticCellAverages,
                            ..CoupledMethods3::default()
                        })
                    }
                    "evolve-compact-cell-averages-v1" => {
                        Selection::Evolve(n, CoupledMethods3 {
                            face: FaceReconstruction3::CompactCellAverages,
                            ..CoupledMethods3::default()
                        })
                    }
                    "event-clock" => Selection::EventClock(n),
                    _ => Selection::GeometryClock(n),
                };
                (wave, catalog, threads, selection)
            }
            _ => return Err(
                "expected initial, induction-rates, induction-donor, induction-quadratic-cell-averages-v1, induction-compact-cell-averages-v1 or geometry-departure with WAVE CATALOG THREADS. Evolution or clocks also take CAP_COUNT. Metric-event-step and metric-event-window take CAP_COUNT LEVEL. Calibrate-compact-cell-averages-v1 takes CAP_COUNT STEPS. Evolve-compact-cell-averages-boost-v1 takes CAP_COUNT BOOST"
                    .into(),
            ),
        };
    let wave = match wave.as_str() {
        "travelling" => ObliqueWave3::Travelling,
        "standing" => ObliqueWave3::Standing,
        _ => return Err("expected travelling or standing".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || run(wave, catalog, selection))??;
    Ok(())
}
