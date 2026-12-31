//! Normal mass flux only. Sample the ideal-gas Riemann solution at zero
//! in the face frame. This diagnostic is restricted to non-vacuum states.
use crate::{
    gas::Primitive,
    vector::{Vec3, dot, sub},
};

#[derive(Clone, Copy)]
struct Side {
    rho: f64,
    pressure: f64,
    u: f64,
    sound: f64,
}

impl Side {
    fn wave(self, pressure: f64, gamma: f64) -> f64 {
        let ratio = pressure / self.pressure;
        if ratio > 1. {
            let square = ((gamma + 1.) * pressure + (gamma - 1.) * self.pressure) * self.rho;
            (pressure - self.pressure) * (2. / square).sqrt()
        } else {
            2. * self.sound / (gamma - 1.) * (ratio.powf((gamma - 1.) / (2. * gamma)) - 1.)
        }
    }

    /// Reflect a right donor to the left before sampling.
    fn sample(self, pressure: f64, velocity: f64, sign: f64, gamma: f64) -> f64 {
        let u = sign * self.u;
        let ratio = pressure / self.pressure;
        let c = self.sound;
        if ratio > 1. {
            let speed = u - c * (((gamma + 1.) * ratio + gamma - 1.) / (2. * gamma)).sqrt();
            if speed >= 0. {
                return self.rho * self.u;
            }
            let a = (gamma - 1.) / (gamma + 1.);
            return self.rho * (ratio + a) / (a * ratio + 1.) * velocity;
        }
        if u >= c {
            return self.rho * self.u;
        }
        let tail = sign * velocity - c * ratio.powf((gamma - 1.) / (2. * gamma));
        if tail <= 0. {
            return self.rho * ratio.powf(1. / gamma) * velocity;
        }
        let middle = (2. * c + (gamma - 1.) * u) / (gamma + 1.);
        sign * self.rho * (middle / c).powf(2. / (gamma - 1.)) * middle
    }
}

pub(super) fn mass(
    left: &Primitive,
    right: &Primitive,
    normal: Vec3,
    frame: Vec3,
    gamma: f64,
) -> f64 {
    let side = |q: &Primitive| Side {
        rho: q.density,
        pressure: q.pressure,
        u: dot(sub(q.velocity, frame), normal),
        sound: (gamma * q.pressure / q.density).sqrt(),
    };
    let (a, b) = (side(left), side(right));
    let residual = |p| a.wave(p, gamma) + b.wave(p, gamma) + (b.u - a.u);
    let mut lo = 0.;
    let mut hi = a.pressure.max(b.pressure);
    assert!(residual(lo) < 0., "vacuum in face comparison");
    while residual(hi) < 0. {
        hi *= 2.;
        assert!(hi.is_finite());
    }
    for _ in 0..64 {
        let p = (lo + hi) * 0.5;
        if residual(p) > 0. {
            hi = p;
        } else {
            lo = p;
        }
    }
    let pressure = (lo + hi) * 0.5;
    assert!(pressure > 0. && residual(pressure).abs() <= 1e-12);
    let velocity = (a.u + b.u + b.wave(pressure, gamma) - a.wave(pressure, gamma)) * 0.5;
    if velocity >= 0. {
        a.sample(pressure, velocity, 1., gamma)
    } else {
        b.sample(pressure, velocity, -1., gamma)
    }
}

#[test]
fn normal_flux() {
    use crate::gas::TRACERS;
    let q = |rho, u| Primitive {
        density: rho,
        velocity: [0., u, 0.5],
        pressure: 0.6,
        tracers: [0.; TRACERS],
    };
    let check = |left, right, boost, expected: f64| {
        for (a, b, sign) in [(left, right, 1.), (right, left, -1.)] {
            let flux = mass(&a, &b, [0., sign, 0.], [0., -boost, 0.7], 5. / 3.);
            assert!((flux - sign * expected).abs() < 1e-12, "{flux} {expected}");
        }
    };
    // Two shocks. For equal incident speeds and sounds of one,
    // the outgoing speed solves 3 s² + 2 s − 4 = 0.
    let s = (13_f64.sqrt() - 1.) / 3.;
    check(q(1., 1.), q(1., -1.), 0., 0.);
    check(q(1., 1.), q(1., -1.), 0.3, (1. + 1. / s) * 0.3);
    check(q(1., 1.), q(1., -1.), 1.2, 2.2);
    // A contact passing the face from either side.
    check(q(1., 0.), q(2., 0.), 0.5, 0.5);
    check(q(1., 0.), q(2., 0.), -0.5, -1.);
    // Two rarefactions. The star sound speed is 2/3 and density (2/3)^3.
    // In the fan with boost 0.8 the sonic sample has u = c = 0.7.
    check(q(1., -1.), q(1., 1.), 0.1, 0.1 * (2.0_f64 / 3.).powi(3));
    check(q(1., -1.), q(1., 1.), 0.8, 0.7_f64.powi(4));
    check(q(1., -1.), q(1., 1.), 2.5, 1.5);
}
