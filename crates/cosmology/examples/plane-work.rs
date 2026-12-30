//! Plane-symmetric, equal-mass control. See gas-box/shock/planes/COLD.md.
//! The first n points are gas faces. The remaining n keep their dark labels.
//! Positions are unwrapped, with no relative path allowed to span a period.
use std::io::{self, Write};

#[path = "plane_work/inertia.rs"]
mod inertia;

const F: f64 = 0.16;
const GAMMA: f64 = 5. / 3.;
const COLD: f64 = 1e-6 / (GAMMA * (GAMMA - 1.));
const EPOCHS: [f64; 10] = [0.5, 0.8, 0.9, 0.95, 1., 1.05, 1.1, 1.2, 1.35, 1.5];

#[derive(Clone)]
struct State {
    x: Vec<f64>,
    v: Vec<f64>,
    // Integrated internal energy in each gas interval.
    heat: Vec<f64>,
}

#[derive(Clone, Copy)]
enum Law {
    Local,
    Strain,
    Curvature,
    Compact,
}

impl Law {
    /// Neighbours in the original, uniform mass coordinate.
    fn excess(self, left: f64, here: f64, right: f64) -> f64 {
        let common = match self {
            Self::Local => 0.,
            Self::Strain => here.min(right).min(left),
            Self::Curvature | Self::Compact => here.min(0.5 * (left + right)),
        };
        let speed = here - common;
        // Two-interval steady cold front scale. See sampling/COMPACT.md.
        match self {
            Self::Compact => speed * (2. * (GAMMA + 1.)).sqrt() / std::f64::consts::PI,
            _ => speed,
        }
    }
}

struct Sheet {
    n: usize,
    mass: Vec<f64>,
    law: Law,
    inertia: Option<inertia::Inertia>,
}

fn width(x: &[f64], i: usize, n: usize) -> f64 {
    if i + 1 == n {
        1. + x[0] - x[i]
    } else {
        x[i + 1] - x[i]
    }
}

struct Path {
    x: Vec<f64>,
    velocity: Vec<f64>,
    heat: Vec<f64>,
    gravity: Vec<f64>,
    gas_rhs: Option<Vec<f64>>,
}

impl Sheet {
    fn new(n: usize, law: Law) -> (Self, State) {
        use std::f64::consts::TAU;
        let mut x = Vec::new();
        let mut v = Vec::new();
        let mut mass = Vec::new();
        for (offset, part) in [(0., F), (0.5, 1. - F)] {
            for i in 0..n {
                let q = (i as f64 + offset) / n as f64 - 0.5;
                let shift = -0.1 * (TAU * q).sin() / TAU;
                x.push(q + shift);
                v.push(0.1_f64.sqrt() * shift);
                mass.push(part / n as f64);
            }
        }
        let heat = (0..n)
            .map(|i| mass[i] * COLD * (n as f64 * width(&x, i, n)).powf(1. - GAMMA))
            .collect();
        (
            Self {
                n,
                mass,
                law,
                inertia: None,
            },
            State { x, v, heat },
        )
    }

    fn sum(&self, values: &[f64]) -> f64 {
        self.mass.iter().zip(values).map(|(m, v)| m * v).sum()
    }

    fn kinetic(&self, s: &State) -> f64 {
        if self.inertia.is_some() {
            return inertia::kinetic(self, s);
        }
        self.mass
            .iter()
            .zip(&s.v)
            .map(|(m, v)| 0.5 * m * v * v)
            .sum()
    }

    fn order(&self, x: &[f64]) -> Vec<usize> {
        let mut order: Vec<_> = (0..x.len()).collect();
        order.sort_by(|&i, &j| x[i].total_cmp(&x[j]));
        assert!(x[order[x.len() - 1]] - x[order[0]] < 1.);
        order
    }

    // Sum m_i m_j (|d| - d²) over unordered pairs by prefix moments.
    fn binding(&self, x: &[f64]) -> f64 {
        let center = self.sum(x);
        let mut left = 0.;
        let mut sum = 0.;
        for i in self.order(x) {
            let m = self.mass[i];
            sum += m * ((2. * left + m - 1.) * x[i] - (x[i] - center).powi(2));
            left += m;
        }
        0.75 * sum
    }

