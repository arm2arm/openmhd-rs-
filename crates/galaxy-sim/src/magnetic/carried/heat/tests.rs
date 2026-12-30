//! The heat of the field against conservation and an exact shock.
use super::*;
use crate::{
    gas::TRACERS,
    magnetic::carried::{
        force::tests::{GAMMA, boxed, run, sheet, state, sum, system, turning},
        tests::lattice,
    },
    system::{Finest, System},
    voronoi::Domain,
};
use sha2::Digest;

pub(in crate::magnetic::carried) fn warmed(mut system: System) -> System {
    let field = system.carried.take().unwrap();
    system.carried = Some(field.warming(&system.gas).unwrap());
    system
}

fn field(system: &System) -> (&Carried, &Heat) {
    let field = system.carried.as_ref().unwrap();
    (field, field.heat.as_ref().unwrap())
}

/// Energy of the gas, with what it is owed, and of the field.
fn energy(system: &System) -> f64 {
    let gas = system.gas.total();
    gas.energy + gas.tracers[OWED] + field(system).1.energy.iter().sum::<f64>()
}

/// The sheet of the force tests: the heat over the work of the gas, the mean error of the
/// entropy, and the change of the total energy.
fn sheet_heat(n: usize, warm: bool) -> [f64; 3] {
    let mut system = system(n, true, true, |_| state(1.0, [0.0; 3], 1.0), sheet(0.8));
    if warm {
        system = warmed(system);
    }
    let before = warm.then(|| energy(&system));
    run(&mut system, 0.2);
    let entropy = sum(&system, |i| {
        let q = system.gas.primitive(i);
        q.pressure / q.density.powf(GAMMA) - 1.0
    });
    let Some(before) = before else {
        return [0.0, entropy, 0.0];
    };
    let (carried, heat) = field(&system);
    let part = (heat.given - heat.taken) / carried.work;
    [part, entropy, energy(&system) - before]
}

#[test]
fn the_energy_of_gas_and_field_is_conserved() {
    let [part, entropy, change] = sheet_heat(12, true);
    let without = sheet_heat(12, false)[1];
    println!("sheet heat {part:.4} entropy {entropy:.5} change {change:e} without {without:.5}");
    assert!(change.abs() < 1e-13 && part > 0.0 && part < 0.15);
    // The fits misplace energy between neighbours, which shows in the entropy.
    assert!(entropy < 0.01);
}

#[test]
fn heat_survives_splits_and_a_restart_to_the_last_bit() {
    survives(warmed(turning(16, true)));
}

/// Splits, mergers and a new order of the cells, and a run that goes on from its files.
pub(in crate::magnetic::carried) fn survives(mut system: System) {
    system.settings.cell_mass = 1.2 / 4096.0;
    system.finest = Some(Finest {
        radius: 0.25,
        height: 0.25,
        volume: 0.058_f64.powi(3),
        growth: 0.3,
    });
    let before = energy(&system);
    let (end, mut saved) = (0.3, None);
    while system.time < end {
        if saved.is_none() && system.time > 0.5 * end {
            let state = system.to_bytes();
            let field = system.carried.as_ref().unwrap().to_bytes(&state);
            saved = Some((state, field));
        }
        system.step(end).unwrap();
    }
    let change = energy(&system) - before;
    let split = system.ledger.split;
    println!(
        "split {split} change {change:e} heat {:e}",
        field(&system).1.given
    );
    assert!(split > 50 && change.abs() < 1e-12 && field(&system).1.given > 0.0);
    let (state, bytes) = saved.unwrap();
    assert_eq!(&bytes[..8], b"carryA05");
    let mut again = System::from_bytes(&state, None).unwrap();
    again.carried = Some(Carried::from_bytes(&bytes, &state).unwrap());
    run(&mut again, end);
    assert!(again.to_bytes() == system.to_bytes() && again.carried == system.carried);
    // Larger cells from here on.
    system.finest = None;
    system.settings.cell_mass = 2.5 / 4096.0;
    run(&mut system, 0.35);
    let (merged, change) = (system.ledger.merged, energy(&system) - before);
    println!("merged {merged} change {change:e}");
    assert!(merged > 50 && change.abs() < 1e-12);
    // A file of the older kind, without the last three numbers before the count.
    let mut old = bytes[..bytes.len() - 32].to_vec();
    old[7] = b'3';
    old.drain(72..96);
    old.extend(sha2::Sha256::digest(&old));
    let old = Carried::from_bytes(&old, &state).unwrap();
    let new = Carried::from_bytes(&bytes, &state).unwrap();
    assert!(old.potential == new.potential && old.heat == new.heat && old.work == new.work);
    assert!(!old.damped && old.careful && old.growth == 0.0);
    let mut damaged = bytes.clone();
    damaged[200] ^= 1;
    assert!(Carried::from_bytes(&damaged, &state).is_err());
}

