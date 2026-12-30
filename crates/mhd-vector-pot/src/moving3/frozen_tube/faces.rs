//! Test-only comparison of face methods at fixed gas state. See
//! benchmarks/m2/inclined-tube/face-replay/PROTOCOL.md.
use super::*;
use stage::tube::{Part, Replay};
mod recovery;

const COMPACT: FaceReconstruction3 = FaceReconstruction3::CompactCellAveragesHlld;
const DRIFT: FaceReconstruction3 = FaceReconstruction3::CartesianDriftHlld;

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Shared,
    Field,
    Coupled,
    Trace(Part),
}

// Independently validated meshes carry distinct epoch handles even when
// the sites match. Build both sets of fits on the actual reference mesh.
fn compact_on(sim: &PeriodicMhd3) -> Result<Arc<Epoch>> {
    let methods = CoupledMethods3 {
        face: COMPACT,
        ..sim.methods
    };
    let other = Epoch::from_shared_support(
        Arc::clone(&sim.epoch.support),
        &sim.velocity,
        methods,
        None,
        None,
        None,
    )?;
    if !Arc::ptr_eq(&sim.epoch.support, &other.support)
        || other.magnetic_field(
            sim.model.mean_field,
            sim.cells().iter().map(|c| c.potential),
        )? != sim.field()
    {
        return Err("unmatched compact operator on shared geometry".into());
    }
    Ok(Arc::new(other))
}

struct Flux {
    rates: Rates,
    physical: Vec<Vec3>,
    pressure_error: f64,
    reference: String,
    digest: String,
}

fn evaluate(
    s: AcceptedStages<'_>,
    epoch: &Epoch,
    mode: Mode,
    state: &[Gauge],
    b: &[Vec3],
    predicted: bool,
) -> Result<Flux> {
    evaluate_selected(s, epoch, mode, state, b, predicted, None)
}

fn evaluate_selected(
    s: AcceptedStages<'_>,
    epoch: &Epoch,
    mode: Mode,
    state: &[Gauge],
    b: &[Vec3],
    predicted: bool,
    restore: Option<&[bool]>,
) -> Result<Flux> {
    let sim = s.old;
    let (gas, closed, side, reference) = if predicted {
        (
            s.predictor,
            s.predictor_closure,
            DepartureSide3::Past,
            s.rates,
        )
    } else {
        (
            sim.cells(),
            &sim.closure,
            DepartureSide3::Future,
            &sim.staged,
        )
    };
    if gas.len() != state.len() || b.len() != gas.len() || closed.b.len() != gas.len() {
        return Err("unmatched face inputs".into());
    }
    let mut supplied = closed.clone();
    let mut cells = gas.to_vec();
    let mut pressure_error = 0_f64;
    for (i, c) in cells.iter_mut().enumerate() {
        c.potential = state[i].a;
        c.phi = state[i].phi;
        if matches!(mode, Mode::Field | Mode::Trace(_)) {
            // The conserved face reconstruction needs the corresponding
            // magnetic energy. Keep the material primitives exactly fixed.
            let v = sim.geometry().cells()[i].volume;
            let old = closed.b[i];
            c.conserved[4] += 0.5 * v * (dot(b[i], b[i]) - dot(old, old));
            supplied.gas[i].magnetic = b[i];
            supplied.b[i] = b[i];
            let recovered = sim.model.eos.recover(c.conserved.map(|x| x / v), b[i])?;
            pressure_error =
                pressure_error.max((recovered.pressure - closed.gas[i].pressure).abs());
        }
    }
    let mut physical = Vec::with_capacity(b.len());
    let mut stage = epoch.stage_geometry(side);
    if let Mode::Trace(part) = mode {
        let mut replay = Replay::new(part, epoch, &sim.model, reference, closed, b)?;
        if let Some(selected) = restore {
            replay.restore_on(selected)?;
        }
        stage.tube = Some(replay);
    } else if restore.is_some() {
        return Err("magnetic traces required for a face selection".into());
    }
    let rates = stage.rates_observing::<true>(
        &cells,
        &supplied,
        &sim.model,
        &sim.velocity,
        sim.methods.induction,
        None,
        |_, rate| physical.push(rate),
    )?;
    if rates.epoch != reference.epoch {
        return Err("face rates do not share the reference epoch".into());
    }
    if pressure_error > 1e-12
        || physical.len() != b.len()
        || rates.timestep_limit < s.dt
        || !rates.timestep_limit.is_finite()
        || rates.face_reconstruction_fallbacks != 0
        || reference.face_reconstruction_fallbacks != 0
        || rates.average_rows.len() != b.len()
        || reference.average_rows.len() != b.len()
    {
        return Err("face reconstruction, geometry, material or clock check".into());
    }
    for (a, r) in rates.average_rows.iter().zip(&reference.average_rows) {
        if a[..4] != r[..4] || (matches!(mode, Mode::Shared | Mode::Coupled) && a != r) {
            return Err("face inputs changed".into());
        }
    }
    let digest = if mode == Mode::Coupled {
        check_shared(reference, &rates)?
    } else {
        check_shared(&rates, &rates)?
    };
    Ok(Flux {
        rates,
        physical,
        pressure_error,
        reference: check_shared(reference, reference)?,
        digest,
    })
}

