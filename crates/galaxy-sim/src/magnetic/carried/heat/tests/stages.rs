//! Entry points for the paired gas substep diagnostics. One profile per workflow.
use super::{
    GAMMA, OWED, System, behind, collision, convergence, run, sheet, state, system, warmed,
};
use crate::{
    magnetic::carried::stages::{Probe, observing},
    vector::{norm, sub},
};
use sha2::{Digest, Sha256};

fn smooth(n: usize) -> System {
    system(n, true, true, |_| state(1.0, [0.0; 3], 1.0), sheet(0.8))
}

#[test]
fn observing_preserves_the_evolution() {
    let end = 0.06;
    let mut baseline = warmed(smooth(8));
    let mut instrumented = warmed(smooth(8));
    run(&mut baseline, end);
    observing(Probe { end, shock: None }, || run(&mut instrumented, end));
    assert!(baseline.to_bytes() == instrumented.to_bytes());
    assert!(baseline.carried == instrumented.carried);
}

#[test]
#[ignore = "one substep profile, see magnetic/shock/stages/PROTOCOL.md"]
fn substeps() {
    let case = std::env::var("STAGE_CASE").unwrap();
    let mode = std::env::var("STAGE_MODE").unwrap();
    let n: usize = std::env::var("STAGE_N").unwrap().parse().unwrap();
    let warm = match mode.as_str() {
        "heat" => true,
        "force" => false,
        _ => panic!("unregistered model"),
    };
    let (mut s, middle, end) = match (case.as_str(), n) {
        ("box", 96 | 192) => (collision(n, 6., false), 3., 0.6),
        ("long", 96 | 192) => (collision(3 * n / 2, 9., false), 4.5, 0.6),
        ("sheet", 12 | 24) => (smooth(n), 0.5, 0.2),
        _ => panic!("unregistered fixture"),
    };
    let seed = s.carried.as_ref().unwrap().to_bytes(&s.to_bytes());
    let shock = (case != "sheet").then(|| behind(1., 0.6, 0.8));
    if warm {
        s = warmed(s);
    }
    let before = s.gas.total();
    let field = s.carried.as_ref().unwrap();
    let start = field.summary(&s.gas, [middle, 0., 0.]);
    let e0 = before.energy + before.tracers[OWED] + start.energy;
    assert_eq!(start.failed, 0);
    println!(
        "SEED {case} {mode} {n} {:x} {:.16e} {e0:.16e}",
        Sha256::digest(seed),
        before.mass
    );
    observing(Probe { end, shock }, || run(&mut s, end));
    let field = s.carried.as_ref().unwrap();
    assert_eq!(field.linear, 0);
    if shock.is_some() {
        convergence::measure(&s, middle, &before, e0);
    } else {
        let gas = &s.gas;
        let summary = field.summary(gas, [middle, 0., 0.]);
        let now = gas.total();
        let mass = now.mass / before.mass - 1.;
        let momentum = norm(sub(now.momentum, before.momentum)) / before.mass;
        let energy = (now.energy + now.tracers[OWED] + summary.energy) / e0 - 1.;
        let [fit, face] = summary.divergence;
        let mut min_rho = f64::INFINITY;
        let mut min_p = f64::INFINITY;
        let mut entropy = 0.;
        for i in 0..gas.len() {
            let q = gas.primitive(i);
            min_rho = min_rho.min(q.density);
            min_p = min_p.min(q.pressure);
            entropy += gas.mesh.shapes[i].volume * (q.pressure / q.density.powf(GAMMA) - 1.).abs();
        }
        println!(
            "STATE {:.16e} {} {} {mass:.16e} {momentum:.16e} {energy:.16e} {min_rho:.16e} {min_p:.16e} {fit:.16e} {face:.16e} {} {}",
            s.time, s.steps, s.ledger.repeated, summary.failed, field.linear
        );
        println!("ENTROPY {entropy:.16e}");
    }
    println!("WORK {:.16e}", field.work);
}
