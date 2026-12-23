//! Divergence against the exact field. See benchmarks/m2/paired-divergence.
use super::*;
use mhd_vector_pot::operators3::{IndependentDivergence3, SharedFaceCurl3};
use moving_mesh::three_d::operator_mesh::{MeshFit3, MetricRadius3};

const NAMES: [&str; 3] = ["cell_ls", "face_mean", "face_limited"];

fn operators(d: &IndependentDivergence3) -> [&[f64]; 3] {
    [&d.cell_ls, &d.face_mean, &d.face_limited]
}

/// Print one row per operator: raw, exact and paired RMS, RMS of h times the
/// pair over the amplitude, RMS of the pair over the physical gradient, the
/// largest h|D(B)|/|B|, the volume sum over the amplitude, then for the
/// injected field its paired RMS over the gradient, the gain and correlation.
/// A second row repeats the largest value beside that of the exact field, which
/// no limit uses.
fn report(
    label: &str,
    case: &Case,
    g: &ValidatedGeometry3,
    field: &[Vec3],
    exact: &[Vec3],
) -> Result<()> {
    let amplitude = case.wave.amplitude();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = moving_mesh::parallel::map(g.cells().len(), |i| mesh.fit(i, FitOrder3::Linear))
        .into_iter()
        .collect::<std::result::Result<Vec<MeshFit3>, _>>()?;
    let volume: Vec<f64> = g.cells().iter().map(|c| c.volume).collect();
    let total: f64 = volume.iter().sum();
    let average = |f: &dyn Fn(usize) -> f64| -> f64 {
        volume
            .iter()
            .enumerate()
            .map(|(i, v)| v * f(i))
            .sum::<f64>()
            / total
    };
    let x = |i: usize| {
        let c = &g.cells()[i];
        c.generator.position[0] + c.centroid_offset[0]
    };
    let wave = |i: usize| 0.25 * amplitude * (TAU * x(i)).sin();
    let shift = average(&wave);
    let injected: Vec<Vec3> = field
        .iter()
        .enumerate()
        .map(|(i, b)| [b[0] + wave(i) - shift, b[1], b[2]])
        .collect();
    let size = |b: Vec3| b.iter().map(|x| x * x).sum::<f64>().sqrt();
    let error = average(&|i| size(std::array::from_fn(|k| field[i][k] - exact[i][k])));
    println!(
        "FIELD {label} {} {:.10e}",
        g.cells().len(),
        error / amplitude
    );
    let exact_field = exact;
    let of = |b: &[Vec3]| independent_divergence(&mesh, b, &fits);
    let (raw, reference, changed) = (of(field)?, of(exact)?, of(&injected)?);
    let gradient = TAU * case.wave.wavenumber() * amplitude;
    let rows = operators(&raw)
        .into_iter()
        .zip(operators(&reference))
        .zip(operators(&changed));
    for (name, ((raw, exact), changed)) in NAMES.iter().zip(rows) {
        let rms = |f: &dyn Fn(usize) -> f64| average(&|i| f(i).powi(2)).sqrt();
        let pair = |i: usize| raw[i] - exact[i];
        let h = |i: usize| volume[i].cbrt();
        let largest = |d: &[f64], b: &[Vec3]| {
            (0..volume.len())
                .map(|i| h(i) * d[i].abs() / size(b[i]))
                .fold(0., f64::max)
        };
        let of_exact = largest(exact, exact_field);
        let largest = largest(raw, field);
        let (response, model) = (
            |i: usize| changed[i] - raw[i],
            |i: usize| 0.25 * amplitude * TAU * (TAU * x(i)).cos(),
        );
        let power = average(&|i| model(i).powi(2));
        let cross = average(&|i| response(i) * model(i));
        println!(
            "PAIR {label} {name} {:.6e} {:.6e} {:.6e} {:.6e} {:.6e} {largest:.6e} {:.3e} {:.6e} {:.4} {:.4}",
            rms(&|i| raw[i]),
            rms(&|i| exact[i]),
            rms(&pair),
            rms(&|i| h(i) * pair(i)) / amplitude,
            rms(&pair) / gradient,
            volume
                .iter()
                .zip(raw)
                .map(|(v, d)| v * d)
                .sum::<f64>()
                .abs()
                / amplitude,
            rms(&|i| changed[i] - exact[i]) / gradient,
            cross / power,
            cross / (power.sqrt() * rms(&response)),
        );
        println!("WORST {label} {name} {largest:.6e} {of_exact:.6e}");
    }
    Ok(())
}

/// Evaluate stored ladder states: `divergence THREADS CHECKPOINT...`
pub(super) fn stored(args: &[String]) -> Result<()> {
    let [threads, paths @ ..] = args else {
        return Err(usage());
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        for path in paths {
            let sim = PeriodicMhd3::inspect_checkpoint(&std::fs::read(path)?)?;
            let metadata = &sim.metadata;
            let split = metadata.len().checked_sub(8).ok_or("short metadata")?;
            let identity = std::str::from_utf8(&metadata[..split])?;
            let done = u64::from_le_bytes(metadata[split..].try_into()?);
            let mut own: Vec<String> = identity.split(' ').map(str::to_owned).collect();
            own.extend(["1", "1", "-"].map(str::to_owned));
            let case = parse(&own)?;
            let label = identity.replace(' ', "-");
            println!("STORED {label} {done} {:.17e}", sim.time());
            let exact = exact_field(sim.geometry(), &case, sim.time())?;
            report(&label, &case, sim.geometry(), sim.field(), &exact)?;
        }
        Ok(())
    })?
}

/// Curl of the exact centroid potential: `static WAVE N regular|jitter THREADS`
pub(super) fn exact_potential(args: &[String]) -> Result<()> {
    let [wave, n, mesh, threads] = args else {
        return Err(usage());
    };
    let own = [
        wave, n, mesh, "fixed", "averages", "1", "3", "1", threads, "-",
    ];
    let case = parse(&own.map(|s: &str| s.to_owned()))?;
    moving_mesh::parallel::with_threads(threads.parse()?, || -> Result<()> {
        let g = build(&sites(case.n, case.jitter))?;
        let samples = moving_mesh::parallel::map(g.cells().len(), |i| {
            case.wave.sample(&g, g.cell_ref(i)?, 0.)
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let potential: Vec<Vec3> = samples.iter().map(|s| s.state.potential).collect();
        let exact: Vec<Vec3> = samples.iter().map(|s| s.mean_field).collect();
        let curl =
            SharedFaceCurl3::from_validated_metric_radius(&g, MetricRadius3::TwoAndAHalfWidths)?;
        let mean = case.wave.model()?.mean_field;
        let field: Vec<Vec3> = curl
            .apply(&potential)?
            .into_iter()
            .map(|b| std::array::from_fn(|k| b[k] + mean[k]))
            .collect();
        report(
            &format!("static-{wave}-{n}-{mesh}"),
            &case,
            &g,
            &field,
            &exact,
        )
    })?
}