// Accumulate the shared-face exchanges through the same fixed-volume
// sweep as the fluid. Independently compare against the scattered cell
// target *rates* from the two Riemann evaluations, before projection.
fn target(
    s: AcceptedStages<'_>,
    initial: &[Vec3],
    old: &Flux,
    next: Option<&Flux>,
) -> Result<(Vec<Vec3>, f64)> {
    let sweep = if next.is_some() {
        s.sweep
    } else {
        s.predictor_sweep
    };
    let faces = integrated_on_sweep(
        sweep,
        (old.rates.epoch, &old.rates.face_rows, &old.rates.face_flux),
        next.map(|p| {
            (
                p.rates.epoch,
                p.rates.face_rows.as_slice(),
                &p.rates.face_flux,
            )
        }),
        s.dt,
    );
    let increments = sweep
        .exchange_rows(
            &faces,
            &old.rates.average_rows,
            next.map(|p| p.rates.average_rows.as_slice()),
        )?
        .cell_increments;
    if increments.len() != initial.len() {
        return Err("unmatched induction owners".into());
    }
    let mut max_error = 0_f64;
    let mut field = Vec::with_capacity(initial.len());
    for (i, &v) in initial.iter().enumerate() {
        let volume = s.old.geometry().cells()[i].volume;
        let rate = next.map_or(old.physical[i], |p| {
            add(old.physical[i], p.physical[i]).map(|x| 0.5 * x)
        });
        let expected = axpy(v, s.dt, rate);
        let b: Vec3 = std::array::from_fn(|k| (volume * v[k] + increments[i][5 + k]) / volume);
        let delta = sub(b, expected);
        max_error = max_error.max(dot(delta, delta).sqrt() / SCALE);
        field.push(b);
    }
    if max_error > 1e-11 {
        return Err("induction exchange differs from cell rate".into());
    }
    Ok((field, max_error))
}

fn distance(a: &[Vec3], b: &[Vec3]) -> f64 {
    a.iter()
        .zip(b)
        .map(|(&x, &y)| {
            let r = sub(x, y);
            dot(r, r).sqrt()
        })
        .sum::<f64>()
        / (a.len() as f64 * SCALE)
}

struct Stage {
    faces: String,
    target: Vec<Vec3>,
    raw: [f64; 3],
    raw_field: Vec<Vec3>,
    cfl_fraction: f64,
    pressure_error: f64,
    target_error: f64,
    residual: f64,
    initial_to_target: f64,
}

impl Stage {
    fn new(
        flux: &Flux,
        dt: f64,
        initial: &[Vec3],
        raw: &[Vec3],
        solve: SolveReport,
        checked: (Vec<Vec3>, f64),
    ) -> Result<Self> {
        let (target, target_error) = checked;
        if !(0. ..=1e-9).contains(&solve.true_residual) {
            return Err("face replay projection residual".into());
        }
        Ok(Self {
            faces: flux.digest.clone(),
            raw: metrics(raw)?,
            raw_field: raw.to_vec(),
            cfl_fraction: dt / flux.rates.timestep_limit,
            pressure_error: flux.pressure_error,
            target_error,
            residual: solve.true_residual,
            initial_to_target: distance(initial, &target),
            target,
        })
    }
}

