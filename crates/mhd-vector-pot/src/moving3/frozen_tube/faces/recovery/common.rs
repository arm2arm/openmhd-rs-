//! Three face rules on one archived state and one common predictor.
//! See benchmarks/m2/inclined-tube/recovery/{same-state,reciprocal}/PROTOCOL.md.
use super::*;
mod reversal;
mod zones;

struct Sample {
    sim: PeriodicMhd3,
    gauge: Vec<Gauge>,
    field: Vec<Vec3>,
}

fn recover(seed: PeriodicMhd3, step: u32, dt: f64, row: &[u8]) -> Result<Sample> {
    let count = seed.cells().len();
    if row.len() != 8 + count * 208 || row[..8] != u64::from(step).to_le_bytes() {
        return Err("unmatched pair frame".into());
    }
    let mut gas = Vec::with_capacity(count);
    let mut gauge = Vec::with_capacity(count);
    for cell in row[8..].as_chunks::<208>().0 {
        let q: [f64; 26] =
            std::array::from_fn(|k| f64::from_le_bytes(cell[8 * k..8 * k + 8].try_into().unwrap()));
        if !q.iter().all(|x| x.is_finite()) || q[5] <= 0. {
            return Err("invalid pair row".into());
        }
        gas.push(CellState3 {
            conserved: q[..5].try_into()?,
            potential: q[6..9].try_into()?,
            phi: q[9],
        });
        gauge.push(Gauge {
            a: q[16..19].try_into()?,
            phi: q[19],
        });
    }
    let time = f64::from(step) * dt;
    // Reset the auxiliary grid to the analytic
    // bulk displacement, identical for all treatments. The mean is zero.
    let saved = Continuation {
        time,
        origin: seed.origin.shifted(seed.geometry().domain(), FLOW, time)?,
        gauge_offset: seed.gauge_offset_after(time)?,
        initial_totals: seed.initial_totals,
        injected_energy: 0.,
    };
    let drift = curl(&seed, &potentials(&gas))?;
    let field = curl(&seed, &gauge)?;
    let sim = PeriodicMhd3::finish_assembly(
        seed.epoch,
        seed.velocity,
        seed.model,
        seed.methods,
        Some(saved),
        gas,
        drift,
    )?;
    let mut actual = Vec::new();
    frame(&mut actual, step, &sim, &gauge, &field)?;
    if actual != row {
        return Err("restored frame changed".into());
    }
    Ok(Sample { sim, gauge, field })
}

fn shifted_seed(sim: &PeriodicMhd3, t: f64) -> Result<Vec<Vec3>> {
    sim.epoch.magnetic_field(
        [0.; 3],
        sim.geometry().cells().iter().map(|cell| {
            let [x, y, z] = axpy(cell.generator.position, -t, FLOW);
            let phase = x + 0.5 * z;
            let xp = 2. * (phase - phase.round()) / 5_f64.sqrt();
            let a = SCALE * (0.3 - xp.hypot(y - y.round())).max(0.) / 5_f64.sqrt();
            [-a, 0., 2. * a]
        }),
    )
}

fn rms(a: &[Vec3], b: &[Vec3]) -> f64 {
    assert_eq!(a.len(), b.len());
    (a.iter()
        .zip(b)
        .map(|(&x, &y)| {
            let d = sub(x, y);
            dot(d, d)
        })
        .sum::<f64>()
        / a.len() as f64)
        .sqrt()
}

fn divergence(sim: &PeriodicMhd3, field: &[Vec3]) -> Result<Vec3> {
    let mesh = sim.epoch.magnetic.samples().mesh();
    let fits = (0..field.len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(mesh, field, &fits)?;
    Ok([div.cell_ls, div.face_mean, div.face_limited]
        .map(|v| (v.iter().map(|x| x * x).sum::<f64>() / v.len() as f64).sqrt()))
}

#[derive(Clone, Copy, PartialEq)]
enum Pairing {
    Local,
    Drift,
    DriftLocal,
    LocalDrift,
}

impl Pairing {
    fn predictor(self) -> Part {
        match self {
            Self::Local | Self::DriftLocal => Part::Local,
            Self::Drift | Self::LocalDrift => Part::Line,
        }
    }
}

struct Regions<'a> {
    cells: &'a [usize],
    restore: Option<&'a [bool]>,
}