    /// The smooth background is linear. For each rank inversion subtract the
    /// part of the old sheet force after the crossing and add its opposite.
    fn average(&self, x: &[f64], y: &[f64], start: &[usize]) -> Vec<f64> {
        let mut order = start.to_vec();
        let center = 0.5 * (self.sum(x) + self.sum(y));
        let mut g = vec![0.; x.len()];
        let mut left = 0.;
        for &i in start {
            g[i] = 1.5 * (0.5 * (x[i] + y[i]) - center + 0.5 - left - 0.5 * self.mass[i]);
            left += self.mass[i];
        }
        for k in 1..order.len() {
            let mut j = k;
            while j > 0 {
                let (l, r) = (order[j - 1], order[j]);
                if y[l] <= y[r] {
                    break;
                }
                let after = y[l] - y[r];
                let change = 1.5 * after / (after + (x[r] - x[l]));
                g[l] -= change * self.mass[r];
                g[r] += change * self.mass[l];
                order.swap(j - 1, j);
                j -= 1;
            }
        }
        // Stationary coincidences have zero pair force. Each coincident block
        // sees a common mass-weighted acceleration.
        let mut i = 0;
        while i < order.len() {
            let mut end = i + 1;
            while end < order.len() && y[order[i]] == y[order[end]] {
                end += 1;
            }
            for a in i..end {
                for b in a + 1..end {
                    let (l, r) = (order[a], order[b]);
                    if x[l] == x[r] {
                        g[l] -= 0.75 * self.mass[r];
                        g[r] += 0.75 * self.mass[l];
                    }
                }
            }
            i = end;
        }
        g
    }

    fn drift_limit(&self, s: &State) -> f64 {
        (0..self.n)
            .map(|i| {
                let sound = (GAMMA * (GAMMA - 1.) * s.heat[i] / self.mass[i]).sqrt();
                let closing = (s.v[i] - s.v[(i + 1) % self.n]).max(0.);
                0.1 * width(&s.x, i, self.n) / (sound + closing)
            })
            .fold(f64::INFINITY, f64::min)
    }

    fn path(&self, s: &State, v: &[f64], order: &[usize], d: f64, k: f64) -> Path {
        let n = self.n;
        let mid: Vec<_> = v.iter().zip(&s.v).map(|(a, b)| 0.5 * (a + b)).collect();
        let x: Vec<_> = s.x.iter().zip(&mid).map(|(a, b)| a + d * b).collect();
        let gravity = self.average(&s.x, &x, order);
        let mut velocity: Vec<_> = s.v.iter().zip(&gravity).map(|(a, b)| a + k * b).collect();
        let h = |i| width(&s.x, i, n);
        let w = |i| width(&x, i, n);
        let mean = |i| 0.5 * (h(i) + w(i));
        let rates: Vec<_> = (0..n)
            .map(|i| {
                if w(i) < h(i) {
                    (mid[i] - mid[(i + 1) % n]).max(0.) / mean(i)
                } else {
                    0.
                }
            })
            .collect();
        let mut heat = Vec::with_capacity(n);
        for i in 0..n {
            let j = (i + 1) % n;
            let speed = mean(i) * self.law.excess(rates[(i + n - 1) % n], rates[i], rates[j]);
            let dh = w(i) - h(i);
            assert!(w(i) > 0.);
            let log_r = (1. - GAMMA) * (dh / h(i)).ln_1p();
            let secant = if dh == 0. {
                (GAMMA - 1.) * s.heat[i] / h(i)
            } else {
                -s.heat[i] * log_r.exp_m1() / dh
            };
            let pressure =
                secant + 2. / (1. + (-log_r).exp()) * self.mass[i] * speed * speed / mean(i);
            assert!(pressure > 0. && pressure.is_finite());
            velocity[i] -= d * pressure / self.mass[i];
            velocity[j] += d * pressure / self.mass[j];
            heat.push(s.heat[i] - pressure * dh);
        }
        let gas_rhs = self
            .inertia
            .as_ref()
            .map(|m| m.apply(&s.v, &mut velocity));
        Path {
            x,
            gas_rhs,
            velocity,
            heat,
            gravity,
        }
    }
}

#[derive(Default)]
struct Audit {
    initial_momentum: f64,
    steps: usize,
    max_trials: usize,
    impulse: f64,
    mechanical: f64,
    chain: f64,
    net: f64,
    entropy_loss: f64,
    expansion: f64,
    effective: f64,
    pressure_min: f64,
    width_min: f64,
}