struct History {
    pair: Pair,
    stage: [Stage; 2],
}

fn replay_faces(
    s: AcceptedStages<'_>,
    other: &Epoch,
    mode: Mode,
    shadow: &[Gauge],
    start: &[Vec3],
) -> Result<History> {
    replay_selected(s, other, mode, shadow, start, None)
}

fn replay_selected(
    s: AcceptedStages<'_>,
    other: &Epoch,
    mode: Mode,
    shadow: &[Gauge],
    start: &[Vec3],
    restore: Option<&[bool]>,
) -> Result<History> {
    let sim = s.old;
    if !std::ptr::eq(sim.geometry(), s.endpoint)
        || sim.earlier.is_some()
        || sim.dual.is_some()
        || sim.velocity.values().any(|v| *v != [0.; 3])
        || sim.induction_screen_scales().is_none()
    {
        return Err("fixed ordinary Heun stages required".into());
    }
    let dt = s.dt;
    let initial = potentials(sim.cells());
    let local_p = advance(&initial, &sim.staged, None, dt)?;
    let local_c = advance(&initial, &sim.staged, Some(s.rates), dt)?;
    let old = evaluate_selected(s, other, mode, shadow, start, false, restore)?;
    let mut p = advance(shadow, &old.rates, None, dt)?;
    let (opening, rp) = sim.epoch.screen.correction(&old.rates.defect, dt)?;
    let predictor = Stage::new(
        &old,
        dt,
        start,
        &curl(sim, &p)?,
        rp,
        target(s, start, &old, None)?,
    )?;
    for (q, &z) in p.iter_mut().zip(&opening) {
        q.a = add(q.a, z);
    }
    let bp = curl(sim, &p)?;
    if mode == Mode::Coupled && (p != potentials(s.predictor) || bp != s.predictor_closure.b) {
        return Err("coupled predictor identity".into());
    }
    let pred = evaluate_selected(s, other, mode, &p, &bp, true, restore)?;
    let mut next = advance(shadow, &old.rates, Some(&pred.rates), dt)?;
    let (closing, rc) = sim.epoch.screen.correction(&pred.rates.defect, 0.5 * dt)?;
    let corrector = Stage::new(
        &pred,
        dt,
        start,
        &curl(sim, &next)?,
        rc,
        target(s, start, &old, Some(&pred))?,
    )?;
    for ((q, z), w) in next.iter_mut().zip(closing).zip(opening) {
        q.a = add(q.a, axpy(z, 0.5, w));
    }
    let pair = Pair {
        faces: [old.reference, pred.reference],
        reference_predictor: s.predictor_closure.b.clone(),
        local: [curl(sim, &local_p)?, curl(sim, &local_c)?],
        shadow: [bp, curl(sim, &next)?],
        next,
    };
    Ok(History {
        pair,
        stage: [predictor, corrector],
    })
}

fn check(mode: Mode, sim: &PeriodicMhd3, report: &StepReport3, h: &History) -> Result<()> {
    if report.face_reconstruction_fallbacks != [0, 0] {
        return Err("unregistered face fallback".into());
    }
    if mode == Mode::Coupled
        && (h.pair.next != potentials(sim.cells())
            || h.pair.shadow[1] != sim.field()
            || h.stage[0].target != report.predictor.target_field
            || h.stage[1].target != report.corrector.target_field)
    {
        return Err("coupled face or state identity".into());
    }
    Ok(())
}

#[test]
fn drift_identity() -> Result<()> {
    identity_steps(DRIFT)
}

#[test]
fn compact_identity() -> Result<()> {
    identity_steps(COMPACT)
}

fn identity_steps(method: FaceReconstruction3) -> Result<()> {
    let mut sim = tube_with(8, method)?;
    let other = Arc::clone(&sim.epoch);
    for _ in 0..3 {
        let start = sim.field().to_vec();
        let shadow = potentials(sim.cells());
        let (r, h) = sim.step_observing::<false, _>(
            1. / 512.,
            None,
            |_| {},
            |s| replay_faces(s, &other, Mode::Coupled, &shadow, &start),
        )?;
        check(Mode::Coupled, &sim, &r, &h)?;
    }
    Ok(())
}

