//! Black holes: Stage 1 of `benchmarks/galaxy/black-holes/PROTOCOL.md`.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS},
    holes::Holes,
    system::{Body, Kind, Settings, System, Totals},
    vector::{Vec3, norm, scale, shift, sub},
    voronoi::Domain,
};
use std::{f64::consts::PI, fs, path::Path};

const GAMMA: f64 = 5.0 / 3.0;
/// So weak that it moves nothing.
const GRAVITY: f64 = 1e-15;

/// Uniform gas on `n³` irregular cells, with weak gravity.
fn system(n: usize, width: f64, state: Primitive, holes: Vec<Body>) -> System {
    let mut seed = 5_u64;
    let mut random = move || {
        seed = seed.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
        (seed >> 33) as f64 / (1_u64 << 31) as f64 - 0.5
    };
    let sites = (0..n.pow(3))
        .map(|i| [i % n, i / n % n, i / (n * n)])
        .map(|i| i.map(|k| (k as f64 + 0.5 + 0.6 * random()) * width / n as f64))
        .collect();
    let domain = Domain::cube(width, true);
    let gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |_| state).unwrap();
    let settings = Settings {
        gravity: GRAVITY,
        softening: 0.1,
        opening: 0.5,
        lanes: 8,
        courant: 0.3,
        gas_steps: 1,
        fall: 0.025,
        longest_step: 1.0,
        cell_mass: 0.0,
        largest_volume: 1e9,
    };
    System::new(settings, None, gas, holes).unwrap()
}

fn gas(density: f64, velocity: Vec3, sound: f64) -> Primitive {
    let mut tracers = [0.0; TRACERS];
    tracers[0] = 0.02;
    Primitive {
        density,
        velocity,
        pressure: density * sound * sound / GAMMA,
        tracers,
    }
}

fn hole(id: u64, mass: f64, position: Vec3, velocity: Vec3) -> Body {
    Body {
        id,
        kind: Kind::Hole,
        mass,
        position,
        velocity,
        metals: 0.0,
        born: 0.0,
    }
}

/// Mass of the only hole after it doubled in theory, over twice its first mass.
///
/// The gas is so heavy that its state hardly changes.
fn doubling(boost: f64, end: f64, steps: u32) -> f64 {
    let state = gas(1e6, [0.0; 3], 1e-3);
    let mut system = system(6, 6.0, state, vec![hole(0, 1.0, [3.1, 2.9, 3.0], [0.0; 3])]);
    system.holes = Holes {
        boost,
        coupling: 0.0,
        ..Holes::default()
    };
    system.settings.longest_step = end / f64::from(steps) * (1.0 + 1e-9);
    system.settings.courant = 1e9;
    system.settings.fall = 1e9;
    while system.time < end {
        system.step(end).unwrap();
    }
    assert_eq!(system.steps, u64::from(steps));
    system.bodies()[0].mass / 2.0
}

#[test]
fn uniform_gas_around_a_hole_is_seen_exactly() {
    // The kernel reaches across the sides of the box.
    let state = gas(0.7, [3.0, -2.0, 1.0], 5.0);
    let place = [0.05, 7.9, 4.0];
    let mut system = system(8, 8.0, state, vec![hole(0, 1.0, place, [3.0, 2.0, 4.0])]);
    system.step(1e-9).unwrap();
    let meal = system.meals[0];
    println!("{meal:?}");
    assert!((meal.density / 0.7 - 1.0).abs() <= 1e-10);
    assert!((meal.sound / 5.0 - 1.0).abs() <= 1e-10);
    assert!((meal.speed / 5.0 - 1.0).abs() <= 1e-10);
    // Radius of a ball with 40 cells of volume one.
    let ball = (3.0 * 40.0 / (4.0 * PI)).cbrt();
    assert!((meal.radius / ball - 1.0).abs() <= 0.1);
    // 4 pi alpha G² M² rho / (c² + v²)^(3/2)
    let rate = 4.0 * PI * 300.0 * GRAVITY.powi(2) * 0.7 / 50.0_f64.powf(1.5);
    assert!((meal.bondi / rate - 1.0).abs() <= 1e-9);
    assert!(meal.rate <= meal.bondi.min(meal.eddington));
}

