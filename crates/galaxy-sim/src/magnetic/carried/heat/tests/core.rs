//! Separate fixed and moving mesh shock startup from the later trajectory.
use super::{
    Carried, Domain, OWED, System, Vec3, behind, boxed, collision, damped, frozen, lattice,
    precision, resting, state,
};
use crate::{gas::Motion, magnetic::carried::frozen::Probe, system::SystemError};
use sha2::{Digest, Sha256};

const END: f64 = 0.6;
const FIELD: f64 = 0.8;

fn guard(s: System) -> System {
    let mut s = damped(s);
    let b = s.carried.as_mut().unwrap();
    b.careful = true;
    assert!(b.force && b.damped && b.heat.is_some());
    s
}

fn replay(s: &mut System, target: f64, previous: f64, shock: Option<[f64; 3]>) {
    frozen::checkpoint(
        s,
        target,
        END,
        Probe {
            skip: false,
            split: true,
            shock,
        },
        previous,
    );
}

#[test]
fn guarded_damped_replay_preserves_both_restarts() {
    let mut s = guard(resting(8, 0.10, 0.4));
    replay(&mut s, 0.02, 0., None);
}

fn start(n: usize, quiet: bool) -> System {
    let rotate = |x: Vec3| precision::rotation(x[0] - 3., FIELD);
    if !quiet {
        let mut s = collision(n, 6., false);
        s.carried = Some(Carried::new(&s.gas, rotate));
        return guard(s);
    }
    let side = 48. / n as f64;
    let block = lattice(8);
    let sites = (0..n / 8).flat_map(|k| {
        block.iter().map(move |x| {
            let mut point = x.map(|v| {
                let cell = (8. * v).floor() + 0.5;
                (cell + 0.1 * (8. * v - cell)) / 8.
            });
            point[0] += k as f64;
            point.map(|v| v * side)
        })
    });
    let domain = Domain::cube(1., true).with_width([6., side, side]);
    let init = |x: Vec3| state(1., [if x[0] < 3. { 1. } else { -1. }, 0., 0.], 0.6);
    guard(boxed(domain, sites.collect(), true, init, rotate))
}

fn hash(s: &System, name: &str) {
    let (gas, field) = frozen::bytes(s);
    println!(
        "{name} {:.16e} {} {:x} {:x}",
        s.time,
        s.steps,
        Sha256::digest(gas),
        Sha256::digest(field)
    );
}

/// Keep the raw core cells for an independent spatial and covariance check.
fn core(s: &System, h: f64, speed: f64) {
    let gas = &s.gas;
    let (values, missed) = s.carried.as_ref().unwrap().field(gas);
    assert_eq!(missed, 0);
    for (i, b) in values.iter().enumerate() {
        let x = gas.center(i)[0] - 3.;
        if x.abs() < 0.3 * speed * s.time {
            let q = gas.primitive(i);
            let v = gas.mesh.shapes[i].volume;
            println!(
                "BIN {i} {:.16e} {v:.16e} {:.16e} {:.16e} {:.16e}",
                x / h,
                q.density,
                q.pressure,
                b[2]
            );
        }
    }
}

#[test]
#[ignore = "one guarded shock with matched startup and tracer controls, see magnetic/shock/core/PROTOCOL.md"]
fn compare() {
    let mode = std::env::var("STARTUP").unwrap();
    let n: usize = std::env::var("CELLS").unwrap().parse().unwrap();
    assert!(matches!(n, 96 | 144 | 192));
    use Motion::{Fixed, Flow};
    let (opening, later) = match mode.as_str() {
        "flow" | "quiet" => (Flow, Flow),
        "fixed" => (Fixed, Fixed),
        "hold" => (Fixed, Flow),
        "park" => (Flow, Fixed),
        _ => panic!("unregistered startup"),
    };
    let mut s = start(n, mode == "quiet");
    let h = 6. / n as f64;
    let exact = behind(1., 0.6, FIELD);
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
    hash(&s, "INPUT");
    s.gas.motion = opening;
    precision::sample(&s, FIELD, &initial, energy0);
    let mut previous = 0.;
    let switch = 2. * h / exact[2];
    assert!(switch < 0.125);
    for target in [switch, 0.125, 0.30, 0.45, END] {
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
        assert_eq!(s.gas.motion, if target == switch { opening } else { later });
        if target == switch {
            println!("PRIOR {previous:.16e} {switch:.16e}");
            hash(&s, "SWITCH");
            s.gas.motion = later;
            continue;
        }
        precision::sample(&s, FIELD, &initial, energy0);
        if target == 0.125 || target == 0.30 {
            replay(&mut s, target, previous, Some(exact));
        }
    }
    core(&s, h, exact[2]);
    hash(&s, "FINAL");
}
