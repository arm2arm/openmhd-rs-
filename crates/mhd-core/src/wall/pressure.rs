//! W3 and W5 in transformed coordinates. W2 and W4 are retained as
//! independent, high-precision reference calculations in the benchmark.
use super::{Branch, Error, Incident, Limits, Probe, Range, Root, Stage, predicates::Signs};
use std::cmp::Ordering;

pub(super) struct Solution {
    pub branch: Branch,
    pub root: Root,
    pub probe: Option<Probe>,
    pub ratio: f64,
    pub thermal: f64,
    pub traction: f64,
    pub waves: [f64; 2],
    pub cfl: f64,
    pub speed_limit: f64,
}

struct Curve {
    rho: Range,
    p: Range,
    m: Range,
    p0: Range,
    g: Range,
    b: Range,
    cf: Range,
    signs: Signs,
}

impl Curve {
    fn new(q: &Incident) -> Self {
        let rho = Range::point(q.gas.density);
        let p = Range::point(q.gas.pressure);
        let b2 = q.gas.magnetic.iter().fold(Range::point(0.0), |sum, &x| {
            let v = Range::point(x.abs());
            sum + v * v
        });
        let m = b2 * Range::point(0.5);
        let g = p * Range::point(5.0) / (rho * Range::point(3.0));
        let b = b2 / rho;
        Self {
            rho,
            p,
            m,
            p0: p + m,
            g,
            b,
            cf: (g + b).sqrt(),
            signs: Signs::new(q),
        }
    }

    fn integral(&self, t: f64) -> Range {
        let x = self.g + self.b;
        let y = self.g + self.b * Range::point(t);
        Range::point(2.0) * Range::around(1.0 - t) * (x + (x * y).sqrt() + y) / (self.cf + y.sqrt())
    }

    fn jump(&self, x: Range) -> Range {
        let h = x * Range::point(3.0) / (Range::point(1.0) + x);
        x * (self.p * Range::point(5.0) + (Range::point(6.0) + h) * self.m)
    }

    fn speed(&self, shock: bool, point: f64) -> Range {
        if shock {
            let x = Range::point(point);
            (self.jump(x) * (x * Range::point(3.0))
                / (self.rho * (Range::point(1.0) + x * Range::point(4.0))))
            .sqrt()
        } else {
            self.integral(point)
        }
    }

    // The W3 speed is negative and increases with t. W5 is positive
    // and increases with x. The interval fast path never decides a tie.
    fn compare(&self, shock: bool, point: f64, target: Range) -> Option<Ordering> {
        let wave = self.speed(shock, point);
        if !wave.valid() {
            return None;
        }
        let order = if wave.1 < target.0 {
            Ordering::Less
        } else if wave.0 > target.1 {
            Ordering::Greater
        } else if shock {
            self.signs.shock(point)?
        } else {
            self.signs.fan(point)?
        };
        Some(if shock { order } else { order.reverse() })
    }

    fn pressure(&self, shock: bool, bracket: Range) -> Range {
        if shock {
            // Evaluate h at each endpoint. Mapping the entire bracket
            // through the quotient would add artificial dependency width.
            let lo = self.p0 + self.jump(Range::point(bracket.0));
            let hi = self.p0 + self.jump(Range::point(bracket.1));
            Range(lo.0, hi.1)
        } else {
            let t = bracket;
            let t2 = t * t;
            t2 * t2 * t * (self.p + self.m * t)
        }
    }
}

fn unresolved(stage: Stage, expansions: u16, bisections: u16) -> Error {
    Error::PressureUnresolved {
        stage,
        expansions,
        bisections,
    }
}

/// For nonnegative wave magnitude and pressure compare a conservative
/// upper bound on the error with a lower bound on 10^-12 of the scale.
fn tolerance(scale: f64) -> f64 {
    (scale / 1e12).next_down()
}

