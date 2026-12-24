//! Gauge check on displaced deforming cells. See benchmarks/m2/gauge-moving.
use super::*;
use mhd_vector_pot::moving3::{CellState3, GaugeRate3, PredictorState3};

/// The gauge check is registered for the two C02 waves only.
const AMPLITUDE: f64 = 0.1;

/// RMS of the physical wave potential, 0.1 / (2π√14).
fn wave_potential() -> f64 {
    AMPLITUDE / (TAU * 14_f64.sqrt())
}

/// ∇χ for χ ∝ sin 2π(x+y) + cos 2π(y−z)/2 − sin 2π(x+2z)/4, with the RMS of
/// the physical wave potential.
pub(super) fn pure_gradient([x, y, z]: Vec3) -> Vec3 {
    let square: f64 = 0.5 * (2. + 0.25 * 2. + 0.0625 * 5.);
    let size = wave_potential() / square.sqrt();
    let a = (TAU * (x + y)).cos();
    let b = -0.5 * (TAU * (y - z)).sin();
    let c = -0.25 * (TAU * (x + 2. * z)).cos();
    [a + c, a + b, -b + 2. * c].map(|v| size * v)
}

/// Binary64 record of both stages of every step, read by `check.py`.
pub(super) struct Trace<W: Write> {
    out: W,
    steps: usize,
}

/// The state and rates of a step before it is taken.
pub(super) struct Opening {
    head: Vec<f64>,
    rows: Vec<Vec<f64>>,
}

fn put(out: &mut impl Write, values: &[f64]) -> Result<()> {
    if !values.iter().all(|x| x.is_finite()) {
        return Err("nonfinite gauge record".into());
    }
    let bytes: Vec<u8> = values.iter().flat_map(|x| x.to_le_bytes()).collect();
    Ok(out.write_all(&bytes)?)
}

fn places(sim: &PeriodicMhd3) -> Vec<Vec<f64>> {
    let cells = sim.geometry().cells().iter();
    cells
        .map(|c| {
            let centroid = (0..3).map(|k| c.generator.position[k] + c.centroid_offset[k]);
            centroid.chain([c.volume]).collect()
        })
        .collect()
}

fn append(rows: &mut [Vec<f64>], cells: &[CellState3], field: &[Vec3]) -> Result<()> {
    if rows.len() != cells.len() || rows.len() != field.len() {
        return Err("incomplete gauge record".into());
    }
    for ((row, s), b) in rows.iter_mut().zip(cells).zip(field) {
        row.extend(s.conserved);
        row.extend(s.potential);
        row.push(s.phi);
        row.extend(b);
    }
    Ok(())
}

fn append_rates(rows: &mut [Vec<f64>], rates: &[GaugeRate3]) -> Result<()> {
    if rows.len() != rates.len() {
        return Err("incomplete gauge rates".into());
    }
    for (row, r) in rows.iter_mut().zip(rates) {
        row.extend(r.auxiliary.value);
        row.extend(r.auxiliary.jacobian.iter().flatten());
        for term in [
            r.guide_cleaning,
            r.distortion,
            r.electromotive,
            r.transport,
            r.raw,
            r.correction,
        ] {
            row.extend(term);
        }
    }
    Ok(())
}

impl<W: Write> Trace<W> {
    pub(super) fn new(mut out: W, sim: &PeriodicMhd3, case: &Case) -> Result<Self> {
        let model = boosted_model(case)?;
        out.write_all(b"OMHDGAU1")?;
        put(&mut out, &[sim.cells().len() as f64, model.field_scale])?;
        put(&mut out, &model.mean_field)?;
        put(&mut out, &model.reference_velocity)?;
        Ok(Self { out, steps: 0 })
    }

    pub(super) fn open(&self, sim: &PeriodicMhd3, dt: f64) -> Result<Opening> {
        let mut head = vec![self.steps as f64, sim.time(), dt];
        head.extend(sim.origin().position);
        let mut rows = places(sim);
        append(&mut rows, sim.cells(), sim.field())?;
        append_rates(&mut rows, &sim.gauge_rates(dt, None)?)?;
        Ok(Opening { head, rows })
    }

    pub(super) fn close(
        &mut self,
        opening: Opening,
        branch: &FrozenEventBranch3<'_>,
        dt: f64,
        star: &PredictorState3,
    ) -> Result<()> {
        let sim = branch.state();
        let Opening { mut head, mut rows } = opening;
        head.extend(star.origin.position);
        head.extend(sim.origin().position);
        head.extend(star.gauge_offset);
        head.extend(sim.gauge_offset());
        for (row, place) in rows.iter_mut().zip(places(sim)) {
            row.extend(place);
        }
        append(&mut rows, &star.cells, &star.field)?;
        append(&mut rows, sim.cells(), sim.field())?;
        append_rates(&mut rows, &sim.gauge_rates(dt, Some(star))?)?;
        put(&mut self.out, &head)?;
        for row in rows {
            put(&mut self.out, &row)?;
        }
        self.steps += 1;
        Ok(())
    }

    pub(super) fn finish(mut self) -> Result<()> {
        Ok(self.out.flush()?)
    }
}

