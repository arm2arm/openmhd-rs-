//! Gas in a shearing box. See `benchmarks/discs/shearing-box/PROTOCOL.md`.

use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics},
    gas::{Gas, Motion, Primitive, TRACERS},
    vector::Vec3,
    voronoi::Domain,
};
use std::f64::consts::TAU;

const GAMMA: f64 = 5.0 / 3.0;
const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};
const LIMITS: Limits = Limits {
    courant: 0.3,
    longest: 0.05,
    fall: 0.05,
};

fn random(seed: u64) -> impl FnMut() -> f64 {
    let mut state = seed;
    move || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 33) as f64 / (1_u64 << 31) as f64
    }
}

/// A flat box of n × n × 4 irregular cells and unit width, and its gas.
fn sheet(
    n: usize,
    jitter: f64,
    moved: Vec3,
    state: impl Fn(&Domain, Vec3) -> Primitive + Sync,
) -> DiscBox {
    let size = 1.0 / n as f64;
    let domain = ORBIT.domain([1.0, 1.0, 4.0 * size], false);
    let mut next = random(3);
    let sites = (0..4 * n * n)
        .map(|i| {
            let place = [i % n, i / n % n, i / (n * n)];
            let place = place.map(|k| (k as f64 + 0.5 + jitter * (next() - 0.5)) * size);
            domain.wrap(std::array::from_fn(|k| place[k] + moved[k]))
        })
        .collect();
    let gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |x| state(&domain, x)).unwrap();
    DiscBox::new(ORBIT, LIMITS, Physics::NONE, gas).unwrap()
}

/// Gas of unit density on its orbit, with something extra.
fn orbiting(domain: &Domain, x: Vec3, density: f64, wind: [f64; 2], sound: f64) -> Primitive {
    Primitive {
        density,
        velocity: [wind[0], ORBIT.flow(domain, x[0]) + wind[1], 0.0],
        pressure: sound * sound / GAMMA * density.powf(GAMMA),
        tracers: [0.0; TRACERS],
    }
}

fn evolve(disc: &mut DiscBox, end: f64) {
    while disc.time < end {
        disc.step(end).unwrap();
    }
}

/// Root mean square over the volume.
fn rms(disc: &DiscBox, error: impl Fn(usize) -> f64) -> f64 {
    let (mut sum, mut all) = (0.0, 0.0);
    for (cell, shape) in disc.gas.mesh.shapes.iter().enumerate() {
        sum += shape.volume * error(cell).powi(2);
        all += shape.volume;
    }
    (sum / all).sqrt()
}

#[test]
fn an_undisturbed_orbit_stays_quiet() {
    for (n, most) in [(8, 1e-2), (16, 3e-3)] {
        let mut disc = sheet(n, 0.3, [0.0; 3], |d, x| orbiting(d, x, 1.0, [0.0; 2], 0.5));
        for k in 1..=4 {
            evolve(&mut disc, f64::from(k) * TAU / 2.0);
            let density = rms(&disc, |i| disc.gas.primitive(i).density - 1.0);
            let wind = rms(&disc, |i| {
                disc.wind(i).iter().map(|v| v * v).sum::<f64>().sqrt()
            });
            let heat: f64 = disc.gas.cells.iter().map(|q| q.thermal()).sum::<f64>()
                / (0.25 / (GAMMA * (GAMMA - 1.0)) * disc.gas.domain.volume());
            println!(
                "quiet {n} density {density:.2e} wind {wind:.2e} heat {:.2e}",
                heat - 1.0
            );
            assert!(density < most && wind < most && (heat - 1.0).abs() < most);
        }
    }
}

#[test]
fn a_displaced_orbit_oscillates() {
    for (n, most) in [(8, 1e-2), (16, 3e-3)] {
        let mut disc = sheet(n, 0.3, [0.0; 3], |d, x| {
            orbiting(d, x, 1.0, [0.1, 0.0], 0.5)
        });
        for k in 1..=4 {
            let end = f64::from(k) * TAU / 4.0;
            evolve(&mut disc, end);
            // κ = Ω for q = 3/2.
            let exact = [0.1 * end.cos(), -0.05 * end.sin()];
            let error = rms(&disc, |i| {
                let wind = disc.wind(i);
                (wind[0] - exact[0]).hypot(wind[1] - exact[1])
            });
            println!("epicycle {n} t {end:.2} error {error:.2e}");
            assert!(error < most);
        }
    }
}