#[test]
fn a_hole_grows_as_bondi_and_eddington_say() {
    // Bondi: M = M0 / (1 - K M0 t), with K = 1 for this boost.
    let boost = 1e-9 / (4.0 * PI * GRAVITY.powi(2) * 1e6);
    let eddington = Holes::default().eddington_time();
    for (name, boost, end) in [
        ("bondi", boost, 0.5),
        ("eddington", 1e30, 2.0_f64.ln() * eddington),
    ] {
        // With K = 1 the Bondi rate stays below the Eddington rate.
        assert!(name == "eddington" || 2.0 < 1.0 / eddington);
        let [coarse, fine] = [200, 400].map(|steps| (doubling(boost, end, steps) - 1.0).abs());
        let order = (coarse / fine).log2();
        println!("{name}: errors {coarse:.2e}, {fine:.2e}, order {order:.2}");
        assert!(fine <= 0.01 && order >= 0.9);
    }
}

/// Change of the total energy that the ledger does not explain, and the totals.
fn unexplained(system: &System, first: &Totals) -> (f64, Totals) {
    let (now, l) = (system.totals(), system.ledger);
    let change = now.kinetic + now.thermal - first.kinetic - first.thermal;
    (change - l.fed + l.swallowed, now)
}

#[test]
fn a_step_conserves_everything_with_holes_that_share_cells() {
    let state = gas(1.0, [30.0, 0.0, 0.0], 10.0);
    let holes = vec![
        hole(0, 3.0, [4.0, 4.0, 4.0], [0.0, 25.0, 0.0]),
        hole(1, 5.0, [4.4, 4.0, 4.1], [-20.0, 0.0, 60.0]),
    ];
    let mut system = system(8, 8.0, state, holes);
    // So hungry that the cells limit the meals.
    system.holes.boost = 1e60;
    let first = system.totals();
    let least = |system: &System| {
        let masses = system.gas.cells.iter().map(|q| q.mass);
        masses.fold(f64::INFINITY, f64::min)
    };
    let before = system.gas.cells.iter().map(|q| q.mass).collect::<Vec<_>>();
    // Longer than the time in which the holes could eat all their cells.
    system.settings.courant = 1e9;
    let dt = system.holes.eddington_time() * 20.0;
    // The gas itself may not move for so long, so only the holes act.
    system.settings.longest_step = dt;
    system.gas.motion = Motion::Fixed;
    system.feed(dt);
    let (error, now) = unexplained(&system, &first);
    println!("{:?}\n{:?}\n{now:?}", system.meals, system.ledger);
    assert!(least(&system) > 0.0);
    let bites = system.gas.cells.iter().zip(&before);
    let largest = bites.map(|(q, m)| 1.0 - q.mass / m).fold(0.0, f64::max);
    assert!((0.49..=0.5 + 1e-12).contains(&largest), "{largest}");
    let mass = first.gas + first.bodies;
    assert!((now.gas + now.bodies - mass).abs() <= 1e-12 * mass);
    assert!((now.metals - first.metals).abs() <= 1e-12 * first.metals);
    assert!(norm(sub(now.momentum, first.momentum)) <= 1e-12 * first.momenta);
    assert!(error.abs() <= 1e-12 * (now.thermal + system.ledger.fed));
    let eaten = system.ledger.accreted;
    assert!((now.bodies - first.bodies - eaten).abs() <= 1e-12 * now.bodies);
    let heat = 0.05 * system.holes.yielded() * eaten;
    assert!((system.ledger.fed / heat - 1.0).abs() <= 1e-12);
    // The momentum of the gas slows the holes down relative to it.
    assert!(system.meals.iter().all(|meal| meal.rate > 0.0));
    assert!(norm(sub(system.bodies()[1].velocity, [30.0, 0.0, 0.0])) < norm([50.0, 0.0, 60.0]));
}

#[test]
fn holes_merge_only_when_close_and_slow() {
    // The speed of sound is 10 and the kernel has a radius of about 2.1.
    let merged = |gap: f64, speed: f64| {
        let holes = vec![
            hole(7, 1.0, [7.9, 4.0, 4.0], [0.0; 3]),
            hole(8, 3.0, [7.9 + gap - 8.0, 4.0, 4.0], [0.0, speed, 0.0]),
            hole(9, 1.0, [4.0, 1.0, 7.0], [0.0; 3]),
        ];
        let mut system = system(8, 8.0, gas(1.0, [0.0; 3], 10.0), holes);
        system.holes.boost = 0.0;
        let first = system.totals();
        system.feed(1e-9);
        let (error, now) = unexplained(&system, &first);
        assert!(error.abs() <= 1e-12 * now.thermal);
        assert!((now.bodies - 5.0).abs() <= 1e-12);
        assert!(norm(sub(now.momentum, first.momentum)) <= 1e-12 * first.momenta.max(1.0));
        assert_eq!(system.bodies().len(), 3 - system.ledger.united as usize);
        (system.ledger.united == 1).then(|| system.bodies()[0])
    };
    assert!(merged(3.0, 5.0).is_none());
    assert!(merged(1.0, 11.0).is_none());
    let one = merged(1.0, 9.0).unwrap();
    // The heavier hole keeps its name. The pair lies on both sides of the box.
    assert_eq!((one.id, one.mass), (8, 4.0));
    assert!(norm(sub(one.position, [0.65, 4.0, 4.0])) < 1e-12);
    assert!(norm(sub(one.velocity, [0.0, 6.75, 0.0])) < 1e-12);
}

