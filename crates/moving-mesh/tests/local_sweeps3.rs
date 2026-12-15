use galaxy_types::{CellId, EntityId};
use mhd_parallel::layout::LocalLayout;
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, generator_endpoints3,
    prescribed_motion_rates3,
    sweeps::{LocalSweeps3, SharedSweeps3, SweepError3},
};
use std::collections::BTreeMap;
use std::num::NonZeroUsize;

fn compare(n: usize, shear: bool) {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let mut velocity = BTreeMap::new();
    let sites: Vec<_> = (0..n.pow(3))
        .map(|i| {
            let id = CellId::new(EntityId::new(u64::MAX, i as u64 + 1));
            let [x, y, z] = [i % n, (i / n) % n, i / (n * n)];
            let axis = if shear { [y, z, x] } else { [x, y, z] };
            velocity.insert(id, axis.map(|j| if j < n / 2 { 0.0625 } else { -0.0625 }));
            Generator3 {
                id,
                position: [x, y, z].map(|k| (k as f64 + 0.5) / n as f64),
                winding: Image3([0, (i % 3) as i64 - 1, -1]),
            }
        })
        .collect();
    let owners = vec![0; sites.len()];
    let dt = 1. / 16.;
    let build = |s: &[Generator3]| {
        HalfSpaceOracle3::build_supported_owned_periodic(domain, s, &owners, &layout, None)
            .unwrap()
            .0
    };
    let a = build(&sites);
    let next = generator_endpoints3(a.geometry(), &velocity, dt).unwrap();
    let b = build(&next);
    let (a, b) = (a.geometry(), b.geometry());
    let r0 = prescribed_motion_rates3(a, &velocity, [0.; 3]).unwrap();
    let r1 = prescribed_motion_rates3(b, &velocity, [0.; 3]).unwrap();
    // The full and local product paths must agree exactly. Independent
    // all-pairs clipping rounds a rectangle via a different arithmetic path.
    // Keep the 6³ all-pairs check on the large campaign, and 3³ in normal CI.
    if n == 3 || (n == 6 && cfg!(feature = "large-geometry-budget")) {
        let independent =
            |s: &[Generator3]| HalfSpaceOracle3::build_supported_periodic(domain, s).unwrap();
        let start = independent(&sites);
        let end = independent(&next);
        let (g, h) = (start.geometry(), end.geometry());
        let w0 = prescribed_motion_rates3(g, &velocity, [0.; 3]).unwrap();
        let w1 = prescribed_motion_rates3(h, &velocity, [0.; 3]).unwrap();
        let mut max_area = 0_f64;
        let mut max_flux = 0_f64;
        let mut max_speed = 0_f64;
        for (u, w, v, z) in [(a, &r0, g, &w0), (b, &r1, h, &w1)] {
            assert_eq!(u.faces().len(), v.faces().len());
            for (j, (f, k)) in u.faces().iter().zip(v.faces()).enumerate() {
                let left = w.face(u.face_ref(j).unwrap()).unwrap();
                let right = z.face(v.face_ref(j).unwrap()).unwrap();
                assert_eq!(f.key, k.key);
                // The exact face speed is the plane midpoint speed for
                // separable axis motion. The independent polygon moment
                // can move its rounded centroid off that plane. Recompute
                // that term from the negative incidence in the other cell.
                let axis = f.normal.iter().position(|v| v.abs() == 1.).unwrap();
                assert_eq!(f.normal, k.normal);
                let l = velocity[&u.cells()[f.left as usize].generator.id][axis];
                let neighbor = f.right.unwrap() as usize;
                let r = velocity[&u.cells()[neighbor].generator.id][axis];
                let analytic = 0.5 * (l + r) * f.normal[axis];
                assert_eq!(left.normal_speed, analytic);
                let shift = v.cells()[neighbor]
                    .incidences
                    .iter()
                    .find(|row| row.face as usize == j && row.sign < 0)
                    .unwrap()
                    .chart_translation;
                let half = -0.5 * shift[axis];
                let skew = k.centroid_offset[axis] - half;
                let rederived = analytic + (0.5 * (l - r) / half.abs()) * skew;
                assert_eq!(right.normal_speed, rederived);
                max_speed = max_speed.max((right.normal_speed - analytic).abs());
                assert_eq!(left.volume_flux, f.area * analytic);
                assert_eq!(right.volume_flux, k.area * rederived);
                max_area = max_area.max((f.area - k.area).abs() / f.area);
                max_flux = max_flux
                    .max((left.volume_flux - right.volume_flux).abs() * dt * sites.len() as f64);
            }
        }
        let mut max_sweep = 0_f64;
        let mut raw_bits = 0;
        for (lhs, rhs) in [
            (
                SharedSweeps3::euler(a, &r0, b, dt),
                SharedSweeps3::euler(g, &w0, h, dt),
            ),
            (
                SharedSweeps3::heun(a, &r0, b, &r1, dt),
                SharedSweeps3::heun(g, &w0, h, &w1, dt),
            ),
        ] {
            let (lhs, rhs) = (lhs.unwrap(), rhs.unwrap());
            assert!(rhs.max_corrected_relative_defect <= 1e-12);
            for (key, f) in lhs.faces() {
                let k = rhs.faces()[key];
                raw_bits += usize::from(f.raw.to_bits() != k.raw.to_bits());
                max_sweep = max_sweep.max(
                    ((f.raw + f.correction) - (k.raw + k.correction)).abs() * sites.len() as f64,
                );
            }
        }
        eprintln!(
            "independent {n} area {max_area:e} speed {max_speed:e} flux {max_flux:e} swept {max_sweep:e} unequal_raw {raw_bits}"
        );
        assert!(max_speed <= 8. * f64::EPSILON * 0.0625);
        assert!(max_area <= 8. * f64::EPSILON && max_flux <= 8. * f64::EPSILON);
        assert!(max_sweep <= 1e-12);
    }
    let local = |s: &[Generator3]| {
        HalfSpaceOracle3::build_local_supported_periodic(domain, s, &owners, &layout, None)
            .unwrap()
            .0
    };
    let first = local(&sites);
    let last = local(&next);
    let v0 = first
        .motion_plan(&owners, &layout)
        .unwrap()
        .apply(&velocity, None)
        .unwrap();
    let plan = last.motion_plan(&owners, &layout).unwrap();
    let v1 = plan.apply(&velocity, None).unwrap();
    let mut changed = velocity.clone();
    changed.get_mut(&sites[0].id).unwrap()[2] += 1.;
    let bad = plan.apply(&changed, None).unwrap();
    assert!(matches!(
        LocalSweeps3::heun(&v0, &bad, dt, &owners, &layout),
        Err(SweepError3::ChangedTrajectory)
    ));
    assert!(LocalSweeps3::heun(&v0, &v1, dt, &owners[1..], &layout).is_err());
    assert!(LocalSweeps3::euler(&v0, &last, 0., &owners, &layout).is_err());
    for predictor in [true, false] {
        let control = if predictor {
            SharedSweeps3::euler(a, &r0, b, dt)
        } else {
            SharedSweeps3::heun(a, &r0, b, &r1, dt)
        }
        .unwrap();
        let actual = if predictor {
            LocalSweeps3::euler(&v0, &last, dt, &owners, &layout)
        } else {
            LocalSweeps3::heun(&v0, &v1, dt, &owners, &layout)
        }
        .unwrap();
        if !predictor {
            let borrowed =
                LocalSweeps3::heun_incident(a, &r0, b, &r1, dt, &owners, &layout).unwrap();
            assert!(LocalSweeps3::heun_incident(a, &r1, b, &r0, dt, &owners, &layout).is_err());
            assert!(
                LocalSweeps3::heun_incident(a, &r0, b, &r1, dt, &owners[1..], &layout).is_err()
            );
            assert_eq!(borrowed.faces().len(), actual.faces().len());
            for ((k, x), (l, y)) in borrowed.faces().zip(actual.faces()) {
                assert_eq!(k, l);
                assert_eq!(borrowed.endpoint_faces(k), actual.endpoint_faces(k));
                assert_eq!(x.raw.to_bits(), y.raw.to_bits());
                assert_eq!(x.weight.to_bits(), y.weight.to_bits());
                assert_eq!(x.correction.to_bits(), y.correction.to_bits());
            }
        }
        assert_eq!(actual.component.anchor, sites[0].id);
        assert_eq!(actual.component.count, sites.len());
        assert_eq!(actual.faces().len(), control.faces().len());
        assert!(actual.max_corrected_relative_defect <= 1e-12);
        if shear {
            assert!(control.endpoint_faces().iter().any(|e| e[0].is_none()));
        }
        let mut physical = BTreeMap::new();
        for (i, (k, row)) in actual.faces().enumerate() {
            let expected = control.faces()[k];
            assert_eq!(actual.endpoint_faces(k), Some(control.endpoint_faces()[i]));
            assert_eq!(row.raw.to_bits(), expected.raw.to_bits());
            assert_eq!(row.weight.to_bits(), expected.weight.to_bits());
            if sites.len() <= 128 {
                assert_eq!(row.correction.to_bits(), expected.correction.to_bits());
            }
            assert!((row.correction - expected.correction).abs() <= 1e-12 / sites.len() as f64);
            physical.insert(*k, [-row.raw, i as f64 / 2048.]);
        }
        let values: BTreeMap<_, _> = sites
            .iter()
            .enumerate()
            .map(|(i, g)| (g.id, [1., i as f64 / 256.]))
            .collect();
        let provisional: BTreeMap<_, _> = sites.iter().map(|g| (g.id, [1., -1.])).collect();
        let predicted = (!predictor).then_some(&provisional);
        assert!(
            actual
                .exchanges(&BTreeMap::new(), &values, predicted)
                .is_err()
        );
        assert!(
            actual
                .exchanges(
                    &physical,
                    &values,
                    if predictor { Some(&provisional) } else { None }
                )
                .is_err()
        );
        let oracle = control.exchanges(&physical, &values, predicted).unwrap();
        let output = actual.exchanges(&physical, &values, predicted).unwrap();
        for (u, v) in a.cells().iter().zip(b.cells()) {
            let id = u.generator.id;
            let dq = output.cell_increments[&id];
            assert!((u.volume + dq[0] - v.volume).abs() <= 1.01e-12 * u.volume.max(v.volume));
            assert!((dq[1] - oracle.cell_increments[&id][1]).abs() <= 1e-12);
            if n == 1 {
                assert_eq!(dq, [0.; 2]);
            }
        }
    }
}

#[test]
fn periodic_self_images_contribute_no_exchange() {
    compare(1, false);
}
#[test]
fn changing_product_faces_reproduce_dense_reference() {
    compare(4, true);
}
#[test]
fn moving_cartesian_planes_use_distributed_iterative_path() {
    compare(6, false);
}

#[test]
fn non_dyadic_face_areas_are_checked_against_independent_clips() {
    compare(3, false);
}
