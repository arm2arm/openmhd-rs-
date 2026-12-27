//! Closed bounds for nonnegative expressions in W1–W5. Every rounded
//! operation is padded outwards. No interval with a nonfinite endpoint
//! or a zero denominator may certify a state.
use std::ops::{Add, Div, Mul};

#[derive(Clone, Copy, Debug)]
pub(super) struct Range(pub f64, pub f64);

impl Range {
    pub fn point(x: f64) -> Self {
        Self(x, x)
    }

    pub fn around(x: f64) -> Self {
        Self::padded(x, x)
    }

    fn padded(lo: f64, hi: f64) -> Self {
        if lo < 0.0 || lo > hi || !lo.is_finite() || !hi.is_finite() {
            return Self(f64::NAN, f64::NAN);
        }
        Self(lo.next_down().max(0.0), hi.next_up())
    }

    pub fn valid(self) -> bool {
        self.0 >= 0.0 && self.0 <= self.1 && self.1.is_finite()
    }

    pub fn sqrt(self) -> Self {
        Self::padded(self.0.sqrt(), self.1.sqrt())
    }

    pub fn pair(self) -> [f64; 2] {
        [self.0, self.1]
    }

    pub fn error(self, other: Self) -> f64 {
        (self.1 - other.0)
            .abs()
            .max((other.1 - self.0).abs())
            .next_up()
    }
}

impl Add for Range {
    type Output = Self;
    fn add(self, b: Self) -> Self {
        if self.1 == 0.0 {
            return b;
        }
        if b.1 == 0.0 {
            return self;
        }
        Self::padded(self.0 + b.0, self.1 + b.1)
    }
}

impl Mul for Range {
    type Output = Self;
    fn mul(self, b: Self) -> Self {
        if (self.1 == 0.0 || b.1 == 0.0) && self.valid() && b.valid() {
            return Self::point(0.0);
        }
        Self::padded(self.0 * b.0, self.1 * b.1)
    }
}

impl Div for Range {
    type Output = Self;
    fn div(self, b: Self) -> Self {
        if b.0 <= 0.0 {
            return Self(f64::NAN, f64::NAN);
        }
        Self::padded(self.0 / b.1, self.1 / b.0)
    }
}