/// A busy system: two hungry holes in moving gas.
fn busy() -> System {
    let holes = vec![
        hole(0, 3e-3, [2.0, 4.0, 4.0], [0.0, 25.0, 0.0]),
        hole(1, 5e-3, [6.4, 4.0, 4.1], [-20.0, 0.0, 6.0]),
    ];
    let mut system = system(14, 8.0, gas(1.0, [30.0, 0.0, 0.0], 10.0), holes);
    system.settings.gravity = 1.0;
    system.settings.longest_step = 1e-3;
    system.holes.boost = 1e9;
    system
}

#[test]
fn restarts_and_threads_change_nothing() {
    let run = |threads: usize| {
        let pool = rayon::ThreadPoolBuilder::new().num_threads(threads);
        pool.build().unwrap().install(|| {
            let mut system = busy();
            for _ in 0..4 {
                system.step(1.0).unwrap();
            }
            let mut again = System::from_bytes(&system.to_bytes(), None).unwrap();
            for _ in 0..4 {
                system.step(1.0).unwrap();
                again.step(1.0).unwrap();
            }
            assert!(system.to_bytes() == again.to_bytes());
            assert!(system.ledger.accreted > 0.0);
            system.to_bytes()
        })
    };
    assert!(run(1) == run(4));
}

#[test]
fn processes_that_share_the_work_change_nothing() {
    let run = |_| {
        let mut system = busy();
        // Some cells split, some merge, and the cells are sorted at the third step.
        system.settings.cell_mass = 512.0 / 14_f64.powi(3);
        system.settings.largest_volume = 1.0;
        for (cell, part) in [(70, 2.5), (900, 0.4)] {
            let q = &mut system.gas.cells[cell];
            q.mass *= part;
            q.momentum = q.momentum.map(|p| part * p);
            q.energy *= part;
        }
        system.steps = 62;
        for _ in 0..4 {
            system.step(1.0).unwrap();
        }
        assert!(system.ledger.split > 0 && system.ledger.merged > 0);
        system.unite().unwrap();
        system.to_bytes()
    };
    let alone = run(0);
    for size in [2, 3, 7] {
        for bytes in mhd_parallel::peers::local::run(size, run) {
            assert!(bytes == alone, "{size} processes");
        }
    }
}

