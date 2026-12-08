//! Exact polynomials for oriented circuit predicates of degree at most five.
use super::{CircuitRoots3, DyadicRoot3};
use crate::three_d::{GeometryError3, exact::D};
use std::cmp::Ordering;

type Result<T> = std::result::Result<T, GeometryError3>;

/// Increasing powers, with all high zeros removed. The zero polynomial is empty.
#[derive(Clone, Debug)]
pub(super) struct Polynomial(Vec<D>);

impl Polynomial {
    pub(super) fn coefficients(&self) -> &[D] {
        &self.0
    }
    pub(super) fn new(mut c: Vec<D>) -> Self {
        while c.last().is_some_and(|x| x.sign() == 0) {
            c.pop();
        }
        Self(c)
    }
    pub(super) fn zero() -> Self {
        Self(Vec::new())
    }
    pub(super) fn one() -> Self {
        Self(vec![D::one()])
    }
    pub(super) fn add(&self, other: &Self) -> Result<Self> {
        let mut a = self.0.clone();
        a.resize_with(a.len().max(other.0.len()), D::zero);
        for (x, y) in a.iter_mut().zip(&other.0) {
            *x = x.add(y)?;
        }
        Ok(Self::new(a))
    }
    pub(super) fn neg(&self) -> Self {
        Self(self.0.iter().map(D::neg).collect())
    }
    pub(super) fn mul(&self, other: &Self) -> Result<Self> {
        if self.0.is_empty() || other.0.is_empty() {
            return Ok(Self::zero());
        }
        let mut c = vec![D::zero(); self.0.len() + other.0.len() - 1];
        for (i, a) in self.0.iter().enumerate() {
            for (j, b) in other.0.iter().enumerate() {
                c[i + j] = c[i + j].add(&a.mul(b)?)?;
            }
        }
        Ok(Self::new(c))
    }
    fn derivative(&self) -> Result<Self> {
        let c = self
            .0
            .iter()
            .enumerate()
            .skip(1)
            .map(|(i, a)| a.mul(&D::dyadic(i as u64, 0)))
            .collect::<Result<_>>()?;
        Ok(Self::new(c))
    }
    pub(super) fn sign_at(&self, x: &D) -> Result<i8> {
        let mut value = D::zero();
        for a in self.0.iter().rev() {
            value = value.mul(x)?.add(a)?;
        }
        Ok(value.sign())
    }
    /// Recover the sign in the adjacent open interval using the first
    /// nonzero Taylor coefficient, even at a repeated or endpoint root.
    fn side(&self, x: &D, right: bool) -> Result<i8> {
        let sign = self.sign_at(x)?;
        if sign != 0 {
            return Ok(sign);
        }
        let mut d = self.derivative()?;
        let mut order = 1;
        while !d.0.is_empty() {
            let sign = d.sign_at(x)?;
            if sign != 0 {
                return Ok(if !right && order % 2 == 1 {
                    -sign
                } else {
                    sign
                });
            }
            d = d.derivative()?;
            order += 1;
        }
        Ok(0)
    }
    /// Small rows are cheaper to leave alone. For larger rows, positive
    /// rescaling keeps the exact signs and avoids carrying common factors
    /// forward through successive pseudo-divisions.
    fn reduce_content(&mut self) -> Result<()> {
        if self.0.iter().any(|value| value.components().2.len() > 32) {
            D::remove_common_content(&mut self.0)?;
        }
        Ok(())
    }

    /// Pseudo-division using a *positive* multiplier at every elimination.
    /// This preserves the signs of Euclidean remainders for Sturm variation.
    fn remainder(&self, divisor: &Self) -> Result<Self> {
        let lead = divisor
            .0
            .last()
            .ok_or(GeometryError3::SingularIntersection)?;
        if divisor.0.len() == 1 {
            return Ok(Self::zero());
        }
        let magnitude = if lead.sign() < 0 {
            lead.neg()
        } else {
            lead.clone()
        };
        let mut remainder = self.clone();
        while remainder.0.len() >= divisor.0.len() {
            let shift = remainder.0.len() - divisor.0.len();
            let last = remainder.0.last().unwrap();
            let factor = if lead.sign() < 0 {
                last.neg()
            } else {
                last.clone()
            };
            let mut c = remainder
                .0
                .iter()
                .map(|v| v.mul(&magnitude))
                .collect::<Result<Vec<_>>>()?;
            for (a, b) in c[shift..].iter_mut().zip(&divisor.0) {
                *a = a.sub(&factor.mul(b)?)?;
            }
            remainder = Self::new(c);
            remainder.reduce_content()?;
        }
        Ok(remainder)
    }
}

