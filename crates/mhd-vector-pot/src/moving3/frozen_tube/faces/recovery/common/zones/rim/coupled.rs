//! Test-only stationary Heun replay with shared fluid and induction fluxes.
//! See benchmarks/m2/inclined-tube/recovery/rim-coupled/PROTOCOL.md.
use super::*;

#[derive(Clone, Copy, PartialEq)]
enum Rule {
    Drift,
    Local,
    Rim,
    Pressure,
    Interface,
}

// Reconstruct material from this stage, never from the other trajectory.
// The selected flux must match the complete reference row on each face.
fn selected(
    sim: &PeriodicMhd3,
    cells: &[CellState3],
    closed: &Closure,
    side: DepartureSide3,
    fixed: Option<&[bool]>,
    rule: Rule,
    dt: f64,
) -> Result<Rates> {
    let epoch = &sim.epoch;
    let dynamic;
    let mask = if let Some(fixed) = fixed {
        fixed
    } else {
        let mesh = epoch.magnetic.samples().mesh();
        let owners = mesh
            .face_endpoints()
            .map(|f| Ok([f.left, f.right.ok_or("periodic pressure face")?]))
            .collect::<Result<Vec<_>>>()?;
        dynamic = match rule {
            Rule::Pressure => stage::tube::pressure::choose(&closed.b, &owners)?,
            Rule::Interface => stage::tube::pressure::interface(&closed.b, &owners)?,
            _ => return Err("missing fixed mask".into()),
        };
        let marked: Vec<_> = dynamic.marked.iter().copied().map(u8::from).collect();
        println!(
            "SENSOR {} {:x} {}",
            marked.iter().filter(|&&b| b != 0).count(),
            Sha256::digest(&marked),
            digest(&closed.b)
        );
        dynamic.restore.as_slice()
    };
    let compute = |tube| {
        let mut stage = epoch.stage_geometry(side);
        stage.tube = tube;
        stage.rates(
            cells,
            closed,
            &sim.model,
            &sim.velocity,
            sim.methods.induction,
            None,
        )
    };
    let drift = compute(None)?;
    let method = || Replay::new(Part::Local, epoch, &sim.model, &drift, closed, &closed.b);
    let local = compute(Some(method()?))?;
    let mut choice = method()?;
    choice.restore_on(mask)?;
    let mixed = compute(Some(choice))?;
    for rates in [&drift, &local, &mixed] {
        assert_eq!(rates.face_reconstruction_fallbacks, 0);
        assert!(rates.timestep_limit.is_finite() && dt <= rates.timestep_limit);
        assert_eq!(rates.face_rows.len(), mask.len());
    }
    let mut changed = 0;
    for (j, &restore) in mask.iter().enumerate() {
        let reference = if restore { &drift } else { &local };
        let row = mixed.face_rows[j].map(f64::to_bits);
        assert_eq!(row, reference.face_rows[j].map(f64::to_bits));
        changed += usize::from(row[..5] != drift.face_rows[j].map(f64::to_bits)[..5]);
    }
    println!(
        "FLUX {} {changed} {:.17e} {}",
        mask.iter().filter(|&&b| !b).count(),
        dt / mixed.timestep_limit,
        check_shared(&mixed, &mixed)?
    );
    Ok(mixed)
}

// Scatter the canonical exchanges a second time by ID with ordinary sums,
// independently of the sweep's compensated incidence lists.
fn audit(
    sim: &PeriodicMhd3,
    next: Option<&Rates>,
    dt: f64,
    state: &[CellState3],
    field: &[Vec3],
    report: &StageReport3,
) -> Result<()> {
    let geometry = sim.geometry();
    let index: BTreeMap<_, _> = geometry
        .cells()
        .iter()
        .enumerate()
        .map(|(i, c)| (c.generator.id, i))
        .collect();
    let mut increments = vec![[0.; 8]; state.len()];
    let old = &sim.staged;
    assert_eq!(report.exchanges.len(), old.face_rows.len());
    for (i, face) in geometry.faces().iter().enumerate() {
        let FaceKey3::Interior { lo, hi, .. } = face.key else {
            return Err("nonperiodic face".into());
        };
        assert_ne!(lo, hi);
        let x = report.exchanges[&face.key];
        let rate = next.map_or(old.face_rows[i], |r| {
            add(old.face_rows[i], r.face_rows[i]).map(|v| 0.5 * v)
        });
        assert_eq!(x, rate.map(|v| dt * v));
        let (l, r) = (index[&lo], index[&hi]);
        increments[l] = sub(increments[l], x);
        increments[r] = add(increments[r], x);
    }
    let mut error = 0_f64;
    for (i, row) in increments.iter().enumerate() {
        let v = geometry.cells()[i].volume;
        for (k, &x) in row.iter().enumerate() {
            let diff = if k < 5 {
                (state[i].conserved[k] - sim.state[i].conserved[k] - x) / v
            } else {
                (report.target_field[i][k - 5] - sim.field()[i][k - 5] - x / v) / SCALE
            };
            assert!(diff.is_finite());
            error = error.max(diff.abs());
        }
    }
    let mean = metrics(field)?[2] / SCALE;
    let q = totals(state);
    let budget: [f64; 5] =
        std::array::from_fn(|k| (q[k] - sim.initial_totals[k]) / sim.budget_scales[k]);
    println!(
        "CHECK {error:.17e} {mean:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
        report.min_density,
        report.min_pressure,
        report.solve.true_residual,
        budget[0],
        budget[1],
        budget[2],
        budget[3],
        budget[4]
    );
    assert!(error <= 1e-11 && budget.iter().all(|v| v.abs() <= 1e-10));
    assert!(report.min_density > 0. && report.min_pressure > 0. && report.max_gcl_residual == 0.);
    assert!((0. ..=1e-9).contains(&report.solve.true_residual));
    Ok(())
}

