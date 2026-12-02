//! A periodic cardinal cubic fitted to the time-zero centroid samples.
use crate::moving3::{Result, axpy};
use moving_mesh::{parallel, three_d::Vec3};

const TOLERANCE: f64 = 5e-12;

#[derive(Clone, Copy)]
struct Row {
    indices: [[usize; 4]; 3],
    weights: [[f64; 4]; 3],
}

fn kernel(distance: f64) -> f64 {
    let d = distance.abs();
    if d < 1. {
        (4. - 6. * d * d + 3. * d * d * d) / 6.
    } else {
        (2. - d).max(0.).powi(3) / 6.
    }
}

fn flat([i, j, k]: [usize; 3], n: usize) -> usize {
    (i * n + j) * n + k
}

impl Row {
    fn new(point: Vec3, n: usize) -> Self {
        let lattice = point.map(|x| x.rem_euclid(1.) * n as f64 - 0.5);
        let base = lattice.map(|x| x.floor() as i64 - 1);
        Self {
            indices: base
                .map(|b| std::array::from_fn(|j| (b + j as i64).rem_euclid(n as i64) as usize)),
            weights: std::array::from_fn(|axis| {
                std::array::from_fn(|j| kernel(lattice[axis] - (base[axis] + j as i64) as f64))
            }),
        }
    }

    fn apply(self, n: usize, coefficients: &[Vec3]) -> Vec3 {
        let mut value = [0.; 3];
        for (&i, &wi) in self.indices[0].iter().zip(&self.weights[0]) {
            for (&j, &wj) in self.indices[1].iter().zip(&self.weights[1]) {
                for (&k, &wk) in self.indices[2].iter().zip(&self.weights[2]) {
                    value = axpy(value, wi * wj * wk, coefficients[flat([i, j, k], n)]);
                }
            }
        }
        value
    }
}

/// Apply the separable inverse of (S^-1 + 4I + S)/6 at regular knots.
/// A rank-one correction closes each tridiagonal solve across the periodic seam.
struct RegularInverse {
    pivots: Vec<f64>,
    correction: Vec<Vec3>,
}

impl RegularInverse {
    fn new(n: usize) -> Self {
        let mut pivots = vec![4.; n];
        pivots[0] = 8.;
        pivots[n - 1] = 4.25;
        for i in 1..n {
            pivots[i] -= 1. / pivots[i - 1];
        }
        let mut correction = vec![[0.; 3]; n];
        correction[0] = [-4.; 3];
        correction[n - 1] = [1.; 3];
        Self::tridiagonal(&pivots, &mut correction);
        Self { pivots, correction }
    }

    fn tridiagonal(pivots: &[f64], line: &mut [Vec3]) {
        let last = line.len() - 1;
        for i in 1..=last {
            line[i] = axpy(line[i], -1. / pivots[i - 1], line[i - 1]);
        }
        line[last] = line[last].map(|x| x / pivots[last]);
        for i in (0..last).rev() {
            line[i] = std::array::from_fn(|k| (line[i][k] - line[i + 1][k]) / pivots[i]);
        }
    }

    fn invert(&self, n: usize, mut values: Vec<Vec3>) -> Vec<Vec3> {
        for (axis, [first, second]) in [[1, 2], [0, 2], [0, 1]].into_iter().enumerate() {
            let index = |line: usize, at: usize| {
                let mut coordinate = [0; 3];
                coordinate[axis] = at;
                coordinate[first] = line / n;
                coordinate[second] = line % n;
                flat(coordinate, n)
            };
            let lines = parallel::map(n * n, |line| {
                let mut rhs: Vec<_> = (0..n)
                    .map(|at| values[index(line, at)].map(|x| 6. * x))
                    .collect();
                Self::tridiagonal(&self.pivots, &mut rhs);
                let denominator = 1. + self.correction[0][0] - self.correction[n - 1][0] / 4.;
                let factor: Vec3 =
                    std::array::from_fn(|k| (rhs[0][k] - rhs[n - 1][k] / 4.) / denominator);
                for (u, z) in rhs.iter_mut().zip(&self.correction) {
                    for (k, x) in u.iter_mut().enumerate() {
                        *x -= factor[k] * z[k];
                    }
                }
                rhs
            });
            for (line, solved) in lines.into_iter().enumerate() {
                for (at, v) in solved.into_iter().enumerate() {
                    values[index(line, at)] = v;
                }
            }
        }
        values
    }
}

