//! The gas solver alone: Stage 1 of `benchmarks/galaxy/merger-3d/PROTOCOL.md`.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS},
    vector::{Vec3, add, dot, norm, sub},
    voronoi::Domain,
};
use std::f64::consts::TAU;

const GAMMA: f64 = 5.0 / 3.0;
const BOX: Domain = Domain::cube(1.0, true);

fn random(seed: u64) -> impl FnMut() -> f64 {
    let mut state = seed;
    move || {
        state = state.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = state;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) >> 11) as f64 / (1_u64 << 53) as f64
    }
}

/// A lattice of `n^3` sites, each moved by up to `jitter` of a cell.
fn lattice(n: usize, jitter: f64) -> Vec<Vec3> {
    let mut next = random(17);
    (0..n * n * n)
        .map(|i| {
            [i % n, i / n % n, i / (n * n)]
                .map(|k| (k as f64 + 0.5 + jitter * (next() - 0.5)) / n as f64)
        })
        .collect()
}

fn state(density: f64, velocity: Vec3, pressure: f64) -> Primitive {
    Primitive {
        density,
        velocity,
        pressure,
        tracers: [0.0; TRACERS],
    }
}

/// Evolves to `end` with a fixed part of the largest stable step.
fn evolve(gas: &mut Gas, end: f64, courant: f64) -> usize {
    let (mut time, mut steps) = (0.0, 0);
    while time < end {
        let prepared = gas.prepare();
        let mut dt = (courant * prepared.courant).min(end - time);
        if time + dt > end - 1e-12 * end {
            dt = end - time;
        }
        gas.step(&prepared, dt).unwrap();
        time = if dt == end - time { end } else { time + dt };
        steps += 1;
    }
    steps
}

/// Volume-weighted mean of an error.
fn mean(gas: &Gas, error: impl Fn(usize) -> f64) -> f64 {
    let sum: f64 = (0..gas.len())
        .map(|cell| gas.mesh.shapes[cell].volume * error(cell))
        .sum();
    sum / gas.domain.volume()
}

fn order(coarse: f64, fine: f64) -> f64 {
    (coarse / fine).log2()
}

#[test]
fn uniform_gas_stays_uniform_and_everything_is_conserved() {
    let mut errors = Vec::new();
    for courant in [0.4, 0.2] {
        let velocity = [1.3, -0.7, 0.4];
        let start = |_: Vec3| state(1.0, velocity, 0.6);
        let mut gas = Gas::new(BOX, GAMMA, Motion::Flow, lattice(12, 0.9), start).unwrap();
        // Random site motion is the hard part, so the gas gets a small swirl.
        let before = gas.total();
        for _ in 0..10 {
            let prepared = gas.prepare();
            gas.step(&prepared, courant * prepared.courant).unwrap();
        }
        let after = gas.total();
        assert!((after.mass - before.mass).abs() < 1e-12);
        assert!((after.energy - before.energy).abs() < 1e-12 * before.energy);
        assert!(norm(sub(after.momentum, before.momentum)) < 1e-12 * norm(before.momentum));
        let worst = (0..gas.len())
            .map(|cell| {
                let q = gas.primitive(cell);
                (q.density - 1.0).abs().max((q.pressure / 0.6 - 1.0).abs())
            })
            .fold(0.0, f64::max);
        errors.push(worst);
    }
    println!(
        "uniform gas: largest errors {:.1e} {:.1e}",
        errors[0], errors[1]
    );
    assert!(errors[0] < 1e-3 && errors[1] < errors[0]);
}

#[test]
fn a_sound_wave_converges_at_second_order() {
    let mut errors = Vec::new();
    for n in [8, 16, 32] {
        let amplitude = 1e-3;
        let wave = |x: Vec3, time: f64| {
            let change = amplitude * (TAU * (x[0] - time)).sin();
            // Unit speed of sound.
            state(
                1.0 + change,
                [change, 0.0, 0.0],
                (1.0 + GAMMA * change) / GAMMA,
            )
        };
        let mut gas =
            Gas::new(BOX, GAMMA, Motion::Flow, lattice(n, 0.5), |x| wave(x, 0.0)).unwrap();
        evolve(&mut gas, 1.0, 0.3);
        errors.push(
            mean(&gas, |cell| {
                let exact = wave(gas.center(cell), 1.0).density;
                (gas.primitive(cell).density - exact).abs()
            }) / amplitude,
        );
    }
    println!(
        "sound wave: errors {:.2e} {:.2e} {:.2e}, orders {:.2} {:.2}",
        errors[0],
        errors[1],
        errors[2],
        order(errors[0], errors[1]),
        order(errors[1], errors[2])
    );
    assert!(order(errors[1], errors[2]) >= 1.8);
}