/// Density, vx and vy of a weak sheared wave at the time `end`, each with its cosine
/// and sine part. It starts as `amplitude` cos(k x) in the density alone.
///
/// The linear equations are those of Goldreich & Lynden-Bell (1965) without
/// self-gravity, solved with 20,000 steps of the classical Runge-Kutta method.
fn wave(first: Vec3, amplitude: f64, sound: f64, end: f64) -> [[f64; 2]; 3] {
    let (omega, shear) = (ORBIT.rate, ORBIT.shear * ORBIT.rate);
    let change = |t: f64, y: [[f64; 2]; 3]| -> [[f64; 2]; 3] {
        let (kx, ky) = (first[0] + shear * first[1] * t, first[1]);
        let [d, u, v] = y;
        // The derivative of a cos + b sin along k is k (b cos - a sin).
        let slope = |k: f64, w: [f64; 2]| [k * w[1], -k * w[0]];
        let (ux, vy) = (slope(kx, u), slope(ky, v));
        let (dx, dy) = (slope(kx, d), slope(ky, d));
        let c = sound * sound;
        [
            std::array::from_fn(|i| -ux[i] - vy[i]),
            std::array::from_fn(|i| 2.0 * omega * v[i] - c * dx[i]),
            std::array::from_fn(|i| (shear - 2.0 * omega) * u[i] - c * dy[i]),
        ]
    };
    let steps = 20_000;
    let h = end / f64::from(steps);
    let plus = |y: [[f64; 2]; 3], f: f64, k: [[f64; 2]; 3]| -> [[f64; 2]; 3] {
        std::array::from_fn(|i| std::array::from_fn(|j| y[i][j] + f * k[i][j]))
    };
    let mut y = [[amplitude, 0.0], [0.0; 2], [0.0; 2]];
    for step in 0..steps {
        let t = f64::from(step) * h;
        let a = change(t, y);
        let b = change(t + 0.5 * h, plus(y, 0.5 * h, a));
        let c = change(t + 0.5 * h, plus(y, 0.5 * h, b));
        let d = change(t + h, plus(y, h, c));
        for (k, part) in [(a, 1.0), (b, 2.0), (c, 2.0), (d, 1.0)] {
            y = plus(y, h * part / 6.0, k);
        }
    }
    y
}

#[test]
fn a_sheared_wave_follows_the_linear_equations() {
    // From a leading wave with kx = -2 ky to a trailing one with kx = 2 ky.
    let (first, sound, amplitude) = ([-2.0 * TAU, TAU, 0.0], 0.3, 0.02);
    for (n, most) in [(16, 0.25), (32, 0.06)] {
        let mut disc = sheet(n, 0.3, [0.0; 3], |d, x| {
            let phase = first[0] * (x[0] - 0.5 * d.width[0]) + first[1] * x[1];
            orbiting(d, x, 1.0 + amplitude * phase.cos(), [0.0; 2], sound)
        });
        for k in 1..=4 {
            let end = f64::from(k) * 2.0 / 3.0;
            evolve(&mut disc, end);
            let exact = wave(first, amplitude, sound, end);
            let kx = first[0] + ORBIT.shear * ORBIT.rate * first[1] * end;
            let mut found = [[0.0; 2]; 3];
            for (i, shape) in disc.gas.mesh.shapes.iter().enumerate() {
                let x = disc.gas.center(i);
                let (sin, cos) = (kx * (x[0] - 0.5) + first[1] * x[1]).sin_cos();
                let wind = disc.wind(i);
                let values = [disc.gas.primitive(i).density - 1.0, wind[0], wind[1]];
                let part = 2.0 * shape.volume / disc.gas.domain.volume();
                for (found, value) in found.iter_mut().zip(values) {
                    found[0] += part * cos * value;
                    found[1] += part * sin * value;
                }
            }
            // Velocities in units of the speed of sound.
            let size = |y: [[f64; 2]; 3]| {
                let [d, u, v] = y.map(|p| p[0] * p[0] + p[1] * p[1]);
                (d + (u + v) / (sound * sound)).sqrt()
            };
            let apart = std::array::from_fn(|i| std::array::from_fn(|j| found[i][j] - exact[i][j]));
            let error = size(apart) / size(exact);
            println!("wave {n} t {end:.3} error {error:.3e}");
            assert!(error < most);
        }
    }
}

