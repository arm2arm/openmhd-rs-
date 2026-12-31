//! Guarded damped shock. Only the return of the field changes on paired meshes.
use super::{Carried, GAMMA, OWED, System, behind, collision, damped};
use crate::{
    gas::Conserved,
    system::SystemError,
    vector::{Vec3, dot, norm, sub},
};
use sha2::{Digest, Sha256};
use std::f64::consts::PI;

const QUARTER: f64 = 1.5;
const HALF: f64 = 0.375;
const K: f64 = PI / (2. * HALF);
const END: f64 = 0.6;

// Potential of a smooth turn from Bz=b to -b. Bx is zero, the magnetic
// normal stress is b²/2 everywhere, and the two transverse fluxes vanish.
pub(super) fn rotation(x: f64, b: f64) -> Vec3 {
    let z = x.abs();
    let (azimuth, vertical) = if z <= QUARTER - HALF {
        (z, 0.)
    } else if z >= QUARTER + HALF {
        (2. * QUARTER - z, -2. / K)
    } else {
        let theta = K * (z - QUARTER + HALF);
        (QUARTER - HALF + theta.sin() / K, (theta.cos() - 1.) / K)
    };
    [0., b * azimuth.copysign(x), b * vertical]
}

#[test]
fn periodic_rotation_has_flat_magnetic_pressure() {
    for b in [0.8, 0.4] {
        assert_eq!(rotation(-3., b), rotation(3., b));
        let h = 1e-6;
        for i in -240..240 {
            let x = (f64::from(i) + 0.5) / 80.;
            let theta = (K * (x.abs() - QUARTER + HALF)).clamp(0., PI);
            let left = rotation(x - h, b);
            let right = rotation(x + h, b);
            let by = (left[2] - right[2]) / (2. * h);
            let bz = (right[1] - left[1]) / (2. * h);
            assert!((by - b * x.signum() * theta.sin()).abs() < 1e-8);
            assert!((bz - b * theta.cos()).abs() < 1e-8);
            assert!((by * by + bz * bz - b * b).abs() < 1e-8);
        }
        let [r, p, s] = behind(1., 0.6, b);
        let fluxes = |density: f64, v: f64, p: f64, b: f64| {
            [
                density * v,
                density * v * v + p + 0.5 * b * b,
                v * (0.5 * density * v * v + GAMMA * p / (GAMMA - 1.) + b * b),
                v * b,
            ]
        };
        for (u, d) in fluxes(1., 1. + s, 0.6, b)
            .into_iter()
            .zip(fluxes(r, s, p, r * b))
        {
            assert!((u - d).abs() < 1e-12);
        }
        println!("BALANCE {b} {r:.16e} {p:.16e} {s:.16e}");
    }
}

#[derive(Default)]
struct Moments<const N: usize> {
    volume: f64,
    values: Vec<[f64; 3]>,
}

impl<const N: usize> Moments<N> {
    fn add(&mut self, v: f64, errors: [f64; N]) {
        self.volume += v;
        if self.values.is_empty() {
            self.values.resize(N, [0.; 3]);
        }
        for (dst, e) in self.values.iter_mut().zip(errors) {
            assert!(e.is_finite());
            dst[0] += v * e;
            dst[1] += v * e.abs();
            dst[2] += v * e * e;
        }
    }

    fn print(&self, label: &str) {
        assert!(self.volume > 0.);
        print!("REGION {label} {:.16e}", self.volume);
        for [mean, absolute, square] in &self.values {
            print!(
                " {:.16e} {:.16e} {:.16e}",
                mean / self.volume,
                absolute / self.volume,
                (square / self.volume).sqrt()
            );
        }
        println!();
    }
}

