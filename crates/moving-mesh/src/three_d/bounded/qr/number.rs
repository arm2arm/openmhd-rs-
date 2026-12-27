//! Binary64 pivot scores and separate outward enclosures for the same branch.

use super::{Error::BoundaryQRDecisionUnresolved as Unknown, Result};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Value {
    pub score: f64,
    pub bounds: [f64; 2],
}

pub(super) const ZERO: Value = Value::point(0.);
pub(super) const ONE: Value = Value::point(1.);

fn representable(x: f64) -> bool {
    x.is_normal() || x == 0.
}

impl Value {
    pub(super) fn root(self) -> Result<Self> {
        let [lo, hi] = self.positive()?.bounds;
        Self::outward(self.score.sqrt(), lo.sqrt(), hi.sqrt())?.positive()
    }

    /// Round a dyadic numerator divided by the common basis divisor.
    /// A rounded numerator is used only to locate a bracket. All
    /// comparisons, including the final midpoint test, use exact inputs.
    pub(in super::super) fn rational(numerator: &super::super::D, divisor: u8) -> Result<Self> {
        use super::super::D;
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
                return Ok(Self::point(a));
            }
            let b = if side == Less {
                a.next_up()
            } else {
                a.next_down()
            };
            let y = product(b)?;
            let other = y.cmp(numerator).map_err(|_| Unknown)?;
            if other == Equal {
                return Ok(Self::point(b));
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
                return Ok(Self {
                    score,
                    bounds: [lo, hi],
                });
            }
            a = b;
        }
        Err(Unknown)
    }

    pub(super) const fn point(x: f64) -> Self {
        Self {
            score: x,
            bounds: [x, x],
        }
    }

    pub(super) fn input(x: f64) -> Result<Self> {
        if !representable(x) {
            return Err(Unknown);
        }
        Ok(if x == 0. { ZERO } else { Self::point(x) })
    }

    fn outward(score: f64, lo: f64, hi: f64) -> Result<Self> {
        if !(lo <= hi && lo.is_finite() && hi.is_finite() && representable(score)) {
            return Err(Unknown);
        }
        let bounds = [lo.next_down().min(score), hi.next_up().max(score)];
        if bounds.iter().any(|x| !x.is_finite()) {
            return Err(Unknown);
        }
        Ok(Self {
            score: if score == 0. { 0. } else { score },
            bounds,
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
        }
    }

    pub(super) fn add(self, b: Self) -> Result<Self> {
        if self == ZERO {
            return Ok(b);
        }
        if b == ZERO {
            return Ok(self);
        }
        Self::outward(
            self.score + b.score,
            self.bounds[0] + b.bounds[0],
            self.bounds[1] + b.bounds[1],
        )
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
        let [a, u] = self.bounds;
        let [c, v] = b.bounds;
        Self::outward(
            score,
            (a * c).min(a * v).min(u * c).min(u * v),
            (a * c).max(a * v).max(u * c).max(u * v),
        )
    }

    /// The QR only divides by a positive norm, positive diagonal or vᵀv.
    pub(super) fn div(self, b: Self) -> Result<Self> {
        let [c, v] = b.positive()?.bounds;
        if self == ZERO {
            return Ok(ZERO);
        }
        let [a, u] = self.bounds;
        let score = self.score / b.score;
        if score == 0. && self.score != 0. {
            return Err(Unknown);
        }
        Self::outward(score, (a / c).min(a / v), (u / c).max(u / v))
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
    let (mut lo, mut hi) = (0_f64, 0_f64);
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
        let [l, h] = x.bounds;
        let min = l.max(-h).max(0.);
        let max = h.max(-l);
        lo = (lo + (min * min).next_down().max(0.)).next_down().max(0.);
        hi = (hi + (max * max).next_up()).next_up();
    }
    if hi == 0. {
        return Ok(ZERO);
    }
    // A computed zero can also be the result of cancellation. Keep its
    // uncertainty so that callers cannot certify a division by that tail.
    let mut norm = Value::outward(scale * sum.sqrt(), lo.sqrt(), hi.sqrt())?;
    norm.bounds[0] = norm.bounds[0].max(0.);
    Ok(norm)
}