/// Heats cold uniform gas on `n³` cells at a constant rate of one.
///
/// Returns the exponent of the shock radius against time, and the largest distance
/// from the exact radius `0.88 t^(3/5)` of Weaver et al. (1977) in the fitted interval.
///
/// With the variable `BUBBLE_FOLDER` the run keeps its radii and its state there and
/// continues from them.
fn bubble(n: usize) -> (f64, f64) {
    // The Eddington rate is nearly constant while the hole hardly grows. The gas
    // is cold, so the shock is strong and its radius grows as t^(3/5).
    let state = gas(1.0, [0.0; 3], 1e-3);
    let mut system = system(n, 1.0, state, vec![hole(0, 1.0, [0.5; 3], [0.0; 3])]);
    // One unit of energy per unit of time, from very little mass: the gas that the
    // hole swallows must not carry a noticeable part of the heat away.
    system.holes.boost = 1e60;
    system.holes.efficiency = 1e9;
    system.holes.coupling = system.holes.eddington_time() / system.holes.yielded();
    // The first steps must be short, because cold gas allows long ones.
    system.settings.longest_step = 5e-4 * 32.0 / n as f64;
    // Gravity moves nothing here, but a wide softening makes it a direct sum.
    system.settings.softening = 1e-3;
    system.settings.lanes = 96;
    let folder = std::env::var_os("BUBBLE_FOLDER");
    let file = |name: &str| {
        let folder = folder.as_ref().map(Path::new);
        folder.map(|folder| folder.join(format!("{name}-{n}")))
    };
    let (state, radii) = (file("state"), file("radii"));
    if let Some(bytes) = state.as_ref().and_then(|path| fs::read(path).ok()) {
        system = System::from_bytes(&bytes, None).unwrap();
    }
    let mut known = radii
        .as_ref()
        .and_then(|path| fs::read_to_string(path).ok())
        .unwrap_or_default();
    let mut track = Vec::new();
    for k in 1..=14 {
        let end = 0.025 * f64::from(k);
        if let Some(line) = known.lines().nth(k as usize - 1) {
            let radius: f64 = line.parse().unwrap();
            track.push((end, radius));
            if radius > 0.45 {
                break;
            }
            continue;
        }
        while system.time < end {
            system.step(end).unwrap();
            if let Some(path) = state.as_ref().filter(|_| system.steps.is_multiple_of(200)) {
                system.save(path).unwrap();
            }
        }
        let radius = front(&system, 60 * n / 32);
        if let (Some(state), Some(radii)) = (&state, &radii) {
            known += &format!("{radius:?}\n");
            system.save(state).unwrap();
            fs::write(radii, &known).unwrap();
        }
        println!(
            "t {end:.3} radius {radius:.4} steps {} swallowed {:.1e}",
            system.steps, system.ledger.swallowed
        );
        track.push((end, radius));
        if radius > 0.45 {
            break;
        }
    }
    let (fed, swallowed) = (system.ledger.fed, system.ledger.swallowed);
    println!(
        "energy {fed:.4}, swallowed {swallowed:.1e}, mass {:.1e}",
        system.ledger.accreted
    );
    assert!(swallowed <= 0.01 * fed);
    assert!((fed / system.time - 1.0).abs() <= 1e-3);
    // Least squares in the logarithms, from where the front is well resolved.
    track.retain(|(_, radius)| (0.18..0.45).contains(radius));
    let count = track.len() as f64;
    let logs = track.iter().map(|(t, r)| (t.ln(), r.ln()));
    let (x, y) = logs.clone().fold((0.0, 0.0), |sum, p| {
        (sum.0 + p.0 / count, sum.1 + p.1 / count)
    });
    let (up, down) = logs.fold((0.0, 0.0), |sum, p| {
        (sum.0 + (p.0 - x) * (p.1 - y), sum.1 + (p.0 - x).powi(2))
    });
    let distance = |(t, r): &(f64, f64)| (r - 0.88 * t.powf(0.6)).abs();
    let error = track.iter().map(distance).fold(0.0, f64::max);
    println!(
        "{n}³: {} radii, exponent {:.3}, error {error:.4}",
        track.len(),
        up / down
    );
    assert!(track.len() >= 5);
    (up / down, error)
}

#[test]
#[ignore = "takes an hour: run with --release"]
fn steady_heating_drives_a_bubble() {
    let (power, _) = bubble(32);
    assert!((power - 0.6).abs() <= 0.03);
}

/// Amendment 1 of the protocol.
#[test]
#[ignore = "takes hours on a cluster node: run with --release"]
fn a_finer_mesh_brings_the_bubble_to_its_exact_radius() {
    let [(_, coarse), (power, fine)] = [32, 64].map(bubble);
    assert!((power - 0.6).abs() <= 0.03 && fine <= 0.6 * coarse);
}

/// Radius of the shock: where the mean density in shells falls through the middle
/// between its peak and the gas outside, between two shells.
fn front(system: &System, bins: usize) -> f64 {
    let gas = &system.gas;
    let (mut mass, mut space) = (vec![0.0; bins], vec![0.0; bins]);
    for cell in 0..gas.len() {
        let away = gas.domain.nearest_image(sub(gas.center(cell), [0.5; 3]));
        let bin = (norm(away) * bins as f64) as usize;
        if bin < bins {
            mass[bin] += gas.cells[cell].mass;
            space[bin] += gas.mesh.shapes[cell].volume;
        }
    }
    let density: Vec<f64> = mass.iter().zip(&space).map(|(m, v)| m / v).collect();
    let peak = density
        .iter()
        .copied()
        .filter(|d| d.is_finite())
        .fold(0.0, f64::max);
    let middle = 0.5 * (peak + 1.0);
    let last = density.iter().rposition(|d| *d > middle).unwrap();
    let next = density[last + 1];
    (last as f64 + 0.5 + (density[last] - middle) / (density[last] - next)) / bins as f64
}

#[test]
fn a_hole_far_from_the_gas_of_a_closed_box_is_harmless() {
    let state = gas(1.0, [0.0; 3], 10.0);
    let mut system = system(6, 6.0, state, vec![hole(0, 1.0, [3.0; 3], [0.0; 3])]);
    system.gas.domain.periodic = [false; 3];
    system.bodies_mut()[0].position = shift([3.0; 3], 100.0, scale(1.0, [1.0, 0.0, 0.0]));
    let first = system.totals();
    system.feed(1e-6);
    assert!(unexplained(&system, &first).0.abs() <= 1e-12 * first.thermal);
}
