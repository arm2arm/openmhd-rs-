//! Static Stokes curl with cubic-exact polygon averages.
use super::{
    dot,
    shared_face::{accumulate_face_potential, face_basis, validate_face_covariance},
    sub,
};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, GeometryError3, SharedFace3, Tensor3, Vec3,
        fit::{CUBIC_TERMS3, FitError3},
        operator_mesh::{MetricRadius3, MetricSupport3, OperatorMesh3},
    },
};

/// Central surface moments in the canonical face chart. The ten third
/// moments follow the unscaled monomials in `CUBIC_TERMS3`.
#[derive(Clone, Copy, Debug)]
pub struct CubicFaceMoments3 {
    pub covariance: Tensor3,
    pub third: [f64; 10],
}

impl CubicFaceMoments3 {
    pub fn from_face(face: &SharedFace3) -> Result<Self, GeometryError3> {
        Ok(Self {
            covariance: face.covariance()?,
            third: face.central_third_moments()?,
        })
    }

    pub(super) fn validate_third(&self, normal: Vec3) -> Result<(), FitError3> {
        if self.third.iter().any(|x| !x.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        let length2 = self
            .covariance
            .iter()
            .flatten()
            .map(|x| x.abs())
            .fold(0., f64::max);
        let scale = self
            .third
            .iter()
            .map(|x| x.abs())
            .fold(length2 * length2.sqrt(), f64::max);
        if !scale.is_finite() {
            return Err(FitError3::InvalidSample);
        }
        if scale == 0. {
            return Ok(());
        }
        let mut tensor = [[[0.; 3]; 3]; 3];
        for ([i, j, k], value) in CUBIC_TERMS3.into_iter().zip(self.third) {
            for [a, b, c] in [
                [i, j, k],
                [i, k, j],
                [j, i, k],
                [j, k, i],
                [k, i, j],
                [k, j, i],
            ] {
                tensor[a][b][c] = value / scale;
            }
        }
        if tensor
            .into_iter()
            .flatten()
            .any(|row| dot(row, normal).abs() > 1e-9)
        {
            return Err(FitError3::InvalidSample);
        }
        Ok(())
    }

    pub(super) fn basis(&self, d: Vec3) -> [f64; 20] {
        let c = &self.covariance;
        let mut out = [0.; 20];
        out[..10].copy_from_slice(&face_basis(d, c));
        for (row, ([i, j, k], m)) in out[10..]
            .iter_mut()
            .zip(CUBIC_TERMS3.into_iter().zip(self.third))
        {
            *row = d[i] * d[j] * d[k] + d[i] * c[j][k] + d[j] * c[i][k] + d[k] * c[i][j] + m;
        }
        out
    }
}

pub(super) fn metric_jets(
    mesh: &OperatorMesh3,
    samples: &[Vec3],
    radius: MetricRadius3,
) -> Result<Vec<[[f64; 20]; 3]>, FitError3> {
    let support = MetricSupport3::with_radius(mesh, radius)?;
    parallel::map(mesh.cells().len(), |i| {
        let fit = support.fit_cubic(i)?;
        let apply = |k| {
            fit.fit.apply_cubic(
                &fit.owners
                    .iter()
                    .map(|&j| samples[j][k])
                    .collect::<Vec<_>>(),
            )
        };
        Ok([apply(0)?, apply(1)?, apply(2)?])
    })
    .into_iter()
    .collect()
}

/// Recover cubic point polynomials and take one potential average per shared
/// face. Opposite incidences use one extensive Stokes exchange. This map
/// returns the fluctuating cell-average field on a static periodic epoch.
pub fn periodic_metric_cubic_curl(
    mesh: &OperatorMesh3,
    moments: &[CubicFaceMoments3],
    samples: &[Vec3],
    radius: MetricRadius3,
) -> Result<Vec<Vec3>, FitError3> {
    if mesh.domain().boundary != Boundary3::Periodic {
        return Err(FitError3::UnsupportedBoundary);
    }
    if moments.len() != mesh.faces().len()
        || samples.len() != mesh.cells().len()
        || samples.iter().flatten().any(|x| !x.is_finite())
    {
        return Err(FitError3::InvalidSample);
    }
    for (moment, f) in moments.iter().zip(mesh.faces()) {
        validate_face_covariance(&moment.covariance, f)?;
        moment.validate_third(f.normal)?;
    }
    let jets = metric_jets(mesh, samples, radius)?;
    let face_values = parallel::map(mesh.faces().len(), |j| {
        let f = &mesh.faces()[j];
        let r = f.right.expect("validated periodic face");
        let bl = moments[j].basis(sub(f.centroid, mesh.cells()[f.left].centroid));
        let br = moments[j].basis(sub(f.centroid, mesh.lifted(r, f.right_image)));
        let evaluate =
            |c: &[f64; 20], b: &[f64; 20]| c.iter().zip(b).map(|(x, y)| x * y).sum::<f64>();
        std::array::from_fn(|k| {
            0.5 * evaluate(&jets[f.left][k], &bl) + 0.5 * evaluate(&jets[r][k], &br)
        })
    });
    if face_values.iter().flatten().any(|x| !x.is_finite()) {
        return Err(FitError3::NonFinite);
    }
    accumulate_face_potential(mesh, face_values)
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3};

