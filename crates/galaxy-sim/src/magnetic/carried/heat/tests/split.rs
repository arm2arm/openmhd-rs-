//! Collision replays and a kinematic map with known exact material tracer.
use super::{Carried, Domain, GAMMA, Gas, Vec3, frozen, lattice, state};
use crate::{gas::Motion, magnetic::carried::frozen::split::crossed};
use std::f64::consts::TAU;

fn speed(x: f64, amplitude: f64) -> f64 {
    amplitude * (TAU * x).sin()
}

fn label(x: f64, amplitude: f64, t: f64) -> f64 {
    let mut origin = x;
    for _ in 0..6 {
        let residual = origin + t * speed(origin, amplitude) - x;
        let jac = 1. + TAU * t * amplitude * (TAU * origin).cos();
        assert!(jac > 0.);
        origin -= residual / jac;
    }
    assert!((origin + t * speed(origin, amplitude) - x).abs() < 1e-14);
    origin
}

fn endpoint(sites: &[Vec3], amplitude: f64, t: f64) -> (Gas, Carried) {
    let moved = sites
        .iter()
        .map(|&[x, y, z]| [x + t * speed(x, amplitude), y, z])
        .collect();
    let sample = |x: Vec3| {
        let origin = label(x[0], amplitude, t);
        let jac = 1. + TAU * t * amplitude * (TAU * origin).cos();
        let rho = 1. / jac;
        state(rho, [speed(origin, amplitude), 0., 0.], rho.powf(GAMMA))
    };
    let gas = Gas::new(Domain::cube(1., true), GAMMA, Motion::Flow, moved, sample).unwrap();
    let a = Carried::new(&gas, |x| {
        let origin = label(x[0], amplitude, t);
        [0., 0.8 / TAU * (TAU * origin).sin(), 0.]
    });
    (gas, a)
}

fn compression(n: usize, amplitude: f64) {
    let dt = 0.02;
    let sites = lattice(n);
    let (old, a0) = endpoint(&sites, amplitude, 0.);
    let (new, exact) = endpoint(&sites, amplitude, dt);
    let mut a1 = a0.clone();
    a1.advance(&a0.before(&old).unwrap(), &new, dt).unwrap();
    assert_eq!(a1.linear, 0);
    let (target, missed) = exact.field(&new);
    assert_eq!(missed, 0);
    let summary = a1.summary(&new, [0.5; 3]);
    assert_eq!(summary.failed, 0);
    let [fit, face] = summary.divergence;
    println!("MAP {n} {amplitude:.16e} {dt:.16e} {fit:.16e} {face:.16e}");
    let rows = crossed(&old, &new, &a0, &a1, dt);
    if amplitude == 0. {
        assert_eq!(a0.potential, a1.potential);
    }
    for (i, row) in rows.iter().enumerate() {
        let [b00, b01, b10, b11] = row.b;
        if amplitude == 0. {
            assert_eq!([b00; 3], [b01, b10, b11]);
            continue;
        }
        let v = old.mesh.shapes[i].volume;
        let x0 = old.center(i)[0];
        let x1 = new.center(i)[0];
        let origin = label(x1, amplitude, dt);
        println!(
            "EXACT {i} {v:.16e} {x0:.16e} {x1:.16e} {origin:.16e} {:.16e}",
            target[i][2]
        );
        row.write(i);
    }
}

#[test]
fn stationary_samples_and_curls_agree() {
    compression(8, 0.);
}

#[test]
#[ignore = "one fixed-motion comparison, see magnetic/shock/split/PROTOCOL.md"]
fn compare() {
    let case = std::env::var("SPLIT_CASE").unwrap();
    match case.as_str() {
        "smooth-8" => compression(8, 0.2),
        "smooth-16" => compression(16, 0.2),
        _ => frozen::profile(&case, "full", true),
    }
}
