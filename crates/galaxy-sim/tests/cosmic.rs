//! Gas and dark matter in an expanding box: stage 1 of
//! `benchmarks/cosmology/gas-box/PROTOCOL.md`.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, Dark, GAMMA, Universe},
    gas::{Conserved, Gas, Motion, Primitive, TRACERS},
    vector::Vec3,
    voronoi::Domain,
};
use std::f64::consts::TAU;

const BOX: Domain = Domain::cube(1.0, true);
/// Part of the gas in all matter.
const PART: f64 = 0.16;
/// Then the mean density is 1 and H = 1 / a^1.5.
const GRAVITY: f64 = 3.0 / (4.0 * TAU);

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(1.0, 1.0, GRAVITY).unwrap()
}

fn accuracy(n: usize) -> Accuracy {
    Accuracy {
        mesh: (2 * n).max(32),
        softening: 0.04 / n as f64,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 2e-4,
    }
}

/// A box in which all matter is moved from a lattice by `shift(q)` and has the
/// velocity `speed(q)`, both along x. `density` is that of all matter at q.
fn waves(
    n: usize,
    a: f64,
    sound: f64,
    shift: impl Fn(f64) -> f64,
    speed: impl Fn(f64) -> f64,
    density: impl Fn(f64) -> f64,
) -> Universe {
    let count = n * n * n;
    let start = |i: usize, offset: f64| {
        [i % n, i / n % n, i / (n * n)].map(|k| (k as f64 + offset) / n as f64)
    };
    let moved = |q: Vec3| BOX.wrap([q[0] + shift(q[0]), q[1], q[2]]);
    let sites = (0..count).map(|i| moved(start(i, 0.25))).collect();
    let mut gas = Gas::new(BOX, GAMMA, Motion::Flow, sites, |_| Primitive {
        density: 1.0,
        velocity: [0.0; 3],
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    })
    .unwrap();
    for (i, cell) in gas.cells.iter_mut().enumerate() {
        let q = start(i, 0.25)[0];
        let mass = PART / count as f64;
        let momentum = [mass * speed(q), 0.0, 0.0];
        let heat = sound * sound / (GAMMA * (GAMMA - 1.0)) * density(q).powf(GAMMA - 1.0);
        *cell = Conserved {
            mass,
            momentum,
            energy: mass * (heat + 0.5 * speed(q).powi(2)),
            tracers: [0.0; TRACERS],
        };
    }
    let dark = (0..count)
        .map(|i| {
            let q = start(i, 0.75);
            Dark {
                mass: (1.0 - PART) / count as f64,
                position: moved(q),
                velocity: [speed(q[0]), 0.0, 0.0],
            }
        })
        .collect();
    Universe::new(background(), accuracy(n), a, gas, dark).unwrap()
}

fn evolve(universe: &mut Universe, end: f64) {
    while universe.a < end {
        universe.step(end).unwrap();
        if std::env::var_os("COSMIC_TRACE").is_some() {
            let e = universe.energy();
            println!(
                "{} {:.4} {:.3e} {:.1e} {:.3e} {}",
                universe.steps, universe.a, e.thermal, e.owed, e.kinetic, universe.repeated
            );
        }
    }
}

#[test]
fn uniform_gas_keeps_its_scaled_heat() {
    let mut universe = waves(12, 0.1, 0.05, |_| 0.0, |_| 0.0, |_| 1.0);
    // Irregular sites, with the mass and energy of the cells they now have.
    let mut state = 5_u64;
    for site in &mut universe.gas.sites {
        for x in site.iter_mut() {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            *x = (*x + 0.3 / 12.0 * ((state >> 33) as f64 / (1_u64 << 31) as f64 - 0.5))
                .rem_euclid(1.0);
        }
    }
    universe.gas.remesh().unwrap();
    for i in 0..universe.gas.len() {
        let volume = universe.gas.mesh.shapes[i].volume;
        universe.gas.cells[i] = Conserved {
            mass: PART * volume,
            energy: PART * volume * 0.05_f64.powi(2) / (GAMMA * (GAMMA - 1.0)),
            ..Conserved::default()
        };
    }
    let (gas, dark) = (universe.gas, universe.dark);
    let mut universe = Universe::new(background(), accuracy(12), 0.1, gas, dark).unwrap();
    let before = universe.energy();
    evolve(&mut universe, 0.2);
    let after = universe.energy();
    let change = after.thermal / before.thermal - 1.0;
    println!("uniform: thermal {change:.2e} in {} steps", universe.steps);
    assert!(change.abs() <= 1e-3);
}