pub(super) fn sample(s: &System, strength: f64, before: &Conserved, energy0: f64) {
    let gas = &s.gas;
    let field = s.carried.as_ref().unwrap();
    let mid = gas.domain.width[0] * 0.5;
    let (magnetic, failed) = field.field(gas);
    let summary = field.summary(gas, [mid, 0., 0.]);
    let [r, p, speed] = behind(1., 0.6, strength);
    let bz = strength * r;
    let mut return_layer = Moments::<3>::default();
    let mut zones: [Moments<7>; 4] = std::array::from_fn(|_| Moments::default());
    let (mut rho_min, mut p_min) = (f64::INFINITY, f64::INFINITY);
    for (i, b) in magnetic.into_iter().enumerate() {
        let q = gas.primitive(i);
        let v = gas.mesh.shapes[i].volume;
        let x = gas.center(i)[0] - mid;
        let [vx, vy, vz] = q.velocity;
        let stress = 0.5 * dot(b, b) - b[0] * b[0];
        let rho = q.density;
        assert!(rho.is_finite() && rho > 0. && q.pressure.is_finite() && q.pressure > 0.);
        rho_min = rho_min.min(rho);
        p_min = p_min.min(q.pressure);
        if (x.abs() - 0.5 * mid).abs() < 0.5 {
            return_layer.add(
                v,
                [
                    stress / (0.5 * strength * strength) - 1.,
                    q.pressure / 0.6 - 1.,
                    1. + x.signum() * vx,
                ],
            );
        }
        if s.time < 0.30 {
            continue;
        }
        let z = x.abs() / (speed * s.time);
        if z < 0.8 {
            let e = [
                rho / r - 1.,
                q.pressure / p - 1.,
                b[2] / bz - 1.,
                b[2] / (strength * rho) - 1.,
                q.pressure / p * (r / rho).powf(GAMMA) - 1.,
                (rho * vx * vx + q.pressure + stress) / (p + 0.5 * bz * bz) - 1.,
                vy.hypot(vz),
            ];
            if z < 0.6 {
                zones[0].add(v, e);
            }
            zones[1 + usize::from(z >= 0.3) + usize::from(z >= 0.6)].add(v, e);
        }
    }
    let now = gas.total();
    let mass = now.mass / before.mass - 1.;
    let momentum = norm(sub(now.momentum, before.momentum)) / before.mass;
    let energy = (now.energy + now.tracers[OWED] + summary.energy) / energy0 - 1.;
    let [fit, face] = summary.divergence;
    println!(
        "STATE {:.16e} {} {} {mass:.16e} {momentum:.16e} {energy:.16e} {rho_min:.16e} {p_min:.16e} {fit:.16e} {face:.16e} {:.16e} {failed} {}",
        s.time, s.steps, s.ledger.repeated, summary.ratio, field.linear
    );
    assert_eq!(failed, 0);
    return_layer.print("return");
    if s.time >= 0.30 {
        for (zone, name) in zones.iter().zip(["primary", "core", "shoulder", "outer"]) {
            zone.print(name);
        }
    }
    if s.time == END {
        assert!(mass.abs() <= 1e-10 && momentum <= 1e-10 && energy.abs() <= 1e-10);
    }
}

#[test]
#[ignore = "one guarded shock, see magnetic/shock/precision/PROTOCOL.md"]
fn guarded_ladder() {
    let mode = std::env::var("RETURN").unwrap();
    let n: usize = std::env::var("CELLS").unwrap().parse().unwrap();
    let b: f64 = std::env::var("FIELD").unwrap().parse().unwrap();
    assert!(matches!(n, 96 | 144 | 192) && matches!(b, 0.8 | 0.4));
    let (nx, width) = match mode.as_str() {
        "abrupt" | "turn" => (n, 6.),
        "wide" if n != 144 && b == 0.8 => (3 * n / 2, 9.),
        _ => panic!("unregistered return control"),
    };
    let mut start = collision(nx, width, false);
    if mode == "turn" {
        start.carried = Some(Carried::new(&start.gas, |x| rotation(x[0] - 3., b)));
    } else if b == 0.4 {
        for value in &mut start.carried.as_mut().unwrap().potential {
            value[1] *= 0.5;
        }
    }
    let mut s = damped(start);
    let field = s.carried.as_mut().unwrap();
    field.careful = true;
    assert!(field.force && field.damped && field.heat.is_some());
    let before = s.gas.total();
    let summary = field.summary(&s.gas, [0.5 * width, 0., 0.]);
    let energy0 = before.energy + before.tracers[OWED] + summary.energy;
    let state = s.to_bytes();
    println!(
        "START {mode} {n} {nx} {width} {b} {:.16e} {energy0:.16e} {:x}",
        before.mass,
        Sha256::digest(state)
    );
    sample(&s, b, &before, energy0);
    let mut targets = [0.125, 0.30, 0.45, END].into_iter().peekable();
    while s.time < END {
        let prior = s.time;
        if let Err(e) = s.step(END) {
            if let SystemError::Field(reason) = &e {
                println!("STOP {prior:.16e} {} {reason}", s.steps);
            }
            panic!("guarded endpoint failed: {e}");
        }
        if targets.peek().is_some_and(|&t| s.time >= t) {
            sample(&s, b, &before, energy0);
            targets.next();
        }
    }
    assert!(targets.next().is_none());
}
