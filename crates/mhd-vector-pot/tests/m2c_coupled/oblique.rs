use super::{domain, model, sites};
use mhd_core::{Primitive, dot};
use mhd_vector_pot::moving3::{CellState3, Model3, PeriodicMhd3};
use moving_mesh::three_d::{FaceKey3, Image3, ValidatedGeometry3, Vec3};
use moving_mesh::three_d::{prescribed_motion_rates3, sweeps::SharedSweeps3};
use std::collections::BTreeMap;

const VELOCITY: Vec3 = [0.3, -0.2, 0.4];
const FIELD: Vec3 = [0.2, 0.1, -0.3];
const MESH: Vec3 = [0.125, -0.25, 0.0625];
const REFERENCE: Vec3 = [0.0625, 0.25, -0.125];
const DT: f64 = 1. / 1024.;

// The ideal-MHD laboratory flux minus the normal mesh speed times the
// conserved density. The stored induction target adds B_n * v_reference.
fn analytic_rate(n: Vec3) -> [f64; 8] {
    let vn = dot(VELOCITY, n);
    let relative = vn - dot(MESH, n);
    let bn = dot(FIELD, n);
    let pressure = 1. + 0.5 * dot(FIELD, FIELD);
    let energy = 1.5 + 0.5 * (dot(VELOCITY, VELOCITY) + dot(FIELD, FIELD));
    let momentum: Vec3 =
        std::array::from_fn(|k| relative * VELOCITY[k] + pressure * n[k] - bn * FIELD[k]);
    let induction: Vec3 =
        std::array::from_fn(|k| relative * FIELD[k] + bn * (REFERENCE[k] - VELOCITY[k]));
    [
        relative,
        momentum[0],
        momentum[1],
        momentum[2],
        energy * relative + pressure * vn - bn * dot(VELOCITY, FIELD),
        induction[0],
        induction[1],
        induction[2],
    ]
}

// Recover the canonical normal from the two generator sites and the named
// periodic image, independently of the normal passed to the Riemann solver.
fn rate_error(
    g: &ValidatedGeometry3,
    f: &moving_mesh::three_d::SharedFace3,
    rate: [f64; 8],
) -> f64 {
    let FaceKey3::Interior { lo, hi, hi_image } = f.key else {
        panic!("unexpected wall in a periodic box");
    };
    let left = g.cells()[f.left as usize].generator;
    let right = g.cells()[f.right.unwrap() as usize].generator;
    assert_eq!((left.id, right.id), (lo, hi));
    assert_eq!((left.winding, right.winding), (Image3::ZERO, Image3::ZERO));
    let dx: Vec3 =
        std::array::from_fn(|k| right.position[k] - left.position[k] + hi_image.0[k] as f64);
    let distance = dot(dx, dx).sqrt();
    assert!(distance > 0. && f.area > 0.);
    let n = dx.map(|x| x / distance);
    let mut worst = 0.0_f64;
    for (measured, reference) in rate.into_iter().zip(analytic_rate(n)) {
        let error = (measured / f.area - reference).abs() / reference.abs().max(1.);
        assert!(
            error.is_finite() && error <= 1e-10,
            "{:?} {measured:e} {reference:e} {error:e}",
            f.key
        );
        worst = worst.max(error);
    }
    worst
}

