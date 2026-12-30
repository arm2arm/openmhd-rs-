//! The force of the field against exact and one-dimensional solutions.
use super::*;
use crate::{
    gas::{Motion, Primitive, TRACERS},
    magnetic::carried::tests::lattice,
    system::{Finest, Settings, System},
    vector::norm,
    voronoi::Domain,
};
use std::f64::consts::TAU;

pub(in crate::magnetic::carried) const GAMMA: f64 = 5.0 / 3.0;

pub(in crate::magnetic::carried) fn state(
    density: f64,
    velocity: Vec3,
    pressure: f64,
) -> Primitive {
    Primitive {
        density,
        velocity,
        pressure,
        tracers: [0.0; TRACERS],
    }
}

/// A unit box with a field and next to no gravity. The mesh follows the gas.
pub(in crate::magnetic::carried) fn system(
    n: usize,
    periodic: bool,
    force: bool,
    start: impl Fn(Vec3) -> Primitive + Sync,
    potential: impl Fn(Vec3) -> Vec3 + Sync,
) -> System {
    boxed(
        Domain::cube(1.0, periodic),
        lattice(n),
        force,
        start,
        potential,
    )
}

pub(in crate::magnetic::carried) fn boxed(
    domain: Domain,
    sites: Vec<Vec3>,
    force: bool,
    start: impl Fn(Vec3) -> Primitive + Sync,
    potential: impl Fn(Vec3) -> Vec3 + Sync,
) -> System {
    let gas = Gas::new(domain, GAMMA, Motion::Flow, sites, start).unwrap();
    let settings = Settings {
        gravity: 1e-12,
        softening: 0.1,
        opening: 0.5,
        lanes: 16,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 0.05,
        cell_mass: 0.0,
        largest_volume: 1.0,
    };
    let mut system = System::new(settings, None, gas, Vec::new()).unwrap();
    let mut field = Carried::new(&system.gas, potential);
    field.force = force;
    // These tests are about the force as it is.
    field.careful = false;
    system.carried = Some(field);
    system
}

pub(in crate::magnetic::carried) fn run(system: &mut System, end: f64) {
    while system.time < end {
        system.step(end).unwrap();
    }
}

/// Σ V |f| over all cells.
pub(in crate::magnetic::carried) fn sum(system: &System, f: impl Fn(usize) -> f64) -> f64 {
    let shapes = system.gas.mesh.shapes.iter().enumerate();
    shapes.map(|(i, shape)| shape.volume * f(i).abs()).sum()
}

/// Energy of the gas and of the field.
pub(in crate::magnetic::carried) fn energies(system: &System) -> [f64; 2] {
    let field = system.carried.as_ref().unwrap();
    [
        system.gas.total().energy,
        field.summary(&system.gas, [0.5; 3]).energy,
    ]
}

/// A = (0, B sin(kx) / k, 0), so that B points along z with the size B cos(kx).
pub(in crate::magnetic::carried) fn sheet(size: f64) -> impl Fn(Vec3) -> Vec3 + Sync {
    move |x| [0.0, size / TAU * (TAU * x[0]).sin(), 0.0]
}

#[test]
fn a_uniform_field_has_no_force_and_no_field_moves_the_whole() {
    let gas = system(8, true, true, |_| state(1.0, [0.0; 3], 1.0), sheet(1.0));
    let (gas, field) = (&gas.gas, gas.carried.as_ref().unwrap());
    let b = [0.3, -0.7, 1.1];
    let size = dot(b, b) / 64.0;
    let most = |forces: &[Vec3]| forces.iter().map(|f| norm(*f)).fold(0.0, f64::max);
    let faces = gas.mesh.faces.iter();
    let uniform: Vec<_> = faces.map(|face| stress(b, face.normal)).collect();
    let uniform = forces(gas, &uniform);
    assert!(most(&uniform) < 1e-13 * size, "{:e}", most(&uniform));
    let own = field.pushes(gas, &field.fits(gas).unwrap()).forces;
    let all = own.iter().fold([0.0; 3], |sum, f| add(sum, *f));
    assert!(most(&own) > 1e-3 && norm(all) < 1e-14, "{all:?}");
}

