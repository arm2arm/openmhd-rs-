//! Conservative comparisons through two spacings in a gas-only collision.
use super::{OWED, System, behind, crossing, state};
use crate::{
    gas::{Gas, Motion, planar::Observer, shock_entropy::N},
    vector::{norm, sub},
    voronoi::planar::{H, Sections, V},
};
use sha2::{Digest, Sha256};

fn hashes(s: &System, name: &str) {
    let mut sha = Sha256::new();
    for x in s.gas.sites.iter().flatten() {
        sha.update(x.to_le_bytes());
    }
    println!(
        "{name} {:.16e} {} {:x} {:x}",
        s.time,
        s.steps,
        Sha256::digest(s.to_bytes()),
        sha.finalize()
    );
}

fn start(seed: u64, quiet: bool, mode: &str) -> System {
    let mut system = crossing::start(N, seed, quiet);
    system.carried = None;
    if matches!(mode, "mirror" | "impulse") {
        let mut sites = system.gas.sites.clone();
        for index in 0..sites.len() / 2 {
            let col = index / 512 * 8 + index % 8;
            let source = N - 1 - col;
            let [x, y, z] = sites[source / 8 * 512 + index % 512 / 8 * 8 + source % 8];
            sites[index] = [6. - x, y, z];
        }
        let init = |x: [f64; 3]| state(1., [if x[0] < 3. { 1. } else { -1. }, 0., 0.], 0.6);
        let gas = Gas::new(
            system.gas.domain,
            system.gas.gamma,
            Motion::Flow,
            sites,
            init,
        )
        .unwrap();
        system = System::new(system.settings, None, gas, Vec::new()).unwrap();
    }
    let gas = &mut system.gas;
    let before = gas.total();
    let ids = (0..gas.len()).collect::<Vec<_>>();
    let cuts = Sections::new(&gas.mesh, &gas.sites, gas.domain, &ids, 0.);
    let mut mixed = 0;
    let mut volumes = [0.; 3];
    let mut largest = 0.0_f64;
    for (q, [left, middle, right]) in gas.cells.iter_mut().zip(cuts.volumes) {
        for (sum, v) in volumes.iter_mut().zip([left, middle, right]) {
            *sum += v;
        }
        let exact = left - right;
        if left.min(right) > 1e-10 * V {
            mixed += 1;
        }
        if mode == "average" {
            q.momentum[0] = exact;
        }
        largest = largest.max((q.momentum[0] - exact).abs() / V);
        assert!(q.thermal() > 0.);
    }
    let after = gas.total();
    println!(
        "INITIAL {mixed} {largest:.16e} {:.16e} {:.16e} {:.16e} {:.16e} {:.16e} {:.16e}",
        volumes[0], volumes[1], volumes[2], after.mass, after.momentum[0], after.energy
    );
    assert!(
        (volumes[0] - 0.75).abs() < 1e-10
            && (volumes[2] - 0.75).abs() < 1e-10
            && volumes[1].abs() < 1e-10
    );
    assert_eq!(before.energy, after.energy);
    if mode != "original" {
        assert!(largest < 1e-10 && after.momentum[0].abs() < 1e-10);
    }
    if matches!(mode, "mirror" | "impulse") {
        assert_eq!(mixed, 0);
    }
    system
}

#[test]
fn unchanged() {
    observe("original");
}

#[test]
fn exchange_unchanged() {
    observe("exchange");
}

#[test]
fn front_unchanged() {
    observe("front");
}

#[test]
fn pressure_unchanged() {
    observe("pressure");
}

#[test]
fn subcell_unchanged() {
    observe("subcell");
}

fn observe(mode: &str) {
    let mut plain = start(11, false, "original");
    let mut traced = start(11, false, "original");
    plain.step(0.6).unwrap();
    let _guard = Observer::begin(mode, behind(1., 0.6, 0.));
    traced.step(0.6).unwrap();
    assert!(plain.to_bytes() == traced.to_bytes());
    hashes(&plain, "PLAIN");
    hashes(&traced, "TRACED");
}

#[test]
fn conservative_input() {
    let a = start(11, false, "original");
    let b = start(11, false, "average");
    assert_eq!(a.gas.sites, b.gas.sites);
    assert_eq!(a.gas.total().energy, b.gas.total().energy);
    assert_ne!(a.gas.cells, b.gas.cells);
}

#[test]
fn aligned_input() {
    let a = start(11, false, "mirror");
    let b = start(11, false, "impulse");
    assert!(a.to_bytes() == b.to_bytes());
    hashes(&a, "MIRROR");
    hashes(&b, "IMPULSE");
}