#[test]
fn material_identity() -> Result<()> {
    let mut sim = tube(8)?;
    for _ in 0..3 {
        let start = sim.field().to_vec();
        let shadow = potentials(sim.cells());
        let (r, h) = sim.step_observing::<false, _>(
            1. / 512.,
            None,
            |_| {},
            |s| replay_faces(s, &s.old.epoch, Mode::Trace(Part::Line), &shadow, &start),
        )?;
        check(Mode::Coupled, &sim, &r, &h)?;
        assert_eq!(h.pair.faces, h.stage.map(|v| v.faces));
        assert_eq!(h.pair.reference_predictor, h.pair.shadow[0]);
    }
    Ok(())
}

#[test]
fn magnetic_opening() -> Result<()> {
    unique_openings([Part::Line, Part::Mean, Part::Jump, Part::Both])
}

#[test]
fn tangent_opening() -> Result<()> {
    unique_openings([Part::Line, Part::Transverse, Part::Projected, Part::Jump])
}

fn unique_openings(parts: [Part; 4]) -> Result<()> {
    let mut sim = tube(8)?;
    let start = sim.field().to_vec();
    let shadow = potentials(sim.cells());
    sim.step_observing::<false, _>(
        1. / 512.,
        None,
        |_| {},
        |s| {
            let mut targets = Vec::new();
            for part in parts {
                let flux = evaluate(s, &s.old.epoch, Mode::Trace(part), &shadow, &start, false)?;
                let (field, _) = target(s, &start, &flux, None)?;
                assert!(!targets.contains(&field));
                targets.push(field);
            }
            Ok(())
        },
    )?;
    Ok(())
}

#[test]
fn first_face() -> Result<()> {
    let mut drift = tube(8)?;
    let mut compact = tube_with(8, COMPACT)?;
    let other = compact_on(&drift)?;
    let start = drift.field().to_vec();
    let shadow = potentials(drift.cells());
    let (_, (shared, field)) = drift.step_observing::<false, _>(
        1. / 512.,
        None,
        |_| {},
        |s| {
            Ok((
                replay_faces(s, &other, Mode::Shared, &shadow, &start)?,
                replay_faces(s, &other, Mode::Field, &shadow, &start)?,
            ))
        },
    )?;
    let (_, coupled) = compact.step_observing::<false, _>(
        1. / 512.,
        None,
        |_| {},
        |s| replay_faces(s, &s.old.epoch, Mode::Coupled, &shadow, &start),
    )?;
    assert_ne!(shared.pair.faces[0], shared.stage[0].faces);
    for trial in [shared, field] {
        assert_eq!(trial.stage[0].faces, coupled.stage[0].faces);
        assert_eq!(trial.stage[0].target, coupled.stage[0].target);
        assert_eq!(trial.pair.shadow[0], coupled.pair.shadow[0]);
    }
    Ok(())
}

#[test]
fn altered_exchange() -> Result<()> {
    let mut sim = tube(8)?;
    let other = compact_on(&sim)?;
    let start = sim.field().to_vec();
    let shadow = potentials(sim.cells());
    sim.step_observing::<false, _>(
        1. / 512.,
        None,
        |_| {},
        |s| {
            let mut old = evaluate(s, &other, Mode::Shared, &shadow, &start, false)?;
            target(s, &start, &old, None)?;
            old.rates.face_rows[2][6] += 1e-8;
            assert!(target(s, &start, &old, None).is_err());
            Ok(())
        },
    )?;
    Ok(())
}

fn record_stages(
    stages: &mut impl Write,
    flux: &mut impl Write,
    step: u32,
    sim: &PeriodicMhd3,
    report: &StepReport3,
    h: &History,
) -> Result<()> {
    let pair = &h.pair;
    for (j, a) in h.stage.iter().enumerate() {
        let (r, field) = if j == 0 {
            (&report.predictor, pair.reference_predictor.as_slice())
        } else {
            (&report.corrector, sim.field())
        };
        stage_row(stages, step, j, r, field, pair)?;
        write!(flux, "{step} {j} {}", a.faces)?;
        for v in metrics(&r.target_field)?
            .into_iter()
            .chain(metrics(&a.target)?)
            .chain(a.raw)
            .chain([
                a.cfl_fraction,
                a.pressure_error,
                a.target_error,
                a.residual,
                a.initial_to_target,
                distance(&a.target, &pair.shadow[j]),
                distance(&r.target_field, field),
            ])
        {
            if !v.is_finite() {
                return Err("nonfinite face comparison".into());
            }
            write!(flux, " {v:.17e}")?;
        }
        writeln!(flux)?;
    }
    Ok(())
}