// Use the production trial closure, flux geometry and projection. The only
// alternate rates are the selected pre-HLLD magnetic traces at both stages.
fn advance_fixed(sim: &mut PeriodicMhd3, dt: f64, rule: Rule) -> Result<()> {
    assert!(sim.earlier.is_none() && sim.dual.is_none());
    assert!(sim.velocity.values().all(|&v| v == [0.; 3]));
    // Only the archived controls take their original geometric path.
    // A pressure run stages its own choice from each incoming field.
    let mask = (!matches!(rule, Rule::Pressure | Rule::Interface)).then(|| {
        let mut mask = Selection::new(sim).restore;
        if rule != Rule::Rim {
            mask.fill(rule == Rule::Drift);
        }
        mask
    });
    sim.staged = selected(
        sim,
        &sim.state,
        &sim.closure,
        DepartureSide3::Future,
        mask.as_deref(),
        rule,
        dt,
    )?;
    let end = &sim.epoch;
    let motion = end.magnetic.rates.cells_and_faces();
    let g = sim.geometry();
    let bg = sim.field_on_epoch(end)?;
    let sweep = SharedSweeps3::for_step(g, motion, g, None, dt)?;
    let z = end.screen.correction(&sim.staged.defect, dt)?;
    let op = sim.origin.shifted(g.domain(), sim.closure.bulk, dt)?;
    let (trial, p, start) = sim.trial_stage(
        end,
        dt,
        &bg,
        StageUpdate {
            clocks: None,
            next: None,
            sweep: &sweep,
            increment: Some(&z),
            origin: op,
        },
    )?;
    audit(sim, None, dt, &trial, &p.b, &start)?;
    drop((sweep, start));
    let rates = selected(
        sim,
        &trial,
        &p,
        DepartureSide3::Past,
        mask.as_deref(),
        rule,
        dt,
    )?;
    let sweep = SharedSweeps3::for_step(g, motion, g, Some(motion), dt)?;
    let mut y = end.screen.correction(&rates.defect, 0.5 * dt)?;
    for (a, b) in y.0.iter_mut().zip(z.0) {
        *a = axpy(*a, 0.5, b);
    }
    let origin = sim.origin.shifted(
        g.domain(),
        add(sim.closure.bulk, p.bulk).map(|v| 0.5 * v),
        dt,
    )?;
    let (state, closure, report) = sim.trial_stage(
        end,
        dt,
        &bg,
        StageUpdate {
            clocks: None,
            next: Some(&rates),
            sweep: &sweep,
            increment: Some(&y),
            origin,
        },
    )?;
    audit(sim, Some(&rates), dt, &state, &closure.b, &report)?;
    sim.gauge_offset = sim.gauge_offset_after(dt)?;
    sim.origin = origin;
    sim.time += dt;
    sim.state = state;
    sim.closure = closure;
    // Each next step stages its actual selected opening flux from scratch.
    Ok(())
}

fn record(sim: &PeriodicMhd3, step: u32) -> Result<Vec<u8>> {
    let mut row = Vec::new();
    frame(&mut row, step, sim, &potentials(sim.cells()), sim.field())?;
    Ok(row)
}

#[test]
fn coupled_identity() -> Result<()> {
    let mut a = tube(8)?;
    let mut b = tube(8)?;
    let dt = 1. / 512.;
    for i in 1..=2 {
        a.step(dt)?;
        advance_fixed(&mut b, dt, Rule::Drift)?;
        assert_eq!(a.origin.position, b.origin.position);
        assert!(record(&a, i)? == record(&b, i)?);
    }
    Ok(())
}

#[test]
fn coupled_mixed() -> Result<()> {
    let dt = 1. / 512.;
    let mut a = tube(8)?;
    let mut b = tube(8)?;
    for _ in 0..2 {
        advance_fixed(&mut a, dt, Rule::Rim)?;
        advance_fixed(&mut b, dt, Rule::Local)?;
    }
    assert!(
        a.cells()
            .iter()
            .zip(b.cells())
            .any(|(x, y)| x.conserved != y.conserved)
    );
    assert_ne!(a.field(), b.field());
    Ok(())
}

#[test]
fn coupled_pressure() -> Result<()> {
    coupled_change(Rule::Pressure)
}

