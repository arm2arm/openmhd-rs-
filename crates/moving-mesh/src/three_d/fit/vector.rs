//! Evaluate the three components of a quadratic point fit on the same samples.
use super::{FitError3, FitOrder3, PointFit3, ScalarJet3, Vec3, basis};

impl PointFit3 {
    /// Samples follow the full owner and periodic image order of `samples()`.
    /// Each component uses the scalar accumulation order, including its
    /// baseline, the weighted residual and the sign of a sum of signed zeros.
    pub fn apply_quadratic_vector(&self, values: &[Vec3]) -> Result<[ScalarJet3; 3], FitError3> {
        if self.order != FitOrder3::Quadratic
            || self.map.len() != 10
            || values.len() != self.samples.len()
        {
            return Err(FitError3::InvalidSample);
        }
        let base = values[0];
        if values.iter().flatten().any(|q| !q.is_finite()) {
            // A previous component might overflow before the invalid one.
            // Retain the scalar error precedence on this exceptional path.
            let apply = |k: usize| self.apply(&values.iter().map(|q| q[k]).collect::<Vec<_>>());
            return Ok([apply(0)?, apply(1)?, apply(2)?]);
        }
        let zero = [std::iter::empty::<f64>().sum::<f64>(); 3];
        let mut c = [zero; 10];
        for (sum, row) in c.iter_mut().zip(&self.map) {
            for (&a, q) in row.iter().zip(values) {
                for k in 0..3 {
                    sum[k] += a * (q[k] - base[k]);
                }
            }
        }
        let mut residual = [0.; 3];
        let mut sum_w = 0.;
        for ((sample, q), &sw) in self.samples.iter().zip(values).zip(&self.weights) {
            let mut prediction = zero;
            for (x, v) in basis(sample.displacement).into_iter().zip(&c) {
                for k in 0..3 {
                    prediction[k] += x * v[k];
                }
            }
            for k in 0..3 {
                let r = (q[k] - base[k]) - prediction[k];
                residual[k] += (sw * r).powi(2);
            }
            sum_w += sw * sw;
        }
        let component = |k: usize| {
            let value = base[k] + c[0][k];
            let rms = (residual[k] / sum_w).sqrt();
            if !value.is_finite() || !rms.is_finite() || c.iter().any(|v| !v[k].is_finite()) {
                return Err(FitError3::NonFinite);
            }
            Ok(ScalarJet3 {
                value,
                gradient: [c[1][k], c[2][k], c[3][k]],
                hessian: Some([
                    [c[4][k], c[7][k], c[8][k]],
                    [c[7][k], c[5][k], c[9][k]],
                    [c[8][k], c[9][k], c[6][k]],
                ]),
                weighted_rms_residual: rms,
            })
        };
        Ok([component(0)?, component(1)?, component(2)?])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{
        Image3,
        fit::{SampleKey3, StencilSample3},
    };

    fn stencil(order: FitOrder3) -> Result<PointFit3, FitError3> {
        let samples = (0..27u64)
            .rev()
            .filter(|&i| i != 13)
            .map(|i| {
                let d = [i % 3, i / 3 % 3, i / 9].map(|a| a as f64 - 1.);
                StencilSample3 {
                    key: SampleKey3::from_words(9, i, Image3::ZERO),
                    displacement: [d[0] + 0.0625 * d[1], d[1] - 0.03125 * d[2], d[2]],
                    face_area: Some(1.),
                }
            })
            .collect();
        PointFit3::build(order, 1., samples)
    }

    fn bits(jet: ScalarJet3) -> Vec<u64> {
        [jet.value, jet.weighted_rms_residual]
            .into_iter()
            .chain(jet.gradient)
            .chain(jet.hessian.unwrap().into_iter().flatten())
            .map(f64::to_bits)
            .collect()
    }

    #[test]
    fn vector_fit_reproduces_scalar_values_derivatives_and_residual_bits() -> Result<(), FitError3>
    {
        let fit = stencil(FitOrder3::Quadratic)?;
        for phase in 0..4 {
            let data: Vec<_> = fit
                .samples()
                .iter()
                .enumerate()
                .map(|(i, s)| {
                    let [x, y, z] = s.displacement;
                    let t = i as f64 + 0.125;
                    match phase {
                        0 => [-0., 0., -0.],
                        1 => [x * y + z, 2. * z * z + x, x * x - y * y],
                        2 => [t.sin(), (t * 11.).cos(), t.sqrt()],
                        _ => [1e8 + t.sin(), 1e-105 * t.cos(), -1e5 + z * x],
                    }
                })
                .collect();
            let vector = fit.apply_quadratic_vector(&data)?;
            for (k, result) in vector.into_iter().enumerate() {
                let component: Vec<_> = data.iter().map(|q| q[k]).collect();
                assert_eq!(bits(result), bits(fit.apply(&component)?));
            }
        }
        Ok(())
    }

    #[test]
    fn vector_fit_compares_gathered_samples_in_owner_order() -> Result<(), FitError3> {
        use std::{hint::black_box, time::Instant};
        let fit = stencil(FitOrder3::Quadratic)?;
        let rows: Vec<_> = (0..23)
            .map(|i| {
                let x = i as f64 + 0.125;
                [x.sin(), x.cos(), x.sqrt()]
            })
            .collect();
        let indices: Vec<_> = (0..fit.samples().len())
            .map(|i| (i * 17) % rows.len())
            .collect();
        let evaluate = |vector: bool, data: &[Vec3]| -> Result<[ScalarJet3; 3], FitError3> {
            if vector {
                let samples: Vec<_> = indices.iter().map(|&i| data[i]).collect();
                fit.apply_quadratic_vector(&samples)
            } else {
                let scalar =
                    |k: usize| fit.apply(&indices.iter().map(|&i| data[i][k]).collect::<Vec<_>>());
                Ok([scalar(0)?, scalar(1)?, scalar(2)?])
            }
        };
        let expected = evaluate(false, &rows)?.map(bits);
        assert_eq!(evaluate(true, &rows)?.map(bits), expected);
        if std::env::var_os("OPENMHD_MEASURE_VECTOR_FIT").is_some() {
            for round in 0..12 {
                for vector in [round % 2 == 1, round % 2 == 0] {
                    let start = Instant::now();
                    for _ in 0..2048 {
                        black_box(evaluate(vector, black_box(&rows))?);
                    }
                    let ns = start.elapsed().as_nanos();
                    assert_eq!(evaluate(vector, &rows)?.map(bits), expected);
                    eprintln!(
                        "FITPAIR {} {round} {} 2048 {ns}",
                        indices.len(),
                        u8::from(vector)
                    );
                }
            }
        }
        Ok(())
    }

    #[test]
    fn vector_fit_rejects_bad_samples_and_keeps_scalar_error_order() -> Result<(), FitError3> {
        let fit = stencil(FitOrder3::Quadratic)?;
        let good = vec![[1.; 3]; fit.samples().len()];
        assert_eq!(
            fit.apply_quadratic_vector(&good[1..]).unwrap_err(),
            FitError3::InvalidSample
        );
        assert_eq!(
            stencil(FitOrder3::Linear)?
                .apply_quadratic_vector(&good)
                .unwrap_err(),
            FitError3::InvalidSample
        );
        for k in 0..3 {
            let mut rows = good.clone();
            rows[1][k] = f64::NAN;
            assert_eq!(
                fit.apply_quadratic_vector(&rows).unwrap_err(),
                FitError3::InvalidSample
            );
            rows[0][k] = f64::MAX;
            rows[1][k] = -f64::MAX;
            assert_eq!(
                fit.apply_quadratic_vector(&rows).unwrap_err(),
                FitError3::NonFinite
            );
        }
        let mut mixed = good.clone();
        mixed[0][0] = f64::MAX;
        mixed[1][0] = -f64::MAX;
        mixed[2][1] = f64::INFINITY;
        assert_eq!(
            fit.apply_quadratic_vector(&mixed).unwrap_err(),
            FitError3::NonFinite
        );
        fit.apply_quadratic_vector(&good)?;
        Ok(())
    }
}
