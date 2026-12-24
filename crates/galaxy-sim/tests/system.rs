//! Gravity, restart and conservation: Stage 2 of
//! `benchmarks/galaxy/merger-3d/PROTOCOL.md`.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS},
    system::{Body, Kind, Settings, Stars, System},
    vector::{Vec3, norm, scale, shift, sub},
    voronoi::Domain,
};
use std::f64::consts::PI;

const GAMMA: f64 = 5.0 / 3.0;
const MIDDLE: Vec3 = [5.0; 3];

/// Cold gas sphere of unit mass and radius with density `1 / (2 pi r)`
/// (Evrard 1988), with about `inside` cells of equal mass.
fn evrard(inside: f64) -> System {
    // A lattice stretched so that its cells hold equal mass. It goes on a little
    // beyond the sphere, and coarse sites fill the rest of the box.
    let size = (4.0 * PI / (3.0 * inside)).cbrt();
    let reach = (1.5_f64.powf(2.0 / 3.0) / size).ceil() as i32;
    let mut sites = Vec::new();
    for i in -reach..=reach {
        for j in -reach..=reach {
            for k in -reach..=reach {
                let place = scale(size, [i, j, k].map(|n| f64::from(n) + 0.37));
                let radius = norm(place).powf(1.5);
                if radius < 1.5 {
                    sites.push(shift(MIDDLE, norm(place).sqrt(), place));
                }
            }
        }
    }
    for i in 0..4096 {
        let site = [i % 16, i / 16 % 16, i / 256].map(|n| (f64::from(n) + 0.5) * 10.0 / 16.0);
        if norm(sub(site, MIDDLE)) > 1.6 {
            sites.push(site);
        }
    }
    let state = |x: Vec3| {
        let radius = norm(sub(x, MIDDLE));
        let density = if radius < 1.0 {
            1.0 / (2.0 * PI * radius)
        } else {
            1e-6
        };
        Primitive {
            density,
            velocity: [0.0; 3],
            pressure: (GAMMA - 1.0) * density * 0.05,
            tracers: [0.0; TRACERS],
        }
    };
    let gas = Gas::new(Domain::cube(10.0, false), GAMMA, Motion::Flow, sites, state).unwrap();
    let settings = Settings {
        gravity: 1.0,
        softening: 0.5 * size,
        opening: 0.5,
        lanes: 16,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 0.01,
        cell_mass: 1.0 / inside,
        largest_volume: 0.3,
    };
    System::new(settings, None, gas, Vec::new()).unwrap()
}

/// Largest change of the total energy until `end`, relative to its first value.
fn energy_error(system: &mut System, end: f64) -> f64 {
    let first = system.totals();
    let (mut worst, mut deepest) = (0.0_f64, 0.0_f64);
    while system.time < end {
        let dt = system.step(end).unwrap();
        let now = system.totals();
        worst = worst.max((now.energy() / first.energy() - 1.0).abs());
        deepest = deepest.min(now.potential);
        if system.steps % 50 == 0 {
            println!(
                "t {:.3} steps {} cells {} kinetic {:.4} thermal {:.4} potential {:.4} error {worst:.2e} \
                 step {dt:.1e} repeated {}",
                system.time,
                system.steps,
                system.gas.len(),
                now.kinetic,
                now.thermal,
                now.potential,
                system.ledger.repeated,
            );
        }
    }
    println!(
        "evrard: {} cells, {} steps, deepest potential {deepest:.3}, energy error {worst:.2e}, {:?}",
        system.gas.len(),
        system.steps,
        system.ledger
    );
    worst
}

#[test]
#[ignore = "takes minutes: run with --release"]
fn a_collapsing_sphere_keeps_its_energy() {
    assert!(energy_error(&mut evrard(1e4), 3.0) <= 0.02);
}

#[test]
#[ignore = "takes an hour: run with --release"]
fn a_collapsing_sphere_keeps_its_energy_better_with_more_cells() {
    assert!(energy_error(&mut evrard(8e4), 3.0) <= 0.01);
}

#[test]
fn a_restarted_run_is_identical_and_conserves_mass_and_metals() {
    let mut system = evrard(400.0);
    // Dense gas with stars: a ball of 10^10 solar masses, 3 kpc across.
    let factor = 4.0 * 43_009.17 / 3.0;
    system.settings.gravity = 43_009.17;
    // Smaller cells than at the start, so that some split.
    system.settings.cell_mass = 1.0 / 1000.0;
    for q in &mut system.gas.cells {
        q.energy *= factor;
        q.tracers[0] = 0.001 * q.mass;
    }
    let bodies = (0..200_u32)
        .map(|i| {
            let angle = f64::from(i);
            let radius = 0.2 + 1.5 * f64::from(i) / 200.0;
            Body {
                id: u64::from(i),
                kind: Kind::Dark,
                mass: 0.01,
                position: shift(
                    MIDDLE,
                    radius,
                    [angle.cos(), angle.sin(), 0.3 * (3.0 * angle).sin()],
                ),
                velocity: scale(150.0, [-angle.sin(), angle.cos(), 0.0]),
                metals: 0.0,
                born: 0.0,
            }
        })
        .collect();
    let stars = || Some(Stars::new([7; 32], 1.0 / 400.0).unwrap());
    let mut system = System::new(system.settings, stars(), system.gas, bodies).unwrap();
    system.gas.floor = [1.0, 0.5];
    let first = system.totals();
    for _ in 0..12 {
        system.step(1.0).unwrap();
    }
    let bytes = system.to_bytes();
    let mut again = System::from_bytes(&bytes, stars()).unwrap();
    assert!(again.to_bytes() == bytes);
    for _ in 0..12 {
        system.step(1.0).unwrap();
        again.step(1.0).unwrap();
    }
    assert!(system.to_bytes() == again.to_bytes());
    assert!(System::from_bytes(&bytes[1..], None).is_err());

    let last = system.totals();
    println!("{:?}\n{:?}\n{:?}", first, last, system.ledger);
    let mass = first.gas + first.bodies;
    assert!((last.gas + last.bodies - mass).abs() <= 1e-10 * mass);
    let metals = first.metals + system.ledger.metals;
    assert!((last.metals - metals).abs() <= 1e-10 * metals);
    assert!(norm(sub(last.momentum, first.momentum)) <= 1e-3 * last.momenta);
    assert!(system.ledger.drawn > 0.0 && system.ledger.split > 0 && system.ledger.merged > 0);
}