fn probe(
    s: AcceptedStages<'_>,
    gauge: &[Gauge],
    field: &[Vec3],
    op: &Symbol,
    pairing: Pairing,
    regions: Option<Regions<'_>>,
) -> Result<(Vec<Vec3>, History)> {
    probe_path(s, gauge, field, op, pairing, regions, PathMode::Original)
}

#[derive(Clone, Copy, PartialEq)]
enum PathMode {
    Original,
    Reset,
    Carry,
}

fn probe_path(
    s: AcceptedStages<'_>,
    gauge: &[Gauge],
    field: &[Vec3],
    op: &Symbol,
    pairing: Pairing,
    regions: Option<Regions<'_>>,
    path: PathMode,
) -> Result<(Vec<Vec3>, History)> {
    let sim = s.old;
    let dt = s.dt;
    let anchor = Mode::Trace(pairing.predictor());
    let restore = regions.as_ref().and_then(|r| r.restore);
    let anchor_mask = if path == PathMode::Carry {
        Some(restore.ok_or("missing carried mask")?)
    } else {
        None
    };
    let clock = std::time::Instant::now();
    let original = replay_selected(s, &sim.epoch, anchor, gauge, field, anchor_mask)?;
    if path != PathMode::Original {
        println!("REPLAY_NS {}", clock.elapsed().as_nanos());
    }
    let predictor = {
        let old = evaluate_selected(s, &sim.epoch, anchor, gauge, field, false, anchor_mask)?;
        let mut p = advance(gauge, &old.rates, None, dt)?;
        let (shift, report) = sim.epoch.screen.correction(&old.rates.defect, dt)?;
        assert!((0. ..=1e-9).contains(&report.true_residual));
        for (q, z) in p.iter_mut().zip(shift) {
            q.a = add(q.a, z);
        }
        p
    };
    let predicted = curl(sim, &predictor)?;
    assert_eq!(predicted, original.pair.shadow[0]);
    if pairing == Pairing::Drift {
        assert_eq!(predictor, potentials(s.predictor));
        assert_eq!(predicted, s.predictor_closure.b);
        for (reference, stage) in original.pair.faces.iter().zip(&original.stage) {
            assert_eq!(reference, &stage.faces);
        }
    }
    let endpoint = shifted_seed(sim, s.end_time)?;
    let mut drift_open = Vec::new();
    let mut audit = restore.map(zones::FaceCheck::new);
    let third = if restore.is_some() {
        assert!(pairing == Pairing::Local);
        ("partial", Part::Local, restore)
    } else {
        ("jump", Part::Jump, None)
    };
    for (name, part, mask) in [
        ("drift", Part::Line, None),
        ("local", Part::Local, None),
        third,
    ] {
        let mode = Mode::Trace(part);
        let a = evaluate_selected(s, &sim.epoch, mode, gauge, field, false, mask)?;
        let b = evaluate_selected(s, &sim.epoch, mode, &predictor, &predicted, true, mask)?;
        if let Some(check) = &mut audit {
            check.observe(name, [&a.rates.face_rows, &b.rates.face_rows])?;
        }
        let (first, err0) = target(s, field, &a, None)?;
        if part == Part::Line {
            if s.old.time() == 0. {
                assert_eq!(a.digest, a.reference);
            }
            drift_open = first;
        }
        let (t, err1) = target(s, field, &a, Some(&b))?;
        let mut q = advance(gauge, &a.rates, Some(&b.rates), dt)?;
        let native_raw = curl(sim, &q)?;
        let (opening, r0) = sim.epoch.screen.correction(&a.rates.defect, dt)?;
        let (closing, r1) = sim.epoch.screen.correction(&b.rates.defect, 0.5 * dt)?;
        for ((cell, z), w) in q.iter_mut().zip(closing).zip(opening) {
            cell.a = add(cell.a, axpy(z, 0.5, w));
        }
        let native = curl(sim, &q)?;
        let predicted_native = op.predict(&t, &native_raw)?;
        let native_error = max_error(&native, &predicted_native.second);
        assert!(native_error <= 1e-10 && predicted_native.raw_error <= 1e-10);
        // Trace choices also affect the raw potential rate. Hold that path
        // fixed explicitly when comparing the induction targets.
        let raw = &original.stage[1].raw_field;
        let delta: Vec<_> = t.iter().zip(raw).map(|(&x, &y)| sub(x, y)).collect();
        let (parts, solve) = sim.epoch.screen.parts(&delta, 1., None)?;
        assert!((0. ..=1e-9).contains(&solve.true_residual));
        let shift = sim.epoch.screen.direct(&projection::sum_of(&parts))?;
        let y: Vec<_> = raw.iter().zip(shift).map(|(&x, z)| add(x, z)).collect();
        let wave = op.predict(&t, raw)?;
        assert_eq!(wave.range, predicted_native.range);
        if part == pairing.predictor() && mask == anchor_mask {
            assert_eq!(q, original.pair.next);
            assert_eq!(native, original.pair.shadow[1]);
            assert_eq!(native_raw, *raw);
            assert_eq!(t, original.stage[1].target);
            assert!(max_error(&native, &y) <= 1e-10);
        }
        println!(
            "NATIVE {name} {} {} {:.17e} {:.17e} {native_error:.17e} {:.17e} {:.17e}",
            digest(&native_raw),
            digest(&native),
            max_error(raw, &native_raw),
            max_error(&y, &native),
            predicted_native.raw_error,
            solve.true_residual
        );
        if let Some(r) = &regions {
            reversal::grouped(name, r.cells, [field, &t, &wave.range, &y, &native])?;
        }
        if pairing != Pairing::Local || regions.is_some() {
            let mut effect = format!("EMF {name}");
            for f in [&native_raw, &native] {
                for x in metrics(f)?.into_iter().chain([distance(f, &endpoint)]) {
                    effect.push_str(&format!(" {x:.17e}"));
                }
            }
            println!("{effect}");
        }
        let error = max_error(&y, &wave.second);
        assert!(error <= 1e-10 && wave.raw_error <= 1e-10);
        let miss = rms(&t, &wave.range);
        let null = rms(&t, &wave.nonnull);
        let long = rms(&wave.nonnull, &wave.range);
        let change = rms(&t, field);
        let projected = rms(&wave.range, field);
        assert!(change > 0. && (miss.hypot(projected) - change).abs() < 1e-10 * SCALE);
        assert!((null.hypot(long) - miss).abs() < 1e-10 * SCALE);
        let mut line = Vec::new();
        write!(
            line,
            "RULE {name} {} {} {} {} {}",
            a.digest,
            b.digest,
            digest(&t),
            digest(raw),
            digest(&y)
        )?;
        for v in [
            change,
            miss,
            null,
            long,
            projected,
            error,
            wave.raw_error,
            err0,
            err1,
            r0.true_residual,
            r1.true_residual,
            a.pressure_error,
            b.pressure_error,
            dt / a.rates.timestep_limit,
            dt / b.rates.timestep_limit,
        ]
        .into_iter()
        .chain(divergence(sim, &y)?)
        {
            assert!(v.is_finite());
            write!(line, " {v:.17e}")?;
        }
        for f in [&t, &wave.nonnull, &wave.range, &y] {
            for x in metrics(f)? {
                write!(line, " {x:.17e}")?;
            }
            write!(line, " {:.17e}", distance(f, &endpoint))?;
        }
        println!("{}", std::str::from_utf8(&line)?);
    }
    Ok((drift_open, original))
}