/// Amplitude of the first cosine wave along x.
fn amplitude(points: impl Iterator<Item = (f64, f64)>) -> f64 {
    let (sum, mass) = points.fold((0.0, 0.0), |(sum, mass), (m, x)| {
        (sum + m * (TAU * x).cos(), mass + m)
    });
    2.0 * sum / mass
}

#[test]
fn waves_feel_pressure_gravity_and_expansion() {
    let (first, end, size) = (0.1_f64, 0.2_f64, 0.01);
    // du/ds = a g, so the critical speed of sound follows from 3/2 a = (k c)².
    let sound = (1.5 * first).sqrt() / TAU;
    // Growing wave of cold matter: u = a² dx/dt = a² H x = sqrt(a) x.
    let shift = |q: f64| -size / TAU * (TAU * q).sin();
    let mut universe = waves(
        16,
        first,
        sound,
        shift,
        |q| first.sqrt() * shift(q),
        |q| 1.0 + size * (TAU * q).cos(),
    );
    let measure = |u: &Universe| {
        let gas = (0..u.gas.len()).map(|i| (u.gas.cells[i].mass, u.gas.center(i)[0]));
        let dark = u.dark.iter().map(|p| (p.mass, p.position[0]));
        [amplitude(gas), amplitude(dark)]
    };
    let [gas, dark] = measure(&universe);
    evolve(&mut universe, end);
    let [gas_end, dark_end] = measure(&universe);
    // d²δ/ds² = 3/2 a (mean δ) - (k c)² δ with da/ds = a³ H = a^1.5, in ln(a).
    let slope = |a: f64, y: [f64; 4]| {
        let clock = 1.0 / a.sqrt();
        let pull = 1.5 * a * (PART * y[0] + (1.0 - PART) * y[2]);
        [
            clock * y[1],
            clock * (pull - (TAU * sound).powi(2) * y[0]),
            clock * y[3],
            clock * pull,
        ]
    };
    let mut y = [gas, first.sqrt() * gas, dark, first.sqrt() * dark];
    let (steps, mut log) = (2000, first.ln());
    let h = (end / first).ln() / f64::from(steps);
    for _ in 0..steps {
        let at = |y: [f64; 4], k: [f64; 4], f: f64| std::array::from_fn(|i| y[i] + f * k[i]);
        let k1 = slope(log.exp(), y);
        let k2 = slope((log + 0.5 * h).exp(), at(y, k1, 0.5 * h));
        let k3 = slope((log + 0.5 * h).exp(), at(y, k2, 0.5 * h));
        let k4 = slope((log + h).exp(), at(y, k3, h));
        y = std::array::from_fn(|i| y[i] + h / 6.0 * (k1[i] + 2.0 * (k2[i] + k3[i]) + k4[i]));
        log += h;
    }
    println!(
        "wave: gas {gas:.5} -> {gas_end:.5}, wanted {:.5}; dark {dark:.5} -> {dark_end:.5}, wanted {:.5}; {} steps",
        y[0], y[2], universe.steps
    );
    assert!((gas_end / y[0] - 1.0).abs() <= 0.02);
    assert!((dark_end / y[2] - 1.0).abs() <= 0.02);
}

