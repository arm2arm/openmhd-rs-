use super::super::super::{ShortGas, short_gas::one_image};
use super::*;

const BUDGET: usize = 2_000_000_000;
const TOL: [f64; 2] = [2e-6, 2e-8];

fn shells() -> [f64; 4] {
    let angles = [4. * PI, 2. * PI, 8. / 3., 1.];
    from_fn(|j| -G * angles[j] * moment(j as i32 + 2) / (j + 3) as f64)
}

fn overlap() -> [f64; 4] {
    let [a, b, c, d] = shells();
    [a - 3. * b + 3. * c - d, b - 2. * c + d, c - d, d]
}

#[test]
fn same_cell_and_positive_images_match_cube_overlap() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let [a, b, c, _] = shells();
    let f = -0.5 * (a - 2. * b + c);
    for (depth, &tol) in TOL.iter().enumerate() {
        for (q, u) in overlap().into_iter().enumerate() {
            let offset = from_fn(|k| if k < q { 1. } else { 0. });
            let (v, count) = one_image(&pm, &g, offset, depth).unwrap();
            let [value, x, y, z] = v.map(|v| G * v);
            let expected = u / (1 << q) as f64;
            eprintln!(
                "GAS_IMAGE {depth} {q} {count} {value:.16e} {expected:.16e} {x:.16e} {y:.16e} {z:.16e} {f:.16e}"
            );
            assert!((value - expected).abs() < tol);
            if q == 1 {
                assert!(x > 0. && (x - f).abs() < tol && y.abs() < tol && z.abs() < tol);
            }
            if q == 0 {
                assert!(x.abs() < tol && y.abs() < tol && z.abs() < tol);
            }
        }
    }
}

#[test]
fn force_is_derivative_of_rigid_face_separation() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let sample = |d| one_image(&pm, &g, [1. + d, 0., 0.], 1).unwrap().0;
    let h = 1e-5;
    let f = G * sample(0.)[1];
    let slope = G * (sample(h)[0] - sample(-h)[0]) / (2. * h);
    eprintln!("GAS_DERIVATIVE {f:.16e} {slope:.16e}");
    assert!(f > 0. && (slope - f).abs() < 2e-6);
}

fn closure(v: &ShortGas, m: &[f64]) {
    check(
        v.energy,
        0.5 * m.iter().zip(&v.potential).map(|(m, x)| m * x).sum::<f64>(),
    );
    for k in 0..3 {
        check(
            m.iter().zip(&v.acceleration).map(|(m, a)| m * a[k]).sum(),
            0.,
        );
    }
}

fn difference(a: &ShortGas, b: &ShortGas) -> f64 {
    let x = a.potential.iter().chain(a.acceleration.iter().flatten());
    let y = b.potential.iter().chain(b.acceleration.iter().flatten());
    x.zip(y)
        .map(|(x, y)| (x - y).abs())
        .fold((a.energy - b.energy).abs(), f64::max)
}

#[test]
#[ignore = "full double-volume cube campaign, run separately with --release --ignored"]
fn full_periodic_cubes_match_overlap_at_both_levels() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let u = overlap();
    for (depth, &tol) in TOL.iter().enumerate() {
        for (label, m) in [("uniform", [1.; 8]), ("unequal", MASS)] {
            let v = map.short_gas(&g, &m, G, depth as u32, BUDGET).unwrap();
            let potential: [f64; 8] = from_fn(|i| {
                m.iter()
                    .enumerate()
                    .map(|(j, m)| m * u[(i ^ j).count_ones() as usize])
                    .sum()
            });
            let expected = 0.5 * m.iter().zip(potential).map(|(m, y)| m * y).sum::<f64>();
            let error = v
                .potential
                .iter()
                .zip(potential)
                .map(|(a, b)| (a - b).abs())
                .fold(0., f64::max);
            let force = v
                .acceleration
                .iter()
                .flatten()
                .map(|a| a.abs())
                .fold(0., f64::max);
            eprintln!(
                "GAS_PERIODIC {depth} {label} {} {:.16e} {expected:.16e} {error:.16e} {force:.16e}",
                v.evaluations, v.energy
            );
            if label == "uniform" {
                check(expected, 4. * shells()[0]);
            }
            assert!((v.energy - expected).abs() < tol && error < tol && force < tol);
            closure(&v, &m);
        }
    }
}

