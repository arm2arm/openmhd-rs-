//! Dust that drifts through gas. See `benchmarks/discs/dust/PROTOCOL.md`.

use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, Primitive, TRACERS},
    layer::Layer,
    vector::{Vec3, add, norm, scale, sub},
    voronoi::Domain,
};
use std::f64::consts::TAU;

const GAMMA: f64 = 5.0 / 3.0;
const LIMITS: Limits = Limits {
    courant: 0.3,
    longest: 0.05,
    fall: 0.05,
};
/// So slow that nothing of the orbit shows.
const STILL: Orbit = Orbit {
    rate: 1e-9,
    shear: 1.5,
};
const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};

struct Start {
    density: f64,
    wind: Vec3,
    pressure: f64,
    dust: (f64, Vec3),
}

/// A flat box of n × n × 4 irregular cells and unit width with gas and dust.
fn sheet(
    orbit: Orbit,
    n: usize,
    stopping: f64,
    state: impl Fn(&Domain, Vec3) -> Start + Sync,
) -> DiscBox {
    let size = 1.0 / n as f64;
    let domain = orbit.domain([1.0, 1.0, 4.0 * size], false);
    let mut seed = 3_u64;
    let mut next = move || {
        seed = seed
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (seed >> 33) as f64 / (1_u64 << 31) as f64 - 0.5
    };
    let sites = (0..4 * n * n).map(|i| {
        let place = [i % n, i / n % n, i / (n * n)];
        domain.wrap(place.map(|k| (k as f64 + 0.5 + 0.3 * next()) * size))
    });
    let along = |x: Vec3, wind: Vec3| add(wind, [0.0, orbit.flow(&domain, x[0]), 0.0]);
    let gas = Gas::new(domain, GAMMA, Motion::Flow, sites.collect(), |x| {
        let start = state(&domain, x);
        Primitive {
            density: start.density,
            velocity: along(x, start.wind),
            pressure: start.pressure,
            tracers: [0.0; TRACERS],
        }
    })
    .unwrap();
    let dust = Dust::new(&gas, Stopping::Constant(stopping), |x| {
        let (density, wind) = state(&domain, x).dust;
        (density, along(x, wind))
    });
    let disc = DiscBox::new(orbit, LIMITS, Physics::NONE, gas).unwrap();
    disc.with_dust(dust).unwrap()
}

fn evolve(disc: &mut DiscBox, end: f64) {
    while disc.time < end {
        disc.step(end).unwrap();
    }
}

fn dust_wind(disc: &DiscBox, cell: usize) -> Vec3 {
    let gas = disc.gas.cells[cell].velocity();
    let dust = disc.dust.as_ref().unwrap().cells[cell].velocity();
    add(disc.wind(cell), sub(dust, gas))
}

#[test]
fn drag_stops_the_drift() {
    // From steps far below to far above the stopping time.
    for stopping in [1.0, 0.03, 1e-4] {
        let ratio = 0.5;
        let mut disc = sheet(STILL, 8, stopping, |_, _| Start {
            density: 1.0,
            wind: [0.2, 0.0, 0.0],
            pressure: 1.0 / GAMMA,
            dust: (ratio, [-0.4, 0.3, 0.0]),
        });
        let energy = |disc: &DiscBox| {
            let dust = &disc.dust.as_ref().unwrap().cells;
            let moving = dust
                .iter()
                .map(|d| 0.5 * d.mass * norm(d.velocity()).powi(2));
            disc.gas.total().energy + moving.sum::<f64>()
        };
        let momentum = |disc: &DiscBox| {
            let dust = disc.dust.as_ref().unwrap().total();
            add(disc.gas.total().momentum, dust.momentum)
        };
        let (heat, sum) = (energy(&disc), momentum(&disc));
        let mut worst = 0.0_f64;
        for i in 1..=4 {
            let time = 0.1 * f64::from(i);
            evolve(&mut disc, time);
            let left = (-time * (1.0 + ratio) / stopping).exp();
            let wind = scale(left, [-0.6, 0.3, 0.0]);
            for cell in 0..disc.gas.len() {
                let found = sub(dust_wind(&disc, cell), disc.wind(cell));
                worst = worst.max(norm(sub(found, wind)));
            }
        }
        let change = (energy(&disc) / heat - 1.0).abs();
        let push = norm(sub(momentum(&disc), sum));
        println!(
            "drag {stopping}: wind {worst:.1e} energy {change:.1e} momentum {push:.1e} steps {}",
            disc.steps
        );
        // The box turns at the rate 1e-9, so changes of this order are expected.
        assert!(worst < 1e-8 && change < 1e-8 && push < 1e-8, "{stopping}");
    }
}

