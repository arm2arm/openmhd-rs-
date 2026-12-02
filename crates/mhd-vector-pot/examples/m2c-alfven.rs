//! C02 on a supplied periodic mesh. Every snapshot retains its actual oriented polygons.
use mhd_vector_pot::benchmarks::oblique3::ObliqueWave3;
use mhd_vector_pot::moving3::{
    InductionTransport3, PeriodicMhd3, Result,
    event::{CertifiedEventLimits3, CertifiedEventPlan3},
};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{
    FaceKey3, HalfSpaceOracle3,
    fit::FitOrder3,
    kinetic::{clock::DyadicClock3, contact::topology::FaceTopologyLimits3},
    motion_io,
    operator_mesh::OperatorMesh3,
};
use std::io::{self, Write};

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
        let reference = wave.sample(g, owner, sim.time())?;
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
    Evolve(u32, InductionTransport3),
    Rates,
    DonorComparison,
    EventClock(u32),
    GeometryClock(u32),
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
            ("m2c-oblique-induction-rates-v1", "RATE_CELL", &baseline)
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
    let limits = CertifiedEventLimits3 {
        max_owner_images: 100_000,
        topology: FaceTopologyLimits3 {
            fraction_bits: 60,
            max_minors: 120_000,
            max_root_occurrences: 100_000,
            max_basis_checks: 50_000_000,
        },
        max_candidate_clouds: 64,
    };
    let plan = plan(clock, limits)?;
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
    let velocity = catalog
        .flow
        .iter()
        .map(|(&id, p)| (id, p.velocity))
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
    let model = wave.model()?;
    let induction_transport = match selection {
        Selection::Evolve(_, transport) => transport,
        _ => InductionTransport3::LinearUpwind,
    };
    let mut sim = PeriodicMhd3::from_conserved_integrals_with_induction(
        catalog.domain,
        &catalog.generators,
        velocity,
        model,
        induction_transport,
        |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
    )?;
    let caps = match selection {
        Selection::Initial => None,
        Selection::Evolve(count, _) => Some(count),
        Selection::Rates => return induction_rates(&mut out, &sim, wave, false),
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
        Selection::GeometryClock(_) => {
            return Err("geometry clock must precede fluid construction".into());
        }
    };
    let end = ObliqueWave3::end_time();
    let header = match sim.induction_transport() {
        InductionTransport3::LinearUpwind => "m2c-oblique-alfven-v1",
        InductionTransport3::LowDissipationPoint => "m2c-oblique-alfven-low-dissipation-point-v1",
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
    snapshot(&mut out, &sim, wave, 0)?;
    let Some(count) = caps else {
        return Ok(());
    };
    // Use the same per-owner image envelope as the small coupled event reference.
    const PATH_IMAGE_BUDGET: usize = 100_000;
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
    }
    if sim.time().to_bits() != end.to_bits() {
        return Err("C02 did not reach the common represented final time".into());
    }
    snapshot(&mut out, &sim, wave, step)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (wave, catalog, threads, selection) =
        match args.as_slice() {
            [mode, wave, catalog, threads] if mode == "initial" => {
                (wave, catalog, threads, Selection::Initial)
            }
            [mode, wave, catalog, threads] if mode == "induction-rates" => {
                (wave, catalog, threads, Selection::Rates)
            }
            [mode, wave, catalog, threads] if mode == "induction-donor" => {
                (wave, catalog, threads, Selection::DonorComparison)
            }
            [mode, wave, catalog, threads, count]
                if matches!(
                    mode.as_str(),
                    "evolve" | "evolve-low-dissipation-point-v1" | "event-clock" | "geometry-clock"
                ) => {
                let n: u32 = count.parse()?;
                if n == 0 {
                    return Err("positive timestep cap count required".into());
                }
                let selection = match mode.as_str() {
                    "evolve" => Selection::Evolve(n, InductionTransport3::LinearUpwind),
                    "evolve-low-dissipation-point-v1" => {
                        Selection::Evolve(n, InductionTransport3::LowDissipationPoint)
                    }
                    "event-clock" => Selection::EventClock(n),
                    _ => Selection::GeometryClock(n),
                };
                (wave, catalog, threads, selection)
            }
            _ => return Err(
                "expected initial, induction-rates or induction-donor WAVE CATALOG THREADS, or evolve/evolve-low-dissipation-point-v1/event-clock/geometry-clock WAVE CATALOG THREADS CAP_COUNT"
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