fn step(sheet: &Sheet, s: &State, d: f64, k: f64, a: f64, b: f64, audit: &mut Audit) -> State {
    let order = sheet.order(&s.x);
    let mut v = s.v.clone();
    for trial in 1..=32 {
        let path = sheet.path(s, &v, &order, d, k);
        let change = path
            .velocity
            .iter()
            .zip(&v)
            .map(|(x, y)| (x - y).abs())
            .fold(0., f64::max);
        v = path.velocity;
        if change > 5e-13 {
            continue;
        }
        let accepted = sheet.path(s, &v, &order, d, k);
        let diff = accepted
            .velocity
            .iter()
            .zip(&v)
            .zip(&sheet.mass)
            .map(|((x, y), m)| m * (x - y).abs())
            .fold(0., f64::max);
        let diff = match &accepted.gas_rhs {
            Some(rhs) => diff.max(inertia::mismatch(sheet.mass[0], &s.v, &v, rhs)),
            None => diff,
        };
        let t = State {
            x: accepted.x,
            v,
            heat: accepted.heat,
        };
        let work: f64 = accepted
            .gravity
            .iter()
            .enumerate()
            .map(|(i, g)| sheet.mass[i] * g * (t.x[i] - s.x[i]))
            .sum();
        let du = sheet.binding(&t.x) - sheet.binding(&s.x);
        let de = sheet.kinetic(&t) - sheet.kinetic(s) + t.heat.iter().sum::<f64>()
            - s.heat.iter().sum::<f64>();
        let mech = de + (k / d) * du;
        assert!(diff <= 1e-11 && mech.abs() <= 1e-11 && (du + work).abs() <= 1e-11);
        let net = (sheet.sum(&t.v) - audit.initial_momentum).abs();
        assert!(net <= 1e-10);
        audit.net = audit.net.max(net);
        audit.impulse = audit.impulse.max(diff);
        audit.mechanical = audit.mechanical.max(mech.abs());
        audit.chain = audit.chain.max((du + work).abs());
        audit.expansion += 0.5 * (a + b) * du;
        audit.effective += k / d * du;
        audit.steps += 1;
        audit.max_trials = audit.max_trials.max(trial);
        for i in 0..sheet.n {
            let w = width(&t.x, i, sheet.n);
            let rho = 1. / (w * sheet.n as f64);
            let p = (GAMMA - 1.) * t.heat[i] / w;
            let ratio = t.heat[i] / s.heat[i] * (w / width(&s.x, i, sheet.n)).powf(GAMMA - 1.);
            let total = t.heat[i] / (sheet.mass[i] * COLD * rho.powf(GAMMA - 1.));
            assert!(
                w > 0. && p > 0. && p.is_finite() && ratio >= 1. - 1e-10 && total >= 1. - 1e-10
            );
            audit.entropy_loss = audit.entropy_loss.max(1. - ratio).max(1. - total);
            audit.pressure_min = audit.pressure_min.min(p);
            audit.width_min = audit.width_min.min(w);
        }
        return t;
    }
    panic!("trial limit at a={a} step {}", audit.steps + 1);
}

