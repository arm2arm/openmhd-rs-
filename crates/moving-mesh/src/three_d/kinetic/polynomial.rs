//! Exact polynomials for oriented circuit predicates of degree at most five.
use super::{CircuitRoots3, DyadicRoot3};
use crate::three_d::{GeometryError3, exact::D};

type Result<T> = std::result::Result<T, GeometryError3>;

/// Increasing powers, with all high zeros removed. The zero polynomial is empty.
#[derive(Clone, Debug)]
pub(super) struct Polynomial(Vec<D>);

impl Polynomial {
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
    fn sign_at(&self, x: &D) -> Result<i8> {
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
        }
        Ok(remainder)
    }
}

struct Sturm(Vec<Polynomial>);
impl Sturm {
    fn new(p: Polynomial) -> Result<Self> {
        let mut rows = vec![p];
        let mut next = rows[0].derivative()?;
        while !next.0.is_empty() {
            let rem = rows.last().unwrap().remainder(&next)?.neg();
            rows.push(next);
            next = rem;
        }
        Ok(Self(rows))
    }
    fn variations(&self, x: &D, right: bool) -> Result<usize> {
        let mut last = 0;
        let mut changes = 0;
        for p in &self.0 {
            let sign = p.side(x, right)?;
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
}