/// A smooth vortex in equilibrium, the same at every height (Yee et al. 2000).
fn vortex(x: Vec3) -> Primitive {
    let place = [x[0] - 0.5, x[1] - 0.5, 0.0];
    let r2 = dot(place, place) * 100.0;
    let strength = 5.0 / TAU;
    let swirl = strength * (0.5 * (1.0 - r2)).exp();
    let warmth = 1.0 - (GAMMA - 1.0) / (2.0 * GAMMA) * strength * strength * (1.0 - r2).exp();
    let density = warmth.powf(1.0 / (GAMMA - 1.0));
    state(
        density,
        [-swirl * place[1] * 10.0, swirl * place[0] * 10.0, 0.0],
        density * warmth,
    )
}

#[test]
fn a_rotating_vortex_converges() {
    let mut errors = Vec::new();
    for n in [16_usize, 32, 64] {
        // Four layers of nearly cubic cells: the vortex is the same at every height.
        let mut next = random(3);
        let size = 1.0 / n as f64;
        let sites = (0..4 * n * n)
            .map(|i| {
                [i % n, i / n % n, i / (n * n)]
                    .map(|k| (k as f64 + 0.5 + 0.3 * (next() - 0.5)) * size)
            })
            .collect();
        let domain = Domain {
            width: [1.0, 1.0, 4.0 * size],
            ..Domain::cube(1.0, true)
        };
        let mut gas = Gas::new(domain, GAMMA, Motion::Flow, sites, vortex).unwrap();
        evolve(&mut gas, 0.5, 0.3);
        errors.push(mean(&gas, |cell| {
            norm(sub(
                gas.primitive(cell).velocity,
                vortex(gas.center(cell)).velocity,
            ))
        }));
    }
    println!(
        "vortex: errors {:.2e} {:.2e} {:.2e}, orders {:.2} {:.2}",
        errors[0],
        errors[1],
        errors[2],
        order(errors[0], errors[1]),
        order(errors[1], errors[2])
    );
    assert!(order(errors[1], errors[2]) >= 1.5);
}

/// Exact density of the Riemann problem of Sod (1978) with gamma = 5/3.
fn sod(speed: f64) -> f64 {
    let (dl, pl, dr, pr) = (1.0_f64, 1.0_f64, 0.125_f64, 0.1_f64);
    let (cl, cr) = ((GAMMA * pl / dl).sqrt(), (GAMMA * pr / dr).sqrt());
    let g = GAMMA;
    let excess = |p: f64| {
        let fan = 2.0 * cl / (g - 1.0) * ((p / pl).powf((g - 1.0) / (2.0 * g)) - 1.0);
        let shock = (p - pr) * (2.0 / ((g + 1.0) * dr) / (p + (g - 1.0) / (g + 1.0) * pr)).sqrt();
        fan + shock
    };
    let (mut low, mut high) = (pr, pl);
    for _ in 0..100 {
        let middle = 0.5 * (low + high);
        if excess(middle) > 0.0 {
            high = middle
        } else {
            low = middle
        }
    }
    let p = low;
    let u = -2.0 * cl / (g - 1.0) * ((p / pl).powf((g - 1.0) / (2.0 * g)) - 1.0);
    let behind = dl * (p / pl).powf(1.0 / g);
    let k = (g - 1.0) / (g + 1.0);
    let ahead = dr * (p / pr + k) / (k * p / pr + 1.0);
    let front = cr * ((g + 1.0) / (2.0 * g) * p / pr + (g - 1.0) / (2.0 * g)).sqrt();
    let tail = u - cl * (p / pl).powf((g - 1.0) / (2.0 * g));
    if speed < -cl {
        dl
    } else if speed < tail {
        dl * (2.0 / (g + 1.0) - k * speed / cl).powf(2.0 / (g - 1.0))
    } else if speed < u {
        behind
    } else if speed < front {
        ahead
    } else {
        dr
    }
}

