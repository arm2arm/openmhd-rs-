//! Gravity, restart and conservation: Stage 2 of
//! `benchmarks/galaxy/merger-3d/PROTOCOL.md`.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS},
    system::{Body, Finest, Kind, Settings, Stars, System},
    vector::{Vec3, norm, scale, shift, sub},
    voronoi::Domain,
};
use sha2::{Digest, Sha256};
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

fn stars() -> Option<Stars> {
    Some(Stars::new([7; 32], 1.0 / 400.0).unwrap())
}

/// Dense gas that forms stars: a ball of 10^10 solar masses, 3 kpc across, in as much
/// dark matter.
fn starry(dark: u32) -> System {
    let mut system = evrard(400.0);
    let factor = 4.0 * 43_009.17 / 3.0;
    system.settings.gravity = 43_009.17;
    // Smaller cells than at the start, so that some split.
    system.settings.cell_mass = 1.0 / 1000.0;
    for q in &mut system.gas.cells {
        q.energy *= factor;
        q.tracers[0] = 0.001 * q.mass;
    }
    let bodies = (0..dark)
        .map(|i| {
            let angle = f64::from(i);
            let radius = 0.2 + 1.5 * f64::from(i) / f64::from(dark);
            Body {
                id: u64::from(i),
                kind: Kind::Dark,
                mass: 2.0 / f64::from(dark),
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
    let mut system = System::new(system.settings, stars(), system.gas, bodies).unwrap();
    system.gas.floor = [1.0, 0.5];
    system
}

#[test]
fn a_restarted_run_is_identical_and_conserves_mass_and_metals() {
    let mut system = starry(200);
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

/// A run with a region of small cells goes on from its file to the last bit, on one
/// process and on several, and also from a mesh that is still being refined.
#[test]
fn a_restart_keeps_the_region_of_small_cells() {
    let finest = Finest {
        radius: 0.8,
        height: 0.4,
        volume: 0.07_f64.powi(3),
        growth: 0.25,
    };
    let mut system = starry(200);
    system.step(1.0).unwrap();
    let plain = system.to_bytes();
    system.finest = Some(finest);
    let bytes = system.to_bytes();
    // The older format, and the region behind it.
    assert_eq!(
        (&plain[..8], &bytes[..8]),
        (&b"galaxy06"[..], &b"galaxy08"[..])
    );
    let end = plain.len() - 32;
    assert!(plain[8..end] == bytes[8..end]);
    let region = [finest.radius, finest.height, finest.volume, finest.growth];
    let region: Vec<u8> = region.iter().flat_map(|x| x.to_le_bytes()).collect();
    assert_eq!(bytes[end..end + 32], region);
    assert_eq!(bytes.len(), end + 64);

    let steps = |bytes: &[u8]| {
        let mut system = System::from_bytes(bytes, stars()).unwrap();
        let split = system.ledger.split;
        for _ in 0..8 {
            system.step(1.0).unwrap();
        }
        system.unite().unwrap();
        (system.to_bytes(), system.ledger.split - split)
    };
    let again = System::from_bytes(&bytes, stars()).unwrap();
    assert_eq!(again.finest, Some(finest));
    assert!(again.to_bytes() == bytes);
    for _ in 0..8 {
        system.step(1.0).unwrap();
    }
    let expected = system.to_bytes();
    let (alone, split) = steps(&bytes);
    assert!(alone == expected);
    // Without the region the run would be another one.
    let (_, fewer) = steps(&plain);
    println!("{split} cells split, {fewer} without the region");
    assert!(split > 2 * fewer + 100);
    for size in [2, 3] {
        for (divided, _) in mhd_parallel::peers::local::run(size, |_| steps(&bytes)) {
            assert!(divided == expected, "{size} processes");
        }
    }

    // A region that makes no sense, in a file that is not damaged.
    for (place, value) in [(0, -1.0), (1, f64::NAN), (2, 0.0), (3, -0.1)] {
        let mut wrong = bytes[..end + 32].to_vec();
        wrong[end + 8 * place..][..8].copy_from_slice(&f64::to_le_bytes(value));
        let digest = Sha256::digest(&wrong);
        wrong.extend(digest);
        assert!(System::from_bytes(&wrong, stars()).is_err(), "{place}");
    }
}

/// Processes divide the particles. New stars belong to all of them until the next sort.
#[test]
fn processes_that_share_the_particles_change_nothing() {
    let run = |_| {
        let start = starry(6000);
        let mut bodies = start.bodies().to_vec();
        // Two of the holes merge.
        for (i, place) in [(700, 0.0), (2500, 0.02), (5999, 1.0)] {
            bodies[i].kind = Kind::Hole;
            bodies[i].position = shift(MIDDLE, 1.0, [place, 0.01, 0.0]);
            bodies[i].velocity = [0.0; 3];
        }
        let mut system = System::new(start.settings, stars(), start.gas, bodies).unwrap();
        system.steps = 54;
        for _ in 0..16 {
            system.step(1.0).unwrap();
        }
        system.unite().unwrap();
        assert_eq!(system.ledger.united, 1);
        let young = system
            .bodies()
            .iter()
            .filter(|b| b.kind == Kind::Young)
            .count();
        println!("{young} new stars");
        assert!(young > 10);
        system.to_bytes()
    };
    let alone = run(0);
    for size in [2, 3, 6] {
        for bytes in mhd_parallel::peers::local::run(size, run) {
            assert!(bytes == alone, "{size} processes");
        }
    }
}