/// Gas behind a shock that runs from a wall into gas of density 1, velocity `u`, pressure `p` and
/// a field `b` along the wall: compression, thermal pressure and speed of the shock.
fn behind(u: f64, p: f64, b: f64) -> [f64; 3] {
    let state = |r: f64| {
        let pressure = p + 0.5 * b * b * (1.0 - r * r) + u * u * r / (r - 1.0);
        let speed = u / (r - 1.0);
        let old = 0.5 * u * u + p / (GAMMA - 1.0) + 0.5 * b * b;
        let new = pressure / (GAMMA - 1.0) + 0.5 * b * b * r * r;
        let gain = speed * (new - old) - u * (old + p + 0.5 * b * b);
        (gain, [r, pressure, speed])
    };
    let (mut low, mut high) = (1.0 + 1e-6, 4.0);
    for _ in 0..100 {
        let r = 0.5 * (low + high);
        if state(r).0 > 0.0 {
            low = r;
        } else {
            high = r;
        }
    }
    state(low).1
}

#[test]
fn the_exact_shock_keeps_mass_and_becomes_that_of_a_gas() {
    // Without a field a strong shock compresses four times, and u = 3 (r − 1) s / 3.
    let [r, pressure, speed] = behind(1.0, 1e-9, 0.0);
    assert!((r - 4.0).abs() < 1e-6 && (pressure - 4.0 / 3.0).abs() < 1e-6);
    assert!((speed - 1.0 / 3.0).abs() < 1e-6);
}

fn collision(n: usize, wide: f64, warm: bool) -> System {
    let (u, p, b) = (1.0, 0.6, 0.8);
    let middle = wide / 2.0;
    let side = 8.0 * wide / n as f64;
    let block = lattice(8);
    let sites = (0..n / 8).flat_map(|k| {
        let place = move |x: &Vec3| [x[0] + k as f64, x[1], x[2]].map(|x| x * side);
        block.iter().map(place)
    });
    let start = |x: Vec3| state(1.0, [if x[0] < middle { u } else { -u }, 0.0, 0.0], p);
    // Reverse the field at a quarter and three quarters of the box.
    let potential = |x: Vec3| {
        let far = (x[0] - middle).abs();
        let size = if far < middle / 2.0 {
            far
        } else {
            middle - far
        };
        [0.0, b * size.copysign(x[0] - middle), 0.0]
    };
    let domain = Domain::cube(1.0, true).with_width([wide, side, side]);
    let mut system = boxed(domain, sites.collect(), true, start, potential);
    if warm {
        system = warmed(system);
    }
    system
}

/// Two streams meet at x = 3, with the field b = 0.8 along z. Relative errors of density, thermal
/// pressure and field in the inner 60% of the gas behind the shocks. `n` is the number of cells along x.
pub(in crate::magnetic::carried) fn shock(n: usize, mode: fn(System) -> System) -> [f64; 3] {
    let (u, p, b, time) = (1.0, 0.6, 0.8, 0.6);
    let mut system = mode(collision(n, 6.0, false));
    run(&mut system, time);
    let [r, pressure, speed] = behind(u, p, b);
    let (field, _) = system.carried.as_ref().unwrap().field(&system.gas);
    let mut sums = [0.0; 4];
    for (i, b) in field.iter().enumerate() {
        if (system.gas.center(i)[0] - 3.0).abs() < 0.6 * speed * time {
            let q = system.gas.primitive(i);
            let volume = system.gas.mesh.shapes[i].volume;
            for (sum, x) in sums.iter_mut().zip([q.density, q.pressure, b[2], 1.0]) {
                *sum += volume * x;
            }
        }
    }
    let exact = [r, pressure, b * r];
    std::array::from_fn(|k| sums[k] / sums[3] / exact[k] - 1.0)
}

#[test]
fn a_magnetic_shock_heats_the_gas_as_the_exact_one() {
    let [with, without] =
        [warmed as fn(System) -> System, |system| system].map(|mode| shock(96, mode));
    println!("shock {with:.4?} without heat {without:.4?}");
    assert!(with.iter().all(|x| x.abs() < 0.05));
    assert!(with[1].abs() < without[1].abs());
}

#[test]
fn a_cell_loses_at_most_half_of_its_heat_at_once() {
    let cell = Conserved {
        mass: 2.0,
        momentum: [2.0, 0.0, 0.0],
        energy: 5.0,
        tracers: [0.0; TRACERS],
    };
    let after = |heat: f64| {
        let mut cell = cell;
        cell.tracers[ENTROPY] = 1.0;
        warm(&mut cell, heat, [0.5, 0.5]);
        (cell.thermal(), cell.tracers[OWED], cell.tracers[ENTROPY])
    };
    // 4 of heat, 1 of it below the floor.
    assert_eq!(after(4.0), (8.0, 0.0, 2.0));
    assert_eq!(after(-1.0), (3.0, 0.0, 0.75));
    assert_eq!(after(-6.0), (2.5, -4.5, 0.625));
}