fn check_permutation(axes: [usize; 3]) {
    let mut cloud = sites();
    let rows = include_str!("../fixtures/m2c_shared_jitter.bits");
    assert_eq!(rows.lines().count(), cloud.len());
    for (site, line) in cloud.iter_mut().zip(rows.lines()) {
        let coords: Vec<_> = line
            .split_whitespace()
            .map(|x| f64::from_bits(u64::from_str_radix(x, 16).unwrap()))
            .collect();
        let coords: Vec3 = coords.try_into().unwrap();
        site.position = axes.map(|k| coords[k]);
    }
    let motion: BTreeMap<_, _> = cloud.iter().map(|g| (g.id, MESH)).collect();
    let physics = Model3 {
        mean_field: FIELD,
        reference_velocity: REFERENCE,
        ..model()
    };
    let q = Primitive {
        density: 1.,
        pressure: 1.,
        velocity: VELOCITY,
        magnetic: FIELD,
    };
    let conserved = physics.eos.conservative(q).unwrap();
    let mut sim = PeriodicMhd3::new(domain(), &cloud, motion.clone(), physics, |c| {
        Ok(CellState3 {
            conserved: conserved.map(|x| x * c.volume),
            potential: [0.; 3],
            phi: 0.,
        })
    })
    .unwrap();
    let start = sim.geometry().clone();
    let (step, ledger) = sim.step_with_face_ledger(DT).unwrap();
    let end = sim.geometry();
    assert_eq!(ledger.interval(), [0., DT]);
    let mut max_error = 0.0_f64;
    for (g, old) in [(&start, true), (end, false)] {
        assert_eq!(g.faces().len(), ledger.faces().len());
        for f in g.faces() {
            let row = &ledger.faces()[&f.key];
            let sample = if old { row.old } else { row.predictor };
            assert_eq!(sample.area, f.area);
            max_error = max_error.max(rate_error(g, f, sample.rate));
        }
    }
    for stage in [&step.predictor, &step.corrector] {
        assert!(stage.min_pressure > 0. && stage.min_density > 0.);
        assert!(stage.max_gcl_residual <= 1e-12 && stage.solve.true_residual <= 1e-9);
    }
    for actual in sim.primitives() {
        let expected = [1., 1.].into_iter().chain(VELOCITY).chain(FIELD);
        let values = [actual.density, actual.pressure]
            .into_iter()
            .chain(actual.velocity)
            .chain(actual.magnetic);
        for (x, y) in values.zip(expected) {
            assert!((x - y).abs() <= 1e-10);
        }
    }

    // Isolate a real, integrated face entry from the accepted update. Zero
    // averages suppress a second GCL correction when replaying that entry.
    let selected = start
        .faces()
        .iter()
        .find(|f| {
            matches!(f.key, FaceKey3::Interior { lo, hi, .. } if lo != hi)
                && f.normal.iter().all(|x| x.abs() > 0.2)
                && f.area > 1e-3
        })
        .expect("a resolved oblique interface");
    let FaceKey3::Interior { lo, hi, .. } = selected.key else {
        unreachable!()
    };
    let a = prescribed_motion_rates3(&start, &motion, [0.; 3]).unwrap();
    let b = prescribed_motion_rates3(end, &motion, [0.; 3]).unwrap();
    let sweep = SharedSweeps3::heun(&start, &a, end, &b, DT).unwrap();
    let zero = motion.keys().map(|&id| (id, [0.; 8])).collect();
    let mut input: BTreeMap<_, _> = sweep.faces().keys().map(|&key| (key, [0.; 8])).collect();
    let exchange = step.corrector.exchanges[&selected.key];
    assert!(exchange.iter().all(|&x| x.is_finite() && x != 0.));
    input.insert(selected.key, exchange);
    let replay = sweep.exchanges(&input, &zero, Some(&zero)).unwrap();
    assert_eq!(replay.faces[&selected.key], exchange);
    for (id, increment) in replay.cell_increments {
        if id == lo {
            assert_eq!(increment, exchange.map(|x| -x));
        } else if id == hi {
            assert_eq!(increment, exchange);
        } else {
            assert_eq!(increment, [0.; 8]);
        }
    }
    println!(
        "OBLIQUE axes={axes:?} faces={} worst_rate={max_error:.17e} key={:?} exchange={exchange:?}",
        start.faces().len(),
        selected.key
    );
}

#[test]
fn uniform_face_xyz() {
    check_permutation([0, 1, 2]);
}

#[test]
fn uniform_face_xzy() {
    check_permutation([0, 2, 1]);
}

#[test]
fn uniform_face_yxz() {
    check_permutation([1, 0, 2]);
}

#[test]
fn uniform_face_yzx() {
    check_permutation([1, 2, 0]);
}

#[test]
fn uniform_face_zxy() {
    check_permutation([2, 0, 1]);
}

#[test]
fn uniform_face_zyx() {
    check_permutation([2, 1, 0]);
}
