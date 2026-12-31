//! Diagnostics for the registered clock and box controls. No extra step boundaries.
use super::{GAMMA, OWED, System, behind, collision};
use crate::vector::{norm, sub};

const B: f64 = 0.8;
const TIME: f64 = 0.6;

#[test]
fn check_perpendicular_jump_in_shock_frame() {
    // Conserved fluxes in the shock frame, with velocity normal and field tangential.
    let [r, p, s] = behind(1., 0.6, B);
    let fluxes = |rho: f64, v: f64, p: f64, b: f64| {
        [
            rho * v,
            rho * v * v + p + 0.5 * b * b,
            v * (0.5 * rho * v * v + GAMMA / (GAMMA - 1.) * p + b * b),
            v * b,
        ]
    };
    assert!(r > 1. && r < 4. && p > 0.6 * r.powf(GAMMA) && s > 0.);
    let left = fluxes(1., 1. + s, 0.6, B);
    for (a, b) in left.into_iter().zip(fluxes(r, s, p, r * B)) {
        assert!((a - b).abs() < 1e-12);
    }
    println!("JUMP {r:.16e} {p:.16e} {s:.16e}");
}

/// Volume weighted signed bias and mean absolute error, relative to the jump.
#[derive(Default)]
struct Window {
    volume: f64,
    signed: [f64; 3],
    absolute: [f64; 3],
}

impl Window {
    fn add(&mut self, volume: f64, relative: [f64; 3]) {
        self.volume += volume;
        for (k, error) in relative.iter().enumerate() {
            self.signed[k] += volume * error;
            self.absolute[k] += volume * error.abs();
        }
    }

    fn print(&self, label: &str) {
        assert!(self.volume > 0.);
        print!("WINDOW {label} {:.16e}", self.volume);
        for errors in [self.signed, self.absolute] {
            for e in errors {
                print!(" {:.16e}", e / self.volume);
            }
        }
        // <Bz> / (B0 <rho>) - 1.
        println!(
            " {:.16e}",
            (self.volume + self.signed[2]) / (self.volume + self.signed[0]) - 1.0
        );
    }
}

pub(super) fn measure(system: &System, middle: f64, before: &crate::gas::Conserved, energy0: f64) {
    let gas = &system.gas;
    let field = system.carried.as_ref().unwrap();
    let (magnetic, missed) = field.field(gas);
    let summary = field.summary(gas, [middle, 0., 0.]);
    let [r, p, speed] = behind(1., 0.6, B);
    let mut windows: [Window; 4] = std::array::from_fn(|_| Window::default());
    let mut min_rho = f64::INFINITY;
    let mut min_p = f64::INFINITY;
    for (i, b) in magnetic.iter().enumerate() {
        let q = gas.primitive(i);
        assert!(q.density.is_finite() && q.pressure.is_finite());
        min_rho = min_rho.min(q.density);
        min_p = min_p.min(q.pressure);
        let x = (gas.center(i)[0] - middle).abs() / (speed * system.time);
        if x < 0.8 {
            let errors = [q.density / r - 1., q.pressure / p - 1., b[2] / (B * r) - 1.];
            let volume = gas.mesh.shapes[i].volume;
            if x < 0.6 {
                windows[0].add(volume, errors);
            }
            windows[1 + usize::from(x >= 0.3) + usize::from(x >= 0.6)].add(volume, errors);
        }
    }
    let now = gas.total();
    let mass = now.mass / before.mass - 1.;
    let momentum = norm(sub(now.momentum, before.momentum)) / before.mass;
    let energy = (now.energy + now.tracers[OWED] + summary.energy) / energy0 - 1.;
    let [fit, face] = summary.divergence;
    println!(
        "STATE {:.16e} {} {} {mass:.16e} {momentum:.16e} {energy:.16e} {min_rho:.16e} {min_p:.16e} {fit:.16e} {face:.16e} {missed} {}",
        system.time, system.steps, system.ledger.repeated, field.linear
    );
    for (label, window) in ["primary", "core", "shoulder", "outer"]
        .into_iter()
        .zip(windows)
    {
        window.print(label);
    }
}

#[test]
#[ignore = "one shock case, see benchmarks/galaxy/stellar-winds/magnetic/shock/PROTOCOL.md"]
fn downstream() {
    let mode = std::env::var("SHOCK_MODE").unwrap();
    let n: usize = std::env::var("SHOCK_N").unwrap().parse().unwrap();
    assert!(matches!(n, 96 | 192 | 288 | 384));
    let (nx, wide, courant, heat) = match mode.as_str() {
        "heat" => (n, 6., 0.3, true),
        "force" => (n, 6., 0.3, false),
        "half" if n != 288 => (n, 6., 0.15, true),
        "long" if n != 288 => (3 * n / 2, 9., 0.3, true),
        _ => panic!("unregistered shock case"),
    };
    let mid = wide / 2.;
    let mut s = collision(nx, wide, heat);
    s.settings.courant = courant;
    let before = s.gas.total();
    let field = s.carried.as_ref().unwrap();
    let start = field.summary(&s.gas, [mid, 0., 0.]);
    let energy0 = before.energy + before.tracers[OWED] + start.energy;
    println!(
        "START {mode} {n} {nx} {wide} {courant} {:.16e} {energy0:.16e} {}",
        before.mass, start.failed
    );
    let mut next = [0.3, 0.45, TIME].into_iter().peekable();
    while s.time < TIME {
        s.step(TIME).unwrap();
        if next.peek().is_some_and(|&bound| s.time >= bound) {
            measure(&s, mid, &before, energy0);
            next.next();
        }
    }
    assert!(next.next().is_none());
}