fn main() -> io::Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [law, n, rate] = args.as_slice() else {
        panic!("expected local|strain|curvature|compact|affine N RATE")
    };
    let n: usize = n.parse().unwrap();
    let rate: usize = rate.parse().unwrap();
    let pressure = match law.as_str() {
        "local" => Law::Local,
        "strain" => Law::Strain,
        "curvature" | "affine" if n <= 64 => Law::Curvature,
        "compact" if n <= 64 => Law::Compact,
        _ => panic!("unregistered law or size"),
    };
    assert!(matches!((n, rate), (32 | 64 | 128, 1) | (64, 2)));
    let (mut sheet, mut s) = Sheet::new(n, pressure);
    if law == "affine" {
        sheet.inertia = Some(inertia::Inertia::new(n));
    }
    let mut audit = Audit {
        pressure_min: f64::INFINITY,
        width_min: f64::INFINITY,
        ..Audit::default()
    };
    let energy0 = sheet.kinetic(&s) + s.heat.iter().sum::<f64>();
    let mut a: f64 = 0.1;
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "PLANE_V1 {law} {n} {rate}")?;
    for end in EPOCHS {
        while a < end {
            let cap = sheet.drift_limit(&s) / rate as f64;
            let b = end
                .min(a * (0.002 / rate as f64).exp())
                .min((1. / a.sqrt() - cap / 2.).max(0.).powi(-2));
            assert!(b > a);
            let d = 2. / a.sqrt() - 2. / b.sqrt();
            let k = d * (a * b).sqrt();
            s = step(&sheet, &s, d, k, a, b, &mut audit);
            a = b;
        }
        let kin = sheet.kinetic(&s);
        let change = kin + s.heat.iter().sum::<f64>() - energy0;
        let size: f64 = sheet.mass.iter().zip(&s.v).map(|(m, q)| m * q.abs()).sum();
        writeln!(
            out,
            "A {a} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            audit.steps,
            audit.max_trials,
            audit.net,
            audit.impulse,
            audit.mechanical,
            audit.chain,
            audit.entropy_loss,
            audit.pressure_min,
            audit.width_min,
            kin,
            change,
            audit.expansion,
            audit.effective,
            sheet.sum(&s.v).abs() / size,
            (change + audit.expansion) / kin
        )?;
        for i in 0..n {
            writeln!(
                out,
                "L {i} {} {} {} {} {} {}",
                s.x[i],
                s.v[i],
                s.heat[i],
                s.x[n + i],
                s.v[n + i],
                width(&s.x, i, n)
            )?;
        }
        out.flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn curvature_ignores_linear_compression() {
        let law = Law::Curvature;
        assert_eq!(law.excess(1., 2., 3.), 0.);
        assert_eq!(law.excess(2., 2., 4.), 0.);
        assert_eq!(law.excess(1., 4., 3.), 2.);
        assert_eq!(law.excess(0., 2., 0.), 2.);
        assert_eq!(law.excess(0., 0., 1.), 0.);
    }

    #[test]
    fn compact_pressure_and_work() {
        let c = Law::Compact.excess(0., 1., 0.).powi(2);
        let length = std::f64::consts::PI * (2. * c / (GAMMA + 1.)).sqrt();
        assert!((length - 2.).abs() < 1e-14);
        assert_eq!(Law::Compact.excess(1., 2., 3.), 0.);
        let (sheet, mut s) = Sheet::new(32, Law::Compact);
        s.v[16] = 0.1;
        let mut audit = Audit {
            initial_momentum: sheet.sum(&s.v),
            ..Audit::default()
        };
        let t = step(&sheet, &s, 1e-4, 1e-5, 0.1, 0.1, &mut audit);
        let ratio = width(&s.x, 16, 32) / width(&t.x, 16, 32);
        assert!(ratio > 1. && t.heat[16] > s.heat[16] * ratio.powf(GAMMA - 1.));
        assert!(audit.mechanical < 1e-14 && audit.net < 1e-14);
    }

    #[test]
    fn crossing_and_ties() {
        let (sheet, s) = Sheet::new(8, Law::Strain);
        let mut y = s.x.clone();
        y.swap(10, 12);
        y[9] = y[2];
        let g = sheet.average(&s.x, &y, &sheet.order(&s.x));
        let work: f64 = (0..g.len())
            .map(|i| sheet.mass[i] * (y[i] - s.x[i]) * g[i])
            .sum();
        assert!((work + sheet.binding(&y) - sheet.binding(&s.x)).abs() < 1e-14);
        assert!(sheet.sum(&g).abs() < 1e-14);
        let at_rest = sheet.average(&y, &y, &sheet.order(&y));
        assert!((at_rest[9] - at_rest[2]).abs() < 1e-14);
    }

    #[test]
    fn uniform_lattice_and_boost() {
        let (sheet, mut s) = Sheet::new(32, Law::Strain);
        for i in 0..64 {
            s.x[i] = ((i % 32) as f64 + if i >= 32 { 0.5 } else { 0. }) / 32.;
            s.v[i] = 0.1;
        }
        s.heat.fill(COLD * F / 32.);
        let t = step(
            &sheet,
            &s,
            0.001,
            0.0001,
            0.1,
            0.1,
            &mut Audit {
                initial_momentum: 0.1,
                ..Audit::default()
            },
        );
        for i in 0..64 {
            assert!((t.v[i] - s.v[i]).abs() < 1e-14);
            assert!((t.x[i] - s.x[i] - 0.0001).abs() < 1e-14);
        }
    }

    #[test]
    fn compression_and_force() {
        let (sheet, s) = Sheet::new(32, Law::Local);
        let order = sheet.order(&s.x);
        let g = sheet.average(&s.x, &s.x, &order);
        for (&a, &v) in g.iter().zip(&s.v) {
            assert!((a - 1.5 * v / 0.1_f64.sqrt()).abs() < 1e-14);
        }
        let t = step(&sheet, &s, 0.001, 0.0001, 0.1, 0.1, &mut Audit::default());
        let w = width(&t.x, 16, 32);
        assert!(w < width(&s.x, 16, 32));
        assert!(t.heat[16] > COLD * sheet.mass[16] * (32. * w).powf(1. - GAMMA));
    }
}
