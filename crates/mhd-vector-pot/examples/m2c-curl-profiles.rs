//! Evaluate one registered curl and support on the same imported geometry.
#[path = "support/field_metrics.rs"]
mod field_metrics;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::operators3::{SharedFaceCurl3, independent_divergence, recover};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, Domain3, Vec3,
        fit::{FitError3, FitOrder3},
        operator_mesh::{MetricRadius3, MetricSupport3, OperatorMesh3},
    },
};
use std::{error::Error, fs, io::Write};

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;

fn point_field(
    mesh: &OperatorMesh3,
    values: &[Vec3],
    mean: Vec3,
    metric: Option<MetricRadius3>,
) -> std::result::Result<Vec<Vec3>, FitError3> {
    let metric_support = metric
        .map(|radius| MetricSupport3::with_radius(mesh, radius))
        .transpose()?;
    parallel::map(mesh.cells().len(), |owner| {
        let fit = match &metric_support {
            Some(support) => support.fit(owner)?,
            None => mesh.fit(owner, FitOrder3::Quadratic)?,
        };
        let samples: Vec<_> = fit.owners.iter().map(|&i| values[i]).collect();
        Ok(recover(&fit.fit, &samples, mean)?.field)
    })
    .into_iter()
    .collect()
}

fn run(input: &[u8], operator: &str, support: &str) -> Result<Vec<u8>> {
    let metric = match support {
        "rings" => None,
        "metric" => Some(MetricRadius3::FourWidths),
        "compact-metric" => Some(MetricRadius3::TwoAndAHalfWidths),
        _ => return Err("unknown quadratic support".into()),
    };
    let mut reader = Decoder::new(input);
    if reader.take(8)? != b"M2CFFLD1" {
        return Err("unknown field input schema".into());
    }
    let count = reader.usize()?;
    if !(1..=32768).contains(&count) {
        return Err("cell count".into());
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
    } = field_metrics::read(&mut reader, count, domain)?;
    reader.finish()?;
    let linear = parallel::map(count, |i| mesh.fit(i, FitOrder3::Linear))
        .into_iter()
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let (field, divergence, policy, sampling) = match operator {
        "point" => {
            let field = point_field(&mesh, &values, mean, metric)?;
            let divergence = independent_divergence(&mesh, &field, &linear)?;
            (
                field,
                divergence,
                "periodic-ls-quadratic-point-curl-v1",
                "a-point-b-point-v1",
            )
        }
        "shared" => {
            let op = if let Some(radius) = metric {
                SharedFaceCurl3::from_metrics_with_metric_radius(mesh, covariance, radius)?
            } else {
                SharedFaceCurl3::from_metrics(mesh, covariance)?
            };
            let mut field = op.apply(&values)?;
            for v in &mut field {
                for (x, m) in v.iter_mut().zip(mean) {
                    *x += m;
                }
            }
            let divergence = independent_divergence(op.mesh(), &field, &linear)?;
            (
                field,
                divergence,
                SharedFaceCurl3::POLICY,
                SharedFaceCurl3::SAMPLING,
            )
        }
        _ => return Err("unknown curl profile".into()),
    };
    let mut out = Encoder::new();
    out.string(policy);
    out.string(support);
    out.string(sampling);
    out.usize(count);
    for (i, row) in field.iter().enumerate() {
        out.floats(row);
        out.floats(&[
            divergence.cell_ls[i],
            divergence.face_mean[i],
            divergence.face_limited[i],
        ]);
    }
    Ok(out.finish())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [input, output, threads, operator, support] = args.as_slice() else {
        return Err("input output threads operator support".into());
    };
    let input = fs::read(input)?;
    let data = parallel::with_threads(threads.parse()?, || run(&input, operator, support))??;
    let mut file = fs::File::create_new(output)?;
    file.write_all(&data)?;
    file.sync_all()?;
    Ok(())
}