/// The gas shakes along y in a field along z that changes with x. Each field line is a string of
/// its own with the wave speed |B| cos(kx). Exact while the pressure of the wave is small.
/// Errors of the velocity and the field along y, relative to the amplitude, and the change of the
/// total energy over the magnetic energy.
fn strings(n: usize, force: bool) -> [f64; 3] {
    let (small, time, k) = (0.05, 0.5, TAU);
    let field = |x: Vec3| (k * x[0]).cos();
    let mut system = system(
        n,
        true,
        force,
        |x| {
            let velocity = [0.0, small * (k * x[2]).cos(), 0.0];
            state(1.0, velocity, 5.0 - 0.5 * field(x).powi(2))
        },
        sheet(1.0),
    );
    let momentum = system.gas.total().momentum;
    let before: f64 = energies(&system).iter().sum();
    run(&mut system, time);
    let after: f64 = energies(&system).iter().sum();
    let (b, _) = system.carried.as_ref().unwrap().field(&system.gas);
    let velocity = sum(&system, |i| {
        let x = system.gas.center(i);
        let exact = small * (k * x[2]).cos() * (k * field(x) * time).cos();
        system.gas.primitive(i).velocity[1] - exact
    });
    let bent = sum(&system, |i| {
        let x = system.gas.center(i);
        b[i][1] + small * (k * x[2]).sin() * (k * field(x) * time).sin()
    });
    let momentum = norm(sub(system.gas.total().momentum, momentum));
    assert!(momentum < 1e-10, "{momentum:e}");
    [velocity / small, bent / small, (after - before) / 0.25]
}

#[test]
fn field_lines_swing_as_strings() {
    let [coarse, fine] = [12, 16].map(|n| strings(n, true));
    let without = strings(12, false);
    println!("strings {coarse:.4?} {fine:.4?} without force {without:.4?}");
    assert!(fine[0] < 0.15 && fine[1] < 0.25 && fine[2].abs() < 0.01);
    assert!(fine[0] < 0.7 * coarse[0] && without[0] > 0.7);
}

/// The one-dimensional solution for gas that the pressure of the sheet pushes, with zones
/// that keep their mass and flux: x, velocity, density and field.
fn sheet_solution(size: f64, end: f64) -> Vec<[f64; 4]> {
    let n = 2000;
    let dm = 1.0 / n as f64;
    let mut edge: Vec<f64> = (0..=n).map(|i| i as f64 * dm).collect();
    let mut velocity = vec![0.0; n];
    let flux: Vec<f64> = (0..n)
        .map(|i| size / TAU * ((TAU * edge[i + 1]).sin() - (TAU * edge[i]).sin()))
        .collect();
    let zones = |edge: &[f64]| -> Vec<[f64; 2]> {
        (0..n)
            .map(|i| {
                let width = edge[i + 1] - edge[i];
                [dm / width, flux[i] / width]
            })
            .collect()
    };
    let steps = 2000;
    let dt = end / steps as f64;
    let push = |edge: &[f64], velocity: &mut [f64], dt: f64| {
        let total: Vec<f64> = zones(edge)
            .iter()
            .map(|[density, b]| density.powf(GAMMA) + 0.5 * b * b)
            .collect();
        for i in 0..n {
            velocity[i] += dt * (total[(i + n - 1) % n] - total[i]) / dm;
        }
    };
    for _ in 0..steps {
        push(&edge, &mut velocity, 0.5 * dt);
        for i in 0..n {
            edge[i] += dt * velocity[i];
        }
        edge[n] = edge[0] + 1.0;
        push(&edge, &mut velocity, 0.5 * dt);
    }
    let zones = zones(&edge);
    (0..n)
        .map(|i| {
            let x = 0.5 * (edge[i] + edge[i + 1]);
            let speed = 0.5 * (velocity[i] + velocity[(i + 1) % n]);
            [x, speed, zones[i][0], zones[i][1]]
        })
        .collect()
}

/// Errors of velocity, density and field relative to their mean sizes or changes, and the
/// change of the total energy over the work of the field.
fn pressed_sheet(n: usize, force: bool) -> [f64; 4] {
    let (size, time) = (0.8, 0.2);
    let mut system = system(n, true, force, |_| state(1.0, [0.0; 3], 1.0), sheet(size));
    let before: f64 = energies(&system).iter().sum();
    run(&mut system, time);
    let after: f64 = energies(&system).iter().sum();
    let table = sheet_solution(size, time);
    let exact = |x: f64| {
        let next = table.partition_point(|row| row[0] < x);
        let (a, b) = match next {
            0 => (table[0], table[0]),
            _ if next == table.len() => (table[next - 1], table[next - 1]),
            _ => (table[next - 1], table[next]),
        };
        let part = if b[0] > a[0] {
            (x - a[0]) / (b[0] - a[0])
        } else {
            0.0
        };
        [1, 2, 3].map(|k| a[k] + part * (b[k] - a[k]))
    };
    let field = system.carried.as_ref().unwrap();
    let (b, _) = field.field(&system.gas);
    let at = |i: usize| exact(system.gas.center(i)[0].rem_euclid(1.0));
    let state = |i: usize| system.gas.primitive(i);
    [
        sum(&system, |i| state(i).velocity[0] - at(i)[0]) / sum(&system, |i| at(i)[0]),
        sum(&system, |i| state(i).density - at(i)[1]) / sum(&system, |i| at(i)[1] - 1.0),
        sum(&system, |i| b[i][2] - at(i)[2]) / sum(&system, |i| at(i)[2]),
        if force {
            (after - before) / field.work
        } else {
            0.0
        },
    ]
}