/// For the tables in `benchmarks/galaxy/stellar-winds/magnetic/HEAT.md`.
#[test]
#[ignore = "takes minutes: finer meshes, CASE=shock CELLS=192"]
fn finer_heat() {
    let n: usize = std::env::var("CELLS").unwrap().parse().unwrap();
    for warm in [false, true] {
        match std::env::var("CASE").unwrap().as_str() {
            "shock" => println!(
                "shock {n} heat {warm} {:.4?}",
                shock(n, if warm { warmed } else { |system| system })
            ),
            _ => println!("sheet {n} heat {warm} {:.6?}", sheet_heat(n, warm)),
        }
    }
}

/// A variable of the environment, or its usual value.
pub(in crate::magnetic::carried) fn chosen(name: &str, usual: f64) -> f64 {
    std::env::var(name).map_or(usual, |x| x.parse().unwrap())
}

/// The shock of [`shock`] with one thing changed at a time, for
/// `benchmarks/galaxy/stellar-winds/magnetic/SHOCK.md`. CELLS along x, FIELD, COURANT, SIDE cells
/// across, JITTER of the first mesh, WIDE box, and HEAT or DAMPED.
#[test]
#[ignore = "takes minutes: a study of one shock"]
fn shock_study() {
    let (u, p) = (1.0, 0.6);
    let (n, b) = (chosen("CELLS", 192.0) as usize, chosen("FIELD", 0.8));
    let (wide, side) = (chosen("WIDE", 6.0), chosen("SIDE", 8.0) as usize);
    let jitter = chosen("JITTER", 0.4) / 0.4;
    let (h, middle) = (wide / n as f64, 0.5 * wide);
    let block = lattice(8);
    let mut sites = Vec::new();
    for i in 0..n * side * side / 512 {
        let (blocks, across) = (n / 8, side / 8);
        let corner = [i % blocks, i / blocks % across, i / blocks / across];
        sites.extend(block.iter().map(|x| -> Vec3 {
            std::array::from_fn(|k| {
                let cell = (8.0 * x[k]).floor() + 0.5;
                (8.0 * corner[k] as f64 + cell + jitter * (8.0 * x[k] - cell)) * h
            })
        }));
    }
    let start = |x: Vec3| state(1.0, [if x[0] < middle { u } else { -u }, 0.0, 0.0], p);
    let quarter = 0.25 * wide;
    let potential = |x: Vec3| {
        let far = (x[0] - middle).abs();
        let size = if far < quarter { far } else { middle - far };
        [0.0, b * size.copysign(x[0] - middle), 0.0]
    };
    let across = side as f64 * h;
    let domain = Domain::cube(1.0, true).with_width([wide, across, across]);
    let mut system = boxed(domain, sites, true, start, potential);
    system.settings.courant = chosen("COURANT", 0.3);
    system = choice(system);
    let [r, pressure, speed] = behind(u, p, b);
    println!(
        "EXACT density {r:.5} pressure {pressure:.5} field {:.5} speed {speed:.5}",
        b * r
    );
    for time in [0.2, 0.4, 0.6] {
        run(&mut system, time);
        let (field, _) = system.carried.as_ref().unwrap().field(&system.gas);
        // By distance from the middle over that of the shock: volume, density, velocity along x,
        // square of the velocity across, gas pressure, |Bz|, square of the field in the plane.
        const BINS: usize = 40;
        let mut rows = [[0.0; 7]; BINS];
        let mut whole = [0.0; 7];
        for (i, b) in field.iter().enumerate() {
            let x = system.gas.center(i)[0] - middle;
            let place = x.abs() / (speed * time);
            let q = system.gas.primitive(i);
            let volume = system.gas.mesh.shapes[i].volume;
            let v = q.velocity;
            let parts = [
                1.0,
                q.density,
                -v[0] * x.signum(),
                v[1] * v[1] + v[2] * v[2],
                q.pressure,
                b[2].abs(),
                b[0] * b[0] + b[1] * b[1],
            ];
            let add = |sums: &mut [f64; 7]| {
                for (sum, part) in sums.iter_mut().zip(parts) {
                    *sum += volume * part;
                }
            };
            if place < 0.6 {
                add(&mut whole);
            }
            if let Some(row) = rows.get_mut((place * 10.0) as usize) {
                add(row);
            }
        }
        let mean = |sums: [f64; 7]| sums.map(|x| x / sums[0]);
        let m = mean(whole);
        println!(
            "PLATEAU time {time} steps {} density {:+.4} pressure {:+.4} field {:+.4} across_v {:.5} plane_b {:.5}",
            system.steps,
            m[1] / r - 1.0,
            m[4] / pressure - 1.0,
            if b > 0.0 { m[5] / (b * r) - 1.0 } else { 0.0 },
            m[3].sqrt(),
            m[6].sqrt()
        );
        for (k, row) in rows.iter().enumerate().filter(|(_, row)| row[0] > 0.0) {
            println!(
                "PROFILE {time} {:.2} {:.4?}",
                (k as f64 + 0.5) / 10.0,
                &mean(*row)[1..]
            );
        }
    }
    let carried = system.carried.as_ref().unwrap();
    println!(
        "WORK {:.6e} HEAT {:?}",
        carried.work,
        carried.heat.as_ref().map(|x| (x.given, x.taken))
    );
}

