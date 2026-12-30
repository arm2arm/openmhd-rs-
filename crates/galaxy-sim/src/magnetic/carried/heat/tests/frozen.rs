//! Two independent replays of each checkpoint, one branch per workflow.
use super::{Carried, OWED, System, behind, collision, sheet, state, system, warmed};
use crate::{
    magnetic::carried::frozen::{Probe, replay},
    vector::{norm, sub},
};
use sha2::{Digest, Sha256};

fn smooth(n: usize) -> System {
    warmed(system(
        n,
        true,
        true,
        |_| state(1., [0.; 3], 1.),
        sheet(0.8),
    ))
}

pub(super) fn bytes(s: &System) -> (Vec<u8>, Vec<u8>) {
    let gas = s.to_bytes();
    let field = s.carried.as_ref().unwrap().to_bytes(&gas);
    (gas, field)
}

/// Step the original without observation. Discard the trial after checking it.
pub(super) fn checkpoint(
    s: &mut System,
    target: f64,
    end: f64,
    probe: Probe,
    mut previous: f64,
) -> f64 {
    // The last ordinary interval of the preceding trial can already have
    // crossed this target. Its endpoint is then the requested checkpoint.
    assert!(previous < target && previous <= s.time);
    while s.time < target {
        previous = s.time;
        s.step(end).unwrap();
    }
    assert!(s.time < end);
    let (gas, field) = bytes(s);
    println!(
        "FREEZE {target:.16e} {previous:.16e} {:.16e} {} {:x} {:x}",
        s.time,
        s.steps,
        Sha256::digest(&gas),
        Sha256::digest(&field)
    );
    let mut trial = System::from_bytes(&gas, None).unwrap();
    trial.carried = Some(Carried::from_bytes(&field, &gas).unwrap());
    assert!(bytes(&trial) == (gas, field));
    let retries = s.ledger.repeated;
    let start = s.time;
    s.step(end).unwrap();
    replay(probe, || {
        trial.step(end).unwrap();
    });
    assert_eq!(trial.ledger.repeated, retries);
    assert_eq!(s.ledger.repeated, retries);
    assert_eq!(trial.time, s.time);
    assert_eq!(trial.carried.as_ref().unwrap().linear, 0);
    let (gas, field) = bytes(s);
    let (tg, tf) = bytes(&trial);
    if !probe.skip {
        assert!(tg == gas && tf == field, "tracer changed the trajectory");
    }
    println!(
        "REPLAY {:x} {:x} {:x} {:x}",
        Sha256::digest(gas),
        Sha256::digest(field),
        Sha256::digest(tg),
        Sha256::digest(tf)
    );
    start
}

#[test]
fn the_passive_tracer_preserves_a_heated_restart() {
    let mut s = smooth(8);
    let probe = Probe {
        skip: false,
        split: false,
        shock: None,
    };
    let previous = checkpoint(&mut s, 0.02, 0.2, probe, 0.);
    let crossed = s.time;
    let target = 0.5 * (previous + crossed);
    assert_eq!(checkpoint(&mut s, target, 0.2, probe, previous), crossed);
}

#[test]
#[ignore = "one trial branch, see magnetic/shock/frozen/PROTOCOL.md"]
fn trial() {
    let case = std::env::var("FROZEN_CASE").unwrap();
    let branch = std::env::var("FROZEN_BRANCH").unwrap();
    profile(&case, &branch, false);
}

pub(super) fn profile(case: &str, branch: &str, split: bool) {
    let skip = match branch {
        "full" => false,
        "skip" => true,
        _ => panic!("unregistered impulse"),
    };
    let mut s = match case {
        "heat-96" => collision(96, 6., true),
        "heat-192" => collision(192, 6., true),
        "force-192" => collision(192, 6., false),
        "long-192" => collision(288, 9., true),
        "sheet-12" => smooth(12),
        _ => panic!("unregistered case"),
    };
    let middle = [s.gas.domain.width[0] / 2., 0., 0.];
    let shock = (case != "sheet-12").then(|| behind(1., 0.6, 0.8));
    let (targets, end) = if shock.is_some() {
        ([0.32, 0.45], 0.6)
    } else {
        ([0.1, 0.15], 0.2)
    };
    let initial = s.gas.total();
    let start = s.carried.as_ref().unwrap().summary(&s.gas, middle);
    assert_eq!(start.failed, 0);
    let e0 = initial.energy + initial.tracers[OWED] + start.energy;
    println!("CASE {case} {branch} {:.16e} {e0:.16e}", initial.mass);
    let mut previous = 0.;
    for target in targets {
        previous = checkpoint(&mut s, target, end, Probe { skip, shock, split }, previous);
        let field = s.carried.as_ref().unwrap();
        let summary = field.summary(&s.gas, middle);
        let now = s.gas.total();
        let mass = now.mass / initial.mass - 1.;
        let momentum = norm(sub(now.momentum, initial.momentum)) / initial.mass;
        let energy = (now.energy + now.tracers[OWED] + summary.energy) / e0 - 1.;
        let [fit, face] = summary.divergence;
        let mut min_rho = f64::INFINITY;
        let mut min_p = f64::INFINITY;
        for i in 0..s.gas.len() {
            let q = s.gas.primitive(i);
            assert!(q.density > 0. && q.pressure > 0.);
            min_rho = min_rho.min(q.density);
            min_p = min_p.min(q.pressure);
        }
        println!(
            "STATE {:.16e} {} {mass:.16e} {momentum:.16e} {energy:.16e} {min_rho:.16e} {min_p:.16e} {fit:.16e} {face:.16e} {} {}",
            s.time, s.steps, summary.failed, field.linear
        );
    }
}