pub(super) fn solve(q: &Incident, a: f64, limits: Limits) -> Result<Solution, Error> {
    let curve = Curve::new(q);
    let p = q.gas.pressure;
    let m = 0.5 * super::dot(q.gas.magnetic, q.gas.magnetic);
    let cf = ((5.0 / 3.0 * p + 2.0 * m) / q.gas.density).sqrt();
    let incident_error = unresolved(Stage::Incident, 0, 0);
    if !a.is_finite()
        || !curve.cf.valid()
        || !curve.p0.valid()
        || curve.cf.0 <= 0.0
        || curve.p0.0 <= 0.0
        || !cf.is_finite()
        || cf <= 0.0
        || (m == 0.0 && q.gas.magnetic.iter().any(|&v| v != 0.0))
    {
        return Err(incident_error);
    }
    let pressure_limit = tolerance(curve.p0.0);
    if a == 0.0 {
        if (curve.p0.1 - curve.p0.0).next_up() > pressure_limit {
            return Err(incident_error);
        }
        return Ok(Solution {
            branch: Branch::Contact,
            ratio: 1.0,
            thermal: p,
            traction: p + m,
            root: Root {
                bracket: [1.0, 1.0],
                point: 1.0,
                pressure: curve.p0.pair(),
                expansions: 0,
                bisections: 0,
                velocity_error_bound: 0.0,
            },
            waves: [0.0; 2],
            probe: None,
            cfl: curve.signs.contact_ceiling(cf).ok_or(incident_error)?,
            speed_limit: tolerance(curve.cf.0),
        });
    }

    let target = Range::around(a.abs());
    let speed_limit = tolerance(curve.cf.0.max(target.0));
    let shock = a > 0.0;
    let probe = if shock {
        None
    } else {
        let vacuum = curve.integral(0.0);
        if !vacuum.valid() || !target.valid() {
            return Err(incident_error);
        }
        let probe = Probe {
            a,
            vacuum: vacuum.pair(),
        };
        let margin = (curve.cf.1.max(target.1) / 1e12).next_up();
        if (vacuum.1 - target.0).next_up() < -margin {
            return Err(Error::VacuumEncounter(probe));
        }
        if (vacuum.0 - target.1).next_down() <= margin {
            return Err(Error::VacuumThresholdUnresolved(probe));
        }
        Some(probe)
    };

    let mut expansions = 0;
    let mut lo = 0.0;
    let mut hi = 1.0;
    if shock {
        loop {
            let failure = unresolved(Stage::ShockBracket, expansions, 0);
            if !target.valid() || 3.0 * hi / (1.0 + hi) >= 3.0 {
                return Err(failure);
            }
            if curve.compare(true, hi, target).ok_or(failure)? != Ordering::Less {
                break;
            }
            if expansions >= limits.expansions.min(128) {
                return Err(failure);
            }
            expansions += 1;
            hi *= 2.0;
        }
    }
    let stage = if shock {
        Stage::ShockBisection
    } else {
        Stage::FanBisection
    };
    let max_steps = limits.bisections.min(256);
    let mut width = hi;
    for k in 1..=max_steps {
        width *= 0.5;
        let mid = lo + width;
        let failure = unresolved(stage, expansions, k - 1);
        // An unrepresentable midpoint cannot supply a dyadic split history.
        if mid - lo != width || hi - mid != width {
            return Err(failure);
        }
        if curve.compare(shock, mid, target).ok_or(failure)? == Ordering::Less {
            lo = mid;
        } else {
            hi = mid;
        }
        let bracket = Range(lo, hi);
        let pressure = curve.pressure(shock, bracket);
        if !pressure.valid()
            || pressure.0 <= 0.0
            || (pressure.1 - pressure.0).next_up() > pressure_limit
        {
            continue;
        }
        let point = lo + 0.5 * width;
        let velocity = curve.speed(shock, point);
        let error = velocity.error(target);
        if !velocity.valid() || error > speed_limit {
            continue;
        }
        let root = Root {
            point,
            bracket: bracket.pair(),
            pressure: pressure.pair(),
            velocity_error_bound: error,
            expansions,
            bisections: k,
        };
        let (branch, ratio, thermal, traction, waves, cfl) = if shock {
            let x = point;
            let h = 3.0 * x / (1.0 + x);
            let r = 1.0 + h;
            if lo <= 0.0 || r <= 1.0 || r >= 4.0 {
                continue;
            }
            let thermal = p + x * (5.0 * p + m * h * h);
            let traction = p + m + x * (5.0 * p + (6.0 + h) * m);
            // Cancel x in a_wave(x)/h(x) before rounding. A tiny shock
            // can pass the incident-scale residual test even if its h
            // has a large relative error. Enclose the speed separately.
            let speed = (1.0 + x)
                * ((5.0 * p + (6.0 + h) * m) / (3.0 * q.gas.density * (1.0 + 4.0 * x))).sqrt();
            let f = Range::point;
            let h_span = f(3.0) * bracket / (f(1.0) + bracket);
            let factor = f(5.0) * curve.p + (f(6.0) + h_span) * curve.m;
            let denom = f(3.0) * curve.rho * (f(1.0) + f(4.0) * bracket);
            let speeds = (f(1.0) + bracket) * (factor / denom).sqrt();
            if !speeds.valid()
                || speed < speeds.0
                || speed > speeds.1
                || (speeds.1 - speeds.0).next_up() > speed_limit
            {
                continue;
            }
            let bound = speeds.1;
            (Branch::Shock, r, thermal, traction, [-speed; 2], bound)
        } else {
            let t = point;
            let r = t * t * t;
            let thermal = p * r * t * t;
            let traction = thermal + m * r * r;
            let tail = -t * ((5.0 / 3.0 * p + 2.0 * m * t) / q.gas.density).sqrt();
            (
                Branch::Fan,
                r,
                thermal,
                traction,
                [a - cf, tail],
                (target + curve.cf).1,
            )
        };
        if !ratio.is_finite()
            || !thermal.is_finite()
            || thermal <= 0.0
            || ratio <= 0.0
            || !traction.is_finite()
            || traction < pressure.0
            || traction > pressure.1
            || !cfl.is_finite()
            || !waves
                .iter()
                .all(|v| v.is_finite() && *v < 0.0 && v.abs() <= cfl)
            || waves[0] > waves[1]
            || (!shock && (waves[0] == waves[1] || ratio >= 1.0))
        {
            return Err(unresolved(stage, expansions, k));
        }
        return Ok(Solution {
            branch,
            root,
            probe,
            ratio,
            thermal,
            traction,
            waves,
            cfl,
            speed_limit,
        });
    }
    Err(unresolved(stage, expansions, max_steps))
}
