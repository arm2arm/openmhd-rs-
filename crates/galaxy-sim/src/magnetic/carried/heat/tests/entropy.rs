//! Conservative entropy tracers through the first two spacings of a shock.
use super::{GAMMA, OWED, System, behind, crossing};
use crate::{
    gas::shock_entropy::{N, Recording},
    system::SystemError,
    vector::{norm, sub},
};
use sha2::{Digest, Sha256};

const END: f64 = 0.6;

fn start(seed: u64, quiet: bool, magnetic: bool) -> System {
    let mut system = crossing::start(N, seed, quiet);
    if !magnetic {
        system.carried = None;
    }
    system
}

fn hashes(s: &System, tag: &str) {
    let gas = s.to_bytes();
    let field = s.carried.as_ref().map_or_else(
        || "-".to_owned(),
        |b| format!("{:x}", Sha256::digest(b.to_bytes(&gas))),
    );
    println!(
        "{tag} {:.16e} {} {:x} {field}",
        s.time,
        s.steps,
        Sha256::digest(gas)
    );
}

#[test]
fn hydro_shock_jump() {
    let [r, p, s] = behind(1., 0.6, 0.);
    let fluxes = |density: f64, v: f64, p: f64| {
        [
            density * v,
            density * v * v + p,
            v * (0.5 * density * v * v + GAMMA * p / (GAMMA - 1.)),
        ]
    };
    assert!(r > 1. && r < 4. && p > 0.6 * r.powf(GAMMA) && s > 0.);
    for (a, b) in fluxes(1., 1. + s, 0.6).into_iter().zip(fluxes(r, s, p)) {
        assert!((a - b).abs() < 1e-12);
    }
    println!("JUMP {r:.16e} {p:.16e} {s:.16e}");
}

fn unchanged(magnetic: bool) {
    let mut plain = start(11, false, magnetic);
    let mut observed = start(11, false, magnetic);
    let speed = behind(1., 0.6, if magnetic { 0.8 } else { 0. })[2];
    plain.step(END).unwrap();
    let _record = Recording::begin(speed, magnetic);
    observed.step(END).unwrap();
    assert!(plain.to_bytes() == observed.to_bytes());
    assert!(plain.carried == observed.carried);
    assert_eq!(observed.ledger.repeated, 0);
    hashes(&plain, "PLAIN");
    hashes(&observed, "OBSERVED");
}

#[test]
fn magnetic_replay() {
    unchanged(true);
}

#[test]
fn gas_replay() {
    unchanged(false);
}

fn sample(s: &System) -> f64 {
    let q = s.gas.total();
    let mut energy = q.energy + q.tracers[OWED];
    if let Some(b) = &s.carried {
        let v = b.summary(&s.gas, [3., 0., 0.]);
        assert!(b.careful && b.force && b.damped && b.heat.is_some());
        assert_eq!(v.failed, 0);
        let [fit, face] = v.divergence;
        println!(
            "FIELD {fit:.16e} {face:.16e} {:.16e} {} {}",
            v.ratio, v.failed, b.linear
        );
        energy += v.energy;
    }
    let (mut rho, mut p) = (f64::INFINITY, f64::INFINITY);
    for i in 0..s.gas.len() {
        let q = s.gas.primitive(i);
        assert!(q.density > 0. && q.pressure > 0.);
        rho = rho.min(q.density);
        p = p.min(q.pressure);
    }
    println!(
        "STATE {:.16e} {} {:.16e} {energy:.16e} {rho:.16e} {p:.16e}",
        s.time, s.steps, q.mass
    );
    energy
}

#[test]
#[ignore = "one short paired collision at a time, see magnetic/shock/entropy/PROTOCOL.md"]
fn compare() {
    let seed: u64 = std::env::var("TILE").unwrap().parse().unwrap();
    assert!(matches!(seed, 104729 | 130363 | 155921));
    let mode = std::env::var("STARTUP").unwrap();
    let branch = std::env::var("COLLISION").unwrap();
    assert!(
        matches!(mode.as_str(), "flow" | "quiet") && matches!(branch.as_str(), "field" | "gas")
    );
    let magnetic = branch == "field";
    let mut s = start(seed, mode == "quiet", magnetic);
    let b = if magnetic { 0.8 } else { 0. };
    let [r, p, speed] = behind(1., 0.6, b);
    println!("START {branch} {mode} {N} {seed} {r:.16e} {p:.16e} {speed:.16e}");
    hashes(&s, "INPUT");
    let initial = s.gas.total();
    let energy0 = sample(&s);
    let target = 12. / (N as f64 * speed);
    let record = Recording::begin(speed, magnetic);
    let mut previous = 0.;
    let mut energy = energy0;
    while s.time < target {
        previous = s.time;
        if let Err(e) = s.step(END) {
            if let SystemError::Field(reason) = &e {
                println!("STOP {previous:.16e} {} {reason}", s.steps);
            }
            panic!("guarded startup failed: {e}");
        }
        energy = sample(&s);
    }
    hashes(&s, "SWITCH");
    let final_gas = s.gas.total();
    let mass = final_gas.mass / initial.mass - 1.;
    let momentum = norm(sub(final_gas.momentum, initial.momentum)) / initial.mass;
    let change = energy / energy0 - 1.;
    println!(
        "CHECK {previous:.16e} {target:.16e} {mass:.16e} {momentum:.16e} {change:.16e} {}",
        s.ledger.repeated
    );
    assert!(mass.abs() <= 1e-10 && momentum <= 1e-10 && change.abs() <= 1e-10);
    assert_eq!(s.ledger.repeated, 0);
    record.report();
}
