//! Binary64 pivot scores and separate outward enclosures for the same branch.

use super::super::D;
use super::directed::Interval;
use super::{Error::BoundaryQRDecisionUnresolved as Unknown, Result};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Value {
    pub score: f64,
    /// Display hull only. Never propagated to later proof operations.
    pub bounds: [f64; 2],
    proof: Interval,
}

pub(super) const ZERO: Value = Value::integer(0);
pub(super) const ONE: Value = Value::integer(1);

fn representable(x: f64) -> bool {
    x.is_normal() || x == 0.
}

impl Value {
    pub(super) fn root(self) -> Result<Self> {
        self.positive()?;
        Self::paired(self.score.sqrt(), self.proof.root()?)?.positive()
    }

    /// Round a dyadic numerator divided by the common basis divisor.
    /// A rounded numerator is used only to locate a bracket. All
    /// comparisons, including the final midpoint test, use exact inputs.
    pub(in super::super) fn rational(numerator: &D, divisor: u8) -> Result<Self> {
        use std::cmp::Ordering::*;
        if !matches!(divisor, 1 | 3) {
            return Err(Unknown);
        }
        if numerator.sign() == 0 {
            return Ok(ZERO);
        }
        if numerator.sign() < 0 {
            return Ok(Self::rational(&numerator.neg(), divisor)?.neg());
        }
        let approx = numerator.rounded_binary64().map_err(|_| Unknown)? / f64::from(divisor);
        let den = D::dyadic(u64::from(divisor), 0);
        let product = |x: f64| {
            if !x.is_normal() {
                return Err(Unknown);
            }
            D::from_f64(x).mul(&den).map_err(|_| Unknown)
        };
        let mut a = approx;
        // The dyadic rounding and division may err on opposite sides
        // of a midpoint. Refuse an unproven bracket on exhaustion.
        for _ in 0..4 {
            let x = product(a)?;
            let side = x.cmp(numerator).map_err(|_| Unknown)?;
            if side == Equal {
                return Self::input(a);
            }
            let b = if side == Less {
                a.next_up()
            } else {
                a.next_down()
            };
            let y = product(b)?;
            let other = y.cmp(numerator).map_err(|_| Unknown)?;
            if other == Equal {
                return Self::input(b);
            }
            if other != side {
                let lo = a.min(b);
                let hi = a.max(b);
                let midpoint = x.add(&y).map_err(|_| Unknown)?.half();
                let score = match midpoint.cmp(numerator).map_err(|_| Unknown)? {
                    Greater => lo,
                    Less => hi,
                    Equal if lo.to_bits() & 1 == 0 => lo,
                    Equal => hi,
                };
                let raw = Interval::enclose(numerator)?;
                let proof = if divisor == 1 {
                    raw
                } else {
                    raw.mul(Interval::integer(3).reciprocal()?)?
                };
                return Self::paired(score, proof);
            }
            a = b;
        }
        Err(Unknown)
    }

    pub fn proof(&self) -> &Interval {
        &self.proof
    }

    pub(super) const fn integer(n: u32) -> Self {
        Self {
            score: n as f64,
            bounds: [n as f64; 2],
            proof: Interval::integer(n),
        }
    }

    pub(super) fn input(x: f64) -> Result<Self> {
        if !representable(x) {
            return Err(Unknown);
        }
        Self::paired(x, Interval::enclose(&D::from_f64(x))?)
    }

    fn paired(score: f64, proof: Interval) -> Result<Self> {
        if !representable(score) {
            return Err(Unknown);
        }
        let [lo, hi] = proof.binary()?;
        Ok(Self {
            score: if score == 0. { 0. } else { score },
            bounds: [lo.min(score), hi.max(score)],
            proof,
        })
    }

    pub(super) fn positive(self) -> Result<Self> {
        if self.bounds[0] > 0. {
            Ok(self)
        } else {
            Err(Unknown)
        }
    }

    pub(super) fn neg(self) -> Self {
        if self == ZERO {
            return ZERO;
        }
        Self {
            score: -self.score,
            bounds: [-self.bounds[1], -self.bounds[0]],
            proof: self.proof.neg(),
        }
    }

    pub(super) fn add(self, b: Self) -> Result<Self> {
        if self == ZERO {
            return Ok(b);
        }
        if b == ZERO {
            return Ok(self);
        }
        Self::paired(self.score + b.score, self.proof.add(b.proof)?)
    }

    pub(super) fn sub(self, b: Self) -> Result<Self> {
        self.add(b.neg())
    }

    pub(super) fn mul(self, b: Self) -> Result<Self> {
        if self == ZERO || b == ZERO {
            return Ok(ZERO);
        }
        let score = self.score * b.score;
        if score == 0. && self.score != 0. && b.score != 0. {
            return Err(Unknown);
        }
        Self::paired(score, self.proof.mul(b.proof)?)
    }

    /// The QR only divides by a positive norm, positive diagonal or vᵀv.
    pub(super) fn div(self, b: Self) -> Result<Self> {
        b.positive()?;
        if self == ZERO {
            return Ok(ZERO);
        }
        let score = self.score / b.score;
        if score == 0. && self.score != 0. {
            return Err(Unknown);
        }
        Self::paired(score, self.proof.mul(b.proof.reciprocal()?)?)
    }
}

pub(super) fn dot(a: &[Value], b: &[Value]) -> Result<Value> {
    debug_assert_eq!(a.len(), b.len());
    a.iter()
        .zip(b)
        .try_fold(ZERO, |s, (&x, &y)| s.add(x.mul(y)?))
}

/// The pivot score uses scaled squares in input order. For the proof,
/// sum endpoint squares with outward rounding, using zero as the exact
/// lower bound on each square of an interval containing the origin.
pub(super) fn norm(xs: impl IntoIterator<Item = Value>) -> Result<Value> {
    let (mut scale, mut sum) = (0_f64, 1_f64);
    let mut proof = Interval::integer(0);
    for x in xs {
        if x == ZERO {
            continue;
        }
        let a = x.score.abs();
        if a > 0. {
            let ratio = if a > scale { scale / a } else { a / scale };
            let squared = ratio * ratio;
            if scale > 0. && !squared.is_normal() {
                return Err(Unknown);
            }
            if a > scale {
                sum = 1. + sum * squared;
                scale = a;
            } else {
                sum += squared;
            }
        }
        proof = proof.add(x.proof.square()?)?;
    }
    Value::paired(scale * sum.sqrt(), proof.root()?)
}