/// `WAVE N rest|boosted SCALE MACROS LEVEL STOP THREADS CHECKPOINT TRACE|- [PARENT]`
pub(super) fn run(args: &[String]) -> Result<()> {
    let [
        wave,
        n,
        frame,
        scale,
        macros,
        level,
        stop,
        threads,
        output,
        trace,
        parent @ ..,
    ] = args
    else {
        return Err(usage());
    };
    let own = [
        wave, n, "jitter", "sampled", "averages", macros, level, stop, threads, output,
    ];
    let mut case = parse(&own.map(|s: &str| s.to_owned()))?;
    if case.flow || strong(case.wave) {
        return Err(usage());
    }
    case.boost = match frame.as_str() {
        "rest" => [0.; 3],
        "boosted" => RIGID_VELOCITY.map(|w| -w),
        _ => return Err(usage()),
    };
    case.gradient = scale.parse()?;
    if !case.gradient.is_finite() || parent.len() > 1 || (trace != "-" && !parent.is_empty()) {
        return Err(usage());
    }
    let identity = format!("gauge {}", args[..6].join(" ")).into_bytes();
    println!("GAUGE {}", args[..8].join(" "));
    let path = (trace != "-").then_some(trace.as_str());
    moving_mesh::parallel::with_threads(threads.parse()?, || {
        execute(
            &case,
            &identity,
            output,
            parent.first().map(String::as_str),
            path,
        )
    })?
}

/// Volume-weighted L1 distance of two accepted states on the same cells, for
/// B over the wave amplitude and A over the RMS wave potential. The last two
/// values are the RMS cleaning scalars.
pub(super) fn gap(paths: [&str; 2]) -> Result<()> {
    let [a, b] = paths.map(|p| -> Result<PeriodicMhd3> {
        Ok(PeriodicMhd3::from_checkpoint(&std::fs::read(p)?)?.0)
    });
    difference("GAP", &a?, &b?)
}

/// `base` with the part of ∇χ that its discrete curl does not see, scaled to
/// the RMS of the physical wave potential.
/// The curl-free part of `gradient` and its iterations. `rule` is TOLERANCE or
/// TOLERANCE:FILE. The part depends on the cells only, so cases with equal
/// cells may share the file. The first one computes and writes it.
fn free_part(base: &PeriodicMhd3, gradient: &[Vec3], rule: &str) -> Result<(Vec<Vec3>, usize)> {
    let (tolerance, file) = match rule.split_once(':') {
        Some((tolerance, file)) => (tolerance, Some(file)),
        None => (rule, None),
    };
    if let Some(bytes) = file.and_then(|f| std::fs::read(f).ok()) {
        let words: Vec<_> = bytes
            .as_chunks()
            .0
            .iter()
            .map(|b| f64::from_le_bytes(*b))
            .collect();
        if bytes.len() != 8 + 24 * gradient.len() || words.iter().any(|x| !x.is_finite()) {
            return Err("stored curl-free part does not fit".into());
        }
        let part = words[1..]
            .as_chunks::<3>()
            .0
            .iter()
            .map(|v| [v[0], v[1], v[2]]);
        return Ok((part.collect(), words[0] as usize));
    }
    let (part, iterations) = base.curl_free_part(gradient, tolerance.parse()?)?;
    if let Some(file) = file {
        // Processes of one job write equal files. Each renames its own.
        let own = format!("{file}.{}", std::process::id());
        let words = std::iter::once(iterations as f64).chain(part.iter().flatten().copied());
        std::fs::write(&own, words.flat_map(f64::to_le_bytes).collect::<Vec<_>>())?;
        std::fs::rename(&own, file)?;
    }
    Ok((part, iterations))
}

fn same_field(base: &PeriodicMhd3, case: &Case, rule: &str) -> Result<PeriodicMhd3> {
    let cells = base.geometry().cells();
    let gradient: Vec<_> = cells
        .iter()
        .map(|c| {
            let at = std::array::from_fn(|k| c.generator.position[k] + c.centroid_offset[k]);
            pure_gradient(at).map(|v| case.gradient * v)
        })
        .collect();
    let (part, iterations) = free_part(base, &gradient, rule)?;
    let norm = |v: &[Vec3]| -> f64 {
        let sum = v.iter().zip(cells);
        sum.map(|(v, c)| c.volume * v.iter().map(|x| x * x).sum::<f64>())
            .sum::<f64>()
            .sqrt()
    };
    // The box has unit volume, so this norm is an RMS value.
    let scale = wave_potential() / norm(&part);
    println!("FREE {iterations} {:.6e}", norm(&part) / norm(&gradient));
    let sites = sites(case.n, case.jitter);
    PeriodicMhd3::from_conserved_integrals_with_methods(
        DOMAIN,
        &sites,
        velocities(case, &sites),
        boosted_model(case)?,
        case.methods,
        |g, owner| {
            let id = g.cell(owner)?.generator.id;
            let i = cells.binary_search_by_key(&id, |c| c.generator.id);
            let i = i.map_err(|_| "second start lost a cell")?;
            let mut state = base.cells()[i];
            for (a, x) in state.potential.iter_mut().zip(part[i]) {
                *a += scale * x;
            }
            Ok(state)
        },
    )
}