fn run_faces(n: u32, full: bool, mode: Mode, observe: bool) -> Result<()> {
    let mut sim = tube_with(
        n,
        if mode == Mode::Coupled {
            COMPACT
        } else {
            DRIFT
        },
    )?;
    let other = if matches!(mode, Mode::Coupled | Mode::Trace(_)) {
        Arc::clone(&sim.epoch)
    } else {
        compact_on(&sim)?
    };
    let mut shadow = potentials(sim.cells());
    let mut b = sim.field().to_vec();
    let mut stages = BufWriter::new(std::fs::File::create_new("stages.txt")?);
    let mut fields = BufWriter::new(std::fs::File::create_new("pairs.bin")?);
    let mut flux = BufWriter::new(std::fs::File::create_new("flux.txt")?);
    let mut audit = observe
        .then(|| recovery::Audit::new(&sim, n as usize))
        .transpose()?;
    writeln!(fields, "PAIRED_TUBE_1 {n}")?;
    frame(&mut fields, 0, &sim, &shadow, &b)?;
    let dt = 1. / f64::from(64 * n);
    for step in 1..=if full { 64 * n } else { 4 * n } {
        let (report, h) = sim.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |s| replay_faces(s, &other, mode, &shadow, &b),
        )?;
        check(mode, &sim, &report, &h)?;
        if let Some(audit) = &mut audit {
            audit.observe(&sim, step, &h.stage[1], &h.pair.shadow[1])?;
        }
        record_stages(&mut stages, &mut flux, step, &sim, &report, &h)?;
        let pair = h.pair;
        if sim.time() != dt * f64::from(step) {
            return Err("time mismatch".into());
        }
        if step == 4 * n || step.is_multiple_of(16 * n) {
            frame(&mut fields, step, &sim, &pair.next, &pair.shadow[1])?;
        }
        shadow = pair.next;
        let [_, end] = pair.shadow;
        b = end;
    }
    fields.flush()?;
    stages.flush()?;
    flux.flush()?;
    Ok(())
}

#[test]
#[ignore = "one registered face feedback pair per REANA workflow"]
fn trajectory() -> Result<()> {
    let n = std::env::var("PAIR_N")?.parse()?;
    let full = match (n, std::env::var("PAIR_STOP")?.as_str()) {
        (16 | 32, "short") => false,
        (16, "full") => true,
        _ => return Err("unregistered face trajectory".into()),
    };
    let mode = match std::env::var("FACE_INPUTS")?.as_str() {
        "shared" => Mode::Shared,
        "field" => Mode::Field,
        "coupled" => Mode::Coupled,
        "mean" if !full => Mode::Trace(Part::Mean),
        "jump" if !full => Mode::Trace(Part::Jump),
        "both" if !full => Mode::Trace(Part::Both),
        "transverse" if n == 16 && !full => Mode::Trace(Part::Transverse),
        "projected" if n == 16 && !full => Mode::Trace(Part::Projected),
        _ => return Err("unregistered face inputs".into()),
    };
    parallel::with_threads(4, || run_faces(n, full, mode, false))?
}

#[test]
fn derived_opening() -> Result<()> {
    unique_openings([Part::Line, Part::Local, Part::Global, Part::Jump])
}

#[test]
#[ignore = "one registered frozen-target analysis per REANA workflow"]
fn frozen_targets() -> Result<()> {
    let part = match std::env::var("FACE_INPUTS")?.as_str() {
        "jump" => Part::Jump,
        "transverse" => Part::Transverse,
        "projected" => Part::Projected,
        "local" => Part::Local,
        "global" => Part::Global,
        _ => return Err("unregistered frozen-target input".into()),
    };
    parallel::with_threads(4, || run_faces(16, false, Mode::Trace(part), true))?
}

#[test]
#[ignore = "one registered N=32 Local transfer check on REANA"]
fn local_32() -> Result<()> {
    parallel::with_threads(4, || run_faces(32, false, Mode::Trace(Part::Local), true))?
}