fn run(mut sample: Sample, n: usize, dt: f64, pairing: Pairing) -> Result<()> {
    // Restore both members first. A Drift start takes the coupled magnetic
    // state, while a Local start retains the independently archived shadow.
    if matches!(pairing, Pairing::Drift | Pairing::DriftLocal) {
        sample.gauge = potentials(sample.sim.cells());
        sample.field = sample.sim.field().to_vec();
    }
    let sim = &mut sample.sim;
    let op = Symbol::new(sim, n)?;
    let exact = shifted_seed(sim, sim.time())?;
    let [energy, axis, mean] = metrics(&sample.field)?;
    println!(
        "STATE {n} {:.17e} {dt:.17e} {} {energy:.17e} {axis:.17e} {mean:.17e} {:.17e}",
        sim.time(),
        digest(&sample.field),
        distance(&sample.field, &exact)
    );
    let initial = sim.time() == 0.;
    let (report, (opening, original)) = sim.step_observing::<false, _>(
        dt,
        None,
        |_| {},
        |s| probe(s, &sample.gauge, &sample.field, &op, pairing, None),
    )?;
    assert_eq!(report.face_reconstruction_fallbacks, [0, 0]);
    if pairing == Pairing::Drift {
        check(Mode::Coupled, sim, &report, &original)?;
    }
    if initial {
        assert_eq!(opening, report.predictor.target_field);
    }
    gas_stages(&report);
    Ok(())
}