/// All places in x are alike. Gas that starts farther out by `shift`, with
/// the orbital velocity that belongs there, must do the same.
#[test]
fn the_sides_of_the_box_are_nowhere_special() {
    let run = |moved: Vec3| {
        let mut disc = sheet(12, 0.4, moved, |d, x| {
            let place = d.wrap([x[0] - moved[0], x[1] - moved[1], x[2] - moved[2]]);
            let phase = TAU * (place[0] + 2.0 * place[1]);
            orbiting(d, x, 1.0 + 0.3 * phase.sin(), [0.1 * phase.cos(), 0.0], 0.3)
        });
        // Step 0 sorts the cells, which differs between the two boxes. The solver of the
        // volumes stops at a rest that depends on the order.
        disc.steps = 1;
        evolve(&mut disc, 1.0);
        disc
    };
    let home = run([0.0; 3]);
    let away = run([0.37, 0.0, 0.0]);
    let density = |d: &DiscBox, i: usize| d.gas.primitive(i).density;
    let worst = (0..home.gas.len())
        .map(|i| (density(&home, i) / density(&away, i) - 1.0).abs())
        .fold(0.0, f64::max);
    let wind = (0..home.gas.len())
        .flat_map(|i| {
            let (a, b) = (home.wind(i), away.wind(i));
            (0..3).map(move |k| (a[k] - b[k]).abs())
        })
        .fold(0.0, f64::max);
    println!("moved box: density {worst:.1e} wind {wind:.1e}");
    assert!(home.steps < 64, "sorted");
    assert_eq!(home.steps, away.steps);
    assert!(worst < 1e-11 && wind < 1e-11);
}

#[test]
fn processes_that_share_the_box_change_nothing() {
    // Enough cells for several pieces.
    let run = |_| {
        let mut disc = sheet(56, 0.4, [0.0; 3], |d, x| {
            let phase = TAU * (x[0] + 2.0 * x[1]);
            orbiting(d, x, 1.0 + 0.3 * phase.sin(), [0.1 * phase.cos(), 0.0], 0.3)
        });
        disc.physics.cooling = Cooling::Beta(2.0);
        disc.steps = 61;
        (0..7).for_each(|_| disc.step(1.0).unwrap());
        disc.unite().unwrap();
        assert!(disc.cooled > 0.0);
        (disc.gas.sites, disc.gas.cells, disc.cooled)
    };
    let alone = run(0);
    for size in [2, 5] {
        for found in mhd_parallel::peers::local::run(size, run) {
            assert!(found == alone, "{size} processes");
        }
    }
}

#[test]
fn heat_decays_at_the_given_rate() {
    let state = |domain: &Domain, x: Vec3| orbiting(domain, x, 1.0, [0.0; 2], 0.3);
    // Regular cells, so that nothing else changes the heat.
    let mut disc = sheet(8, 0.0, [0.0; 3], state);
    disc.physics.cooling = Cooling::Beta(10.0);
    let heat = |disc: &DiscBox| -> f64 { disc.gas.cells.iter().map(|q| q.thermal()).sum() };
    let start = heat(&disc);
    evolve(&mut disc, 3.0);
    let (left, exact) = (heat(&disc) / start, (-0.3_f64).exp());
    println!(
        "cooling: {left} exact {exact}, lost {}",
        disc.cooled / start
    );
    assert!((left - exact).abs() < 1e-12);
    assert!((disc.cooled / start - (1.0 - exact)).abs() < 1e-12);
}