/// Amplitudes over the background: density, velocity and pressure of the gas, then
/// density and velocity of the dust, each with a real and an imaginary part.
type Wave = [[f64; 2]; 5];

/// The linear equations of a wave with the wave number k in gas with unit density
/// and speed of sound.
fn wave_after(start: Wave, k: f64, ratio: f64, stopping: f64, time: f64) -> Wave {
    let slope = |q: &Wave| -> Wave {
        // The derivative along x of a + i b is k (-b + i a).
        let along = |f: [f64; 2]| [-k * f[1], k * f[0]];
        std::array::from_fn(|n| {
            std::array::from_fn(|c| match n {
                0 => -along(q[1])[c],
                1 => -along(q[2])[c] / GAMMA + ratio * (q[4][c] - q[1][c]) / stopping,
                2 => -GAMMA * along(q[1])[c],
                3 => -along(q[4])[c],
                _ => (q[1][c] - q[4][c]) / stopping,
            })
        })
    };
    let steps = (time / (0.01 * stopping.min(0.02))).ceil();
    let dt = time / steps;
    let plus = |q: &Wave, h: f64, d: &Wave| -> Wave {
        std::array::from_fn(|n| std::array::from_fn(|c| q[n][c] + h * d[n][c]))
    };
    let mut q = start;
    for _ in 0..steps as usize {
        let a = slope(&q);
        let b = slope(&plus(&q, 0.5 * dt, &a));
        let c = slope(&plus(&q, 0.5 * dt, &b));
        let d = slope(&plus(&q, dt, &c));
        q = plus(&q, dt / 6.0, &a);
        q = plus(&q, dt / 3.0, &b);
        q = plus(&q, dt / 3.0, &c);
        q = plus(&q, dt / 6.0, &d);
    }
    q
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn sound_moves_through_dusty_gas() {
    const SIZE: f64 = 1e-3;
    let k = TAU;
    let ratio = 1.0;
    let start: Wave = [[1.0, 0.0], [1.0, 0.0], [GAMMA, 0.0], [1.0, 0.0], [1.0, 0.0]];
    for stopping in [3.0, 0.1, 0.01, 1e-4] {
        for n in [16, 32] {
            let mut disc = sheet(STILL, n, stopping, |_, x| {
                let c = SIZE * (k * x[0]).cos();
                Start {
                    density: 1.0 + c,
                    wind: [c, 0.0, 0.0],
                    pressure: (1.0 + GAMMA * c) / GAMMA,
                    dust: (ratio * (1.0 + c), [c, 0.0, 0.0]),
                }
            });
            evolve(&mut disc, 1.0);
            let exact = wave_after(start, k, ratio, stopping, 1.0);
            let (mut errors, mut all) = ([0.0; 4], 0.0);
            for (cell, shape) in disc.gas.mesh.shapes.iter().enumerate() {
                let phase = k * disc.gas.center(cell)[0];
                let value =
                    |n: usize| SIZE * (exact[n][0] * phase.cos() - exact[n][1] * phase.sin());
                let dust = &disc.dust.as_ref().unwrap().cells[cell];
                let found = [
                    disc.gas.primitive(cell).density - 1.0 - value(0),
                    disc.wind(cell)[0] - value(1),
                    dust.mass / shape.volume / ratio - 1.0 - value(3),
                    dust_wind(&disc, cell)[0] - value(4),
                ];
                for (sum, error) in errors.iter_mut().zip(found) {
                    *sum += shape.volume * error * error;
                }
                all += shape.volume;
            }
            let errors = errors.map(|sum| (2.0 * sum / all).sqrt() / SIZE);
            println!(
                "sound {stopping} n {n}: gas {:.3} {:.3} dust {:.3} {:.3}, exact {:.2?}",
                errors[0],
                errors[1],
                errors[2],
                errors[3],
                exact.map(|q| q[0].hypot(q[1]))
            );
            let [gas, dust] = if n == 16 { [0.07, 0.15] } else { [0.02, 0.07] };
            let [a, b, c, d] = errors;
            assert!(
                a.max(b).max(d) < gas && c < dust,
                "{stopping}, {n}: {errors:?}"
            );
        }
    }
}

#[test]
fn drag_changes_the_oscillation_of_an_orbit() {
    let (ratio, stopping) = (0.5, 0.5);
    for n in [8, 16] {
        let mut disc = sheet(ORBIT, n, stopping, |_, _| Start {
            density: 1.0,
            wind: [0.5, 0.0, 0.0],
            pressure: 1.0 / GAMMA,
            dust: (ratio, [0.0, 0.5, 0.0]),
        });
        // u' = 2 v + drag, v' = -u / 2 + drag.
        let slope = |q: [f64; 4]| {
            let [u, v, a, b] = q;
            let (x, y) = ((a - u) / stopping, (b - v) / stopping);
            [
                2.0 * v + ratio * x,
                -0.5 * u + ratio * y,
                2.0 * b - x,
                -0.5 * a - y,
            ]
        };
        let mut q = [0.5, 0.0, 0.0, 0.5];
        let steps = 3000;
        let h = 3.0 / f64::from(steps);
        for _ in 0..steps {
            let a = slope(q);
            let b = slope(std::array::from_fn(|k| q[k] + 0.5 * h * a[k]));
            q = std::array::from_fn(|k| q[k] + h * b[k]);
        }
        evolve(&mut disc, 3.0);
        let mut worst = 0.0_f64;
        for cell in 0..disc.gas.len() {
            let (gas, dust) = (disc.wind(cell), dust_wind(&disc, cell));
            worst = worst.max(norm(sub(gas, [q[0], q[1], 0.0])));
            worst = worst.max(norm(sub(dust, [q[2], q[3], 0.0])));
        }
        println!(
            "orbit n {n}: {:.2e} of the start, exact {q:.3?}",
            worst / 0.5
        );
        assert!(
            worst / 0.5 < if n == 8 { 0.06 } else { 0.03 },
            "{n}: {worst}"
        );
    }
}

/// Every grain falls as z'' = -z - z' / t, so a layer keeps its shape and shrinks.
#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn dust_settles_to_the_middle_plane() {
    for stopping in [0.1, 1.0, 5.0] {
        for n in [8, 16] {
            let width = [1.0, 1.0, 8.0];
            let domain = ORBIT.domain(width, true);
            let across = 4;
            let size = 1.0 / n as f64;
            let up = (width[2] / size) as usize;
            let sites = (0..across * across * up)
                .map(|i| {
                    let at = |k: usize, s: f64| (k as f64 + 0.5) * s;
                    [
                        at(i % across, 0.25),
                        at(i / across % across, 0.25),
                        at(i / (across * across), size),
                    ]
                })
                .collect();
            let bell = |z: f64, h: f64| (-0.5 * ((z - 4.0) / h).powi(2)).exp();
            let gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |x| Primitive {
                density: bell(x[2], 1.0),
                velocity: [0.0, ORBIT.flow(&domain, x[0]), 0.0],
                pressure: bell(x[2], 1.0),
                tracers: [0.0; TRACERS],
            })
            .unwrap();
            let dust = Dust::new(&gas, Stopping::Constant(stopping), |x| {
                (
                    1e-3 * bell(x[2], 0.8),
                    [0.0, ORBIT.flow(&domain, x[0]), 0.0],
                )
            });
            let physics = Physics {
                vertical: true,
                cooling: Cooling::Isothermal(1.0),
                ..Physics::NONE
            };
            let disc = DiscBox::new(ORBIT, LIMITS, physics, gas).unwrap();
            let mut disc = disc.with_dust(dust).unwrap();
            let height = |disc: &DiscBox| {
                let (mut sum, mut all) = (0.0, 0.0);
                for (cell, dust) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
                    sum += dust.mass * (disc.gas.center(cell)[2] - 4.0).powi(2);
                    all += dust.mass;
                }
                (sum / all).sqrt()
            };
            let first = height(&disc);
            let (mut z, mut w, mut time) = (1.0, 0.0, 0.0);
            for end in [0.5, 1.0, 2.0] {
                let steps = 20_000;
                let h = (end - time) / f64::from(steps);
                for _ in 0..steps {
                    let (a, b) = (z + 0.5 * h * w, w + 0.5 * h * (-z - w / stopping));
                    (z, w) = (z + h * b, w + h * (-a - b / stopping));
                }
                time = end;
                evolve(&mut disc, end);
                println!(
                    "settling {stopping} n {n} t {end}: height {:.4} exact {:.4}",
                    height(&disc) / first,
                    f64::abs(z)
                );
                // Later, weakly coupled grains from above and below pass each other in
                // the middle plane. A fluid with one velocity cannot do that.
                if end <= 1.0 {
                    let error = (height(&disc) / first - f64::abs(z)).abs();
                    let limit = if n == 8 { 5e-3 } else { 1.5e-3 };
                    assert!(error < limit, "{stopping}, {n}, {end}: {error}");
                }
            }
        }
    }
}