/// Both starting gauges advanced together, compared after every macro
/// interval: `WAVE N MESH MOTION PROFILE rest|boosted projected|TOLERANCE[:FILE]
/// MACROS LEVEL STOP THREADS`. With a tolerance the second start adds only the
/// curl-free part of ∇χ, so both fields are equal up to that tolerance.
pub(super) fn series(args: &[String]) -> Result<()> {
    let [
        wave,
        n,
        mesh,
        motion,
        profile,
        frame,
        added,
        macros,
        level,
        stop,
        threads,
    ] = args
    else {
        return Err(usage());
    };
    // Without intervals only the starts are built and compared.
    let last = if stop == "0" { "1" } else { stop };
    let own = [
        wave, n, mesh, motion, profile, macros, level, last, threads, "-",
    ];
    let cases = [0., 1.].map(|gradient| -> Result<Case> {
        let mut case = parse(&own.map(|s: &str| s.to_owned()))?;
        if case.flow || strong(case.wave) {
            return Err(usage());
        }
        if frame == "boosted" && motion == "sampled" {
            case.boost = RIGID_VELOCITY.map(|w| -w);
        } else if frame != "rest" {
            return Err(usage());
        }
        case.gradient = gradient;
        case.stop = stop.parse()?;
        Ok(case)
    });
    let [a, b] = cases;
    let cases = [a?, b?];
    println!("SERIES {}", args.join(" "));
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let period = ObliqueWave3::end_time();
        let first = start(&cases[0])?;
        let second = match added.as_str() {
            "projected" => start(&cases[1])?,
            rule => same_field(&first, &cases[1], rule)?,
        };
        let mut runs = [first, second];
        difference("GAP 0", &runs[0], &runs[1])?;
        for index in 0..cases[0].stop {
            let mut checks = Checks::default();
            for (sim, case) in runs.iter_mut().zip(&cases) {
                advance(sim, case, index, period, &mut checks)?;
            }
            let Checks {
                gcl, solve, mean, ..
            } = checks;
            println!("CHECK {} {gcl:.3e} {solve:.3e} {mean:.3e}", index + 1);
            difference(&format!("GAP {}", index + 1), &runs[0], &runs[1])?;
            std::io::stdout().flush()?;
        }
        println!("END {}", cases[0].stop);
        Ok(())
    })?
}

fn difference(label: &str, a: &PeriodicMhd3, b: &PeriodicMhd3) -> Result<()> {
    let place = |s: &PeriodicMhd3| -> Vec<_> {
        let cells = s.geometry().cells().iter();
        cells
            .map(|c| (c.generator.id, c.generator.position.map(f64::to_bits)))
            .collect()
    };
    if a.time() != b.time() || place(a) != place(b) {
        return Err("states differ in time or cells".into());
    }
    let norm = |x: Vec3, y: Vec3| (0..3).map(|k| (x[k] - y[k]).powi(2)).sum::<f64>().sqrt();
    let (mut field, mut potential, mut phi, mut volume) = (0., 0., [0.; 2], 0.);
    for (i, cell) in a.geometry().cells().iter().enumerate() {
        let v = cell.volume;
        field += v * norm(a.field()[i], b.field()[i]);
        potential += v * norm(a.cells()[i].potential, b.cells()[i].potential);
        for (sum, s) in phi.iter_mut().zip([a, b]) {
            *sum += v * s.cells()[i].phi.powi(2);
        }
        volume += v;
    }
    println!(
        "{label} {:.17e} {:.10e} {:.6e} {:.6e} {:.6e}",
        a.time(),
        field / volume / AMPLITUDE,
        potential / volume / wave_potential(),
        (phi[0] / volume).sqrt(),
        (phi[1] / volume).sqrt()
    );
    Ok(())
}

#[test]
fn added_gradient_matches_its_scalar_and_registered_size() {
    let chi = |[x, y, z]: Vec3| {
        (TAU * (x + y)).sin() + 0.5 * (TAU * (y - z)).cos() - 0.25 * (TAU * (x + 2. * z)).sin()
    };
    let (n, h) = (12, 1e-5);
    let mut square = 0.;
    let mut ratio = None::<f64>;
    for i in 0..n * n * n {
        let p = [i / (n * n), i / n % n, i % n].map(|q| (q as f64 + 0.3) / n as f64);
        let g = pure_gradient(p);
        square += g.iter().map(|x| x * x).sum::<f64>();
        let fine: Vec3 = std::array::from_fn(|k| {
            let (mut lo, mut hi) = (p, p);
            lo[k] -= h;
            hi[k] += h;
            (chi(hi) - chi(lo)) / (2. * h)
        });
        let size = *ratio.get_or_insert(g[0] / fine[0]);
        for k in 0..3 {
            assert!((g[k] - size * fine[k]).abs() < 1e-10);
        }
    }
    assert!(((square / (n * n * n) as f64).sqrt() / wave_potential() - 1.).abs() < 1e-12);
}
