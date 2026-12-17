//! Derivatives of polynomial fit weights with respect to the sample geometry.
use super::{CUBIC_TERMS3, FitError3, PointFit3, Vec3, basis, length};

fn inner<const N: usize>(a: &[f64; N], b: &[f64; N]) -> f64 {
    a.iter().zip(b).map(|(a, b)| a * b).sum()
}

struct SampleRate<const N: usize> {
    x: [f64; N],
    dx: [f64; N],
    w: f64,
    dw: f64,
}

/// Geometry-dependent part of the quadratic weight derivative at one
/// prescribed velocity. Face bases and their derivatives remain independent.
pub struct QuadraticSampleRates3<'a> {
    fit: &'a PointFit3,
    rows: Vec<SampleRate<10>>,
    volume_rate: f64,
}

impl QuadraticSampleRates3<'_> {
    /// Evaluate the derivative for one physical basis on this same fit.
    pub fn evaluate(&self, basis: [f64; 10], rate: [f64; 10]) -> Result<Vec<f64>, FitError3> {
        self.fit
            .prepared_weight_rate(&self.rows, self.volume_rate, basis, rate)
    }
}

impl PointFit3 {
    /// Bind the sample velocities and Vdot/V once for multiple evaluations.
    pub fn quadratic_sample_rates(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
    ) -> Result<QuadraticSampleRates3<'_>, FitError3> {
        Ok(QuadraticSampleRates3 {
            fit: self,
            rows: self.sample_rates(relative_velocities, relative_volume_rate)?,
            volume_rate: relative_volume_rate,
        })
    }

    // Solve XᵀWX z = rhs through the existing scaled, pivoted QR. The
    // returned vector and rhs both belong to the unnormalized polynomial basis.
    fn solve_dual<const N: usize>(&self, rhs: [f64; N]) -> [f64; N] {
        let p = &self.quality.permutation;
        let scales = &self.quality.scales;
        let r = &self.triangular;
        let mut v = [0.; N];
        for (k, &column) in p.iter().enumerate() {
            let previous: f64 = v[..k].iter().zip(r).map(|(v, row)| v * row[k]).sum();
            v[k] = (rhs[column] / scales[column] - previous) / r[k][k];
        }
        let mut out = [0.; N];
        for (k, &column) in p.iter().enumerate().rev() {
            let upper: f64 = r[k][k + 1..]
                .iter()
                .zip(&v[k + 1..])
                .map(|(r, v)| r * v)
                .sum();
            v[k] = (v[k] - upper) / r[k][k];
            out[column] = v[k] / scales[column];
        }
        out
    }

    fn sample_rates<const N: usize>(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
    ) -> Result<Vec<SampleRate<N>>, FitError3> {
        if self.order.columns() != N
            || relative_velocities.len() != self.samples.len()
            || !relative_volume_rate.is_finite()
            || !relative_velocities.iter().flatten().all(|v| v.is_finite())
        {
            return Err(FitError3::InvalidSample);
        }
        let h = self.quality.h;
        let dilation = relative_volume_rate / 3.;
        let rows: Vec<_> = self
            .samples
            .iter()
            .zip(relative_velocities)
            .zip(&self.weights)
            .map(|((s, v), sw)| {
                let d = s.displacement;
                let u = d.map(|d| d / h);
                let [x, y, z] = u;
                let du = std::array::from_fn(|k| v[k] / h - u[k] * dilation);
                let [vx, vy, vz] = du;
                let w = sw * sw;
                let dw = if let Some(radius_factor) = self.metric_radius_factor {
                    // q=|d/h|²/radius_factor², w=(1-q)^4. Differentiate
                    // the zero-extended weight without dividing by the cutoff gap.
                    let dq = (x * vx + y * vy + z * vz) / (0.5 * radius_factor.powi(2));
                    -4. * sw * sw.sqrt() * dq
                } else {
                    let radius = length(&d);
                    let log_weight_rate: f64 = d
                        .iter()
                        .zip(v)
                        .map(|(d, v)| -(d / radius) * (v / radius))
                        .sum();
                    w * log_weight_rate
                };
                let mut terms = [0.; N];
                let mut rates = [0.; N];
                terms[..10].copy_from_slice(&basis(u));
                rates[..10].copy_from_slice(&[
                    0.,
                    vx,
                    vy,
                    vz,
                    x * vx,
                    y * vy,
                    z * vz,
                    vx * y + x * vy,
                    vx * z + x * vz,
                    vy * z + y * vz,
                ]);
                for ((term, rate), [i, j, k]) in terms[10..]
                    .iter_mut()
                    .zip(&mut rates[10..])
                    .zip(CUBIC_TERMS3)
                {
                    *term = u[i] * u[j] * u[k];
                    *rate = du[i] * u[j] * u[k] + u[i] * du[j] * u[k] + u[i] * u[j] * du[k];
                }
                SampleRate {
                    x: terms,
                    dx: rates,
                    w,
                    dw,
                }
            })
            .collect();
        Ok(rows)
    }

    fn dual_rate<const N: usize>(
        &self,
        rows: &[SampleRate<N>],
        select: [f64; N],
        select_rate: [f64; N],
    ) -> Vec<f64> {
        let z = self.solve_dual(select);
        // N z' = select' - N' z. Apply both X' terms as well as W' directly
        // to z, including the residual contribution for non-polynomial data.
        let mut rhs = select_rate;
        for r in rows {
            let xz = inner(&r.x, &z);
            let factor = r.dw * xz + r.w * inner(&r.dx, &z);
            for (j, v) in rhs.iter_mut().enumerate() {
                *v -= r.dx[j] * r.w * xz + r.x[j] * factor;
            }
        }
        let dz = self.solve_dual(rhs);
        rows.iter()
            .map(|r| r.dw * inner(&r.x, &z) + r.w * (inner(&r.dx, &z) + inner(&r.x, &dz)))
            .collect()
    }

    /// Differentiate an evaluation row on physical coefficients in this fit's
    /// public basis order. The value and its derivative act on sample-minus-
    /// baseline values. A physical constant term is restored by the caller.
    pub fn quadratic_evaluation_weight_rate(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
        physical_basis: [f64; 10],
        physical_basis_rate: [f64; 10],
    ) -> Result<Vec<f64>, FitError3> {
        self.evaluation_weight_rate(
            relative_velocities,
            relative_volume_rate,
            physical_basis,
            physical_basis_rate,
        )
    }

    /// Differentiate an evaluation row of the cubic fit at fixed sample values.
    /// The physical basis and its rate use the same coefficient order as
    /// apply_cubic. Supply centroid-relative sample velocities and Vdot/V.
    /// The returned weights act on sample-minus-baseline values.
    pub fn cubic_evaluation_weight_rate(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
        physical_basis: [f64; 20],
        physical_basis_rate: [f64; 20],
    ) -> Result<Vec<f64>, FitError3> {
        self.evaluation_weight_rate(
            relative_velocities,
            relative_volume_rate,
            physical_basis,
            physical_basis_rate,
        )
    }

    fn evaluation_weight_rate<const N: usize>(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
        physical_basis: [f64; N],
        physical_basis_rate: [f64; N],
    ) -> Result<Vec<f64>, FitError3> {
        let rows = self.sample_rates(relative_velocities, relative_volume_rate)?;
        self.prepared_weight_rate(
            &rows,
            relative_volume_rate,
            physical_basis,
            physical_basis_rate,
        )
    }

    fn prepared_weight_rate<const N: usize>(
        &self,
        rows: &[SampleRate<N>],
        relative_volume_rate: f64,
        physical_basis: [f64; N],
        physical_basis_rate: [f64; N],
    ) -> Result<Vec<f64>, FitError3> {
        let h = self.quality.h;
        let mut select = physical_basis;
        let mut rate = physical_basis_rate;
        for (i, (value, derivative)) in select.iter_mut().zip(&mut rate).enumerate() {
            let degree = match i {
                0 => 0,
                1..=3 => 1,
                4..=9 => 2,
                _ => 3,
            };
            let scale = h.powi(degree);
            *value /= scale;
            *derivative = (*derivative
                - physical_basis[i] * f64::from(degree) * relative_volume_rate / 3.)
                / scale;
        }
        let out = self.dual_rate(rows, select, rate);
        if out.iter().all(|v| v.is_finite()) {
            Ok(out)
        } else {
            Err(FitError3::NonFinite)
        }
    }

    /// For each sorted owner/image sample, return the time derivative of its
    /// three physical gradient coefficients, acting on sample-minus-baseline
    /// values. Supply centroid-relative velocities and Vdot/V at this epoch.
    pub fn quadratic_gradient_rate(
        &self,
        relative_velocities: &[Vec3],
        relative_volume_rate: f64,
    ) -> Result<Vec<Vec3>, FitError3> {
        let rows = self.sample_rates(relative_velocities, relative_volume_rate)?;
        let h = self.quality.h;
        let dilation = relative_volume_rate / 3.;
        let mut result = vec![[0.; 3]; rows.len()];
        for axis in 0..3 {
            let mut select = [0.; 10];
            select[1 + axis] = 1.;
            let rates = self.dual_rate(&rows, select, [0.; 10]);
            for (j, (gradient, derivative)) in result.iter_mut().zip(rates).enumerate() {
                gradient[axis] = derivative / h - dilation * self.map[axis + 1][j];
            }
        }
        if result.iter().flatten().all(|v| v.is_finite()) {
            Ok(result)
        } else {
            Err(FitError3::NonFinite)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{
        Image3,
        fit::{FitOrder3, SampleKey3, StencilSample3},
    };
    use std::collections::BTreeMap;

    fn point_basis(t: f64) -> [f64; 20] {
        let d = [0.125 - t / 16., -0.3125 + t / 8., 0.1875 + t / 4.];
        let mut terms = [0.; 20];
        terms[..10].copy_from_slice(&basis(d));
        for (term, [i, j, k]) in terms[10..].iter_mut().zip(CUBIC_TERMS3) {
            *term = d[i] * d[j] * d[k];
        }
        terms
    }

    fn rebuild(t: f64) -> (PointFit3, Vec<f64>, Vec<Vec3>) {
        let width = 1. + t / 16.;
        let radius = 2.5;
        let mut rows = Vec::new();
        let mut gaps = BTreeMap::new();
        let mut values = Vec::new();
        let mut speeds = Vec::new();
        for index in 0..65 {
            let key = SampleKey3::from_words(37, index, Image3::ZERO);
            let (origin, speed) = if index == 64 {
                ([radius, 0., 0.], [1., 0., 0.])
            } else {
                (
                    [index / 16, index / 4 % 4, index % 4].map(|i| (i as f64 - 1.5) * 0.5),
                    [11, 13, 17].map(|k| (((k * index + 3) % 19) as f64 - 9.) / 32.),
                )
            };
            let displacement = std::array::from_fn(|k| origin[k] + t * speed[k]);
            let q = displacement.iter().map(|x| x * x).sum::<f64>() / (radius * width).powi(2);
            if q < 1. {
                rows.push(StencilSample3 {
                    key,
                    displacement,
                    face_area: None,
                });
                gaps.insert(key, 1. - q);
                values.push(((index * index + 5 * index) % 41) as f64 / 16. - 1.);
                speeds.push(speed);
            }
        }
        let fit =
            PointFit3::metric_polynomial(FitOrder3::Cubic, width.powi(3), rows, &gaps, radius)
                .unwrap();
        (fit, values, speeds)
    }

    #[test]
    fn quadratic_rates_share_only_sample_motion() {
        let (cubic, _, mut speeds) = rebuild(0.);
        let fit = PointFit3::build(FitOrder3::Quadratic, 1., cubic.samples().to_vec()).unwrap();
        assert!(cubic.quadratic_sample_rates(&speeds, 0.).is_err());
        assert!(fit.quadratic_sample_rates(&speeds[1..], 0.).is_err());
        assert!(fit.quadratic_sample_rates(&speeds, f64::NAN).is_err());
        let volume_rate = 3. / 16.;
        let first = fit.quadratic_sample_rates(&speeds, volume_rate).unwrap();
        for t in [-0.5, 0., 0.125] {
            let b = point_basis(t)[..10].try_into().unwrap();
            let db = std::array::from_fn(|i| (i as f64 - 2.) / 8.);
            let direct = fit
                .quadratic_evaluation_weight_rate(&speeds, volume_rate, b, db)
                .unwrap();
            let bits = |v: Vec<f64>| v.into_iter().map(f64::to_bits).collect::<Vec<_>>();
            assert_eq!(bits(first.evaluate(b, db).unwrap()), bits(direct));
        }
        let b = point_basis(0.)[..10].try_into().unwrap();
        speeds[0][1] += 0.25;
        let changed = fit.quadratic_sample_rates(&speeds, volume_rate).unwrap();
        assert_ne!(
            first.evaluate(b, [0.; 10]).unwrap(),
            changed.evaluate(b, [0.; 10]).unwrap()
        );
        assert!(first.evaluate([f64::NAN; 10], [0.; 10]).is_err());
    }

    #[test]
    fn cubic_evaluation_tangent_matches_moving_metric_rebuild_at_finer_offsets() {
        let (fit, values, speeds) = rebuild(0.);
        let select = point_basis(0.);
        let [m2, m1, p1, p2] = [-0.25, -0.125, 0.125, 0.25].map(point_basis);
        // The centered four-point derivative is exact for every cubic term.
        let rate = std::array::from_fn(|i| (8. * (p1[i] - m1[i]) - (p2[i] - m2[i])) / 1.5);
        let weights = fit
            .cubic_evaluation_weight_rate(&speeds, 3. / 16., select, rate)
            .unwrap();
        let tangent = weights
            .iter()
            .zip(&values)
            .map(|(w, y)| w * (y - values[0]))
            .sum::<f64>();
        assert_eq!(fit.samples().len(), 64);
        assert!(tangent.abs() > 1e-3);
        let evaluated = |t| {
            let (fit, values, _) = rebuild(t);
            assert_eq!(fit.samples().len(), if t < 0. { 65 } else { 64 });
            inner(&fit.apply_cubic(&values).unwrap(), &point_basis(t))
        };
        let errors = [
            1. / 128.,
            1. / 256.,
            1. / 512.,
            1. / 1024.,
            1. / 2048.,
            1. / 4096.,
            1. / 8192.,
        ]
        .map(|h| {
            let centered = (evaluated(h) - evaluated(-h)) / (2. * h);
            (centered - tangent).abs()
        });
        println!("Cubic fit derivative finite-difference errors: {errors:?}");
        assert!(errors[6] < 2e-7, "{errors:?}");
        assert!(errors.windows(2).all(|p| p[0] > 3.5 * p[1]), "{errors:?}");
    }
}
