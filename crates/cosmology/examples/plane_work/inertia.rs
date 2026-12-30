//! Consistent inertia for periodic equal-mass linear gas elements.
//! M/m has rows (1, 4, 1)/6. Multiplication by this matrix preserves sums.
use super::{Sheet, State};

pub(super) struct Inertia {
    pivots: Vec<f64>,
    corner: Vec<f64>,
    denominator: f64,
}

impl Inertia {
    pub(super) fn new(n: usize) -> Self {
        assert!(n >= 3);
        // 6 M/m = T - u u^T, u = e_0 - e_last. T has corner
        // diagonals 5, interior diagonals 4 and off-diagonals 1.
        let mut pivots = vec![5.; n];
        for i in 1..n {
            let diagonal = if i + 1 == n { 5. } else { 4. };
            pivots[i] = diagonal - 1. / pivots[i - 1];
        }
        let mut corner = vec![0.; n];
        corner[0] = 1.;
        corner[n - 1] = -1.;
        triangular(&pivots, &mut corner);
        let denominator = 1. - (corner[0] - corner[n - 1]);
        assert!(denominator > 0.);
        Self {
            pivots,
            corner,
            denominator,
        }
    }

    /// Convert a vector of impulses per nodal mass to velocity increments.
    fn increments(&self, rhs: &[f64]) -> Vec<f64> {
        assert_eq!(rhs.len(), self.pivots.len());
        let mut y: Vec<_> = rhs.iter().map(|f| 6. * f).collect();
        triangular(&self.pivots, &mut y);
        let correction = (y[0] - y[y.len() - 1]) / self.denominator;
        for (v, z) in y.iter_mut().zip(&self.corner) {
            *v += correction * z;
        }
        y
    }

    /// Retain the old right hand side for the independent impulse check.
    pub(super) fn apply(&self, start: &[f64], velocity: &mut [f64]) -> Vec<f64> {
        let n = self.pivots.len();
        let rhs: Vec<_> = (0..n).map(|i| velocity[i] - start[i]).collect();
        for (i, inc) in self.increments(&rhs).into_iter().enumerate() {
            velocity[i] = start[i] + inc;
        }
        rhs
    }
}

fn triangular(pivots: &[f64], v: &mut [f64]) {
    let last = v.len() - 1;
    for i in 1..=last {
        v[i] -= v[i - 1] / pivots[i - 1];
    }
    v[last] /= pivots[last];
    for i in (0..last).rev() {
        v[i] = (v[i] - v[i + 1]) / pivots[i];
    }
}

pub(super) fn kinetic(sheet: &Sheet, state: &State) -> f64 {
    let n = sheet.n;
    let gas: f64 = (0..n)
        .map(|i| {
            let (l, r) = (state.v[i], state.v[(i + 1) % n]);
            sheet.mass[i] * (l * l + l * r + r * r) / 6.
        })
        .sum();
    let dark: f64 = (n..2 * n)
        .map(|i| 0.5 * sheet.mass[i] * state.v[i].powi(2))
        .sum();
    gas + dark
}

pub(super) fn mismatch(mass: f64, start: &[f64], end: &[f64], rhs: &[f64]) -> f64 {
    let n = rhs.len();
    let dv = |i: usize| end[i] - start[i];
    (0..n)
        .map(|i| {
            let measured = (dv((i + n - 1) % n) + 4. * dv(i) + dv((i + 1) % n)) / 6.;
            mass * (measured - rhs[i]).abs()
        })
        .fold(0., f64::max)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Audit, Law, step};

    #[test]
    fn inverse_resolves_periodic_modes_and_an_impulse_at_the_seam() {
        for n in [4, 9, 32, 64] {
            let matrix = Inertia::new(n);
            let mut rhs = vec![0.; n];
            rhs[0] = 1.;
            let update = matrix.increments(&rhs);
            assert!(mismatch(1., &vec![0.; n], &update, &rhs) < 1e-14);
            assert!((update.iter().sum::<f64>() - 1.).abs() < 1e-14);
            for (i, v) in update.iter().enumerate() {
                assert!((v - update[(n - i) % n]).abs() < 1e-14);
            }
            if n.is_multiple_of(2) {
                let mode: Vec<_> = (0..n)
                    .map(|i| if i.is_multiple_of(2) { 1. } else { -1. })
                    .collect();
                for (v, u) in matrix.increments(&mode).iter().zip(mode) {
                    assert!((v - 3. * u).abs() < 1e-14);
                }
            }
        }
    }

    #[test]
    fn kinetic_work_and_linear_velocity_integral() {
        let (mut sheet, mut s) = Sheet::new(32, Law::Curvature);
        let matrix = Inertia::new(sheet.n);
        let impulse: Vec<_> = (0..sheet.n).map(|i| (i as f64).sin()).collect();
        let old = s.clone();
        let update = matrix.increments(&impulse);
        let mut work = 0.;
        for (i, dv) in update.into_iter().enumerate() {
            s.v[i] += dv;
            work += sheet.mass[i] * 0.5 * (s.v[i] + old.v[i]) * impulse[i];
        }
        assert!((kinetic(&sheet, &s) - kinetic(&sheet, &old) - work).abs() < 1e-14);
        let lumped = sheet.kinetic(&s);
        let excess: f64 = (0..sheet.n)
            .map(|i| sheet.mass[i] * (s.v[i] - s.v[(i + 1) % sheet.n]).powi(2) / 12.)
            .sum();
        sheet.inertia = Some(matrix);
        assert!(excess > 0. && (lumped - sheet.kinetic(&s) - excess).abs() < 1e-14);
    }

    #[test]
    fn boosted_collapse_keeps_pressure_work_and_relative_velocity() {
        let (mut sheet, mut s) = Sheet::new(32, Law::Curvature);
        sheet.inertia = Some(Inertia::new(sheet.n));
        s.v[16] = 0.1;
        let advance = |s: &State| {
            let mut audit = Audit {
                initial_momentum: sheet.sum(&s.v),
                ..Audit::default()
            };
            let t = step(&sheet, s, 0.001, 0.0001, 0.1, 0.1, &mut audit);
            assert!(audit.mechanical < 1e-14 && audit.net < 1e-14);
            assert!(audit.impulse < 1e-14 && t.heat[16] > s.heat[16]);
            t
        };
        let rest = advance(&s);
        let boost = 0.25;
        s.v.iter_mut().for_each(|v| *v += boost);
        let moved = advance(&s);
        for i in 0..2 * sheet.n {
            assert!((moved.v[i] - rest.v[i] - boost).abs() < 1e-13);
            assert!((moved.x[i] - rest.x[i] - 0.001 * boost).abs() < 1e-14);
            if i < sheet.n {
                assert!((moved.heat[i] - rest.heat[i]).abs() < 1e-14);
            }
        }
    }
}