/// A tall box of flat layers of cells, with an isothermal gas and dust.
fn column(
    height: f64,
    levels: usize,
    gravity: Option<f64>,
    density: impl Fn(f64) -> [f64; 2] + Sync,
    stopping: Stopping,
    diffusion: f64,
) -> DiscBox {
    let size = height / levels as f64;
    // Gravity needs a box wider than its near zone. Without it, four cells suffice.
    let across = gravity.map_or(4, |_| (2.0 / size).round() as usize);
    let wide = gravity.map_or(4.0 * size, |_| 2.0);
    let domain = ORBIT.domain([wide, wide, height], true);
    let sites = (0..across * across * levels).map(|i| {
        let place = [i % across, i / across % across, i / (across * across)];
        let step = [wide / across as f64, wide / across as f64, size];
        std::array::from_fn(|k| (place[k] as f64 + 0.5) * step[k])
    });
    let middle = 0.5 * height;
    let flow = |x: Vec3| [0.0, ORBIT.flow(&domain, x[0]), 0.0];
    let gas = Gas::new(domain, GAMMA, Motion::Flow, sites.collect(), |x| {
        Primitive {
            density: density(x[2] - middle)[0],
            velocity: flow(x),
            pressure: density(x[2] - middle)[0],
            tracers: [0.0; TRACERS],
        }
    })
    .unwrap();
    let mut dust = Dust::new(&gas, stopping, |x| (density(x[2] - middle)[1], flow(x)));
    dust.diffusion = diffusion;
    let layer = Layer {
        grid: [across, across, levels],
        softening: 0.4 * size,
        split: 1.2,
        cutoff: 5.0,
    };
    let physics = Physics {
        vertical: true,
        gravity: gravity.map(|constant| (layer, constant)),
        cooling: Cooling::Isothermal(1.0),
    };
    let disc = DiscBox::new(ORBIT, LIMITS, physics, gas).unwrap();
    disc.with_dust(dust).unwrap()
}