#[test]
#[ignore = "non-cubic periodic double-volume campaign, run separately with --release --ignored"]
fn irregular_translation_refinement_and_mass_derivative() {
    let pm = mesh();
    let run = |shift: Vec3, level: u32, delta: f64, uniform: bool| {
        let (domain, mut sites) = fixture(2, 0.043, shift);
        sites.truncate(3);
        let g = HalfSpaceOracle3::build(domain, &sites).unwrap();
        let m = if uniform {
            g.cells().iter().map(|c| c.volume).collect::<Vec<_>>()
        } else {
            vec![0.31, 0.61 + delta, 0.39]
        };
        let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
        let v = map.short_gas(&g, &m, G, level, BUDGET).unwrap();
        closure(&v, &m);
        let force = v
            .acceleration
            .iter()
            .flatten()
            .map(|x| x.abs())
            .fold(0., f64::max);
        eprintln!(
            "GAS_IRREGULAR {shift:?} {level} {delta} {uniform} {} {:.16e} {force:.16e}",
            v.evaluations, v.energy
        );
        if uniform {
            let phi = shells()[0];
            assert!(force < 2e-6 && (v.energy - 4. * phi).abs() < 2e-6);
            assert!(v.potential.iter().all(|u| (u - phi).abs() < 2e-6));
        } else {
            assert!(force > 1e-6);
        }
        v
    };
    run([0.; 3], 0, 0., true);
    let v = run([0.; 3], 0, 0., false);
    let shifted = run([2.25, -0.5, -1.25], 0, 0., false);
    let fine = run([0.; 3], 1, 0., false);
    let h = 1e-5;
    let derivative =
        (run([0.; 3], 0, h, false).energy - run([0.; 3], 0, -h, false).energy) / (2. * h);
    let changes = [
        difference(&v, &shifted),
        difference(&v, &fine),
        (derivative - v.potential[1]).abs(),
    ];
    eprintln!("GAS_CHANGE {changes:?}");
    assert!(changes.iter().all(|x| *x < 2e-6));
}

#[test]
fn invalid_inputs_and_budget_rejected_without_work() {
    let pm = mesh();
    let g = geometry(1, 0., [0.; 3]);
    let other = geometry(1, 0., [0.2; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let plain = ParticleMesh::new(4, 2.).unwrap();
    let wrong = plain.volume_cic(&g, LIMIT).unwrap();
    assert!(wrong.short_gas(&g, &[1.], G, 0, BUDGET).is_err());
    assert!(map.short_gas(&other, &[1.], G, 0, BUDGET).is_err());
    assert!(map.short_gas(&g, &[], G, 0, BUDGET).is_err());
    for x in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(map.short_gas(&g, &[x], G, 0, BUDGET).is_err());
        assert!(map.short_gas(&g, &[1.], x, 0, BUDGET).is_err());
    }
    for (depth, limit) in [
        (0, 0),
        (0, 1000),
        (u32::MAX, BUDGET),
        (usize::BITS - 1, usize::MAX),
    ] {
        assert_eq!(
            map.short_gas(&g, &[1.], G, depth, limit),
            Err(Error::Allocation)
        );
    }
}

#[test]
#[ignore = "periodic double-volume budget replay, run separately with --release --ignored"]
fn periodic_self_binding_keeps_half_energy_and_retries() {
    let pm = mesh();
    let g = geometry(1, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let run = |m, n| map.short_gas(&g, &[m], G, 0, n);
    let v = run(8., BUDGET).unwrap();
    let count = v.evaluations;
    let expected = 4. * shells()[0];
    eprintln!("GAS_BUDGET {count} {:.16e} {expected:.16e}", v.energy);
    assert!((v.energy - expected).abs() < 2e-6);
    check(v.energy, 4. * v.potential[0]);
    assert_eq!(v.acceleration, [[0.; 3]]);
    assert_eq!(run(8., count - 1), Err(Error::Allocation));
    assert_eq!(
        run(1e160, count),
        Err(Error::Nonrepresentable("short gas binding"))
    );
    assert_eq!(run(8., count).unwrap(), v);
}
