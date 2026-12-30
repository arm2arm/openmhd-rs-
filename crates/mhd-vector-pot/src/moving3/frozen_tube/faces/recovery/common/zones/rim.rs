//! Two matched windows, comparing a reset and carried Local-on-rim state.
//! See benchmarks/m2/inclined-tube/recovery/rim-history/PROTOCOL.md.
use super::*;
mod coupled;

struct Selection {
    cells: Vec<usize>,
    restore: Vec<bool>,
}

impl Selection {
    fn new(sim: &PeriodicMhd3) -> Self {
        let start = (sim.time() * 1024.).floor() / 1024.;
        let mesh = sim.epoch.magnetic.samples().mesh();
        let mut counts = [0; 4];
        let clock = std::time::Instant::now();
        let restore: Vec<_> = (0..mesh.face_count())
            .map(|j| {
                let k = reversal::region(mesh.face_at(j).centroid, start);
                counts[k] += 1;
                // Keep both Local traces only on the rim.
                k != 2
            })
            .collect();
        let ns = clock.elapsed().as_nanos();
        let cells = sim
            .geometry()
            .cells()
            .iter()
            .map(|c| reversal::region(c.generator.position, start))
            .collect();
        assert!(counts[2] > 0 && counts[2] < restore.len());
        println!(
            "RIM {} {} {} {} {ns}",
            counts[0], counts[1], counts[2], counts[3]
        );
        Self { cells, restore }
    }

    fn trial(
        &self,
        s: AcceptedStages<'_>,
        n: u32,
        op: &Symbol,
        state: &Magnetic,
        path: PathMode,
    ) -> Result<History> {
        let sim = s.old;
        let [energy, axis, mean] = metrics(&state.b)?;
        println!(
            "STATE {n} {:.17e} {:.17e} {} {energy:.17e} {axis:.17e} {mean:.17e} {:.17e}",
            sim.time(),
            s.dt,
            digest(&state.b),
            distance(&state.b, &shifted_seed(sim, sim.time())?)
        );
        let regions = Regions {
            cells: &self.cells,
            restore: Some(&self.restore),
        };
        let (_, h) = probe_path(
            s,
            &state.a,
            &state.b,
            op,
            Pairing::Local,
            Some(regions),
            path,
        )?;
        Ok(h)
    }
}

#[derive(Clone)]
struct Magnetic {
    a: Vec<Gauge>,
    b: Vec<Vec3>,
}

impl From<History> for Magnetic {
    fn from(h: History) -> Self {
        let [_, b] = h.pair.shadow;
        Self { a: h.pair.next, b }
    }
}

fn trajectory(sample: Sample, n: u32, start: u32, end: u32, out: &mut impl Write) -> Result<()> {
    let Sample {
        mut sim,
        gauge,
        field,
    } = sample;
    let op = Symbol::new(&sim, n as usize)?;
    let dt = 1. / f64::from(64 * n);
    let mut local = Magnetic { a: gauge, b: field };
    let mut carried = local.clone();
    frame(out, start, &sim, &carried.a, &carried.b)?;
    for step in start..end {
        assert_eq!(sim.time(), dt * f64::from(step));
        println!("BEGIN_STEP {step}");
        let choice = Selection::new(&sim);
        let (report, (reset, next)) = sim.step_observing::<false, _>(
            dt,
            None,
            |_| {},
            |s| {
                println!("RESET");
                let reset = choice.trial(s, n, &op, &local, PathMode::Reset)?;
                println!("CARRY");
                let next = choice.trial(s, n, &op, &carried, PathMode::Carry)?;
                Ok((reset, next))
            },
        )?;
        check(Mode::Trace(Part::Local), &sim, &report, &reset)?;
        gas_stages(&report);
        local = reset.into();
        carried = next.into();
        let mut reference = Vec::new();
        frame(&mut reference, step + 1, &sim, &local.a, &local.b)?;
        println!("REFERENCE {:x}", Sha256::digest(&reference));
        frame(out, step + 1, &sim, &carried.a, &carried.b)?;
        println!("END_STEP");
    }
    assert_eq!(sim.time(), dt * f64::from(end));
    assert_ne!(local.b, carried.b);
    out.flush()?;
    Ok(())
}

#[test]
#[ignore = "one paired continuation per grid on REANA"]
fn paired() -> Result<()> {
    let n: u32 = std::env::var("PAIR_N")?.parse()?;
    if !matches!(n, 16 | 32) {
        return Err("unregistered grid".into());
    }
    parallel::with_threads(4, || {
        let mut out = BufWriter::new(std::fs::File::create_new("carried.bin")?);
        writeln!(out, "PAIRED_TUBE_1 {n}")?;
        {
            let seed = tube(n)?;
            frame(&mut out, 0, &seed, &potentials(seed.cells()), seed.field())?;
        }
        let start = 11 * (n / 16);
        let input = std::fs::read("input.bin")?;
        println!("INITIAL {:x}", Sha256::digest(&input));
        let sample = native_input(n, start, &input)?;
        trajectory(sample, n, start, 13 * (n / 16), &mut out)
    })?
}

#[test]
fn rim_pair() -> Result<()> {
    let mut sim = tube(8)?;
    for _ in 0..2 {
        sim.step(1. / 512.)?;
    }
    let mut row = Vec::new();
    frame(&mut row, 2, &sim, &potentials(sim.cells()), sim.field())?;
    let sample = native_input(8, 2, &row)?;
    sim.step_observing::<false, _>(
        1. / 512.,
        None,
        |_| {},
        |s| {
            let ep = &s.old.epoch;
            let (a, b) = (&sample.gauge, &sample.field);
            for (restore, part) in [(true, Part::Line), (false, Part::Local)] {
                let selected = vec![restore; ep.magnetic.samples().mesh().face_count()];
                let h = replay_selected(s, ep, Mode::Trace(Part::Local), a, b, Some(&selected))?;
                let reference = replay_faces(s, ep, Mode::Trace(part), a, b)?;
                assert_eq!(h.pair.next, reference.pair.next);
                assert_eq!(h.pair.shadow, reference.pair.shadow);
                assert_eq!(h.stage.map(|v| v.faces), reference.stage.map(|v| v.faces));
            }
            Ok(())
        },
    )?;
    let mut out = Vec::new();
    trajectory(sample, 8, 2, 4, &mut out)?;
    assert_eq!(&out[..row.len()], row);
    assert_eq!(out.len(), 3 * row.len());
    Ok(())
}
