//! Native trajectory and one-interval probes around the Local sign reversal.
//! See benchmarks/m2/inclined-tube/recovery/reversal/PROTOCOL.md.
use super::*;

pub(super) fn region(point: Vec3, t: f64) -> usize {
    let [x, y, z] = axpy(point, -t, FLOW);
    let phase = x + 0.5 * z;
    let xp = 2. * (phase - phase.round()) / 5_f64.sqrt();
    let radius = xp.hypot(y - y.round());
    let h = 1. / 16.;
    [h, 0.3 - h, 0.3 + h].partition_point(|&r| r <= radius)
}

pub(super) fn grouped(name: &str, bins: &[usize], fields: [&[Vec3]; 5]) -> Result<()> {
    let mut counts = [0; 4];
    let mut sums = [[0.; 5]; 4];
    assert!(fields.iter().all(|v| v.len() == bins.len()));
    for (i, &bin) in bins.iter().enumerate() {
        counts[bin] += 1;
        for (sum, f) in sums[bin].iter_mut().zip(fields) {
            let [x, _, z] = f[i];
            *sum += (2. * z - x).abs() / 5_f64.sqrt();
        }
    }
    for (j, f) in fields.iter().enumerate() {
        let total = sums.iter().map(|v| v[j]).sum::<f64>() / bins.len() as f64;
        assert!((total - metrics(f)?[1]).abs() <= 1e-10 * SCALE);
    }
    for (bin, values) in sums.iter().enumerate() {
        let mut line = format!("ZONE {name} {bin} {}", counts[bin]);
        for v in values {
            line.push_str(&format!(" {:.17e}", v / bins.len() as f64));
        }
        println!("{line}");
    }
    Ok(())
}

fn exact_prefix(prior: &[u8], current: &[u8], lines: usize) -> Result<()> {
    if current.is_empty()
        || !current.ends_with(b"\n")
        || current.iter().filter(|&&c| c == b'\n').count() != lines
        || !prior.starts_with(current)
    {
        return Err("unmatched trajectory prefix".into());
    }
    Ok(())
}

fn snapshot(
    file: &mut impl Write,
    step: u32,
    sim: &PeriodicMhd3,
    gauge: &[Gauge],
    field: &[Vec3],
) -> Result<()> {
    let mut row = Vec::new();
    frame(&mut row, step, sim, gauge, field)?;
    let hash = format!("{:x}", Sha256::digest(&row));
    if step == 0 && hash != std::fs::read_to_string("seed.sha")?.trim() {
        return Err("changed initial frame".into());
    }
    file.write_all(&row)?;
    println!(
        "FRAME {step} {hash} {} {}",
        digest(sim.field()),
        digest(field)
    );
    Ok(())
}

fn inspect(
    s: AcceptedStages<'_>,
    n: u32,
    gauge: &[Gauge],
    field: &[Vec3],
    op: &Symbol,
    pairing: Pairing,
) -> Result<History> {
    let sim = s.old;
    let drift;
    let (a, b) = if matches!(pairing, Pairing::Drift | Pairing::DriftLocal) {
        drift = potentials(sim.cells());
        (drift.as_slice(), sim.field())
    } else {
        (gauge, field)
    };
    let [energy, axis, mean] = metrics(b)?;
    let exact = shifted_seed(sim, sim.time())?;
    println!(
        "STATE {n} {:.17e} {:.17e} {} {energy:.17e} {axis:.17e} {mean:.17e} {:.17e}",
        sim.time(),
        s.dt,
        digest(b),
        distance(b, &exact)
    );
    // The second fine step must use the same physical shell membership
    // as the first, even though its actual incoming field has advanced.
    let start = (sim.time() * 1024.).floor() / 1024.;
    let bins = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| region(c.generator.position, start))
        .collect::<Vec<_>>();
    let (_, h) = probe(
        s,
        a,
        b,
        op,
        pairing,
        Some(Regions {
            cells: &bins,
            restore: None,
        }),
    )?;
    Ok(h)
}