struct Sturm(Vec<Polynomial>);
impl Sturm {
    fn new(mut p: Polynomial) -> Result<Self> {
        p.reduce_content()?;
        let next = p.derivative()?;
        Self::with_second(p, next)
    }

    fn with_second(mut p: Polynomial, mut next: Polynomial) -> Result<Self> {
        p.reduce_content()?;
        next.reduce_content()?;
        let mut rows = vec![p];
        while !next.0.is_empty() {
            let rem = rows.last().unwrap().remainder(&next)?.neg();
            rows.push(next);
            next = rem;
        }
        Ok(Self(rows))
    }
    fn variations(&self, x: &D, right: bool) -> Result<usize> {
        self.variations_by(|p| p.side(x, right))
    }

    fn variations_by(&self, mut sign_of: impl FnMut(&Polynomial) -> Result<i8>) -> Result<usize> {
        let mut last = 0;
        let mut changes = 0;
        for p in &self.0 {
            let sign = sign_of(p)?;
            if sign != 0 {
                changes += usize::from(last != 0 && sign != last);
                last = sign;
            }
        }
        Ok(changes)
    }
    fn count_open(&self, lo: &D, hi: &D) -> Result<usize> {
        self.variations(lo, true)?
            .checked_sub(self.variations(hi, false)?)
            .ok_or(GeometryError3::InvalidTopology(
                "inconsistent Sturm variations",
            ))
    }
}

struct Isolation {
    bits: u8,
    // Each terminal nonconstant Sturm member is gcd(p,p'). Repeating that
    // construction removes one copy of every multiple root at each level.
    chains: Vec<Sturm>,
    roots: Vec<DyadicRoot3>,
}

impl Isolation {
    fn point(&mut self, n: u64, x: &D) -> Result<()> {
        if self.chains[0].0[0].sign_at(x)? == 0 {
            let mut multiplicity = 0;
            for s in &self.chains {
                if s.0[0].sign_at(x)? != 0 {
                    break;
                }
                multiplicity += 1;
            }
            self.roots.push(DyadicRoot3 {
                lower: n,
                upper: n,
                multiplicity,
            });
        }
        Ok(())
    }
    fn between(&mut self, l: u64, r: u64, a: &D, b: &D) -> Result<()> {
        let count = self.chains[0].count_open(a, b)?;
        if count == 0 {
            return Ok(());
        }
        if r - l == 1 {
            if count != 1 {
                return Err(GeometryError3::ResourceLimit(
                    "distinct circuit roots in one dyadic bin",
                ));
            }
            let mut multiplicity = 1;
            for s in &self.chains[1..] {
                match s.count_open(a, b)? {
                    0 => break,
                    1 => multiplicity += 1,
                    _ => {
                        return Err(GeometryError3::InvalidTopology(
                            "multiple gcd roots in a single-root bracket",
                        ));
                    }
                }
            }
            self.roots.push(DyadicRoot3 {
                lower: l,
                upper: r,
                multiplicity,
            });
            return Ok(());
        }
        let mid = l + (r - l) / 2;
        let x = D::dyadic(mid, self.bits);
        self.between(l, mid, a, &x)?;
        self.point(mid, &x)?;
        self.between(mid, r, &x, b)
    }
}