/// With HEAT or DAMPED.
fn choice(system: System) -> System {
    if chosen("DAMPED", 0.0) > 0.0 {
        damped(system)
    } else if chosen("HEAT", 0.0) > 0.0 {
        warmed(system)
    } else {
        system
    }
}

pub(in crate::magnetic::carried) fn damped(mut system: System) -> System {
    let field = system.carried.take().unwrap();
    system.carried = Some(field.damped(&system.gas).unwrap());
    system
}

/// Gas at rest in a field of constant strength that turns with x, B = b (0, sin kx, cos kx). It has
/// no force, so nothing should happen. `ratio` is that of magnetic to gas pressure, and `jitter`
/// that of the first mesh.
pub(in crate::magnetic::carried) fn resting(n: usize, ratio: f64, jitter: f64) -> System {
    let (k, b) = (std::f64::consts::TAU, (2.0 * ratio).sqrt());
    let sites = lattice(n).into_iter().map(|x| {
        x.map(|x| {
            let cell = (n as f64 * x).floor() + 0.5;
            (cell + jitter / 0.4 * (n as f64 * x - cell)) / n as f64
        })
    });
    boxed(
        Domain::cube(1.0, true),
        sites.collect(),
        true,
        |_| state(1.0, [0.0; 3], 1.0),
        |x: Vec3| [0.0, b / k * (k * x[0]).sin(), b / k * (k * x[0]).cos()],
    )
}

/// Mean speed of gas at rest over that of sound, and error of the field of [`resting`].
pub(in crate::magnetic::carried) fn unrest(system: &System, ratio: f64) -> [f64; 2] {
    let (k, b) = (std::f64::consts::TAU, (2.0 * ratio).sqrt());
    let (field, _) = system.carried.as_ref().unwrap().field(&system.gas);
    let speed = sum(system, |i| {
        let v = system.gas.primitive(i).velocity;
        dot(v, v)
    });
    let wrong = sum(system, |i| {
        let x = k * system.gas.center(i)[0];
        let off = sub(field[i], [0.0, b * x.sin(), b * x.cos()]);
        dot(off, off)
    });
    [(speed / GAMMA).sqrt(), wrong.sqrt() / b]
}

/// [`resting`] with the RATIO, CELLS, COURANT, JITTER, HEAT or DAMPED, FORCE = 0 for none, and FOLLOW = 0
/// for a mesh that stays, over 20 times SPAN crossings of a cell.
#[test]
#[ignore = "takes minutes: a study of gas at rest"]
fn rest_study() {
    let (n, ratio) = (chosen("CELLS", 16.0) as usize, chosen("RATIO", 0.5));
    let mut system = resting(n, ratio, chosen("JITTER", 0.4));
    system.carried.as_mut().unwrap().force = chosen("FORCE", 1.0) > 0.0;
    if chosen("FOLLOW", 1.0) == 0.0 {
        system.gas.motion = crate::gas::Motion::Fixed;
    }
    system.settings.courant = chosen("COURANT", 0.3);
    system = choice(system);
    let before = system.gas.total().energy;
    // Time in units of the cell size over the speed of sound.
    let unit = 1.0 / n as f64 / GAMMA.sqrt();
    for part in 0..=20 {
        run(&mut system, part as f64 * chosen("SPAN", 5.0) * unit);
        let [speed, wrong] = unrest(&system, ratio);
        println!(
            "REST crossings {:.0} steps {} speed {speed:.4e} field {wrong:.4e} energy {:+.4e}",
            system.time / unit,
            system.steps,
            (system.gas.total().energy - before) * (GAMMA - 1.0)
        );
        if speed > 0.5 {
            break;
        }
    }
}

mod convergence;

mod stages;

mod frozen;

mod split;

mod precision;

mod core;

mod crossing;

mod entropy;

mod planar;
