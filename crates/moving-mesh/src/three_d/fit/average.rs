//! Quadratic reconstruction of cell averages with a fixed mean in the owner.
use super::{B, FitError3, Qr, Tensor3, Vec3, length};

const SECOND: [(usize, usize); 6] = [(0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2)];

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
    /// Average on a face or another region with this centroid displacement
    /// and central covariance. Zero displacement and the owner covariance
    /// give exactly the prescribed owner mean.
    pub fn average(&self, displacement: Vec3, covariance: Tensor3) -> Result<[f64; N], FitError3> {
        let mut row = [0.; 9];
        row[..3].copy_from_slice(&displacement);
        for (k, (i, j)) in SECOND.into_iter().enumerate() {
            let symmetry = if i == j { 0.5 } else { 1. };
            row[k + 3] = symmetry
                * (displacement[i] * displacement[j] + (covariance[i][j] - self.covariance[i][j]));
        }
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
                        samples.push((offset, cov(0.002 * f64::from(x + 2 * y + 3 * z).abs())));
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
        let poly = fit.reconstruct(mean, &values).unwrap();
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
        assert!(fit.reconstruct(mean, &values[..25]).is_err());
    }
}