pub(super) fn isolate(p: Polynomial, bits: u8) -> Result<CircuitRoots3> {
    if !(1..=60).contains(&bits) {
        return Err(GeometryError3::ResourceLimit(
            "circuit clock requires 1 to 60 fractional bits",
        ));
    }
    if p.0.is_empty() {
        return Ok(CircuitRoots3::Persistent);
    }
    let degree = p.0.len() - 1;
    let a = D::zero();
    let b = D::one();
    let start_sign = p.sign_at(&a)?;
    let end_sign = p.sign_at(&b)?;
    let first_open_sign = p.side(&a, true)?;
    // A root at the start has the multiplicity k of the vanishing low
    // coefficients. The cofactor p / s^k is nonzero at the start and has
    // the same distinct roots, with the same multiplicities, on (0,1].
    // Isolating them on the cofactor alone gives the same bins and
    // multiplicities as the chains of p, whose gcd members carry s^(k-j).
    let start_multiplicity = p.0.iter().take_while(|c| c.sign() == 0).count();
    let mut roots = Vec::new();
    if start_multiplicity > 0 {
        roots.push(DyadicRoot3 {
            lower: 0,
            upper: 0,
            multiplicity: u8::try_from(start_multiplicity)
                .map_err(|_| GeometryError3::ResourceLimit("root multiplicity"))?,
        });
    }
    let cofactor = Polynomial(p.0[start_multiplicity..].to_vec());
    // A certified strict sign on the closed interval excludes every root,
    // so the Sturm chains would bracket nothing.
    if enclosure_sign(&cofactor, &a, &b)? == 0 {
        let mut chains = vec![Sturm::new(cofactor)?];
        loop {
            let gcd = chains.last().unwrap().0.last().unwrap();
            if gcd.0.len() <= 1 {
                break;
            }
            chains.push(Sturm::new(gcd.clone())?);
        }
        let mut work = Isolation {
            bits,
            chains,
            roots,
        };
        let unit = 1_u64 << bits;
        work.point(0, &a)?;
        work.between(0, unit, &a, &b)?;
        work.point(unit, &b)?;
        roots = work.roots;
    }
    Ok(CircuitRoots3::Isolated {
        degree: degree as u8,
        fraction_bits: bits,
        start_sign,
        end_sign,
        first_open_sign,
        roots,
    })
}

/// Horner interval arithmetic for 0 <= lo <= hi. A nonzero result is a
/// strict sign of the polynomial throughout the closed interval. Zero means
/// only that the enclosure contains zero.
fn enclosure_sign(p: &Polynomial, lo: &D, hi: &D) -> Result<i8> {
    let (mut lower, mut upper) = (D::zero(), D::zero());
    for c in p.0.iter().rev() {
        lower = lower.mul(if lower.sign() >= 0 { lo } else { hi })?.add(c)?;
        upper = upper.mul(if upper.sign() >= 0 { hi } else { lo })?.add(c)?;
    }
    Ok(if lower.sign() > 0 {
        1
    } else if upper.sign() < 0 {
        -1
    } else {
        0
    })
}

/// Constant strict sign on the closed interval, or zero if it contains a
/// root. Horner interval arithmetic usually proves separated guard planes
/// directly. Sturm's distinct-root count also detects a tangent contact.
pub(super) fn strict_sign(p: &Polynomial, lo: &D, hi: &D) -> Result<i8> {
    let enclosed = enclosure_sign(p, lo, hi)?;
    if enclosed != 0 {
        return Ok(enclosed);
    }
    let start = p.sign_at(lo)?;
    if start == 0 || start != p.sign_at(hi)? {
        return Ok(0);
    }
    if Sturm::new(p.clone())?.count_open(lo, hi)? == 0 {
        Ok(start)
    } else {
        Ok(0)
    }
}

/// Determine the queried sign at one indexed algebraic root.
pub(super) fn sign_at_root(
    query: &Polynomial,
    defining: &Polynomial,
    index: usize,
    bits: u8,
) -> Result<i8> {
    let CircuitRoots3::Isolated { roots, .. } = isolate(defining.clone(), bits)? else {
        return Err(GeometryError3::InvalidTopology(
            "persistent polynomial has no isolated root",
        ));
    };
    let root = roots.get(index).ok_or(GeometryError3::InvalidTopology(
        "kinetic root index outside interval",
    ))?;
    sign_in_isolator(
        query,
        defining,
        &D::dyadic(root.lower, bits),
        &D::dyadic(root.upper, bits),
    )
}