#[test]
fn coupled_interface() -> Result<()> {
    coupled_change(Rule::Interface)
}

fn coupled_change(rule: Rule) -> Result<()> {
    let mut a = tube(8)?;
    let mut b = tube(8)?;
    for _ in 0..2 {
        advance_fixed(&mut a, 1. / 512., rule)?;
        b.step(1. / 512.)?;
    }
    assert!(
        a.cells()
            .iter()
            .zip(b.cells())
            .any(|(x, y)| x.conserved != y.conserved)
    );
    assert_ne!(a.field(), b.field());
    Ok(())
}

fn run(n: u32, rule: Rule, position: Vec3) -> Result<()> {
    let mut out = BufWriter::new(std::fs::File::create_new("coupled.bin")?);
    let start = 11 * (n / 16);
    let dt = 1. / f64::from(64 * n);
    let seed = tube(n)?;
    writeln!(out, "PAIRED_TUBE_1 {n}")?;
    out.write_all(&record(&seed, 0)?)?;
    let input = std::fs::read("input.bin")?;
    println!("INPUT {:x}", Sha256::digest(&input));
    let Sample {
        mut sim,
        gauge,
        field,
    } = recover(seed, start, dt, &input)?;
    sim.origin.position = position;
    let mut check = Vec::new();
    sim.closure = sim.epoch.close(&sim.model, &sim.state, position)?;
    frame(&mut check, start, &sim, &gauge, &field)?;
    assert!(check == input);
    let mut error = 0_f64;
    if rule != Rule::Drift {
        for (s, g) in sim.state.iter_mut().zip(&gauge) {
            s.potential = g.a;
            s.phi = g.phi;
        }
        let closed = sim.epoch.close(&sim.model, &sim.state, position)?;
        assert_eq!(closed.b, field);
        for (a, b) in closed.gas.iter().zip(&sim.closure.gas) {
            error = error.max((a.pressure - b.pressure).abs());
            assert!(a.pressure > 0. && a.density > 0.);
        }
        sim.closure = closed;
    }
    println!("START {error:.17e}");
    for step in start..=13 * (n / 16) {
        if step != start {
            advance_fixed(&mut sim, dt, rule)?;
        }
        assert_eq!(sim.time(), dt * f64::from(step));
        let translation = distance(sim.field(), &shifted_seed(&sim, sim.time())?);
        println!("ENDPOINT {step} {translation:.17e}");
        out.write_all(&record(&sim, step)?)?;
    }
    out.flush()?;
    Ok(())
}

fn settings() -> Result<(u32, Rule)> {
    let n: u32 = std::env::var("PAIR_N")?.parse()?;
    assert!(matches!(n, 16 | 32));
    let rule = match std::env::var("PAIR_RULE")?.as_str() {
        "drift" => Rule::Drift,
        "local" => Rule::Local,
        "rim" => Rule::Rim,
        "pressure" => Rule::Pressure,
        "interface" => Rule::Interface,
        _ => return Err("unknown rule".into()),
    };
    Ok((n, rule))
}

#[test]
#[ignore = "one grid and coupled rule per REANA workflow"]
fn coupled() -> Result<()> {
    let (n, rule) = settings()?;
    let p = std::env::var("PAIR_ORIGIN")?;
    let position: Vec3 = p
        .split(',')
        .map(str::parse::<f64>)
        .collect::<std::result::Result<Vec<_>, _>>()?
        .try_into()
        .map_err(|_| "three coordinates required")?;
    assert!(position.iter().all(|v| v.is_finite()));
    parallel::with_threads(4, || run(n, rule, position))?
}

/// Continuous gas and magnetic trajectories. The reference axis and
/// translated template only enter the observer after a state is accepted.
fn history(n: u32, rule: Rule) -> Result<()> {
    assert!(rule != Rule::Rim);
    let mut out = BufWriter::new(std::fs::File::create_new("history.bin")?);
    let mut sim = tube(n)?;
    let dt = 1. / f64::from(64 * n);
    writeln!(out, "PAIRED_TUBE_1 {n}")?;
    for step in 0..=4 * n {
        if step != 0 {
            advance_fixed(&mut sim, dt, rule)?;
        }
        assert_eq!(sim.time(), dt * f64::from(step));
        let [power, axis, mean] = metrics(sim.field())?;
        println!(
            "CURVE {step} {power:.17e} {axis:.17e} {mean:.17e} {}",
            digest(sim.field())
        );
        if [0, 11, 12, 13, 32, 48, 64]
            .iter()
            .any(|tick| step == tick * (n / 16))
        {
            let translation = distance(sim.field(), &shifted_seed(&sim, sim.time())?);
            println!("ENDPOINT {step} {translation:.17e}");
            out.write_all(&record(&sim, step)?)?;
            out.flush()?;
        }
    }
    Ok(())
}

#[test]
#[ignore = "one from-seed grid and rule per REANA workflow"]
fn track() -> Result<()> {
    let (n, rule) = settings()?;
    parallel::with_threads(4, || history(n, rule))?
}