#[test]
#[cfg_attr(debug_assertions, ignore = "takes minutes: run with --release")]
fn zeldovich_wave_collapses() {
    let n = 32;
    // x = q - a sin(2 pi q) / (2 pi). The first shells cross at a = 1.
    let shift = |a: f64, q: f64| -a / TAU * (TAU * q).sin();
    let speed = |a: f64, q: f64| a.sqrt() * shift(a, q);
    let density = |a: f64, q: f64| 1.0 / (1.0 - a * (TAU * q).cos());
    let first = 0.1;
    let mut universe = waves(
        n,
        first,
        1e-3,
        |q| shift(first, q),
        |q| speed(first, q),
        |q| density(first, q),
    );
    // The cells become a hundred times wider than thick. With `Motion::Flow` this
    // test runs into cells without mass, see benchmarks/cosmology/gas-box/collapse.
    universe.gas.motion = Motion::Collapsing;
    let begin = universe.energy();
    let origin = |a: f64, x: f64| {
        let mut q = x;
        for _ in 0..60 {
            q -= (q + shift(a, q) - x) / (1.0 - a * (TAU * q).cos());
        }
        q
    };
    evolve(&mut universe, 0.5);
    let a = universe.a;
    let peak = a.sqrt() * a / TAU;
    let count = (n * n * n) as f64;
    let mut dark = 0.0;
    for p in &universe.dark {
        dark += (p.velocity[0] - speed(a, origin(a, p.position[0]))).abs() / count / peak;
    }
    let (mut gas, mut mass, mut heat) = (0.0, 0.0, 0.0);
    for i in 0..universe.gas.len() {
        let q = origin(a, universe.gas.center(i)[0]);
        let state = universe.gas.primitive(i);
        gas += (state.velocity[0] - speed(a, q)).abs() / count / peak;
        mass += (state.density / PART / density(a, q) - 1.0).abs() / count;
        heat += universe.gas.cells[i].mass * 1e-6 / (GAMMA * (GAMMA - 1.0))
            * density(a, q).powf(GAMMA - 1.0);
    }
    let warm = universe.energy().thermal / heat - 1.0;
    println!(
        "zeldovich a = {a}: velocity of dark matter {dark:.2e}, of gas {gas:.2e}, density {mass:.2e}, heat {warm:.2e}, {} steps",
        universe.steps
    );
    evolve(&mut universe, 1.5);
    let now = universe.energy();
    let open =
        now.thermal + now.owed + now.kinetic + universe.released - begin.thermal - begin.kinetic;
    let (sum, size) = universe.momentum();
    let drift = sum.iter().map(|p| p.abs()).fold(0.0, f64::max) / size;
    println!(
        "collapse: thermal {:.3e}, owed {:.1e}, kinetic {:.3e}, energy open {:.2e} of kinetic, momentum {drift:.1e}, {} steps, {} repeated",
        now.thermal,
        now.owed,
        now.kinetic,
        open / now.kinetic,
        universe.steps,
        universe.repeated
    );
    assert!(dark <= 0.01 && gas <= 0.02 && mass <= 0.03);
    assert!(warm.abs() <= 0.1);
    assert!((open / now.kinetic).abs() <= 0.02 && drift <= 1e-6);
    // From reference.py there, which solves the same in one dimension.
    let heat = now.thermal / 1.051e-3 - 1.0;
    assert!(heat.abs() <= 0.15, "heat {heat:.2e}");
}

#[test]
fn processes_that_share_the_box_change_nothing() {
    let run = |_| {
        let wave = |q: f64| 0.02 * (TAU * q).sin();
        let mut universe = waves(8, 0.1, 0.05, wave, wave, |_| 1.0);
        for _ in 0..3 {
            universe.step(1.0).unwrap();
        }
        universe.weigh().unwrap();
        let energy = universe.energy();
        let pull = universe.pull().to_vec();
        (
            pull,
            universe.gas.sites,
            universe.gas.cells,
            universe.dark,
            energy,
        )
    };
    let alone = run(0);
    for size in [2, 3, 5] {
        for found in mhd_parallel::peers::local::run(size, run) {
            let other = found.0.iter().zip(&alone.0).filter(|(a, b)| a != b);
            assert_eq!(other.count(), 0, "forces with {size} processes");
            assert!(found == alone, "{size} processes: {:?}", found.4);
        }
    }
}

