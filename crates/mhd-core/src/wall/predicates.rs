//! Signs near a bisection endpoint are decisions, not toleranced residuals.
//! Retain the exact dyadic value of sums and products for these decisions.
//! A floating expansion is ordered from the smallest term to the largest.

use super::Incident;
use std::cmp::Ordering;

#[derive(Clone, Default)]
struct Exact(Vec<f64>);

impl Exact {
    fn new(x: f64) -> Self {
        Self(if x == 0.0 { Vec::new() } else { vec![x] })
    }

    fn accumulate(&mut self, mut x: f64) {
        let mut i = 0;
        for j in 0..self.0.len() {
            let y = self.0[j];
            let sum = x + y;
            let v = sum - x;
            // Error-free TwoSum (round to nearest with gradual underflow).
            let tail = (x - (sum - v)) + (y - v);
            if tail != 0.0 {
                self.0[i] = tail;
                i += 1;
            }
            x = sum;
        }
        self.0.truncate(i);
        if x != 0.0 {
            self.0.push(x);
        }
    }

    fn add(mut self, rhs: &Self) -> Self {
        for &x in &rhs.0 {
            self.accumulate(x);
        }
        self
    }

    fn sub(mut self, rhs: &Self) -> Self {
        for &x in &rhs.0 {
            self.accumulate(-x);
        }
        self
    }

    fn mul(&self, rhs: &Self) -> Self {
        let mut out = Self::default();
        for &x in &self.0 {
            for &y in &rhs.0 {
                let p = x * y;
                // With at most 106 significand bits the trailing term must
                // remain representable. Decline very small products too.
                if !p.is_finite() || p.abs() < f64::MIN_POSITIVE * 2.0_f64.powi(106) {
                    return Self::new(f64::NAN);
                }
                out.accumulate(x.mul_add(y, -p));
                out.accumulate(p);
            }
        }
        out
    }

    fn scale(&self, x: f64) -> Self {
        self.mul(&Self::new(x))
    }

    fn square(&self) -> Self {
        self.mul(self)
    }

    fn cube(&self) -> Self {
        self.square().mul(self)
    }

    fn sign(self) -> Option<Ordering> {
        if self.0.iter().all(|v| v.is_finite()) {
            self.0.last().unwrap_or(&0.0).partial_cmp(&0.0)
        } else {
            None
        }
    }
}

pub(super) struct Signs {
    rho: Exact,
    five_p: Exact,
    b2: Exact,
    a2: Exact,
}

impl Signs {
    pub(super) fn new(q: &Incident) -> Self {
        let axis = q.owner.patch.axis();
        Self {
            rho: Exact::new(q.gas.density),
            five_p: Exact::new(q.gas.pressure).scale(5.0),
            b2: q
                .gas
                .magnetic
                .iter()
                .fold(Exact::default(), |sum, &b| sum.add(&Exact::new(b).square())),
            a2: Exact::new(q.gas.velocity[axis])
                .sub(&Exact::new(q.wall[axis]))
                .square(),
        }
    }

    /// Sign of c² - cf0² after multiplying by 3 rho.
    fn speed(&self, c: f64) -> Option<Ordering> {
        Exact::new(c)
            .square()
            .mul(&self.rho)
            .scale(3.0)
            .sub(&self.five_p)
            .sub(&self.b2.scale(3.0))
            .sign()
    }

    pub(super) fn contact_ceiling(&self, initial: f64) -> Option<f64> {
        let mut c = initial;
        for _ in 0..32 {
            if !c.is_finite() || c <= 0.0 {
                return None;
            }
            if self.speed(c)? == Ordering::Less {
                c = c.next_up();
            } else if self.speed(c.next_down())? == Ordering::Less {
                return Some(c);
            } else {
                c = c.next_down();
            }
        }
        None
    }

    /// Compare the positive W5 velocity to a. Clear (1+x)(1+4x) rho.
    pub(super) fn shock(&self, x: f64) -> Option<Ordering> {
        let x = Exact::new(x);
        let one = Exact::new(1.0);
        let d = one.clone().add(&x);
        let factor = self
            .five_p
            .mul(&d)
            .add(&self.b2.mul(&d.scale(3.0).add(&x.scale(1.5))));
        x.square()
            .scale(3.0)
            .mul(&factor)
            .sub(&self.a2.mul(&self.rho).mul(&d).mul(&one.add(&x.scale(4.0))))
            .sign()
    }

    /// Sign of I(t) - |a|. Compare 2 X^(3/2) with 2 Y^(3/2) + sqrt(C)
    /// where X=5p+3B², Y=5p+3B²t, C=(3B²a)² 3rho. Check the
    /// sign of the first difference before squaring a second time.
    pub(super) fn fan(&self, t: f64) -> Option<Ordering> {
        let t = Exact::new(t);
        let z = self.rho.scale(3.0);
        let b = self.b2.scale(3.0);
        if b.clone().sign()? == Ordering::Equal {
            return Exact::new(1.0)
                .sub(&t)
                .square()
                .scale(9.0)
                .mul(&self.five_p)
                .sub(&self.a2.mul(&z))
                .sign();
        }
        let x3 = self.five_p.clone().add(&b).cube();
        let y3 = self.five_p.clone().add(&b.mul(&t)).cube();
        let c = b.square().mul(&self.a2).mul(&z);
        let left = x3.sub(&y3).scale(4.0).sub(&c);
        if left.clone().sign()? != Ordering::Greater {
            return Some(Ordering::Less);
        }
        left.square().sub(&y3.mul(&c).scale(16.0)).sign()
    }
}