fn replay(n: u32, pairing: Pairing) -> Result<()> {
    let mut sim = tube(n)?;
    let mut shadow = potentials(sim.cells());
    let mut b = sim.field().to_vec();
    let mut audit = Audit::new(&sim, n as usize)?;
    let mut fields = BufWriter::new(std::fs::File::create_new("frames.bin")?);
    writeln!(fields, "PAIRED_TUBE_1 {n}")?;
    snapshot(&mut fields, 0, &sim, &shadow, &b)?;
    let mut stages = Vec::new();
    let mut flux = Vec::new();
    let steps = 13 * (n / 16);
    let start = 10 * (n / 16);
    let dt = 1. / f64::from(64 * n);
    for step in 1..=steps {
        let (report, (local, trial)) = sim.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |s| {
                let local = replay_faces(s, &s.old.epoch, Mode::Trace(Part::Local), &shadow, &b)?;
                let trial = if step > start {
                    println!("INTERVAL {}", step - 1);
                    Some(inspect(s, n, &shadow, &b, &audit.symbol, pairing)?)
                } else {
                    None
                };
                Ok((local, trial))
            },
        )?;
        check(Mode::Trace(Part::Local), &sim, &report, &local)?;
        if let Some(h) = trial {
            if pairing == Pairing::Drift {
                check(Mode::Coupled, &sim, &report, &h)?;
            } else if pairing == Pairing::Local {
                assert_eq!(h.pair.next, local.pair.next);
                assert_eq!(h.pair.shadow, local.pair.shadow);
                for (a, b) in h.stage.iter().zip(&local.stage) {
                    assert_eq!(a.faces, b.faces);
                    assert_eq!(a.target, b.target);
                    assert_eq!(a.raw_field, b.raw_field);
                }
            }
            gas_stages(&report);
            println!("END_INTERVAL");
        }
        audit.observe(&sim, step, &local.stage[1], &local.pair.shadow[1])?;
        record_stages(&mut stages, &mut flux, step, &sim, &report, &local)?;
        assert_eq!(sim.time(), dt * f64::from(step));
        shadow = local.pair.next;
        let [_, end] = local.pair.shadow;
        b = end;
        if step >= start {
            snapshot(&mut fields, step, &sim, &shadow, &b)?;
        }
    }
    fields.flush()?;
    let count = steps as usize;
    for (name, bytes, lines) in [
        ("stages", stages, 2 * count),
        ("flux", flux, 2 * count),
        ("recovery", std::fs::read("recovery.txt")?, count + 1),
    ] {
        exact_prefix(&std::fs::read(format!("prior-{name}"))?, &bytes, lines)?;
        println!("PREFIX {name} {lines} {:x}", Sha256::digest(bytes));
    }
    Ok(())
}

#[test]
#[ignore = "one grid and intervention per REANA workflow"]
fn bracket() -> Result<()> {
    let n: u32 = std::env::var("PAIR_N")?.parse()?;
    if !matches!(n, 16 | 32) {
        return Err("unregistered grid".into());
    }
    let choice = std::env::var("PAIR_RULE")?;
    let pairing = match choice.as_str() {
        "dd" => Pairing::Drift,
        "dl" => Pairing::DriftLocal,
        "ld" => Pairing::LocalDrift,
        "ll" => Pairing::Local,
        _ => return Err("unregistered pairing".into()),
    };
    println!("PAIR {choice}");
    parallel::with_threads(4, || replay(n, pairing))?
}

#[test]
fn damaged_prefix() -> Result<()> {
    exact_prefix(b"a\nb\nc\n", b"a\nb\n", 2)?;
    for v in [b"a\nc\n".as_slice(), b"a\nb", b"a\n", b""] {
        assert!(exact_prefix(b"a\nb\nc\n", v, 2).is_err());
    }
    Ok(())
}

#[test]
fn shell_membership() -> Result<()> {
    for (r, bin) in [(0., 0), (0.0625, 1), (0.25, 2), (0.375, 3)] {
        let initial = [0., r, 0.];
        assert_eq!(region(initial, 0.), bin);
        assert_eq!(region(axpy(initial, 0.125, FLOW), 0.125), bin);
        assert_eq!(region([1., r - 1., 2.], 0.), bin);
    }
    let sim = tube(8)?;
    let bins = sim
        .geometry()
        .cells()
        .iter()
        .map(|c| region(c.generator.position, 0.))
        .collect::<Vec<_>>();
    grouped("sample", &bins, [sim.field(); 5])
}
