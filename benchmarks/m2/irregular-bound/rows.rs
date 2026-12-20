//! Export the two frozen linear maps from one original M2CFFLD1 geometry.
//! Reads no analytic target or magnetic observation.
#[path = "../../../crates/mhd-vector-pot/examples/support/field_metrics.rs"]
mod field_metrics;
use mhd_io::Decoder;
use moving_mesh::three_d::{Boundary3, Domain3, Vec3, fit::FitOrder3};
use std::{
    error::Error,
    io::{self, Read, Write},
};

fn entry(out: &mut impl Write, i: usize, j: usize, derivative: Vec3) -> io::Result<()> {
    out.write_all(&(i as u64).to_le_bytes())?;
    out.write_all(&(j as u64).to_le_bytes())?;
    for x in derivative {
        out.write_all(&x.to_le_bytes())?;
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn Error + Send + Sync>> {
    let mut bytes = vec![];
    io::stdin().read_to_end(&mut bytes)?;
    let mut r = Decoder::new(&bytes);
    if r.take(8)? != b"M2CFFLD1" {
        return Err("metric schema".into());
    }
    let count = r.usize()?;
    if !matches!(count, 512 | 4096) {
        return Err("unregistered cell count".into());
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let field_metrics::MetricField3 {
        mesh,
        covariance,
        values,
        mean,
    } = field_metrics::read(&mut r, count, domain)?;
    r.finish()?;
    if values.len() != count || mean != [0.3, -0.2, 0.4] || covariance.len() != mesh.faces().len() {
        return Err("localized fixture mismatch".into());
    }
    let mut out = io::BufWriter::new(io::stdout().lock());
    for i in 0..count {
        let fit = mesh.fit(i, FitOrder3::Linear)?;
        let rows = fit.fit.coefficients();
        // PointFit3 acts on the difference from the first neighbour.
        for (s, &j) in fit.owners.iter().enumerate().skip(1) {
            let g: Vec3 = std::array::from_fn(|k| rows[k + 1][s]);
            entry(&mut out, i, j, g)?;
            entry(&mut out, i, fit.owners[0], g.map(|x| -x))?;
        }
    }
    for f in mesh.faces() {
        let right = f.right.ok_or("periodic boundary")?;
        for (i, sign) in [(f.left, 1.), (right, -1.)] {
            let g = f
                .normal
                .map(|x| sign * 0.5 * f.area * x / mesh.cells()[i].volume);
            for j in [f.left, right] {
                entry(&mut out, i, j, g)?;
            }
        }
    }
    out.flush()?;
    Ok(())
}