#[test]
fn magnetic_pressure_drives_the_gas_as_in_one_dimension() {
    let [coarse, fine] = [12, 16].map(|n| pressed_sheet(n, true));
    let without = pressed_sheet(12, false);
    println!("sheet {coarse:.4?} {fine:.4?} without force {without:.4?}");
    assert!(fine[0] < 0.6 && fine[1] < 0.2 && fine[2] < 0.12 && fine[3].abs() < 0.1);
    assert!(fine[0] < 0.65 * coarse[0] && without[0] > 0.9);
}

/// A ring of field around the z axis in a ball. The gas turns with the Alfvén speed, so that
/// the tension holds it on its way and nothing changes. (Chandrasekhar 1956.)
fn ring(x: Vec3) -> (Vec3, Vec3) {
    const RADIUS: f64 = 0.33;
    let x = sub(x, [0.5; 3]);
    let s = (1.0 - dot(x, x) / (RADIUS * RADIUS)).max(0.0);
    let slope = -8.0 * s.powi(3) / (RADIUS * RADIUS) * SIZE;
    // A along z and its curl.
    (
        [0.0, 0.0, SIZE * s.powi(4)],
        [slope * x[1], -slope * x[0], 0.0],
    )
}

const SIZE: f64 = 0.12;

pub(in crate::magnetic::carried) fn turning(n: usize, force: bool) -> System {
    let start = |x: Vec3| {
        let b = ring(x).1;
        state(1.0, b, 2.0 - 0.5 * dot(b, b))
    };
    system(n, true, force, start, |x| ring(x).0)
}

/// The error of the velocity after a time of 0.5, relative to its mean size.
fn ring_error(n: usize, force: bool) -> f64 {
    let mut system = turning(n, force);
    run(&mut system, 0.5);
    let exact = |i: usize| ring(system.gas.center(i)).1;
    let speed = |i: usize| system.gas.primitive(i).velocity;
    sum(&system, |i| norm(sub(speed(i), exact(i)))) / sum(&system, |i| norm(exact(i)))
}

#[test]
fn tension_holds_a_turning_ring() {
    let [coarse, fine] = [16, 24].map(|n| ring_error(n, true));
    let without = ring_error(16, false);
    println!("ring {coarse:.4} {fine:.4} without force {without:.4}");
    assert!(fine < 0.45 && fine < 0.65 * coarse && without > 1.0);
}

/// For the table in `benchmarks/galaxy/stellar-winds/magnetic/FORCE.md`.
#[test]
#[ignore = "takes minutes: finer meshes, CELLS=36"]
fn finer_meshes() {
    let n: usize = std::env::var("CELLS").unwrap().parse().unwrap();
    match std::env::var("CASE").unwrap().as_str() {
        "strings" => println!("strings {n} {:.4?}", strings(n, true)),
        "sheet" => println!("sheet {n} {:.4?}", pressed_sheet(n, true)),
        _ => println!("ring {n} {:.4}", ring_error(n, true)),
    }
}

/// Splits, mergers and a new order of the cells, and a run that goes on from its files.
#[test]
fn a_pushed_gas_goes_on_from_its_files_to_the_last_bit() {
    let mut system = turning(16, true);
    system.settings.cell_mass = 1.2 / 4096.0;
    system.finest = Some(Finest {
        radius: 0.25,
        height: 0.25,
        volume: 0.058_f64.powi(3),
        growth: 0.3,
    });
    let end = 0.3;
    let mut saved = None;
    while system.time < end {
        if saved.is_none() && system.time > 0.5 * end {
            let state = system.to_bytes();
            let field = system.carried.as_ref().unwrap().to_bytes(&state);
            saved = Some((state, field));
        }
        system.step(end).unwrap();
    }
    let field = system.carried.as_ref().unwrap();
    println!(
        "split {} merged {} work {:e} steps {}",
        system.ledger.split, system.ledger.merged, field.work, system.steps
    );
    assert!(system.ledger.split > 50 && field.work != 0.0);
    let (state, bytes) = saved.unwrap();
    let mut again = System::from_bytes(&state, None).unwrap();
    again.carried = Some(Carried::from_bytes(&bytes, &state).unwrap());
    run(&mut again, end);
    assert!(again.to_bytes() == system.to_bytes() && again.carried == system.carried);
    // The file without a force keeps its kind.
    let mut quiet = field.clone();
    quiet.force = false;
    assert_eq!(&quiet.to_bytes(&state)[..8], b"carryA01");
    assert_eq!(&field.to_bytes(&state)[..8], b"carryA04");
}