#[test]
fn a_divided_box_has_the_bits_of_a_whole_one() {
    let wave = |q: f64| 0.05 * (TAU * q).sin();
    let begin = || waves(16, 0.1, 0.05, wave, wave, |_| 1.0);
    let results = |universe: &mut Universe| {
        for step in 0..4 {
            universe.step(1.0).unwrap();
            if step == 1 {
                universe.sort().unwrap();
            }
        }
        // To save a state changes nothing.
        let (before, saved) = (universe.released, universe.released_now().unwrap());
        assert_eq!(universe.released, before);
        universe.weigh().unwrap();
        assert_eq!(universe.released, saved);
        let sums = (
            universe.energy(),
            universe.momentum(),
            universe.cell_masses(),
        );
        (universe.a, universe.released, universe.repeated, sums)
    };
    let mut alone = begin();
    let wanted = results(&mut alone);
    for size in [1, 2, 3, 5] {
        mhd_parallel::peers::local::run(size, |rank| {
            let start = begin();
            let count = start.gas.len();
            let bounds = galaxy_sim::gas::bounds(count, size);
            let cells = bounds[rank]..bounds[rank + 1];
            let volumes: Vec<_> = start.gas.mesh.shapes[cells.clone()]
                .iter()
                .map(|shape| shape.volume)
                .collect();
            let own = (
                start.gas.sites[cells.clone()].to_vec(),
                start.gas.cells[cells.clone()].to_vec(),
            );
            let mut gas = Gas::divided(BOX, GAMMA, Motion::Flow, count, own, &volumes).unwrap();
            gas.faint = start.gas.faint;
            let particles = mhd_parallel::peers::range(rank, size, count);
            let dark = start.dark[particles.clone()].to_vec();
            let mut universe =
                Universe::divided(background(), accuracy(16), 0.1, gas, dark, count).unwrap();
            assert_eq!(results(&mut universe), wanted, "sums with {size} processes");
            let (gas, own) = (&universe.gas, universe.gas.own());
            assert_eq!(own.len(), cells.len());
            assert!(gas.len() < count || size < 3);
            for cell in own.clone() {
                let name = gas.name(cell);
                let place = cell - own.start;
                assert_eq!(gas.sites[cell], alone.gas.sites[name]);
                assert_eq!(gas.cells[cell], alone.gas.cells[name]);
                assert_eq!(gas.mesh.shapes[cell], alone.gas.mesh.shapes[name]);
                assert_eq!(universe.pull()[place], alone.pull()[name]);
            }
            assert_eq!(universe.dark, alone.dark[particles.clone()]);
            assert_eq!(universe.pull()[own.len()..], {
                let pull = &alone.pull()[count..];
                pull[particles].to_vec()
            });
        });
    }
}

#[test]
fn sorting_moves_matter_only_in_memory() {
    let wave = |q: f64| 0.05 * (TAU * q).sin();
    let mut universe = waves(12, 0.1, 0.05, wave, wave, |_| 1.0);
    universe.step(1.0).unwrap();
    let rows = |universe: &Universe| {
        let gas = &universe.gas;
        let cells = (0..gas.len()).map(|i| {
            let shape = gas.mesh.shapes[i];
            (gas.sites[i], gas.cells[i], shape.volume, universe.pull()[i])
        });
        let dark = universe.dark.iter().enumerate();
        let dark = dark.map(|(i, p)| (*p, universe.pull()[gas.len() + i]));
        let (mut cells, mut dark): (Vec<_>, Vec<_>) = (cells.collect(), dark.collect());
        let near = |a: Vec3, b: Vec3| (0..3).map(|k| (a[k] - b[k]).abs()).fold(0.0, f64::max);
        let steps = cells.windows(2).map(|pair| near(pair[0].0, pair[1].0));
        let step = steps.sum::<f64>() / cells.len() as f64;
        cells.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
        dark.sort_by(|a, b| a.0.position.partial_cmp(&b.0.position).unwrap());
        (cells, dark, step)
    };
    let before = rows(&universe);
    universe.sort().unwrap();
    let after = rows(&universe);
    assert_eq!(before.0.len(), after.0.len());
    for (a, b) in before.0.iter().zip(&after.0) {
        assert_eq!((a.0, a.1, a.3), (b.0, b.1, b.3));
        assert!((a.2 / b.2 - 1.0).abs() < 1e-9);
    }
    assert_eq!(before.1, after.1);
    assert!(
        after.2 < 1.5 / 12.0,
        "neighbours in memory are {} apart",
        after.2
    );
}
