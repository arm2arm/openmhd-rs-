//! Emit original owner-centred supports and coefficients, before any A values are used.
#[path = "../../../crates/mhd-vector-pot/examples/support/field_metrics.rs"]
mod field_metrics;
use mhd_io::Decoder;
use moving_mesh::three_d::{
    Boundary3, Domain3,
    operator_mesh::{MetricRadius3, MetricSupport3},
};
use std::{
    error::Error,
    io::{self, Read, Write},
};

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
    let packet = field_metrics::read(&mut r, count, domain)?;
    r.finish()?;
    if packet.values.len() != count
        || packet.mean != [0.3, -0.2, 0.4]
        || packet.covariance.len() != packet.mesh.faces().len()
    {
        return Err("localized fixture mismatch".into());
    }
    let support = MetricSupport3::with_radius(&packet.mesh, MetricRadius3::TwoAndAHalfWidths)?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    for i in 0..count {
        let fit = support.fit_cubic(i)?;
        out.write_all(&(fit.owners.len() as u64).to_le_bytes())?;
        for (s, (&owner, sample)) in fit.owners.iter().zip(fit.fit.samples()).enumerate() {
            out.write_all(&(owner as u64).to_le_bytes())?;
            for k in sample.key.image.0 {
                out.write_all(&k.to_le_bytes())?;
            }
            for row in fit.fit.coefficients() {
                out.write_all(&row[s].to_le_bytes())?;
            }
        }
    }
    out.flush()?;
    Ok(())
}
