//! Sign certificates from integer prefixes of exact dyadics.
//!
//! Scale each row by a positive power of two, keeping the largest
//! magnitude strictly below U. Truncation toward zero then changes
//! each component by less than one. In a product of k entries, replace
//! them one at a time: the total change is less than k * U^(k-1).
//! Every term of each predicate has one factor per row, so the omitted
//! row scales are common and positive. Unresolved signs use all limbs.
use super::{D, Point};
use std::cmp::Ordering;

const BITS: i32 = 30;
const U: i64 = 1 << BITS;

// Preserve the resource contract of the exact fallback. A nonzero
// input here occupies bits in [-1024, 1536). In a sum of at most six
// products of up to three factors, even intermediate magnitudes fit
// in [-3072, 4611). Including padding for a shift and one carry limb,
// no intermediate can approach the original 1024-word limit.
/// Scale all terms with one common positive factor. Each returned
/// integer has magnitude below 2^30 and absolute error below one.
pub(in super::super) fn prefixes<const N: usize>(row: [&D; N]) -> Option<[i64; N]> {
    let mut top = i32::MIN;
    for x in row {
        if x.sign != 0 {
            if x.words.len() > 16 || !(-1024..=1024).contains(&x.exponent) {
                return None;
            }
            top = top.max(x.exponent + x.significant_bits() as i32);
        }
    }
    if top == i32::MIN {
        return None;
    }
    Some(row.map(|x| {
        if x.sign == 0 {
            return 0;
        }
        let shift = top - BITS - x.exponent;
        let magnitude = if shift < 0 {
            // The whole significand and the left shift fit in BITS.
            u64::from(x.words[0]) << -shift
        } else {
            // At most BITS bits survive. Two adjacent limbs suffice
            // even when the first retained bit is at a limb boundary.
            let i = shift as usize / 32;
            let lo = x.words.get(i).copied().unwrap_or(0);
            let hi = x.words.get(i + 1).copied().unwrap_or(0);
            (u64::from(lo) | (u64::from(hi) << 32)) >> (shift % 32)
        };
        debug_assert!(magnitude < U as u64);
        i64::from(x.sign) * magnitude as i64
    }))
}

// Each two-factor product is below 2^60 in magnitude. Sums of up to
// four of these and the two-factor minors are safe in signed i64.
pub(super) fn order(a: &Point, b: &Point, axis: usize) -> Option<Ordering> {
    let [x, w] = prefixes([&a.numerator[axis], &a.denominator])?;
    let [y, v] = prefixes([&b.numerator[axis], &b.denominator])?;
    let difference = x * v - y * w;
    (difference.abs() > 4 * U).then(|| difference.cmp(&0))
}

pub(crate) fn side(normal: &[D; 3], offset: &D, point: &Point) -> Option<i8> {
    let [a, b, c, h] = prefixes([&normal[0], &normal[1], &normal[2], offset])?;
    let [x, y, z] = &point.numerator;
    let [x, y, z, w] = prefixes([x, y, z, &point.denominator])?;
    let value = a * x + b * y + c * z - h * w;
    (value.abs() > 8 * U).then_some(value.signum() as i8)
}

pub(crate) fn orientation(rows: [[&D; 3]; 3]) -> Option<i8> {
    let [a, b, c] = prefixes(rows[0])?;
    let [d, e, f] = prefixes(rows[1])?;
    let [g, h, i] = prefixes(rows[2])?;
    // The widened six-term determinant is bounded by 6 * 2^90.
    let value = i128::from(a) * i128::from(e * i - f * h)
        - i128::from(b) * i128::from(d * i - f * g)
        + i128::from(c) * i128::from(d * h - e * g);
    (value.abs() > 18 * i128::from(U).pow(2)).then_some(value.signum() as i8)
}

#[cfg(test)]
mod tests {
    use super::super::{GeometryError3, Limbs, MAX_WORDS, det_of, dot};
    use super::*;

    fn point(x: D, y: D, z: D, w: D) -> Point {
        Point {
            numerator: [x, y, z],
            denominator: w,
        }
    }

    fn exact_order(p: &Point, q: &Point, axis: usize) -> Ordering {
        p.numerator[axis]
            .mul(&q.denominator)
            .unwrap()
            .cmp(&q.numerator[axis].mul(&p.denominator).unwrap())
            .unwrap()
    }