fn gas_stages(report: &StepReport3) {
    for stage in [&report.predictor, &report.corrector] {
        assert!(stage.min_density > 0. && stage.min_pressure > 0. && stage.max_gcl_residual == 0.);
        assert!((0. ..=1e-9).contains(&stage.solve.true_residual));
        println!(
            "GAS {:.17e} {:.17e} {:.17e}",
            stage.min_density, stage.min_pressure, stage.solve.true_residual
        );
    }
}

#[test]
#[ignore = "one registered time and resolution per REANA workflow"]
fn shared() -> Result<()> {
    archived(Pairing::Local)
}

#[test]
#[ignore = "one registered time, resolution and pairing per REANA workflow"]
fn reciprocal() -> Result<()> {
    let choice = std::env::var("PAIR_RULE")?;
    let pairing = match choice.as_str() {
        "dd" => Pairing::Drift,
        "dl" => Pairing::DriftLocal,
        "ld" => Pairing::LocalDrift,
        _ => return Err("unregistered pairing".into()),
    };
    println!("PAIR {choice}");
    archived(pairing)
}

fn archived(pairing: Pairing) -> Result<()> {
    let n: u32 = std::env::var("PAIR_N")?.parse()?;
    let step: u32 = std::env::var("PAIR_STEP")?.parse()?;
    if !matches!(n, 16 | 32)
        || !(step == 0 || step == 4 * n)
        || (step == 0 && matches!(pairing, Pairing::DriftLocal | Pairing::LocalDrift))
    {
        return Err("unregistered frame".into());
    }
    parallel::with_threads(4, || {
        let dt = 1. / f64::from(64 * n);
        let seed = tube(n)?;
        let header = format!("PAIRED_TUBE_1 {n}\n");
        let bytes = std::fs::read("pairs.bin")?;
        let data = bytes.strip_prefix(header.as_bytes()).ok_or("pair header")?;
        let len = 8 + 208 * seed.cells().len();
        if data.len() != 2 * len {
            return Err("pair length".into());
        }
        let row = if step == 0 {
            &data[..len]
        } else {
            &data[len..]
        };
        run(recover(seed, step, dt, row)?, n as usize, dt, pairing)
    })?
}

#[test]
fn local_identity() -> Result<()> {
    initial_pair(Pairing::Local)
}

#[test]
fn reciprocal_identity() -> Result<()> {
    initial_pair(Pairing::Drift)
}

#[test]
fn crossed() -> Result<()> {
    let mut sim = tube(8)?;
    let dt = 1. / 512.;
    let (_, h) = sim.step_observing::<false, _>(
        dt,
        None,
        |_| {},
        |s| {
            replay_faces(
                s,
                &s.old.epoch,
                Mode::Trace(Part::Local),
                &potentials(s.old.cells()),
                s.old.field(),
            )
        },
    )?;
    assert_ne!(h.pair.shadow[1], sim.field());
    let mut data = Vec::new();
    frame(&mut data, 1, &sim, &h.pair.next, &h.pair.shadow[1])?;
    for pairing in [Pairing::LocalDrift, Pairing::DriftLocal] {
        run(recover(tube(8)?, 1, dt, &data)?, 8, dt, pairing)?;
    }
    Ok(())
}

fn initial_pair(pairing: Pairing) -> Result<()> {
    let sim = tube(8)?;
    let gauge = potentials(sim.cells());
    let field = sim.field().to_vec();
    let mut data = Vec::new();
    frame(&mut data, 0, &sim, &gauge, &field)?;
    run(recover(sim, 0, 1. / 512., &data)?, 8, 1. / 512., pairing)
}

#[test]
fn damaged_field() -> Result<()> {
    let sim = tube(8)?;
    let mut data = Vec::new();
    frame(&mut data, 0, &sim, &potentials(sim.cells()), sim.field())?;
    data[8 + 20 * 8] ^= 1;
    assert!(recover(sim, 0, 1. / 512., &data).is_err());
    Ok(())
}