pub(super) struct Spline3 {
    n: usize,
    coefficients: Vec<Vec3>,
    pub iterations: usize,
    pub residual: f64,
}

impl Spline3 {
    pub fn fit(n: usize, points: &[Vec3], samples: &[Vec3]) -> Result<Self> {
        if !(4..=32).contains(&n)
            || points.len() != n.pow(3)
            || samples.len() != points.len()
            || points
                .iter()
                .chain(samples)
                .flatten()
                .any(|x| !x.is_finite())
        {
            return Err("invalid unit-box spline samples".into());
        }
        let mut ordered = vec![None; points.len()];
        for (&point, &value) in points.iter().zip(samples) {
            let cell = point.map(|x| ((x.rem_euclid(1.) * n as f64).floor() as usize) % n);
            if ordered[flat(cell, n)]
                .replace((Row::new(point, n), value))
                .is_some()
            {
                return Err("each initial lattice bin requires one centroid".into());
            }
        }
        let (rows, right): (Vec<_>, Vec<_>) = ordered
            .into_iter()
            .collect::<Option<Vec<_>>>()
            .ok_or("missing initial spline centroid")?
            .into_iter()
            .unzip();
        let limit = TOLERANCE * right.iter().flatten().map(|x| x.abs()).fold(0., f64::max);
        let inverse = RegularInverse::new(n);
        let mut coefficients = inverse.invert(n, right.clone());
        for iterations in 0..=80 {
            let difference = parallel::map(rows.len(), |i| {
                axpy(right[i], -1., rows[i].apply(n, &coefficients))
            });
            if difference.iter().flatten().any(|x| !x.is_finite()) {
                return Err("nonfinite spline residual".into());
            }
            let residual = difference
                .iter()
                .flatten()
                .map(|x| x.abs())
                .fold(0., f64::max);
            if residual <= limit {
                return Ok(Self {
                    n,
                    coefficients,
                    iterations,
                    residual,
                });
            }
            for (coefficient, update) in coefficients.iter_mut().zip(inverse.invert(n, difference))
            {
                *coefficient = axpy(*coefficient, 1., update);
            }
        }
        Err("periodic spline inverse residual exceeded the declared tolerance".into())
    }

    pub fn sample(&self, point: Vec3) -> Vec3 {
        Row::new(point, self.n).apply(self.n, &self.coefficients)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn half_knot_crosses_the_periodic_seam() {
        let row = Row::new([1. / 8., 0.5 / 8., 0.5 / 8.], 8);
        assert_eq!(row.indices[0], [7, 0, 1, 2]);
        for (actual, numerator) in row.weights[0].into_iter().zip([1., 23., 23., 1.]) {
            assert!((actual - numerator / 48.).abs() <= 2e-16);
        }
    }

    #[test]
    fn periodic_spline_preserves_a_constant() {
        let points: Vec<_> = (0..64)
            .map(|i| [i / 16, (i / 4) % 4, i % 4].map(|j| (j as f64 + 0.625) / 4.))
            .collect();
        let value = [0.25, -0.5, 0.125];
        let fitted = Spline3::fit(4, &points, &[value; 64]).unwrap();
        let actual = fitted.sample([-0.25, 1.625, 0.75]);
        assert!(
            actual
                .into_iter()
                .zip(value)
                .all(|(a, b)| (a - b).abs() <= 1e-14)
        );
    }
}