#[test]
fn first_shared_pressure() {
    let jump = behind(1., 0.6, 0.);
    let mut s = start(11, false, "impulse");
    let _guard = Observer::begin("impulse", jump);
    let initial = s.gas.total();
    s.step(0.6).unwrap();
    let end = s.gas.total();
    assert!((end.mass - initial.mass).abs() <= 1e-10);
    assert!(norm(sub(end.momentum, initial.momentum)) <= 1e-10);
    assert!((end.energy + end.tracers[OWED] - initial.energy).abs() <= 1e-10);
}

#[test]
#[ignore = "one short gas-only case, see magnetic/shock/planar/PROTOCOL.md"]
fn compare() {
    run(None)
}

#[test]
#[ignore = "read-only central mass fluxes on a gas-only trajectory"]
fn exchange() {
    run(Some("exchange"))
}

#[test]
#[ignore = "read-only substitutions on resolved upstream, cut and downstream faces"]
fn front() {
    run(Some("front"))
}

#[test]
#[ignore = "read-only pressure handoffs and patch sensitivity in a gas collision"]
fn pressure() {
    run(Some("pressure"))
}

#[test]
#[ignore = "joint subcell profiles with the trajectory and live states held fixed"]
fn subcell() {
    run(Some("subcell"))
}

#[test]
#[ignore = "one qualified local shock reconstruction to two spacings"]
fn tracked() {
    let name = std::env::var("TRACKER").unwrap();
    assert!(matches!(name.as_str(), "live-area" | "live-margin"));
    run(Some(&name))
}

#[test]
fn area_step() {
    first_active("live-area");
}

#[test]
fn margin_step() {
    first_active("live-margin");
}

fn first_active(name: &str) {
    let mut baseline = start(11, false, "original");
    let mut candidate = start(11, false, "original");
    let initial = candidate.gas.total();
    baseline.step(0.6).unwrap();
    let _capture = Observer::begin(name, behind(1., 0.6, 0.));
    candidate.step(0.6).unwrap();
    let end = candidate.gas.total();
    assert_ne!(baseline.gas.cells, candidate.gas.cells);
    assert!((end.mass - initial.mass).abs() <= 1e-10);
    assert!(norm(sub(end.momentum, initial.momentum)) <= 1e-10);
    assert!((end.energy + end.tracers[OWED] - initial.energy).abs() <= 1e-10);
    assert_eq!(candidate.ledger.repeated, 0);
    hashes(&candidate, "ACTIVE");
}

fn refine(s: &mut System, factor: u32) {
    assert!(matches!(factor, 1 | 2 | 4));
    assert_eq!((s.settings.courant, s.settings.gas_steps), (0.3, 4));
    s.settings.courant /= f64::from(factor);
    s.settings.gas_steps *= factor;
}

fn read_only(factor: u32) {
    let mut plain = start(11, true, "original");
    let mut measured = start(11, true, "original");
    refine(&mut plain, factor);
    refine(&mut measured, factor);
    plain.step(0.6).unwrap();
    let capture = Observer::begin("original", behind(1., 0.6, 0.));
    capture.audit_integration();
    measured.step(0.6).unwrap();
    assert!(plain.to_bytes() == measured.to_bytes());
    assert_eq!(measured.ledger.repeated, 0);
    hashes(&plain, "PLAIN");
    hashes(&measured, "TRACED");
}

#[test]
fn base_clock() {
    read_only(1);
}

#[test]
fn half_clock() {
    read_only(2);
}

#[test]
fn quarter_clock() {
    read_only(4);
}

#[test]
#[ignore = "one matched gas-clock diagnostic on the quiet mesh"]
fn refined() {
    let name = std::env::var("TRACKER").unwrap();
    let mode = match name.as_str() {
        "native" => None,
        "live-area" | "live-margin" => Some(name.as_str()),
        _ => panic!("unexpected gas treatment"),
    };
    let factor = std::env::var("FACTOR").unwrap().parse().unwrap();
    evolve(mode, Some(factor), None);
}

fn run(observer: Option<&str>) {
    evolve(observer, None, None);
}

fn check_crossings(mode: &str, motion: bool) {
    let jump = behind(1., 0.6, 0.);
    let mut original = start(11, true, "original");
    let mut replay = start(11, true, "original");
    {
        let capture = Observer::begin(mode, jump);
        if motion {
            capture.audit_crossings();
        } else {
            capture.audit_integration();
        }
        original.step(0.6).unwrap();
    }
    let capture = Observer::begin(mode, jump);
    if motion {
        capture.audit_motion();
    } else {
        capture.audit_crossings();
    }
    replay.step(0.6).unwrap();
    assert_eq!(replay.ledger.repeated, 0);
    assert!(replay.to_bytes() == original.to_bytes());
    hashes(&original, "PLAIN");
    hashes(&replay, "TRACED");
}