/// Mean density error of two mirrored shock tubes in a periodic box.
fn tube(n: usize, boost: f64) -> f64 {
    let mut next = random(23);
    let (across, size) = (6, 1.0 / n as f64);
    let sites = (0..across * across * n)
        .map(|i| {
            [i / (across * across), i % across, i / across % across]
                .map(|k| (k as f64 + 0.5 + 0.2 * (next() - 0.5)) * size)
        })
        .collect();
    let thin = across as f64 * size;
    let domain = Domain {
        width: [1.0, thin, thin],
        ..Domain::cube(1.0, true)
    };
    let side = |x: f64| (x - 0.5).abs() - 0.25;
    let start = |x: Vec3| {
        let velocity = [boost, 0.0, 0.0];
        if side(x[0]) < 0.0 {
            state(1.0, velocity, 1.0)
        } else {
            state(0.125, velocity, 0.1)
        }
    };
    let mut gas = Gas::new(domain, GAMMA, Motion::Flow, sites, start).unwrap();
    let time = 0.08;
    evolve(&mut gas, time, 0.3);
    mean(&gas, |cell| {
        let x = (gas.center(cell)[0] - boost * time).rem_euclid(1.0);
        (gas.primitive(cell).density - sod(side(x) / time)).abs()
    })
}

#[test]
fn a_shock_tube_matches_the_exact_solution_at_rest_and_in_motion() {
    let (coarse, fine) = (tube(32, 0.0), tube(64, 0.0));
    let moving = tube(64, 13.0);
    println!(
        "shock tube: errors {coarse:.2e} {fine:.2e}, order {:.2}, moving {moving:.2e}",
        order(coarse, fine)
    );
    assert!(order(coarse, fine) >= 0.7 && fine <= 0.03);
    assert!((moving / fine - 1.0).abs() <= 0.1);
}

#[test]
fn a_point_explosion_reaches_the_right_radius() {
    let n = 32;
    let sites = lattice(n, 0.3);
    let mut gas = Gas::new(BOX, GAMMA, Motion::Flow, sites, |_| {
        state(1.0, [0.0; 3], 1e-5)
    })
    .unwrap();
    // One unit of energy goes to the cells nearest the centre.
    let distance = |gas: &Gas, cell: usize| norm(sub(gas.center(cell), [0.5; 3]));
    let inside: Vec<_> = (0..gas.len())
        .filter(|&c| distance(&gas, c) < 1.8 / n as f64)
        .collect();
    let volume: f64 = inside
        .iter()
        .map(|&cell| gas.mesh.shapes[cell].volume)
        .sum();
    for &cell in &inside {
        gas.cells[cell].energy += gas.mesh.shapes[cell].volume / volume;
    }
    let time = 0.06;
    evolve(&mut gas, time, 0.3);
    // The shock is where the density, averaged over shells, falls through the
    // middle between its peak and the gas outside.
    let bins = 100;
    let (mut mass, mut space) = (vec![0.0; bins], vec![0.0; bins]);
    for cell in 0..gas.len() {
        let bin = (distance(&gas, cell) * bins as f64) as usize;
        if bin < bins {
            mass[bin] += gas.cells[cell].mass;
            space[bin] += gas.mesh.shapes[cell].volume;
        }
    }
    let density: Vec<f64> = mass
        .iter()
        .zip(&space)
        .map(|(m, v)| if *v > 0.0 { m / v } else { 0.0 })
        .collect();
    let peak = density.iter().copied().fold(0.0, f64::max);
    let outer = density
        .iter()
        .rposition(|d| *d > 0.5 * (peak + 1.0))
        .unwrap();
    let radius = (outer as f64 + 1.0) / bins as f64;
    // Radius for gamma = 5/3: (E t^2 / (0.4936 rho))^(1/5).
    let exact = (time * time / 0.4936_f64).powf(0.2);
    println!("explosion: shock at {radius:.3}, exact {exact:.3}, peak density {peak:.2}");
    assert!((radius / exact - 1.0).abs() <= 0.05);
    let total = gas.total();
    assert!(norm(total.momentum) < 1e-10);
    assert!(
        add([0.0; 3], total.momentum)
            .iter()
            .all(|value| value.is_finite())
    );
}
