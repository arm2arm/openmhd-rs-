//! An isothermal layer held together by the star and its own gravity.
//! See `benchmarks/discs/shearing-box/PROTOCOL.md`.
//!
//! Surface density, speed of sound and angular velocity are 1, so G = 1 / (π Q).

use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics},
    gas::{Gas, Motion, Primitive, TRACERS},
    layer::Layer,
    vector::Vec3,
};
use std::f64::consts::{PI, TAU};

const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};

/// Exact density of a layer at rest between walls at ± `height` / 2.
struct Profile {
    step: f64,
    density: Vec<f64>,
}

impl Profile {
    fn new(q: f64, height: f64) -> Self {
        const STEPS: usize = 20_000;
        let step = 0.5 * height / STEPS as f64;
        // Outwards from the middle: d ln ρ / dz = -z - 4 π G Σ(z).
        let walk = |middle: f64| {
            let (mut log, mut sum) = (middle.ln(), 0.0_f64);
            let mut density = vec![middle];
            for i in 0..STEPS {
                let z = i as f64 * step;
                let half = log + 0.5 * step * (-z - 4.0 / q * sum);
                let above = sum + 0.5 * step * log.exp();
                log += step * (-(z + 0.5 * step) - 4.0 / q * above);
                sum += step * half.exp();
                density.push(log.exp());
            }
            (density, 2.0 * sum)
        };
        let (mut low, mut high) = (1e-3_f64, 1e3_f64);
        for _ in 0..60 {
            let middle = (low * high).sqrt();
            if walk(middle).1 < 1.0 {
                low = middle;
            } else {
                high = middle;
            }
        }
        let density = walk(low).0;
        Self { step, density }
    }

    fn at(&self, z: f64) -> f64 {
        let place = (z.abs() / self.step).min(self.density.len() as f64 - 1.001);
        let i = place as usize;
        self.density[i] + (place - i as f64) * (self.density[i + 1] - self.density[i])
    }
}

/// A layer of irregular cells of about equal mass, `n` per unit length in the
/// middle, with a wave of the density along x.
fn slab(q: f64, width: Vec3, n: f64, wave: f64) -> (DiscBox, Profile) {
    let profile = Profile::new(q, width[2]);
    let domain = ORBIT.domain(width, true);
    let middle = 0.5 * width[2];
    let mut state = 5_u64;
    let mut next = move || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 33) as f64 / (1_u64 << 31) as f64 - 0.5
    };
    let mut sites = Vec::new();
    let mut z = 0.0;
    while z < middle {
        let size = (profile.at(0.0) / profile.at(z)).cbrt().min(3.0) / n;
        let count = [0, 1].map(|k| (width[k] / size).round().max(4.0));
        let place = z + 0.5 * size;
        for side in [-1.0, 1.0] {
            for i in 0..count[0] as usize {
                for j in 0..count[1] as usize {
                    let x = [
                        (i as f64 + 0.5 + 0.3 * next()) * width[0] / count[0],
                        (j as f64 + 0.5 + 0.3 * next()) * width[1] / count[1],
                        middle + side * (place + 0.3 * size * next()),
                    ];
                    if x[2] > 0.0 && x[2] < width[2] {
                        sites.push(domain.wrap(x));
                    }
                }
            }
        }
        z += size;
    }
    let gas = Gas::new(domain, 5.0 / 3.0, Motion::Flow, sites, |x| {
        let density = profile.at(x[2] - middle) * (1.0 + wave * (TAU * x[0] / width[0]).cos());
        Primitive {
            density,
            velocity: [0.0, ORBIT.flow(&domain, x[0]), 0.0],
            pressure: density,
            tracers: [0.0; TRACERS],
        }
    });
    let layer = Layer {
        grid: width.map(|w| (w * n).round() as usize),
        softening: 0.4 / n,
        split: 1.2,
        cutoff: 5.0,
    };
    let physics = Physics {
        vertical: true,
        gravity: Some((layer, 1.0 / (PI * q))),
        cooling: Cooling::Isothermal(1.0),
    };
    let limits = Limits {
        courant: 0.3,
        longest: 0.1,
        fall: 0.1,
    };
    let disc = DiscBox::new(ORBIT, limits, physics, gas.unwrap()).unwrap();
    (disc, profile)
}

/// Largest error of the surface density of an axisymmetric wave over its largest
/// exact value. `exact` has its growth at t = 1, 2, … by `growth.py`.
fn wave_error(q: f64, n: f64, start: f64, exact: &[f64]) -> f64 {
    let width = [TAU, 2.5, 6.0];
    let (mut disc, _) = slab(q, width, n, start);
    let (mut worst, mut top) = (0.0_f64, 0.0_f64);
    for (i, exact) in exact.iter().enumerate() {
        let time = (i + 1) as f64;
        while disc.time < time {
            disc.step(time).unwrap();
        }
        let rows = disc.gas.cells.iter().enumerate();
        let sum = rows.map(|(cell, row)| row.mass * disc.gas.center(cell)[0].cos());
        let found = 2.0 * sum.sum::<f64>() / (width[0] * width[1]) / start;
        println!("Q {q} n {n} t {time}: {found:.4} exact {exact:.4}");
        worst = worst.max((found - exact).abs());
        top = top.max(exact.abs());
    }
    worst / top
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn a_heavy_layer_breaks_up_at_the_exact_rate() {
    let exact = [1.9862, 6.0327, 16.9781, 45.6148];
    for (n, limit) in [(6.0, 0.2), (9.0, 0.12)] {
        let error = wave_error(0.5, n, 1e-3, &exact);
        println!("Q 0.5 n {n}: error {error:.3}");
        assert!(error < limit, "{n} cells: {error}");
    }
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn a_lighter_layer_swings_back() {
    let exact = [1.0831, 1.3157, 1.5111, 1.5103, 1.3515, 1.1219];
    for (n, limit) in [(6.0, 0.2), (9.0, 0.12)] {
        let error = wave_error(1.0, n, 0.03, &exact);
        println!("Q 1 n {n}: error {error:.3}");
        assert!(error < limit, "{n} cells: {error}");
    }
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn a_layer_at_rest_stays_at_rest() {
    for (n, limit) in [(6.0, 0.04), (9.0, 0.03)] {
        let (mut disc, profile) = slab(1.0, [2.5, 2.5, 6.0], n, 0.0);
        while disc.time < 4.0 {
            disc.step(4.0).unwrap();
        }
        let (mut error, mut wind, mut mass) = (0.0, 0.0, 0.0);
        for (cell, row) in disc.gas.cells.iter().enumerate() {
            let exact = profile.at(disc.gas.center(cell)[2] - 3.0);
            let change = disc.gas.primitive(cell).density / exact - 1.0;
            let [u, v, w] = disc.wind(cell);
            error += row.mass * change * change;
            wind += row.mass * (u * u + v * v + w * w);
            mass += row.mass;
        }
        let (error, wind) = ((error / mass).sqrt(), (wind / mass).sqrt());
        println!("rest n {n}: density {error:.2e} wind {wind:.2e}");
        assert!(error < limit && wind < limit, "{n}: {error} {wind}");
    }
}
