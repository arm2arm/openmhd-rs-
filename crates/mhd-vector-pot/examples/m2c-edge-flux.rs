//! Evaluate the static edge diagnostic without reading any reference field.
#[path = "support/field_metrics.rs"]
mod field_metrics;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::operators3::periodic_cubic_face_fluxes;
use moving_mesh::{
    parallel,
    three_d::{Boundary3, Domain3},
};
use std::{error::Error, fs, io::Write};

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;

fn run(bytes: &[u8]) -> Result<Vec<u8>> {
    let mut reader = Decoder::new(bytes);
    if reader.take(8)? != b"M2CFFLD1" {
        return Err("unknown metric schema".into());
    }
    let count = reader.usize()?;
    if !(1..=16usize.pow(3)).contains(&count) {
        return Err("cell count".into());
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let data = field_metrics::read(&mut reader, count, domain)?;
    if reader.take(8)? != b"M2CEDG01"
        || data
            .covariance
            .iter()
            .flatten()
            .flatten()
            .any(|x| !x.is_finite())
    {
        return Err("polygon packet".into());
    }
    let nv = reader.usize()?;
    if !(4..=64 * count).contains(&nv) {
        return Err("vertex count".into());
    }
    let mut vertices = Vec::with_capacity(nv);
    for _ in 0..nv {
        vertices.push(reader.floats()?);
    }
    let mut polygons = Vec::with_capacity(data.mesh.face_count());
    for _ in 0..data.mesh.face_count() {
        let n = reader.usize()?;
        if !(3..=128).contains(&n) {
            return Err("polygon length".into());
        }
        let mut ring = Vec::with_capacity(n);
        for _ in 0..n {
            ring.push(reader.usize()?);
        }
        polygons.push(ring);
    }
    reader.finish()?;
    let fluxes =
        periodic_cubic_face_fluxes(&data.mesh, &vertices, &polygons, &data.values, data.mean)?;
    let mut output = Encoder::new();
    for q in fluxes {
        output.float(q);
    }
    Ok(output.finish())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [input, output, threads] = args.as_slice() else {
        return Err("input output threads".into());
    };
    let packet = fs::read(input)?;
    let bytes = parallel::with_threads(threads.parse()?, || run(&packet))??;
    let mut file = fs::File::create_new(output)?;
    file.write_all(&bytes)?;
    file.sync_all()?;
    Ok(())
}
