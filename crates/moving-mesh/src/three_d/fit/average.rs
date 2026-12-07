//! Quadratic reconstruction of cell averages with a fixed mean in the owner.
use super::{B, FitError3, FitOrder3, PointFit3, Qr, Tensor3, Vec3, length};

const SECOND: [(usize, usize); 6] = [(0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2)];

fn mean_quadratic_terms(d: Vec3, covariance: Tensor3, owner: Tensor3) -> [f64; 6] {
    SECOND.map(|(i, j)| {
        let symmetry = if i == j { 0.5 } else { 1. };
        symmetry * (d[i] * d[j] + (covariance[i][j] - owner[i][j]))
    })
}

pub struct CellAverageFit3 {
    covariance: Tensor3,
    coefficients: Vec<Vec<f64>>,
}

pub struct CellAveragePolynomial3<const N: usize> {
    mean: [f64; N],
    covariance: Tensor3,
    coefficients: [[f64; N]; 9],
}

impl CellAverageFit3 {
    /// Each row specifies a centroid displacement and a volume covariance in
    /// physical units. Rows and supplied averages must have the same ordering.
    pub fn build(
        volume: f64,
        covariance: Tensor3,
        samples: &[(Vec3, Tensor3)],
    ) -> Result<Self, FitError3> {
        if !volume.is_normal() || volume <= 0. {
            return Err(FitError3::InvalidVolume);
        }
        if samples.len() <= 9 {
            return Err(FitError3::InsufficientSamples);
        }
        if samples.len() > 4096 {
            return Err(FitError3::SampleLimit);
        }
        if !covariance.iter().flatten().all(|v| v.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        let h = volume.cbrt();
        let hb = B::cbrt(volume);
        let h2 = h * h;
        let h2b = hb.mul(hb);
        let mut a: Vec<_> = (0..9).map(|_| Vec::with_capacity(samples.len())).collect();
        let mut ab: Vec<_> = (0..9).map(|_| Vec::with_capacity(samples.len())).collect();
        let mut weights = Vec::with_capacity(samples.len());
        for (offset, sample_covariance) in samples {
            if !offset
                .iter()
                .chain(sample_covariance.iter().flatten())
                .all(|v| v.is_finite())
            {
                return Err(FitError3::InvalidSample);
            }
            let distance = length(offset);
            let weight = (1. / distance).sqrt();
            if !weight.is_finite() || weight <= 0. {
                return Err(FitError3::InvalidSample);
            }
            weights.push(weight);
            let bounds = offset.map(B::point);
            let wb = B::point(1.).div(B::norm(&bounds)).sqrt();
            let d = offset.map(|v| v / h);
            let db = bounds.map(|v| v.div(hb));
            for k in 0..3 {
                a[k].push(weight * d[k]);
                ab[k].push(wb.mul(db[k]));
            }
            for (k, (i, j)) in SECOND.into_iter().enumerate() {
                let symmetry = if i == j { 0.5 } else { 1. };
                let s = sample_covariance[i][j];
                let c = covariance[i][j];
                let entry = d[i] * d[j] + (s - c) / h2;
                let bound = db[i].mul(db[j]).add(B::point(s).sub(B::point(c)).div(h2b));
                a[k + 3].push(weight * symmetry * entry);
                ab[k + 3].push(wb.mul(B::point(symmetry)).mul(bound));
            }
        }
        let mut coefficients = Qr::build(a, ab, &weights)?.map;
        for (k, row) in coefficients.iter_mut().enumerate() {
            let scale = if k < 3 { h } else { h2 };
            for entry in row {
                *entry /= scale;
                if !entry.is_finite() {
                    return Err(FitError3::NonFinite);
                }
            }
        }
        Ok(Self {
            covariance,
            coefficients,
        })
    }

    pub fn reconstruct<const N: usize>(
        &self,
        mean: [f64; N],
        averages: &[[f64; N]],
    ) -> Result<CellAveragePolynomial3<N>, FitError3> {
        if averages.len() != self.coefficients[0].len()
            || !mean
                .iter()
                .chain(averages.iter().flatten())
                .all(|v| v.is_finite())
        {
            return Err(FitError3::InvalidSample);
        }
        let coefficients = std::array::from_fn(|k| {
            std::array::from_fn(|j| {
                self.coefficients[k]
                    .iter()
                    .zip(averages)
                    .map(|(a, value)| a * (value[j] - mean[j]))
                    .sum()
            })
        });
        if !coefficients.iter().flatten().all(|v: &f64| v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(CellAveragePolynomial3 {
            mean,
            covariance: self.covariance,
            coefficients,
        })
    }
}

impl<const N: usize> CellAveragePolynomial3<N> {
    /// Replace the gradient using a linear stencil after removing the
    /// wide fit's curvature from each neighbour's cell average.
    pub fn refit_gradient(
        &mut self,
        linear: &PointFit3,
        samples: &[([f64; N], Tensor3)],
    ) -> Result<(), FitError3> {
        let gradient = self.refitted_gradient(linear, samples)?;
        self.coefficients[..3].copy_from_slice(&gradient);
        Ok(())
    }

    /// Keep the owner mean and wide Hessian and average the two gradients.
    pub fn average_refitted_gradient(
        &mut self,
        linear: &PointFit3,
        samples: &[([f64; N], Tensor3)],
    ) -> Result<(), FitError3> {
        let gradient = self.refitted_gradient(linear, samples)?;
        for (wide, local) in self.coefficients[..3].iter_mut().zip(gradient) {
            for (w, l) in wide.iter_mut().zip(local) {
                *w = 0.5 * *w + 0.5 * l;
            }
        }
        Ok(())
    }

    /// Install the compact gradient and return the wide gradient minus the refit.
    /// Both polynomials use the same owner mean, covariance and curvature.
    pub fn refit_gradient_with_difference(
        &mut self,
        linear: &PointFit3,
        samples: &[([f64; N], Tensor3)],
    ) -> Result<[[f64; N]; 3], FitError3> {
        let gradient = self.refitted_gradient(linear, samples)?;
        let difference: [[f64; N]; 3] = std::array::from_fn(|axis| {
            std::array::from_fn(|k| self.coefficients[axis][k] - gradient[axis][k])
        });
        if !difference.iter().flatten().all(|v| v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        self.coefficients[..3].copy_from_slice(&gradient);
        Ok(difference)
    }

    fn refitted_gradient(
        &self,
        linear: &PointFit3,
        samples: &[([f64; N], Tensor3)],
    ) -> Result<[[f64; N]; 3], FitError3> {
        if linear.order != FitOrder3::Linear || samples.len() != linear.samples().len() {
            return Err(FitError3::InvalidSample);
        }
        let corrected: Vec<[f64; N]> = linear
            .samples()
            .iter()
            .zip(samples)
            .map(|(row, &(average, covariance))| {
                let moments = mean_quadratic_terms(row.displacement, covariance, self.covariance);
                std::array::from_fn(|k| {
                    average[k]
                        - self.mean[k]
                        - moments
                            .iter()
                            .zip(&self.coefficients[3..])
                            .map(|(m, h)| m * h[k])
                            .sum::<f64>()
                })
            })
            .collect();
        if !corrected.iter().flatten().all(|v| v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        let base = corrected[0];
        let gradient: [[f64; N]; 3] = std::array::from_fn(|i| {
            std::array::from_fn(|k| {
                linear.coefficients()[i + 1]
                    .iter()
                    .zip(&corrected)
                    .map(|(w, q)| w * (q[k] - base[k]))
                    .sum()
            })
        });
        if !gradient.iter().flatten().all(|v| v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(gradient)
    }

    /// Average on a face or another region with this centroid displacement
    /// and central covariance. Zero displacement and the owner covariance
    /// give exactly the prescribed owner mean.
    pub fn average(&self, displacement: Vec3, covariance: Tensor3) -> Result<[f64; N], FitError3> {
        let mut row = [0.; 9];
        row[..3].copy_from_slice(&displacement);
        row[3..].copy_from_slice(&mean_quadratic_terms(
            displacement,
            covariance,
            self.covariance,
        ));
        let value = std::array::from_fn(|k| {
            self.mean[k]
                + row
                    .iter()
                    .zip(&self.coefficients)
                    .map(|(r, c)| r * c[k])
                    .sum::<f64>()
        });
        if !value.iter().all(|v| v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(value)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{
        Image3,
        fit::{SampleKey3, StencilSample3},
    };

    #[test]
    fn varying_source_covariances_reproduce_quadratic_face_averages() {
        let evaluate = |[x, y, z]: [f64; 3], c: Tensor3| {
            let xy = x * y + c[0][1];
            let xz = x * z + c[0][2];
            let yz = y * z + c[1][2];
            [
                1. + 2. * x - y + z * 0.25 + 4. * (x * x + c[0][0]) - (z * z + c[2][2]) + xy
                    - 2. * yz,
                2. - 3. * z + 2. * xz + 0.5 * (y * y + c[1][1]),
            ]
        };
        let cov = |s: f64| {
            [
                [0.08 + s, 0.01 * s, 0.],
                [0.01 * s, 0.03 + 2. * s, 0.],
                [0., 0., 0.06 + 3. * s],
            ]
        };
        let center = cov(0.);
        let mut samples = Vec::new();
        for x in -1..=1 {
            for y in -1..=1 {
                for z in -1..=1 {
                    if [x, y, z] != [0; 3] {
                        let offset = [x, y, z].map(f64::from);
                        samples.push((offset, cov(0.002 * f64::from(x + 2 * y + 3 * z))));
                    }
                }
            }
        }
        let values = samples
            .iter()
            .map(|&(d, c)| evaluate(d, c))
            .collect::<Vec<_>>();
        let mean = evaluate([0.; 3], center);
        let fit = CellAverageFit3::build(1., center, &samples).unwrap();
        let mut poly = fit.reconstruct(mean, &values).unwrap();
        let check_faces = |poly: &CellAveragePolynomial3<2>| {
            assert_eq!(poly.average([0.; 3], center).unwrap(), mean);
            for d in [[0.5, 0.1, -0.07], [0.09, -0.5, 0.31]] {
                let surface = [[0., 0., 0.], [0., 0.07, 0.03], [0., 0.03, 0.12]];
                let value = poly.average(d, surface).unwrap();
                assert!(
                    value
                        .iter()
                        .zip(evaluate(d, surface))
                        .all(|(a, b)| (a - b).abs() <= 3e-14)
                );
            }
        };
        check_faces(&poly);
        let (one_ring, rows): (Vec<_>, Vec<_>) = samples
            .iter()
            .enumerate()
            .filter(|&(_, (d, _))| d.iter().map(|x| x.abs()).sum::<f64>() == 1.)
            .map(|(i, &(d, c))| {
                (
                    StencilSample3 {
                        key: SampleKey3::from_words(0, i as u64, Image3::ZERO),
                        displacement: d,
                        face_area: Some(1.),
                    },
                    (evaluate(d, c), c),
                )
            })
            .unzip();
        let linear = PointFit3::build(FitOrder3::Linear, 1., one_ring).unwrap();
        let uncorrected_covariance: Vec<_> = rows.iter().map(|&(v, _)| (v, center)).collect();
        poly.refit_gradient(&linear, &uncorrected_covariance)
            .unwrap();
        let d = [0.5, 0., 0.];
        let wrong = poly.average(d, center).unwrap();
        assert!((wrong[0] - evaluate(d, center)[0]).abs() > 1e-4);
        poly.refit_gradient(&linear, &rows).unwrap();
        check_faces(&poly);
        assert!(fit.reconstruct(mean, &values[..25]).is_err());
    }
}