    #[test]
    fn shifted_cubic_moments_match_unit_triangle_integrals() {
        let mut third = [0.; 10];
        third[0] = 1. / 135.;
        third[1] = -1. / 270.;
        third[3] = -1. / 270.;
        third[6] = 1. / 135.;
        let moment = CubicFaceMoments3 {
            covariance: [
                [1. / 18., -1. / 36., 0.],
                [-1. / 36., 1. / 18., 0.],
                [0.; 3],
            ],
            third,
        };
        let d = [1. / 3., 1. / 3., 0.];
        let b = moment.basis(d);
        for (k, [i, j, l]) in CUBIC_TERMS3.into_iter().enumerate() {
            let z = [i, j, l].contains(&2);
            let exact = if z {
                0.
            } else if i == l {
                1. / 10.
            } else {
                1. / 30.
            };
            assert!((b[10 + k] - exact).abs() < 1e-15, "term {k}");
        }
        assert!(moment.validate_third([0., 0., 1.]).is_ok());
        let mut invalid = moment;
        invalid.third[2] = 1. / 135.;
        assert!(matches!(
            invalid.validate_third([0., 0., 1.]),
            Err(FitError3::InvalidSample)
        ));
    }

    #[test]
    fn cubic_metric_curl_preserves_periodic_mean_and_constants() {
        let rows: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(19, i, Image3::ZERO).owner,
                position: [i / 9, i / 3 % 3, i % 3].map(|j| (j as f64 + 0.5) / 3.),
                winding: Image3::ZERO,
            })
            .collect();
        let geometry = HalfSpaceOracle3::build(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &rows,
        )
        .unwrap();
        let mesh = OperatorMesh3::from_validated(&geometry).unwrap();
        let moments: Vec<_> = geometry
            .faces()
            .iter()
            .map(|f| CubicFaceMoments3 {
                covariance: f.covariance().unwrap(),
                third: [0.; 10],
            })
            .collect();
        let radius = MetricRadius3::TwoAndAHalfWidths;
        let constant =
            periodic_metric_cubic_curl(&mesh, &moments, &[[0.25, -0.5, 0.125]; 27], radius)
                .unwrap();
        assert!(constant.iter().flatten().all(|v| v.abs() < 2e-12));
        let samples: Vec<_> = (0..27)
            .map(|i| [i % 5, (i + 2) % 7, (i * i) % 13].map(|x| (x as f64 - 2.) / 16.))
            .collect();
        let field = periodic_metric_cubic_curl(&mesh, &moments, &samples, radius).unwrap();
        assert!(field.iter().flatten().any(|v| v.abs() > 0.01));
        for k in 0..3 {
            let signed: f64 = mesh
                .cells()
                .iter()
                .zip(&field)
                .map(|(c, b)| c.volume * b[k])
                .sum();
            assert!(signed.abs() < 2e-13);
        }
    }
}
