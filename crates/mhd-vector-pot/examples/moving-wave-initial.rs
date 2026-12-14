//! Same periodic initial state as the moving-bin scaling experiment.
//! Compare the projected field with exact *volume means* before the first drift.
#[path = "moving_bins/fixture.rs"]
mod fixture;

use mhd_vector_pot::{moving3::Result, operators3::independent_divergence};
use moving_mesh::three_d::{Vec3, fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::f64::consts::{PI, TAU};

const K: Vec3 = [1., 2., 3.];

fn harmonic(n: usize, p: Vec3) -> Vec3 {
    let k = K.map(|j| j / 14_f64.sqrt());
    let u = [2., -1., 0.].map(|j| j / 5_f64.sqrt());
    let v = [3., 6., -5.].map(|j| j / 70_f64.sqrt());
    let mean: f64 = K
        .iter()
        .map(|j| PI * j / n as f64)
        .map(|x| x.sin() / x)
        .product();
    let angle = TAU * (p[0] + 2. * p[1] + 3. * p[2]);
    let (s, c) = angle.sin_cos();
    std::array::from_fn(|j| k[j] + 0.1 * mean * (u[j] * s + v[j] * c))
}

fn measure(n: usize) -> Result<()> {
    let sim = fixture::start("wave", "mixed", n, 1. / 512., 4, [0.; 3])?.into_synchronized()?;
    let geometry = sim.geometry();
    let cells = geometry.cells();
    let count = n.pow(3) as f64;
    let mesh = OperatorMesh3::from_validated(geometry)?;
    let fits = (0..cells.len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    if sim.time() != 0.
        || cells.len() != n.pow(3)
        || sim.field().len() != cells.len()
        || cells
            .iter()
            .any(|cell| (cell.volume * count - 1.).abs() > 2e-12)
        || sim
            .primitives()
            .iter()
            .any(|q| !(q.density > 0. && q.pressure > 0.))
    {
        return Err("invalid periodic wave initialization".into());
    }
    let exact = cells
        .iter()
        .map(|cell| harmonic(n, cell.generator.position))
        .collect::<Vec<_>>();
    let mut error = 0.;
    let mut mean = [0.; 3];
    for ((cell, b), target) in cells.iter().zip(sim.field()).zip(&exact) {
        for j in 0..3 {
            error += (b[j] - target[j]).powi(2);
            mean[j] += cell.volume * b[j];
        }
    }
    let error = (error / count).sqrt();
    let drift = mean
        .into_iter()
        .zip(K)
        .map(|(b, k)| (b - k / 14_f64.sqrt()).abs())
        .fold(0., f64::max);
    if !error.is_finite() || !mean.into_iter().all(f64::is_finite) || drift > 2e-12 {
        return Err("invalid projected field or harmonic mean".into());
    }
    println!("STATE {n} {} {error:.17e} {drift:.17e}", cells.len());
    for (name, b) in [("analytic", exact.as_slice()), ("projected", sim.field())] {
        let d = independent_divergence(&mesh, b, &fits)?;
        for (op, data) in [
            ("linear", d.cell_ls),
            ("mean", d.face_mean),
            ("limited", d.face_limited),
        ] {
            let peak = data.iter().map(|x| x.abs()).fold(0., f64::max);
            let rms = (data.iter().map(|x| x * x).sum::<f64>() / count).sqrt();
            let integral = data
                .iter()
                .zip(cells)
                .map(|(x, c)| x * c.volume)
                .sum::<f64>();
            if data.len() != cells.len()
                || !rms.is_finite()
                || !integral.is_finite()
                || integral.abs() > 2e-12
            {
                return Err("invalid divergence statistics".into());
            }
            println!("DIV {name} {op} {peak:.17e} {rms:.17e} {integral:.17e}");
        }
    }
    Ok(())
}

fn main() -> Result<()> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let [side, workers] = args.as_slice() else {
        return Err("expected side and thread count".into());
    };
    let n = side.parse()?;
    if !matches!(n, 8 | 16 | 24 | 32) {
        return Err("unregistered grid".into());
    }
    moving_mesh::parallel::with_threads(workers.parse()?, || measure(n))?
}
