//! Opt-in, static quintic curl on original M2CF face packets.
#[path = "support/field_metrics.rs"]
mod field_metrics;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::operators3::{independent_divergence, periodic_quintic_curl};
use moving_mesh::{
    parallel,
    three_d::{Boundary3, Domain3, fit::FitOrder3},
};
use std::{error::Error, fs, io::Write};

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;

fn run(bytes: &[u8], n: usize) -> Result<Vec<u8>> {
    let mut r = Decoder::new(bytes);
    if !matches!(n, 8 | 16 | 32) || r.take(8)? != b"M2CFFLD1" || r.usize()? != n.pow(3) {
        return Err("invalid unit-box packet".into());
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let data = field_metrics::read(&mut r, n.pow(3), domain)?;
    let mesh = &data.mesh;
    if r.take(8)? != b"M2CSPL01"
        || data
            .covariance
            .iter()
            .flatten()
            .flatten()
            .any(|v| !v.is_finite())
    {
        return Err("invalid face extension".into());
    }
    let mut rings = Vec::with_capacity(mesh.face_count());
    for _ in 0..mesh.face_count() {
        let m = r.usize()?;
        if !(3..=128).contains(&m) {
            return Err("polygon count".into());
        }
        let mut polygon = Vec::with_capacity(m);
        for _ in 0..m {
            polygon.push(r.floats()?);
        }
        rings.push(polygon);
    }
    r.finish()?;
    let fit = periodic_quintic_curl(mesh, n, &rings, &data.values)?;
    let mut field = fit.field;
    for b in &mut field {
        for (x, mean) in b.iter_mut().zip(data.mean) {
            *x += mean;
        }
    }
    let linear = parallel::map(mesh.cell_count(), |i| mesh.fit(i, FitOrder3::Linear))
        .into_iter()
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let d = independent_divergence(mesh, &field, &linear)?;
    let mut w = Encoder::new();
    w.usize(fit.corrections);
    w.float(fit.relative_residual);
    for (i, b) in field.iter().enumerate() {
        w.floats(b);
        w.floats(&[d.cell_ls[i], d.face_mean[i], d.face_limited[i]]);
    }
    for row in fit.face_means {
        w.floats(&row);
    }
    Ok(w.finish())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [input, output, side, threads] = args.as_slice() else {
        return Err("input output side threads".into());
    };
    let packet = fs::read(input)?;
    let bytes = parallel::with_threads(threads.parse()?, || run(&packet, side.parse()?))??;
    let mut file = fs::File::create_new(output)?;
    file.write_all(&bytes)?;
    file.sync_all()?;
    Ok(())
}