/// Sign at the single distinct root in the open isolator, or at its exact
/// dyadic point. A Sturm–Tarski query settles signs within a shared bracket
/// without changing the root enclosure or the physical clock.
pub(super) fn sign_in_isolator(
    query: &Polynomial,
    defining: &Polynomial,
    lower: &D,
    upper: &D,
) -> Result<i8> {
    if query.0.is_empty() || lower.cmp(upper)?.is_eq() {
        return query.sign_at(lower);
    }
    if Sturm::new(query.clone())?.count_open(lower, upper)? == 0 {
        return query.side(lower, true);
    }
    // The Cauchy index of defining' * query / defining is the sum of
    // query signs at distinct defining roots. A polynomial quotient has
    // no poles. The positive pseudo-remainder keeps the numerator sign.
    let mut defining = defining.clone();
    let mut query = query.clone();
    defining.reduce_content()?;
    query.reduce_content()?;
    let numerator = defining.derivative()?.mul(&query)?.remainder(&defining)?;
    let chain = Sturm::with_second(defining, numerator)?;
    let before = chain.variations(lower, true)? as i32;
    let after = chain.variations(upper, false)? as i32;
    let sign = before - after;
    if !(-1..=1).contains(&sign) {
        return Err(GeometryError3::InvalidTopology(
            "Tarski query did not isolate one root",
        ));
    }
    Ok(sign as i8)
}