#[test]
fn area_timing() {
    check_crossings("live-area", false);
}

#[test]
fn margin_timing() {
    check_crossings("live-margin", false);
}

#[test]
#[ignore = "read-only crossing-time quadrature on a quiet shock history"]
fn timed() {
    let name = std::env::var("TRACKER").unwrap();
    assert!(matches!(name.as_str(), "live-area" | "live-margin"));
    evolve(Some(&name), Some(1), Some(Observer::audit_crossings));
}

#[test]
fn area_motion() {
    check_crossings("live-area", true);
}

#[test]
fn margin_motion() {
    check_crossings("live-margin", true);
}

#[test]
#[ignore = "read-only moving polygon quadrature on a quiet shock history"]
fn moving() {
    let name = std::env::var("TRACKER").unwrap();
    assert!(matches!(name.as_str(), "live-area" | "live-margin"));
    evolve(Some(&name), Some(1), Some(Observer::audit_motion));
}

#[test]
#[ignore = "one feedback trajectory through two spacings on the quiet mesh"]
fn two_spacings() {
    let model = std::env::var("TRACKER").unwrap();
    assert!(matches!(model.as_str(), "live-area" | "live-margin"));
    trajectory(Some(&model), None, None, true);
}

fn probe_mode() -> (&'static str, bool) {
    match std::env::var("PROBE").unwrap().as_str() {
        "native" => ("original", false),
        "area" => ("live-area", false),
        "margin" => ("live-margin", false),
        "area-split" => ("live-area", true),
        "margin-split" => ("live-margin", true),
        _ => panic!("unregistered integral observer"),
    }
}

#[test]
#[ignore = "one independent restart identity control per probe"]
fn integral_identity() {
    let (model, feed) = probe_mode();
    let [plain, traced] = [false, true].map(|measure| {
        let mut s = start(11, true, "original");
        let capture = Observer::begin(model, behind(1., 0.6, 0.));
        capture.interval(feed);
        if measure {
            capture.integrals();
        }
        s.step(0.6).unwrap();
        hashes(&s, if measure { "TRACED" } else { "PLAIN" });
        s.to_bytes()
    });
    assert!(plain == traced);
}

#[test]
#[ignore = "one read-only moving-face reference on an archived gas history"]
fn integrated() {
    let (model, feed) = probe_mode();
    let observer = (model != "original").then_some(model);
    trajectory(observer, None, Some(Observer::integrals), feed);
}

fn evolve(observer: Option<&str>, refinement: Option<u32>, audit: Option<fn(&Observer)>) {
    trajectory(observer, refinement, audit, false);
}