/// Settling and turbulence balance where the dust is thinner than the gas by
/// 1 / √(1 + t Ω² / D), for a constant stopping time t (Dubrulle et al. 1995).
#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn turbulence_holds_the_dust_up() {
    let (stopping, diffusion) = (0.1, 0.05);
    let bell = |z: f64| (-0.5 * z * z).exp();
    for levels in [32, 64] {
        let density = |z: f64| [bell(z), 1e-3 * bell(z)];
        let mut disc = column(
            6.0,
            levels,
            None,
            density,
            Stopping::Constant(stopping),
            diffusion,
        );
        evolve(&mut disc, 20.0);
        let (mut sum, mut all) = (0.0, 0.0);
        for (cell, dust) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
            sum += dust.mass * (disc.gas.center(cell)[2] - 3.0).powi(2);
            all += dust.mass;
        }
        let exact = (1.0 + stopping / diffusion).sqrt().recip();
        let found = f64::sqrt(sum / all);
        println!("turbulence {levels}: height {found:.4} exact {exact:.4}");
        let limit = if levels == 32 { 0.02 } else { 0.01 };
        assert!((found / exact - 1.0).abs() < limit, "{levels}: {found}");
    }
}

/// Gas and dust with their own gravity: d ln ρ / dz = g (1 + ρd / ρ) for the gas, and
/// d ln (ρd / ρ) / dz = t g / D for the ratio (Rendon Restrepo et al. 2025).
#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn a_heavy_layer_of_gas_and_dust_stays_at_rest() {
    let (stopping, diffusion, constant, height) = (0.05, 0.05, 0.3, 5.0);
    let steps = 20_000;
    let h = 0.5 * height / f64::from(steps);
    let middle: [f64; 2] = [0.5, 0.25];
    let mut table = vec![middle];
    let (mut gas, mut ratio, mut sum) = (middle[0].ln(), (middle[1] / middle[0]).ln(), 0.0);
    for i in 0..steps {
        let slope = |z: f64, gas: f64, ratio: f64, sum: f64| {
            let pull = -z - 2.0 * TAU * constant * sum;
            let part = ratio.exp();
            [
                pull * (1.0 + part),
                stopping / diffusion * pull,
                gas.exp() * (1.0 + part),
            ]
        };
        let z = f64::from(i) * h;
        let a = slope(z, gas, ratio, sum);
        let half = 0.5 * h;
        let b = slope(
            z + half,
            gas + half * a[0],
            ratio + half * a[1],
            sum + half * a[2],
        );
        (gas, ratio, sum) = (gas + h * b[0], ratio + h * b[1], sum + h * b[2]);
        table.push([gas.exp(), (gas + ratio).exp()]);
    }
    let density = |z: f64| {
        let place = (z.abs() / h).min(f64::from(steps) - 0.001);
        let i = place as usize;
        std::array::from_fn(|k| table[i][k] + (place - i as f64) * (table[i + 1][k] - table[i][k]))
    };
    for levels in [30, 60] {
        let mut disc = column(
            height,
            levels,
            Some(constant),
            density,
            Stopping::Constant(stopping),
            diffusion,
        );
        for end in [2.0, 6.0] {
            evolve(&mut disc, end);
            let (mut errors, mut masses) = ([0.0; 2], [0.0; 2]);
            for (cell, shape) in disc.gas.mesh.shapes.iter().enumerate() {
                let exact: [f64; 2] = density(disc.gas.center(cell)[2] - 0.5 * height);
                let found = [
                    disc.gas.cells[cell].mass,
                    disc.dust.as_ref().unwrap().cells[cell].mass,
                ];
                for k in 0..2 {
                    errors[k] += found[k] * (found[k] / shape.volume / exact[k] - 1.0).powi(2);
                    masses[k] += found[k];
                }
            }
            let errors: [f64; 2] = std::array::from_fn(|k| (errors[k] / masses[k]).sqrt());
            println!(
                "heavy {levels} t {end}: gas {:.3e} dust {:.3e}; column gas {:.3} dust {:.3}",
                errors[0],
                errors[1],
                masses[0] / 4.0,
                masses[1] / 4.0
            );
            assert!(
                errors[0].max(errors[1]) < 0.02,
                "{levels}, {end}: {errors:?}"
            );
        }
    }
}

