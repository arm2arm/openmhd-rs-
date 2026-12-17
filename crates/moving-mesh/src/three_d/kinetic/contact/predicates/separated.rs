//! Sufficient condition for strictly positive physical slack at all
//! normalized path times. Uncertain signs still use the full polynomial.
//! No tolerance is used to classify contact.
use super::{D, Polynomial};
use crate::three_d::exact::bounds::prefixes;

// Affine normals, quadratic offsets, cubic determinants and quartic
// Cramer numerators. A larger polynomial simply disables this shortcut.
const TERMS: usize = 5;

pub(super) struct Bounds {
    // Truncated constant and an upper bound on the sum of absolute
    // coefficients of the remainder, including truncation of the constant.
    components: [(i64, i64); 4],
}

impl Bounds {
    pub(super) fn of(row: [&Polynomial; 4]) -> Option<Self> {
        let zero = D::zero();
        let mut values = [&zero; 4 * TERMS];
        for (column, p) in row.iter().enumerate() {
            let coeffs = p.coefficients();
            if coeffs.len() > TERMS {
                return None;
            }
            for (slot, value) in values[column * TERMS..].iter_mut().zip(coeffs) {
                *slot = value;
            }
        }
        let scaled = prefixes(values)?;
        let components = std::array::from_fn(|i| {
            let n = row[i].coefficients().len();
            if n == 0 {
                return (0, 0);
            }
            let start = i * TERMS;
            // Each omitted tail is smaller than one unit. Every positive
            // power of normalized time lies in [0,1], including both ends.
            let radius = n as i64
                + scaled[start + 1..start + n]
                    .iter()
                    .map(|x| x.abs())
                    .sum::<i64>();
            (scaled[start], radius)
        });
        Some(Self { components })
    }

    /// The two positive scales are shared by all four products of
    /// b Δ − a·N. For (p + e)(q + f) the remainder is bounded by
    /// |p| F + E (|q| + F), where E and F bound the two coefficient sums.
    /// Strict dominance also suffices for the existing Horner certificate.
    /// The prefix limits keep the exact products within the original
    /// limb budget. Here |p|+E <= 5·2^30, so four products fit in i128.
    pub(super) fn strictly_inside(&self, point: &Self, orientation: i8) -> bool {
        let mut center = 0;
        let mut radius = 0;
        for (i, (&(p, e), &(q, f))) in self.components.iter().zip(&point.components).enumerate() {
            let [p, e, q, f] = [p, e, q, f].map(i128::from);
            center += if i == 3 { p * q } else { -p * q };
            radius += p.abs() * f + e * (q.abs() + f);
        }
        i128::from(orientation) * center > radius
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::kinetic::contact::predicates::KineticPredicate3;

    fn poly(values: &[f64]) -> Polynomial {
        Polynomial::new(values.iter().copied().map(D::from_f64).collect())
    }

    #[test]
    fn zero_tangent_endpoint_and_dyadic_tail_require_full_predicate() {
        let one = Polynomial::one();
        let z = Polynomial::zero();
        let origin = Bounds::of([&z, &z, &z, &one]).unwrap();
        for p in [
            poly(&[0.25, -1., 1.]),
            poly(&[1., -1.]),
            poly(&[0., 1.]),
            poly(&[1., -4., 4.]),
        ] {
            let plane = Bounds::of([&one, &z, &z, &p]).unwrap();
            assert!(!plane.strictly_inside(&origin, 1));
            assert!(!plane.strictly_inside(&origin, -1));
        }
        let tangent = Bounds::of([&one, &z, &z, &one]).unwrap();
        let delta = D::dyadic(1, 150);
        for tail in [delta.neg(), D::zero(), delta] {
            let almost = Polynomial::new(vec![D::one().add(&tail).unwrap()]);
            let point = Bounds::of([&almost, &z, &z, &one]).unwrap();
            for sign in [-1, 1] {
                assert!(!tangent.strictly_inside(&point, sign));
            }
        }
        let subnormal = poly(&[f64::from_bits(1)]);
        let longer = poly(&[1.; 6]);
        for p in [&subnormal, &longer, &z] {
            assert!(Bounds::of([p, &z, &z, &z]).is_none());
        }
    }

    #[test]
    fn separated_moving_rows_agree_with_full_slack_in_both_orientations() {
        let mut accepted = [0usize; 2];
        for n in 0..192 {
            let scalar = |k: i32| f64::from((n * 19 + k * 13) % 73 - 36) / 32.;
            let scale = 2f64.powi((n % 7 - 3) * 64);
            let xy = |i| poly(&[scalar(i) * scale, scalar(i + 1) * scale / 4096.]);
            let plane = [
                xy(1),
                xy(2),
                xy(3),
                poly(&[scale * scalar(4), scale / 256., scale / 8192.]),
            ];
            let coord = |i| {
                poly(&[
                    scalar(i),
                    -1. / 8192.,
                    scalar(i + 2) / 4096.,
                    1. / 16384.,
                    -1. / 8192.,
                ])
            };
            let point = [
                coord(5),
                coord(6),
                coord(7),
                poly(&[1., 0., 0., 1. / 2048.]),
            ];
            let guard = Bounds::of(plane.each_ref()).unwrap();
            let position = Bounds::of(point.each_ref()).unwrap();
            let mut slack = plane[3].mul(&point[3]).unwrap();
            for (a, x) in plane.iter().zip(&point).take(3) {
                slack = slack.add(&a.mul(x).unwrap().neg()).unwrap();
            }
            let exact = KineticPredicate3(slack).strict_sign(0, 1, 0).unwrap();
            for (i, sign) in [-1, 1].into_iter().enumerate() {
                if guard.strictly_inside(&position, sign) {
                    assert_eq!(exact, sign);
                    accepted[i] += 1;
                }
            }
        }
        assert!(accepted.into_iter().all(|n| n > 30));
    }
}