fn trajectory(
    observer: Option<&str>,
    refinement: Option<u32>,
    audit: Option<fn(&Observer)>,
    feedback: bool,
) {
    let exchange = observer.is_some_and(|mode| !mode.starts_with("live-"));
    let seed: u64 = std::env::var("TILE").unwrap().parse().unwrap();
    let mesh = std::env::var("STARTUP").unwrap();
    let mode = std::env::var("PLANAR").unwrap();
    assert!(matches!(seed, 104729 | 130363 | 155921));
    assert!(matches!(mesh.as_str(), "flow" | "quiet"));
    assert!(matches!(
        mode.as_str(),
        "original" | "average" | "mirror" | "impulse"
    ));
    let jump = behind(1., 0.6, 0.);
    let [r, p, speed] = jump;
    println!("START {mode} {mesh} {N} {seed} {r:.16e} {p:.16e} {speed:.16e}");
    let mut s = start(seed, mesh == "quiet", &mode);
    if exchange {
        assert_eq!(mode, "original");
    }
    hashes(&s, "INPUT");
    let initial = s.gas.total();
    let capture = Observer::begin(observer.unwrap_or(&mode), jump);
    if feedback {
        assert_eq!((mode.as_str(), mesh.as_str()), ("original", "quiet"));
        assert_eq!((s.settings.courant, s.settings.gas_steps), (0.3, 4));
        assert_eq!(s.gas.floor, [0.; 2]);
        assert_eq!(s.gas.faint, 0.);
        capture.interval(true);
    }
    if let Some(factor) = refinement {
        assert_eq!((mode.as_str(), mesh.as_str()), ("original", "quiet"));
        refine(&mut s, factor);
        audit.unwrap_or(Observer::audit_integration)(&capture);
        println!(
            "LEVEL {factor} {:.16e} {}",
            s.settings.courant, s.settings.gas_steps
        );
    }
    if refinement.is_none()
        && let Some(measure) = audit
    {
        measure(&capture);
    }
    let mut previous = 0.;
    let mut minima = [f64::INFINITY; 2];
    let target = if exchange { H / speed } else { 2. * H / speed };
    while s.time < target {
        previous = s.time;
        s.step(0.6).unwrap();
        if feedback {
            assert_eq!(s.gas.added, 0.);
            assert_eq!(s.ledger.repeated, 0);
            let q = s.gas.total();
            let mass = q.mass / initial.mass - 1.;
            let impulse = norm(sub(q.momentum, initial.momentum)) / initial.mass;
            let energy = (q.energy + q.tracers[OWED]) / initial.energy - 1.;
            assert!(mass.abs() <= 1e-10 && impulse <= 1e-10 && energy.abs() <= 1e-10);
            hashes(&s, "OUTER");
            println!("DRIFT {mass:.16e} {impulse:.16e} {energy:.16e}");
        }
        for i in 0..s.gas.len() {
            let q = s.gas.primitive(i);
            assert!(q.density > 0. && q.pressure > 0.);
            if feedback {
                assert!(q.density.is_finite() && q.pressure.is_finite());
                assert!(q.tracers.iter().all(|v| *v == 0.));
            }
            minima[0] = minima[0].min(q.density);
            minima[1] = minima[1].min(q.pressure);
        }
    }
    hashes(&s, "SWITCH");
    let final_gas = s.gas.total();
    let mass = final_gas.mass / initial.mass - 1.;
    let momentum = norm(sub(final_gas.momentum, initial.momentum)) / initial.mass;
    let energy = (final_gas.energy + final_gas.tracers[OWED]) / initial.energy - 1.;
    println!(
        "CHECK {previous:.16e} {target:.16e} {mass:.16e} {momentum:.16e} {energy:.16e} {:.16e} {:.16e} {}",
        minima[0], minima[1], s.ledger.repeated
    );
    assert!(mass.abs() <= 1e-10 && momentum <= 1e-10 && energy.abs() <= 1e-10);
    assert_eq!(s.ledger.repeated, 0);
    if !exchange {
        capture.report();
    }
}

#[test]
#[ignore = "one ordinary outer interval of the quiet regression tile"]
fn interval() {
    let mode = std::env::var("PROBE").unwrap();
    let (model, feed) = probe_mode();
    let seed = 104729;
    let jump = behind(1., 0.6, 0.);
    let [r, p, speed] = jump;
    println!("START original quiet {N} {seed} {r:.16e} {p:.16e} {speed:.16e}");
    let mut s = start(seed, true, "original");
    hashes(&s, "INPUT");
    assert_eq!((s.settings.courant, s.settings.gas_steps), (0.3, 4));
    assert_eq!(s.gas.floor, [0.; 2]);
    assert_eq!(s.gas.faint, 0.);
    let initial = s.gas.total();
    let capture = Observer::begin(model, jump);
    capture.interval(feed);
    s.step(0.6).unwrap();
    assert_eq!(s.steps, 1);
    hashes(&s, "SWITCH");
    let end = s.gas.total();
    let mass = end.mass / initial.mass - 1.;
    let impulse = norm(sub(end.momentum, initial.momentum)) / initial.mass;
    let energy = (end.energy + end.tracers[OWED]) / initial.energy - 1.;
    let (mut rho, mut pressure) = (f64::INFINITY, f64::INFINITY);
    for i in 0..s.gas.len() {
        let q = s.gas.primitive(i);
        assert!(
            q.density > 0. && q.pressure > 0. && q.density.is_finite() && q.pressure.is_finite()
        );
        assert!(q.tracers.iter().all(|x| *x == 0.));
        rho = rho.min(q.density);
        pressure = pressure.min(q.pressure);
    }
    println!(
        "END {mode} {mass:.16e} {impulse:.16e} {energy:.16e} {rho:.16e} {pressure:.16e} {:.16e} {}",
        s.gas.added, s.ledger.repeated
    );
    assert!(mass.abs() <= 1e-10 && impulse <= 1e-10 && energy.abs() <= 1e-10);
    assert_eq!(s.ledger.repeated, 0);
    assert_eq!(s.gas.added, 0.);
    capture.report_interval();
}