    #[test]
    fn prefixes_cover_cross_limb_shifts_and_signed_tails() {
        assert_eq!(prefixes([&D::zero(), &D::zero()]), None);
        for size in 1..=16 {
            for high in 0..32 {
                let mut words = Limbs::from_slice(&[0xa357_1c9b; 16][..size]);
                words[size - 1] = (1_u32 << high) | 1;
                let x = D {
                    sign: 1,
                    words,
                    exponent: -511,
                };
                let expected = (0..BITS).fold(0_i64, |v, k| {
                    let bit = x.significant_bits() as i32 - 1 - k;
                    (v << 1) | i64::from(bit >= 0 && x.bit(bit as usize))
                });
                let neg = x.neg();
                let mut small = D::one();
                small.exponent = -1024;
                assert_eq!(
                    prefixes([&x, &neg, &D::zero(), &small]),
                    Some([expected, -expected, 0, 0])
                );
            }
        }
    }

    #[test]
    fn cancellation_and_exact_contacts_use_all_limbs() {
        let one = D::one();
        let delta = D::dyadic(1, 150);
        let a = point(one.clone(), D::zero(), D::zero(), one.clone());
        let b = point(D::zero(), one.clone(), D::zero(), one.clone());
        let normal = [one.clone(), one.clone(), D::zero()];
        for (perturbation, sign) in [(delta.neg(), -1), (D::zero(), 0), (delta, 1)] {
            let c = point(
                one.add(&perturbation).unwrap(),
                D::zero(),
                D::zero(),
                one.clone(),
            );
            assert_eq!(order(&a, &c, 0), None);
            assert_eq!(a.compare_axis(&c, 0).unwrap(), 0.cmp(&sign));
            assert_eq!(a.same(&c).unwrap(), sign == 0);
            assert_eq!(side(&normal, &one, &c), None);
            let rows = [&a, &b, &c].map(|p| [&p.numerator[0], &p.numerator[1], &p.denominator]);
            assert_eq!(orientation(rows), None);
            assert_eq!(det_of(rows).unwrap().sign(), -sign);
        }
    }

    #[test]
    fn certificates_agree_with_full_products() {
        let mut seed = 0x85ec_257c_1f19_732b_u64;
        let mut next = || {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
            seed
        };
        let mut count = [0; 3];
        for i in 0..1024 {
            let mut value = || {
                let mut x = D::dyadic(next(), 62).mul(&D::dyadic(next(), 62)).unwrap();
                x.exponent -= (next() % if i % 2 == 0 { 4 } else { 190 }) as i32;
                if next() >> 63 == 0 { x } else { x.neg() }
            };
            let [p, q, r] = std::array::from_fn(|_| point(value(), value(), value(), value()));
            let rows = [&p, &q, &r].map(|v| [&v.numerator[0], &v.numerator[1], &v.denominator]);
            if let Some(sign) = orientation(rows) {
                count[0] += 1;
                assert_eq!(sign, det_of(rows).unwrap().sign());
            }
            if let Some(sign) = side(&q.numerator, &q.denominator, &p) {
                count[1] += 1;
                let exact = dot(&q.numerator, &p.numerator)
                    .unwrap()
                    .sub(&q.denominator.mul(&p.denominator).unwrap())
                    .unwrap();
                assert_eq!(sign, exact.sign());
            }
            for axis in 0..3 {
                let expected = exact_order(&p, &q, axis);
                if let Some(result) = order(&p, &q, axis) {
                    count[2] += 1;
                    assert_eq!(result, expected);
                }
                assert_eq!(p.compare_axis(&q, axis).unwrap(), expected);
            }
        }
        assert!(count.iter().all(|n| *n >= 500));
    }

    #[test]
    fn extreme_inputs_retain_exact_errors_and_order() {
        for v in [f64::from_bits(1), f64::MAX] {
            let p = point(D::from_f64(v), D::zero(), D::zero(), D::one());
            let q = point(D::one(), D::zero(), D::zero(), D::one());
            assert_eq!(p.compare_axis(&q, 0).unwrap(), exact_order(&p, &q, 0));
        }
        let huge = D {
            sign: 1,
            exponent: 0,
            words: Limbs::from_slice(&[u32::MAX; MAX_WORDS]),
        };
        let p = point(huge, D::zero(), D::zero(), D::one());
        let q = point(D::one(), D::zero(), D::zero(), D::one());
        assert_eq!(order(&p, &q, 0), None);
        assert!(matches!(
            p.compare_axis(&q, 0),
            Err(GeometryError3::ResourceLimit("dyadic product words"))
        ));
        let mut outside = D::one();
        outside.exponent = 1025;
        assert!(prefixes([&outside, &D::zero()]).is_none());
    }
}
