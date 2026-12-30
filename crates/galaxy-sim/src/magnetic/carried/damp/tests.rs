//! Gas at rest, a shock and the watch.
use crate::{
    magnetic::carried::{
        force::tests::{GAMMA, run, turning},
        heat::tests::{damped, resting, shock, survives, unrest, warmed},
    },
    system::System,
};

/// Speed and error of the field of gas at rest after some crossings of a cell.
fn after(mut system: System, ratio: f64, crossings: f64) -> [f64; 2] {
    let unit = (system.gas.len() as f64).cbrt() * GAMMA.sqrt();
    run(&mut system, crossings / unit);
    unrest(&system, ratio)
}

#[test]
fn gas_at_rest_stays_at_rest() {
    let start = unrest(&resting(12, 0.5, 0.4), 0.5);
    let with = after(damped(resting(12, 0.5, 0.4)), 0.5, 40.0);
    let without = after(warmed(resting(12, 0.5, 0.4)), 0.5, 40.0);
    println!("start {start:.4?} damped {with:.4?} without {without:.4?}");
    assert!(with[0] < 0.005 && with[1] < 1.2 * start[1]);
    assert!(without[0] > 10.0 * with[0]);
}

#[test]
fn damping_keeps_the_energy_and_a_restart() {
    survives(damped(turning(16, true)));
}

#[test]
fn damping_does_not_spoil_a_shock() {
    let with = shock(96, damped);
    println!("shock damped {with:.4?}");
    assert!(with.iter().all(|x| x.abs() < 0.05));
}

#[test]
fn a_careful_run_stops_before_its_force_is_unstable() {
    let stops = |ratio: f64, mode: fn(System) -> System| {
        let mut system = mode(resting(8, ratio, 0.4));
        system.carried.as_mut().unwrap().careful = true;
        let end = 10.0 / 8.0 / GAMMA.sqrt();
        while system.time < end {
            if system.step(end).is_err() {
                return true;
            }
        }
        let growth = system.carried.as_ref().unwrap().growth;
        println!("ratio {ratio} growth {growth:.4}");
        false
    };
    // The fits smooth the field on this mesh, so its ratio is lower. Within 10 crossings: exp(0.75 · 0.01 · 10) without damping is harmless.
    assert!(!stops(0.01, warmed) && stops(0.5, warmed));
    assert!(!stops(0.5, damped) && stops(3.0, damped));
}
