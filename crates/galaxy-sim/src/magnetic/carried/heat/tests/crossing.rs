//! Labelled shock startup on multiple tiles with one temporary heat control.
use super::{Domain, OWED, System, Vec3, behind, boxed, core, frozen, precision, resting, state};
use crate::{
    magnetic::carried::{stages::crossing::Tracking, tests::seeded_lattice},
    system::SystemError,
};
use sha2::{Digest, Sha256};
const FIELD: f64 = 0.8;
const END: f64 = 0.6;
const SEEDS: [u64; 4] = [11, 104729, 130363, 155921];

pub(super) fn start(n: usize, seed: u64, quiet: bool) -> System {
    let side = 48. / n as f64;
    let block = seeded_lattice(8, seed);
    let sites = (0..n / 8).flat_map(|k| {
        block.iter().map(move |x| {
            let mut point = if quiet {
                x.map(|v| {
                    let cell = (8. * v).floor() + 0.5;
                    (cell + 0.1 * (8. * v - cell)) / 8.
                })
            } else {
                *x
            };
            point[0] += k as f64;
            point.map(|v| v * side)
        })
    });
    let domain = Domain::cube(1., true).with_width([6., side, side]);
    let init = |x: Vec3| state(1., [if x[0] < 3. { 1. } else { -1. }, 0., 0.], 0.6);
    let rotate = |x: Vec3| precision::rotation(x[0] - 3., FIELD);
    core::guard(boxed(domain, sites.collect(), true, init, rotate))
}

fn digest(points: &[Vec3]) -> String {
    let mut sha = Sha256::new();
    for x in points.iter().flatten() {
        sha.update(x.to_le_bytes());
    }
    format!("{:x}", sha.finalize())
}

#[test]
fn paired_seeds_keep_the_labels_and_the_observer_is_read_only() {
    let mut hashes = std::collections::BTreeSet::new();
    for seed in SEEDS {
        let block = seeded_lattice(8, seed);
        let tag = digest(&block);
        assert!(hashes.insert(tag.clone()));
        let mut a = start(96, seed, false);
        let b = start(96, seed, true);
        assert_eq!(a.names, b.names);
        for (i, (x, y)) in a.gas.sites.iter().zip(&b.gas.sites).enumerate() {
            assert_eq!(a.names[i], i as u64);
            for (p, q) in x.iter().zip(y) {
                let center = (p * 16.).floor() + 0.5;
                assert!(((p * 16. - center) * 0.1 - (q * 16. - center)).abs() < 1e-13);
            }
        }
        println!("TILE {seed} {tag}");
        if seed == 11 {
            let mut unchanged = core::start(96, "flow");
            assert!(frozen::bytes(&a) == frozen::bytes(&unchanged));
            assert!(frozen::bytes(&b) == frozen::bytes(&core::start(96, "quiet")));
            unchanged.step(END).unwrap();
            let tracking = Tracking::open(96, behind(1., 0.6, FIELD)[2], false);
            a.step(END).unwrap();
            assert!(frozen::bytes(&a) == frozen::bytes(&unchanged));
            assert_eq!(tracking.restore_spreading(), 0);
            drop(tracking);
        }
    }
}

#[test]
fn direct_heat_keeps_every_payment_and_resets() {
    // Impose a known positive debit in one cell. The inferred magnetic
    // energy stays the same, so the mass-weighted heat is known exactly.
    let mut s = core::guard(resting(8, 0.10, 0.4));
    let gas = &mut s.gas;
    let b = s.carried.as_mut().unwrap();
    let fits = b.fits(gas).unwrap();
    let tracking = Tracking::open(8, 1., true);
    for direct in [true, false] {
        let before = gas.cells.clone();
        let added = 1e-5;
        b.heat.as_mut().unwrap().energy[0] += added;
        b.settle(gas, &fits);
        let paid: Vec<_> = gas
            .cells
            .iter()
            .zip(before)
            .map(|(new, old)| new.energy - old.energy)
            .collect();
        let sum = paid.iter().sum::<f64>();
        let count = paid.iter().filter(|x| **x != 0.).count();
        assert!((sum - added).abs() <= 1e-14);
        if direct {
            assert_eq!(count, 1);
            assert!((paid[0] - added).abs() < 1e-14);
            assert_eq!(tracking.restore_spreading(), 1);
        } else {
            assert!(count > 1 && paid[0] < added);
        }
        println!("PLACEMENT {direct} {count} {sum:.16e}");
    }
}

#[test]
#[ignore = "one shock crossing case, see magnetic/shock/crossing/PROTOCOL.md"]
fn compare() {
    let mode = std::env::var("STARTUP").unwrap();
    let n: usize = std::env::var("CELLS").unwrap().parse().unwrap();
    let seed: u64 = std::env::var("TILE").unwrap().parse().unwrap();
    assert!(matches!(n, 96 | 144 | 192) && SEEDS.contains(&seed));
    let (quiet, local) = match mode.as_str() {
        "flow" => (false, false),
        "quiet" => (true, false),
        "local" if n == 192 => (false, true),
        "quietlocal" if n == 192 => (true, true),
        _ => panic!("unregistered startup"),
    };
    let mut s = start(n, seed, quiet);
    let speed = behind(1., 0.6, FIELD)[2];
    let initial = s.gas.total();
    let energy0 = initial.energy
        + initial.tracers[OWED]
        + s.carried
            .as_ref()
            .unwrap()
            .summary(&s.gas, [3., 0., 0.])
            .energy;
    println!(
        "START {mode} {n} {n} 6 {FIELD} {:.16e} {energy0:.16e} {:x}",
        initial.mass,
        Sha256::digest(s.to_bytes())
    );
    println!(
        "SEED {seed} {} {}",
        digest(&seeded_lattice(8, seed)),
        digest(&s.gas.sites)
    );
    core::hash(&s, "INPUT");
    precision::sample(&s, FIELD, &initial, energy0);
    let tracking = Tracking::open(n, speed, local);
    let switch = 12. / (n as f64 * speed);
    let mut previous = 0.;
    for target in [switch, 0.125, 0.3, 0.45, END] {
        assert!(previous < target);
        while s.time < target {
            previous = s.time;
            if let Err(e) = s.step(END) {
                if let SystemError::Field(reason) = &e {
                    println!("STOP {previous:.16e} {} {reason}", s.steps);
                }
                panic!("guarded endpoint failed: {e}");
            }
        }
        if target == switch {
            let calls = tracking.restore_spreading();
            assert_eq!(local, calls > 0);
            println!("RESTORE {previous:.16e} {switch:.16e} {calls}");
            core::hash(&s, "SWITCH");
        } else {
            precision::sample(&s, FIELD, &initial, energy0);
        }
    }
    core::hash(&s, "FINAL");
    tracking.report();
}
