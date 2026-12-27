//! Fixed-point endpoints for O2a proofs. No pivot score enters this module.
//! Magnitudes are unsigned little-endian multiples of 2^-288.

use super::super::D;
use super::{Error, Error::BoundaryQRDecisionUnresolved as Unknown, Result};
use crate::three_d::GeometryError3;
use std::cmp::Ordering;

const WORDS: usize = 16;
const FRAC: i32 = 288;

impl From<GeometryError3> for Error {
    fn from(_: GeometryError3) -> Self {
        Unknown
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Endpoint {
    sign: i8,
    words: [u32; WORDS],
}

impl Endpoint {
    const ZERO: Self = Self {
        sign: 0,
        words: [0; WORDS],
    };

    /// Sign, binary exponent, little-endian magnitude. Trailing high
    /// words may be zero. All three are needed for proof serialization.
    pub fn parts(&self) -> (i8, i32, &[u32]) {
        (self.sign, -FRAC, &self.words)
    }

    pub(super) fn exact(self) -> Result<D> {
        if self.sign == 0 {
            return Ok(D::zero());
        }
        Ok(D::from_components(self.sign, -FRAC, &self.words)?)
    }

    fn neg(self) -> Self {
        Self {
            sign: -self.sign,
            ..self
        }
    }

    fn next_magnitude(mut self) -> Result<Self> {
        for word in &mut self.words {
            let (new, overflow) = word.overflowing_add(1);
            *word = new;
            if !overflow {
                return Ok(self);
            }
        }
        Err(Unknown)
    }

    fn round(d: &D, up: bool) -> Result<Self> {
        let (sign, exp, limbs) = d.components();
        if sign == 0 {
            return Ok(Self::ZERO);
        }
        let offset = exp.checked_add(FRAC).ok_or(Unknown)?;
        let base = offset.div_euclid(32);
        let shift = offset.rem_euclid(32);
        let mut words = [0; WORDS];
        let mut sticky = false;
        for (i, &word) in limbs.iter().enumerate() {
            let bits = u64::from(word) << shift;
            for (j, part) in [bits as u32, (bits >> 32) as u32].into_iter().enumerate() {
                if part == 0 {
                    continue;
                }
                let index = i64::from(base) + (i + j) as i64;
                if index < 0 {
                    sticky = true;
                } else if index >= WORDS as i64 {
                    return Err(Unknown);
                } else {
                    words[index as usize] |= part;
                }
            }
        }
        let rounded = Self { sign, words };
        if sticky && (up == (sign > 0)) {
            return rounded.next_magnitude();
        }
        if words == [0; WORDS] {
            return Ok(Self::ZERO);
        }
        Ok(rounded)
    }

    fn binary(self, up: bool) -> Result<f64> {
        let x = self.exact()?;
        let score = x.rounded_binary64()?;
        let order = D::from_f64(score).cmp(&x)?;
        Ok(match (order, up) {
            (Ordering::Less, true) => score.next_up(),
            (Ordering::Greater, false) => score.next_down(),
            _ => score,
        })
    }

    /// Find a tight grid bracket for x -> x² or x -> x b. Test
    /// each candidate exactly. No rounded division or sqrt is involved.
    fn inverse_image(self, reciprocal: bool, up: bool) -> Result<Self> {
        if self.sign < 0 || (reciprocal && self.sign == 0) {
            return Err(Unknown);
        }
        if self.sign == 0 {
            return Ok(Self::ZERO);
        }
        let input = self.exact()?;
        let one = D::one();
        let compare = |x: Self| -> Result<Ordering> {
            let value = x.exact()?;
            Ok(if reciprocal {
                value.mul(&input)?.cmp(&one)?
            } else {
                value.mul(&value)?.cmp(&input)?
            })
        };
        let mut low = Self::ZERO;
        for i in (0..32 * WORDS).rev() {
            let mut probe = low;
            probe.sign = 1;
            probe.words[i / 32] |= 1_u32 << (i % 32);
            match compare(probe)? {
                Ordering::Less => low = probe,
                Ordering::Equal => return Ok(probe),
                Ordering::Greater => (),
            }
        }
        let mut high = low.next_magnitude()?;
        high.sign = 1;
        if compare(low)? != Ordering::Less || compare(high)? != Ordering::Greater {
            return Err(Unknown);
        }
        Ok(if up { high } else { low })
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Interval {
    lo: Endpoint,
    hi: Endpoint,
}

impl Interval {
    pub fn endpoints(&self) -> (&Endpoint, &Endpoint) {
        (&self.lo, &self.hi)
    }

    pub(super) const fn integer(n: u32) -> Self {
        let mut p = Endpoint::ZERO;
        p.words[(FRAC / 32) as usize] = n;
        p.sign = if n == 0 { 0 } else { 1 };
        Self { lo: p, hi: p }
    }

    pub(super) fn enclose(d: &D) -> Result<Self> {
        Self::between(d, d)
    }

    pub(super) fn between(lo: &D, hi: &D) -> Result<Self> {
        if lo.cmp(hi)?.is_gt() {
            return Err(Unknown);
        }
        Ok(Self {
            lo: Endpoint::round(lo, false)?,
            hi: Endpoint::round(hi, true)?,
        })
    }

    pub(super) fn binary(self) -> Result<[f64; 2]> {
        Ok([self.lo.binary(false)?, self.hi.binary(true)?])
    }

    pub(super) fn neg(self) -> Self {
        Self {
            lo: self.hi.neg(),
            hi: self.lo.neg(),
        }
    }

    pub(super) fn add(self, b: Self) -> Result<Self> {
        Self::between(
            &self.lo.exact()?.add(&b.lo.exact()?)?,
            &self.hi.exact()?.add(&b.hi.exact()?)?,
        )
    }

    pub(super) fn mul(self, b: Self) -> Result<Self> {
        let (l, h) = (self.lo.exact()?, self.hi.exact()?);
        let (a, z) = (b.lo.exact()?, b.hi.exact()?);
        let first = l.mul(&a)?;
        let (mut lo, mut hi) = (&first, &first);
        let more = [l.mul(&z)?, h.mul(&a)?, h.mul(&z)?];
        for v in &more {
            if v.cmp(lo)?.is_lt() {
                lo = v;
            }
            if v.cmp(hi)?.is_gt() {
                hi = v;
            }
        }
        Self::between(lo, hi)
    }

    pub(super) fn square(self) -> Result<Self> {
        let l = self.lo.exact()?;
        let h = self.hi.exact()?;
        let (a, b) = (l.mul(&l)?, h.mul(&h)?);
        if self.lo.sign >= 0 {
            return Self::between(&a, &b);
        }
        if self.hi.sign <= 0 {
            return Self::between(&b, &a);
        }
        Self::between(&D::zero(), if a.cmp(&b)?.is_gt() { &a } else { &b })
    }

    pub(super) fn root(self) -> Result<Self> {
        Ok(Self {
            lo: self.lo.inverse_image(false, false)?,
            hi: self.hi.inverse_image(false, true)?,
        })
    }

    pub(super) fn reciprocal(self) -> Result<Self> {
        if self.lo.sign <= 0 {
            return Err(Unknown);
        }
        Ok(Self {
            lo: self.hi.inverse_image(true, false)?,
            hi: self.lo.inverse_image(true, true)?,
        })
    }
}