#[test]
fn processes_share_the_dust() {
    // Enough cells for several pieces.
    let run = || {
        let mut disc = sheet(ORBIT, 56, 0.1, |_, x| Start {
            density: 1.0 + 0.1 * (TAU * x[1]).cos(),
            wind: [0.0; 3],
            pressure: 1.0 / GAMMA,
            dust: (0.1, [0.5, 0.1 * (TAU * x[0]).sin(), 0.0]),
        });
        for _ in 0..5 {
            disc.step(1.0).unwrap();
        }
        disc.unite().unwrap();
        (disc.gas.cells, disc.dust.unwrap().cells)
    };
    let alone = run();
    for size in [2, 5] {
        for shared in mhd_parallel::peers::local::run(size, |_| run()) {
            assert!(shared == alone, "{size} processes");
        }
    }
}

#[test]
fn a_saved_run_goes_on_with_the_same_bits() {
    let start = || {
        let state = |z: f64| [(-0.5 * z * z).exp(), 0.1 * (-0.5 * z * z).exp()];
        let mut disc = column(4.0, 32, Some(0.2), state, Stopping::Epstein(0.1), 0.01);
        disc.physics.cooling = Cooling::Beta(5.0);
        disc
    };
    let mut disc = start();
    (0..3).for_each(|_| disc.step(1.0).unwrap());
    let saved = disc.to_bytes();
    let mut other = start();
    other.load(&saved).unwrap();
    assert!(other.to_bytes() == saved);
    for disc in [&mut disc, &mut other] {
        (0..3).for_each(|_| disc.step(1.0).unwrap());
    }
    assert!(other.to_bytes() == disc.to_bytes());
    // Another setup does not take the file.
    other.physics.cooling = Cooling::Beta(6.0);
    assert!(other.load(&saved).is_err());
}
