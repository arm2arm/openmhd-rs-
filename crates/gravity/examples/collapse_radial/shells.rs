//! Independent angular integral of the Plummer Green function. Each shell
//! has finite mass distributed over a sphere, including in the diagonal term.
use super::hydro::{State, center, volume};
use std::f64::consts::PI;

fn integral(i: usize, dr: f64) -> f64 {
    // Split each shell at its midpoint and use 8-point Gauss on both
    // halves. All grids have faces at 7/8 and 1.
    const RULE: [(f64, f64); 4] = [
        (0.1834346424956498, 0.362683783378362),
        (0.525532409916329, 0.3137066458778873),
        (0.7966664774136267, 0.22238103445337448),
        (0.9602898564975363, 0.10122853629037626),
    ];
    let mut sum = 0.;
    for c in [0.25, 0.75] {
        for (x, w) in RULE {
            for dx in [-x, x] {
                let r = dr * (i as f64 + c + 0.25 * dx);
                let t = (8. * (1. - r)).clamp(0., 1.);
                sum += w * r * r * t.powi(3) * (10. + t * (6. * t - 15.)) / r.hypot(0.05);
            }
        }
    }
    PI * dr * sum
}

pub fn initial(count: usize, dr: f64, ambient: f64) -> Vec<State> {
    let a = 1. / (0..256).map(|i| integral(i, 1. / 256.)).sum::<f64>();
    (0..count)
        .map(|i| {
            let mass = ambient * volume(i, dr) + a * integral(i, dr);
            [mass, 0., 0.05 * mass]
        })
        .collect()
}

fn angular(r: f64, s: f64, eps: f64) -> [f64; 2] {
    let plus = (r + s).hypot(eps);
    let minus = (r - s).hypot(eps);
    let inv = 1. / (plus + minus);
    [
        -2. * inv,
        -2. * inv * inv * ((r + s) / plus + (r - s) / minus),
    ]
}

pub struct Kernel(Vec<[f64; 2]>);

pub type Field = Vec<[f64; 2]>;

impl Kernel {
    pub fn new(count: usize, dr: f64, eps: f64) -> Self {
        let r: Vec<_> = (0..count).map(|i| center(i, dr)).collect();
        Self(
            r.iter()
                .flat_map(|&t| r.iter().map(move |&s| angular(t, s, eps)))
                .collect(),
        )
    }

    pub fn evaluate(&self, u: &[State]) -> Field {
        let masses: Vec<_> = u.iter().map(|q| q[0]).collect();
        assert_eq!(self.0.len(), masses.len().pow(2));
        self.0
            .chunks_exact(masses.len())
            .map(|row| {
                let mut field = [0.; 2];
                for (p, m) in row.iter().zip(&masses) {
                    field[0] += p[0] * m;
                    field[1] += p[1] * m;
                }
                field
            })
            .collect()
    }
}

pub fn binding(u: &[State], field: &[[f64; 2]]) -> f64 {
    0.5 * u.iter().zip(field).map(|(q, f)| q[0] * f[0]).sum::<f64>()
}

// Each oriented outward transfer contributes half its signed potential
// drop to each adjoining gas cell. This uses the potential computed from
// the actual endpoint masses. No particle self-pair exclusion applies.
pub fn deposit(u: &mut [State], old: &[[f64; 2]], new: &[[f64; 2]], transfers: &[f64]) {
    assert_eq!(transfers.len(), u.len() + 1);
    assert_eq!((transfers[0], transfers[u.len()]), (0., 0.));
    let phi = |i: usize| 0.5 * (old[i][0] + new[i][0]);
    for i in 1..u.len() {
        let work = 0.5 * transfers[i] * (phi(i - 1) - phi(i));
        u[i - 1][2] += work;
        u[i][2] += work;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cloud_integral_includes_the_ambient() {
        for n in [128, 256, 512] {
            for outer in [2, 3] {
                let gas = initial(n * outer, 1. / n as f64, 1e-6);
                let ambient = 4. * PI * (outer as f64).powi(3) / 3. * 1e-6;
                let mass = gas.iter().map(|q| q[0]).sum::<f64>();
                assert!((mass - 1. - ambient).abs() < 5e-14);
                assert!(
                    gas.iter()
                        .all(|q| q[0] > 0. && q[1] == 0. && q[2] == 0.05 * q[0])
                );
            }
        }
    }

    #[test]
    fn shell_acceleration_is_the_negative_potential_gradient() {
        for (r, s) in [(0.01, 0.07), (0.2, 0.2), (0.625, 0.125), (0.5, 0.525)] {
            let eps = 0.05;
            let [p, g] = angular(r, s, eps);
            assert_eq!(p, angular(s, r, eps)[0]);
            assert!(g < 0.);
            let h = 1e-6;
            let fd = (angular(r - h, s, eps)[0] - angular(r + h, s, eps)[0]) / (2. * h);
            assert!((fd - g).abs() < 1e-8 * g.abs().max(1.));
        }
        let [p, g] = angular(0., 0.25, 0.125);
        assert_eq!(g, 0.);
        assert!((p + 1. / 0.25_f64.hypot(0.125)).abs() < 1e-14);
    }

    #[test]
    fn signed_work_cancels_the_binding_change_with_diagonal_terms() {
        let kernel = Kernel::new(3, 0.5, 0.1);
        let old = [[0.4, 0., 0.], [0.2, 0., 0.], [0.4, 0., 0.]];
        let mut next = [[0.38, 0., 0.], [0.25, 0., 0.], [0.37, 0., 0.]];
        let (a, b) = (kernel.evaluate(&old), kernel.evaluate(&next));
        deposit(&mut next, &a, &b, &[0., 0.02, -0.03, 0.]);
        assert!(next[0][2] < 0. && next[2][2] > 0.);
        assert!((next[0][2] + next[2][2] - next[1][2]).abs() < 1e-16);
        let work = next.iter().map(|q| q[2]).sum::<f64>();
        assert!((work + binding(&next, &b) - binding(&old, &a)).abs() < 1e-14);
    }
}