/// Compare the isolated defining root with the unique root of other above
/// other_lower in a bracket already known to contain the defining root.
/// The sign of other at the defining root decides exact coincidence.
/// Otherwise the Sturm count up to that algebraic argument decides order.
pub(super) fn compare_to_isolated_root(
    defining: &Polynomial,
    lower: &D,
    upper: &D,
    other: &Polynomial,
    other_lower: &D,
) -> Result<Ordering> {
    if sign_in_isolator(other, defining, lower, upper)? == 0 {
        return Ok(Ordering::Equal);
    }
    let chain = Sturm::new(other.clone())?;
    let before = chain.variations(other_lower, true)?;
    let at = chain.variations_by(|p| sign_in_isolator(p, defining, lower, upper))?;
    match before.checked_sub(at) {
        Some(0) => Ok(Ordering::Less),
        Some(1) => Ok(Ordering::Greater),
        _ => Err(GeometryError3::InvalidTopology(
            "root order requires one target in the bracket",
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn p(c: &[f64]) -> Polynomial {
        Polynomial::new(c.iter().map(|&x| D::from_f64(x)).collect())
    }
    fn roots(p: Polynomial, b: u8) -> Vec<(u64, u64, u8)> {
        let CircuitRoots3::Isolated { roots, .. } = isolate(p, b).unwrap() else {
            panic!("nonzero polynomial")
        };
        roots
            .into_iter()
            .map(|r| (r.lower, r.upper, r.multiplicity))
            .collect()
    }

    #[test]
    fn counts_endpoint_and_repeated_midpoint_roots_once() {
        let mut f = p(&[0., 1.]);
        for (c, v) in [(-1., 1.), (-1., 4.), (-1., 2.), (-1., 2.)] {
            f = f.mul(&p(&[c, v])).unwrap();
        }
        assert_eq!(
            roots(f.clone(), 4),
            [(0, 0, 1), (4, 4, 1), (8, 8, 2), (16, 16, 1)]
        );
        assert_eq!(roots(f.neg(), 4), roots(f, 4));
    }

    #[test]
    fn primitive_remainders_keep_roots_and_signs_under_large_odd_scaling() {
        let factor = (0..50)
            .try_fold(D::one(), |value, _| value.mul(&D::from_f64(2f64.powi(200))))
            .unwrap()
            .add(&D::one())
            .unwrap();
        let scale = Polynomial::new(vec![factor]);
        let plain = [-0.125, -0.25, -0.5, -0.5, -0.75]
            .into_iter()
            .try_fold(Polynomial::one(), |f, root| f.mul(&p(&[root, 1.])))
            .unwrap();
        let scaled = plain.mul(&scale).unwrap();
        assert_eq!(
            roots(scaled.clone(), 4),
            [(2, 2, 1), (4, 4, 1), (8, 8, 2), (12, 12, 1)]
        );
        assert_eq!(roots(scaled.neg(), 4), roots(plain, 4));

        let q = p(&[1., -8., 8.]);
        let defining = q.mul(&q).unwrap().mul(&p(&[-1., 2.])).unwrap();
        let query = q.mul(&p(&[-1., 4.])).unwrap();
        let defining = defining.mul(&scale).unwrap();
        let query = query.mul(&scale).unwrap();
        for (index, sign) in [0, -1, 0].into_iter().enumerate() {
            assert_eq!(sign_at_root(&query, &defining, index, 12).unwrap(), sign);
        }
    }

    #[test]
    fn detects_two_irrational_tangencies_without_a_sign_change() {
        // The repeated roots of 8x²-8x+1 lie on either side of 1/2.
        let q = p(&[1., -8., 8.]);
        let f = q.mul(&q).unwrap().mul(&p(&[-1., 2.])).unwrap();
        let r = roots(f, 12);
        assert_eq!(r.len(), 3);
        assert_eq!(r[1], (2048, 2048, 1));
        for (l, h, m) in [r[0], r[2]] {
            assert_eq!(h - l, 1);
            assert_eq!(m, 2);
            assert_eq!(
                q.sign_at(&D::dyadic(l, 12)).unwrap() * q.sign_at(&D::dyadic(h, 12)).unwrap(),
                -1
            );
        }
    }

    #[test]
    fn close_distinct_roots_require_sufficient_dyadic_resolution() {
        let f = p(&[-257., 1024.]).mul(&p(&[-258., 1024.])).unwrap();
        assert!(matches!(
            isolate(f.clone(), 4),
            Err(GeometryError3::ResourceLimit(_))
        ));
        assert_eq!(roots(f, 10), [(257, 257, 1), (258, 258, 1)]);
        assert_eq!(isolate(p(&[0.]), 12).unwrap(), CircuitRoots3::Persistent);
        assert!(roots(p(&[-2.]), 12).is_empty());
    }
    #[test]
    fn shared_irrational_roots_are_exact_even_at_tangencies() {
        let q = p(&[1., -8., 8.]);
        let defining = q.mul(&q).unwrap().mul(&p(&[-1., 2.])).unwrap();
        let query = q.mul(&p(&[-1., 4.])).unwrap();
        for (i, value) in [0, -1, 0].into_iter().enumerate() {
            assert_eq!(sign_at_root(&query, &defining, i, 8).unwrap(), value);
        }
        assert_eq!(sign_at_root(&q.neg(), &defining, 0, 4).unwrap(), 0);
        assert_eq!(
            sign_at_root(&Polynomial::zero(), &defining, 2, 8).unwrap(),
            0
        );
    }

    #[test]
    fn distinct_nearby_roots_and_endpoint_neighbors_have_oriented_signs() {
        let a = p(&[-1., 3.]);
        let b = p(&[-1048577., 3145728.]);
        assert_eq!(sign_at_root(&b, &a, 0, 2).unwrap(), -1);
        assert_eq!(sign_at_root(&a, &b, 0, 2).unwrap(), 1);
        assert_eq!(sign_at_root(&b.mul(&b).unwrap(), &a, 0, 2).unwrap(), 1);
        assert_eq!(sign_at_root(&p(&[-1., 4.]), &a, 0, 2).unwrap(), 1);
        assert_eq!(sign_at_root(&p(&[-1., 2.]), &a, 0, 2).unwrap(), -1);
        let endpoints = p(&[0., -1., 1.]);
        assert_eq!(sign_at_root(&a, &endpoints, 0, 4).unwrap(), -1);
        assert_eq!(sign_at_root(&a, &endpoints, 1, 4).unwrap(), 1);
    }

    #[test]
    fn resolves_sub_bracket_signs_at_distinct_and_repeated_roots() {
        let a = p(&[-1., 3.]);
        let b = a.add(&Polynomial::new(vec![D::dyadic(1, 66)])).unwrap();
        assert_eq!(roots(a.clone(), 60), roots(b.clone(), 60));
        assert_eq!(sign_at_root(&b, &a, 0, 60).unwrap(), 1);
        assert_eq!(sign_at_root(&a, &b, 0, 60).unwrap(), -1);
        let repeated = a.mul(&a).unwrap();
        assert_eq!(sign_at_root(&b.neg(), &repeated, 0, 60).unwrap(), -1);
        assert_eq!(sign_at_root(&a, &repeated, 0, 60).unwrap(), 0);
    }

    #[test]
    fn orders_distinct_sub_bracket_roots_and_preserves_a_common_tangency() {
        let a = p(&[-1., 3.]);
        let b = a.add(&Polynomial::new(vec![D::dyadic(1, 66)])).unwrap();
        let repeated = b.mul(&b).unwrap();
        let (lo, hi, _) = roots(a.clone(), 60)[0];
        let lo = D::dyadic(lo, 60);
        let hi = D::dyadic(hi, 60);
        let compare = |p, q| compare_to_isolated_root(p, &lo, &hi, q, &lo).unwrap();
        assert_eq!(compare(&a, &repeated), Ordering::Greater);
        assert_eq!(compare(&repeated, &a), Ordering::Less);
        assert_eq!(compare(&b, &repeated.neg()), Ordering::Equal);
    }

    /// Isolation with the chains of the full polynomial, as before the
    /// start-root cofactor and the enclosure prescreen.
    fn isolate_with_full_chains(p: Polynomial, bits: u8) -> Result<CircuitRoots3> {
        if p.0.is_empty() {
            return Ok(CircuitRoots3::Persistent);
        }
        let degree = p.0.len() - 1;
        let a = D::zero();
        let b = D::one();
        let start_sign = p.sign_at(&a)?;
        let end_sign = p.sign_at(&b)?;
        let first_open_sign = p.side(&a, true)?;
        let mut chains = vec![Sturm::new(p)?];
        loop {
            let gcd = chains.last().unwrap().0.last().unwrap();
            if gcd.0.len() <= 1 {
                break;
            }
            chains.push(Sturm::new(gcd.clone())?);
        }
        let mut work = Isolation {
            bits,
            chains,
            roots: Vec::new(),
        };
        let unit = 1_u64 << bits;
        work.point(0, &a)?;
        work.between(0, unit, &a, &b)?;
        work.point(unit, &b)?;
        Ok(CircuitRoots3::Isolated {
            degree: degree as u8,
            fraction_bits: bits,
            start_sign,
            end_sign,
            first_open_sign,
            roots: work.roots,
        })
    }

    #[test]
    fn start_root_cofactor_isolation_matches_the_full_chains() {
        // Cofactors with no root, simple, repeated, irrational, dyadic and
        // endpoint roots in (0,1], and roots outside it.
        let irrational = p(&[1., -8., 8.]);
        let cofactors = [
            p(&[3.]),
            p(&[-0.5]),
            p(&[1., 1.]),
            p(&[-1., 3.]),
            p(&[-1., 1.]),
            p(&[0.25, -1., 1.]),
            p(&[2., -3., 1.]),
            irrational.clone(),
            irrational.mul(&irrational).unwrap(),
            irrational.mul(&p(&[-1., 2.])).unwrap(),
            irrational
                .mul(&irrational)
                .unwrap()
                .mul(&p(&[-1., 3.]))
                .unwrap(),
            p(&[5., -1., 0.5, 2.]),
            p(&[-1048577., 3145728.]).mul(&p(&[-1., 3.])).unwrap(),
        ];
        let start = p(&[0., 1.]);
        for cofactor in cofactors {
            let mut power = Polynomial::one();
            for _ in 0..4 {
                let full = power.mul(&cofactor).unwrap();
                for value in [full.clone(), full.neg()] {
                    for bits in [4, 12, 60] {
                        let expected = isolate_with_full_chains(value.clone(), bits);
                        let result = isolate(value.clone(), bits);
                        match (&result, &expected) {
                            (Ok(a), Ok(b)) => assert_eq!(a, b, "{value:?} at {bits} bits"),
                            (Err(a), Err(b)) => assert_eq!(a, b),
                            _ => panic!("{value:?} at {bits}: {result:?} vs {expected:?}"),
                        }
                    }
                }
                power = power.mul(&start).unwrap();
            }
        }
    }

    #[test]
    fn missing_root_indices_and_persistent_defining_polynomials_reject() {
        let a = p(&[-1., 3.]);
        assert!(sign_at_root(&a, &a, 1, 4).is_err());
        assert!(sign_at_root(&a, &Polynomial::zero(), 0, 4).is_err());
        assert!(sign_at_root(&a, &p(&[4.]), 0, 4).is_err());
    }
    #[test]
    fn closed_interval_sign_detects_tangencies_and_certifies_strict_quadratics() {
        let (a, b) = (D::zero(), D::one());
        let q = p(&[1., -6., 9.]);
        assert_eq!(strict_sign(&q, &a, &b).unwrap(), 0);
        assert_eq!(strict_sign(&p(&[0.125, -0.5, 1.]), &a, &b).unwrap(), 1);
        assert_eq!(strict_sign(&p(&[-0.125, 0.5, -1.]), &a, &b).unwrap(), -1);
        assert_eq!(strict_sign(&p(&[-1., 1.]), &a, &b).unwrap(), 0);
        assert_eq!(strict_sign(&q, &D::dyadic(1, 1), &b).unwrap(), 1);
    }
}
