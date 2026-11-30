use super::{domain, sites};
use mhd_core::cross;
use mhd_vector_pot::{moving3::kinematic::*, operators3::SharedFaceCurl3};
use moving_mesh::three_d::{fit::SampleKey3, operator_mesh::CellId, *};
use std::collections::BTreeMap;

fn model() -> PrescribedFlow3 {
    PrescribedFlow3 {
        velocity: [1., 0.5, -0.25],
        reference_velocity: [1., 0.5, -0.25],
        mean_field: [0.25, -0.125, 0.5],
    }
}

fn stage(g: &ValidatedGeometry3, velocity: Vec3, m: PrescribedFlow3) -> KinematicStage3 {
    let rates: Vec<_> = g
        .cells()
        .iter()
        .map(|c| (c.generator.id, velocity))
        .collect();
    KinematicStage3::from_curl(SharedFaceCurl3::from_validated(g).unwrap(), &rates, m).unwrap()
}

fn initial(s: &KinematicStage3) -> Vec<Vec3> {
    s.mesh()
        .cells()
        .iter()
        .map(|cell| {
            let [x, y, z] = cell.centroid.map(|p| (std::f64::consts::TAU * p).sin());
            [y * z, z * x, x * y]
        })
        .collect()
}

fn different(a: &[Vec3], b: &[Vec3]) -> f64 {
    a.iter()
        .flatten()
        .zip(b.iter().flatten())
        .map(|(a, b)| (a - b).abs())
        .fold(0., f64::max)
}

#[test]
fn quadratic_face_reproduces_the_local_quadratic_rate_on_unequal_cells() {
    check_quadratic_rate_on_unequal_cells(KinematicDonor3::QuadraticFace);
}

#[test]
fn compact_upwind_point_reproduces_the_local_quadratic_rate_on_unequal_cells() {
    check_quadratic_rate_on_unequal_cells(KinematicDonor3::CompactUpwindPoint);
}

#[test]
fn blended_upwind_point_reproduces_the_local_quadratic_rate_on_unequal_cells() {
    check_quadratic_rate_on_unequal_cells(KinematicDonor3::BlendedUpwindPoint);
}

#[test]
fn low_dissipation_point_reproduces_the_local_quadratic_rate_on_unequal_cells() {
    check_quadratic_rate_on_unequal_cells(KinematicDonor3::LowDissipationPoint);
}

fn check_quadratic_rate_on_unequal_cells(donor: KinematicDonor3) {
    let axes = [
        [0.054, 0.162, 0.285, 0.414, 0.553, 0.693, 0.813, 0.936],
        [0.071, 0.219, 0.343, 0.449, 0.566, 0.711, 0.826, 0.958],
        [0.039, 0.207, 0.324, 0.474, 0.591, 0.714, 0.861, 0.963],
    ];
    let sites: Vec<_> = (0..512)
        .map(|i| Generator3 {
            id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
            position: [axes[0][i % 8], axes[1][(i / 8) % 8], axes[2][i / 64]],
            winding: Image3::ZERO,
        })
        .collect();
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites)
        .unwrap()
        .unwrap();
    let flow = model();
    let w = [-0.125, 0.25, 0.125];
    let op = stage(g.geometry(), w, flow).with_donor(donor);
    let a: Vec<_> = op
        .mesh()
        .cells()
        .iter()
        .map(|cell| {
            let [x, y, z] = cell.centroid;
            let p = 4. * x + y - 2. * z + 0.5 * y * z + 0.25 * x * y + 0.125 * x * x;
            [p, -2. * p, 0.25 * p + 3.]
        })
        .collect();
    let center = sites[4 + 8 * 4 + 64 * 4].id;
    let i = op
        .mesh()
        .cells()
        .iter()
        .position(|c| c.id == center)
        .unwrap();
    let [x, y, z] = op.mesh().cells()[i].centroid;
    let relative = std::array::from_fn(|j| w[j] - flow.velocity[j]);
    let rate = mhd_core::dot(
        relative,
        [
            4. + 0.25 * y + 0.25 * x,
            1. + 0.5 * z + 0.25 * x,
            -2. + 0.5 * y,
        ],
    );
    let dt = 1. / 2048.;
    let step = op.heun_step(&op, &a, dt).unwrap();
    for (k, exact) in [rate, -2. * rate, 0.25 * rate].into_iter().enumerate() {
        let observed = (step.predictor[i][k] - a[i][k]) / dt;
        assert!(
            (observed - exact).abs() < 5e-12,
            "{observed} versus {exact}"
        );
    }
}

#[test]
fn quadratic_face_retains_boost_covariance_and_separates_rigid_gauge_motion() {
    check_face_transport_under_boost_and_rigid_motion(KinematicDonor3::QuadraticFace);
}

#[test]
fn compact_upwind_point_retains_boost_covariance_and_separates_rigid_gauge_motion() {
    check_face_transport_under_boost_and_rigid_motion(KinematicDonor3::CompactUpwindPoint);
}

#[test]
fn blended_upwind_point_retains_boost_covariance_and_separates_rigid_gauge_motion() {
    check_face_transport_under_boost_and_rigid_motion(KinematicDonor3::BlendedUpwindPoint);
}

#[test]
fn low_dissipation_point_retains_boost_covariance_and_separates_rigid_gauge_motion() {
    check_face_transport_under_boost_and_rigid_motion(KinematicDonor3::LowDissipationPoint);
}

fn check_face_transport_under_boost_and_rigid_motion(donor: KinematicDonor3) {
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let flow = model();
    let w = [-0.125, 0.25, 0.125];
    let shift = |v: Vec3| [v[0] + 2., v[1] - 1., v[2] + 0.5];
    let build = |w, flow| stage(g.geometry(), w, flow).with_donor(donor);
    let op = build(w, flow);
    let other = build(
        shift(w),
        PrescribedFlow3 {
            velocity: shift(flow.velocity),
            reference_velocity: shift(flow.reference_velocity),
            ..flow
        },
    );
    let a = initial(&op);
    let dt = 1. / 512.;
    let step = op.heun_step(&op, &a, dt).unwrap();
    let boosted = other.heun_step(&other, &a, dt).unwrap();
    assert_eq!(step.predictor, boosted.predictor);
    assert_eq!(step.potential, boosted.potential);
    assert!(different(&a, &step.potential) > 1e-8);

    let rigid = build(flow.velocity, flow);
    let rigid_step = rigid.heun_step(&rigid, &a, 1.).unwrap();
    assert_eq!(rigid_step.predictor, a);
    assert_eq!(rigid_step.potential, a);
    assert_eq!(
        rigid_step.gauge_increment,
        cross(flow.velocity, flow.mean_field)
    );
    let baseline = stage(g.geometry(), flow.velocity, flow);
    assert!(baseline.heun_step(&rigid, &a, dt).is_err());
}

#[test]
fn compact_upwind_point_uses_the_cubic_exact_stencil_for_both_flow_signs() {
    check_cubic_stencil_for_both_flow_signs(KinematicDonor3::CompactUpwindPoint);
}

#[test]
fn blended_upwind_point_uses_the_cubic_exact_stencil_for_both_flow_signs() {
    check_cubic_stencil_for_both_flow_signs(KinematicDonor3::BlendedUpwindPoint);
}

#[test]
fn low_dissipation_point_has_one_thirty_second_upwind_damping_for_both_flow_signs() {
    let h: f64 = 1. / 8.;
    // For a quartic the centered stencil is exact and the extra rate is
    // -|v| sigma h^3 p'''' / 12. Here p'''' = 6 and |v| = 1.
    check_uniform_point_stencil(
        KinematicDonor3::LowDissipationPoint,
        |x| 3. * x + 0.25 * x.powi(4),
        |sign, x| -sign * (3. + x.powi(3)) - h.powi(3) / 64.,
    );
}

fn check_cubic_stencil_for_both_flow_signs(donor: KinematicDonor3) {
    check_uniform_point_stencil(
        donor,
        |x| 3. * x + 0.25 * x.powi(3),
        |sign, x| -sign * (3. + 0.75 * x * x),
    );
}

fn check_uniform_point_stencil(
    donor: KinematicDonor3,
    sample: impl Fn(f64) -> f64,
    expected_rate: impl Fn(f64, f64) -> f64,
) {
    let sites: Vec<_> = (0..512)
        .map(|i| Generator3 {
            id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
            position: [i % 8, (i / 8) % 8, i / 64].map(|j| (2 * j + 1) as f64 / 16.),
            winding: Image3::ZERO,
        })
        .collect();
    let geometry = HalfSpaceOracle3::try_supported_product(domain(), &sites)
        .unwrap()
        .unwrap();
    let center = sites[4 + 8 * 4 + 64 * 4].id;
    let dt = 1. / 2048.;
    for sign in [-1., 1.] {
        let velocity = [sign, 0., 0.];
        let flow = PrescribedFlow3 {
            velocity,
            reference_velocity: velocity,
            ..model()
        };
        let op = stage(geometry.geometry(), [0.; 3], flow).with_donor(donor);
        let a: Vec<_> = op
            .mesh()
            .cells()
            .iter()
            .map(|c| {
                let p = sample(c.centroid[0]);
                [p, -p, 2. * p]
            })
            .collect();
        let i = op
            .mesh()
            .cells()
            .iter()
            .position(|c| c.id == center)
            .unwrap();
        let x = op.mesh().cells()[i].centroid[0];
        let rate = expected_rate(sign, x);
        let evaluated = op.potential_rate(&a).unwrap();
        let step = op.heun_step(&op, &a, dt).unwrap();
        for (k, exact) in [rate, -rate, 2. * rate].into_iter().enumerate() {
            assert!((evaluated[i][k] - exact).abs() < 5e-12);
            let observed = (step.predictor[i][k] - a[i][k]) / dt;
            assert!(
                (observed - exact).abs() < 5e-12,
                "{sign}: {observed} versus {exact}"
            );
        }
    }
}

#[test]
fn compact_donor_advances_a_distinct_field_and_respects_a_joint_velocity_boost() {
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let flow = model();
    let w = [-0.125, 0.25, 0.125];
    let boost = [2., -1., 0.5];
    let shift = |v: Vec3| std::array::from_fn(|i| v[i] + boost[i]);
    let original = stage(g.geometry(), w, flow);
    let compact =
        stage(g.geometry(), w, flow).with_donor(KinematicDonor3::CompactCurvatureCorrected);
    let boosted = stage(
        g.geometry(),
        shift(w),
        PrescribedFlow3 {
            velocity: shift(flow.velocity),
            reference_velocity: shift(flow.reference_velocity),
            ..flow
        },
    )
    .with_donor(KinematicDonor3::CompactCurvatureCorrected);
    let a = initial(&original);
    let dt = 1. / 512.;
    let baseline = original.heun_step(&original, &a, dt).unwrap();
    let candidate = compact.heun_step(&compact, &a, dt).unwrap();
    let other = boosted.heun_step(&boosted, &a, dt).unwrap();
    assert_eq!(original.timestep_limit(), compact.timestep_limit());
    assert_eq!(candidate.predictor, other.predictor);
    assert_eq!(candidate.potential, other.potential);
    assert!(different(&candidate.predictor, &baseline.predictor) > 1e-8);
    assert!(different(&candidate.potential, &baseline.potential) > 1e-8);
    assert_eq!(
        compact.magnetic(&a).unwrap(),
        original.magnetic(&a).unwrap()
    );
}

#[test]
fn compact_rigid_transport_preserves_the_field_and_rejects_mixed_endpoint_profiles() {
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let flow = model();
    let original = stage(g.geometry(), flow.velocity, flow);
    let compact = stage(g.geometry(), flow.velocity, flow)
        .with_donor(KinematicDonor3::CompactCurvatureCorrected);
    let a = initial(&original);
    let step = compact.heun_step(&compact, &a, 1.).unwrap();
    assert_eq!(step.predictor, a);
    assert_eq!(step.potential, a);
    assert_eq!(step.gauge_increment, cross(flow.velocity, flow.mean_field));
    assert_eq!(
        compact.magnetic(&step.potential).unwrap(),
        original.magnetic(&a).unwrap()
    );
    assert!(original.heun_step(&compact, &a, 1.).is_err());
    assert!(compact.heun_step(&original, &a, 1.).is_err());
}

#[test]
fn rigid_nonuniform_cells_preserve_all_potentials_and_magnetic_components_over_one_box() {
    let m = model();
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let op = stage(g.geometry(), m.velocity, m);
    let a = initial(&op);
    assert!(op.timestep_limit().is_infinite());
    let step = op.heun_step(&op, &a, 1.).unwrap();
    assert_eq!(step.predictor, a);
    assert_eq!(step.potential, a);
    assert_eq!(step.gauge_increment, cross(m.velocity, m.mean_field));
    assert_eq!(
        op.magnetic(&step.potential).unwrap(),
        op.magnetic(&a).unwrap()
    );
}

#[test]
fn frame_offset_and_harmonic_source_give_the_complete_uniform_electric_source() {
    let mut m = model();
    m.reference_velocity = [0.25, -0.125, 0.5];
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let op = stage(g.geometry(), [0.; 3], m);
    let a = vec![[0.5, -0.25, 0.125]; op.mesh().cells().len()];
    let dt = 1. / 512.;
    let result = op.heun_step(&op, &a, dt).unwrap();
    for (&pred, &end) in result.predictor.iter().zip(&result.potential) {
        let expected = cross(m.velocity, m.mean_field);
        assert_eq!(pred, end);
        for i in 0..3 {
            assert_eq!(
                end[i] + result.gauge_increment[i],
                a[0][i] + dt * expected[i]
            );
        }
    }
    assert!(op.magnetic(&result.potential).unwrap().iter().all(|b| {
        b.iter()
            .zip(m.mean_field)
            .all(|(&x, y)| (x - y).abs() < 1e-13)
    }));
}

#[test]
fn an_independent_joint_velocity_boost_preserves_the_reduced_transport_update() {
    let m = model();
    let boost = [2., -1., 0.5];
    let add = |x: Vec3, y: Vec3| std::array::from_fn(|i| x[i] + y[i]);
    let w = [-0.125, 0.25, 0.125];
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let base = stage(g.geometry(), w, m);
    let boosted = stage(
        g.geometry(),
        add(w, boost),
        PrescribedFlow3 {
            velocity: add(m.velocity, boost),
            reference_velocity: add(m.reference_velocity, boost),
            ..m
        },
    );
    let a = initial(&base);
    let dt = 1. / 512.;
    let first = base.heun_step(&base, &a, dt).unwrap();
    let second = boosted.heun_step(&boosted, &a, dt).unwrap();
    assert_eq!(base.timestep_limit(), boosted.timestep_limit());
    assert_eq!(first.predictor, second.predictor);
    assert_eq!(first.potential, second.potential);
    assert!(different(&first.potential, &a) > 1e-5);
    for (i, delta) in cross(boost, m.mean_field).iter().enumerate() {
        assert_eq!(
            second.gauge_increment[i] - first.gauge_increment[i],
            dt * delta
        );
    }
}

#[test]
fn nonrigid_step_uses_actual_centroid_motion_and_reevaluates_the_endpoint() {
    let m = model();
    let s = sites();
    let dt = 1. / 128.;
    let velocity: BTreeMap<CellId, Vec3> = s
        .iter()
        .map(|p| (p.id, p.position.map(|v| 0.375 * (v - 0.5))))
        .collect();
    let displaced: Vec<_> = s
        .iter()
        .map(|p| Generator3 {
            position: std::array::from_fn(|i| p.position[i] + dt * velocity[&p.id][i]),
            ..*p
        })
        .collect();
    let g = HalfSpaceOracle3::try_supported_product(domain(), &s)
        .unwrap()
        .unwrap();
    let h = HalfSpaceOracle3::try_supported_product(domain(), &displaced)
        .unwrap()
        .unwrap();
    let old = KinematicStage3::from_geometry(g.geometry(), &velocity, m).unwrap();
    let new = KinematicStage3::from_geometry(h.geometry(), &velocity, m).unwrap();
    let a = initial(&old);
    let accepted = old.heun_step(&new, &a, dt).unwrap();
    let stale = old.heun_step(&old, &a, dt).unwrap();
    assert_eq!(accepted.predictor, stale.predictor);
    assert!(different(&accepted.potential, &stale.potential) > 1e-8);
    let raw: Vec<_> = velocity.iter().map(|(&id, &w)| (id, w)).collect();
    let generator_rates = KinematicStage3::from_curl(
        SharedFaceCurl3::from_validated(g.geometry()).unwrap(),
        &raw,
        m,
    )
    .unwrap();
    let wrong = generator_rates.heun_step(&new, &a, dt).unwrap();
    assert!(different(&accepted.predictor, &wrong.predictor) > 1e-6);
    let field = new.magnetic(&accepted.potential).unwrap();
    for (k, b0) in m.mean_field.iter().enumerate() {
        let actual: f64 = new
            .mesh()
            .cells()
            .iter()
            .zip(&field)
            .map(|(c, b)| c.volume * b[k])
            .sum();
        assert!((actual - b0).abs() < 1e-12);
    }
}

#[test]
fn incompatible_endpoint_and_invalid_input_are_rejected_before_an_update() {
    let m = model();
    let g = HalfSpaceOracle3::try_supported_product(domain(), &sites())
        .unwrap()
        .unwrap();
    let slow = stage(g.geometry(), m.velocity, m);
    let fast = stage(g.geometry(), [-4.; 3], m);
    let a = initial(&slow);
    let other = stage(
        g.geometry(),
        m.velocity,
        PrescribedFlow3 {
            mean_field: [0.; 3],
            ..m
        },
    );
    assert!(slow.heun_step(&other, &a, 1. / 512.).is_err());
    assert!(
        slow.heun_step(&fast, &a, fast.timestep_limit() * 1.01)
            .is_err()
    );
    assert!(slow.heun_step(&slow, &a[..a.len() - 1], 1.).is_err());
    let mut invalid = a.clone();
    invalid[3][1] = f64::NAN;
    assert!(slow.heun_step(&slow, &invalid, 1.).is_err());
    for dt in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(slow.heun_step(&slow, &a, dt).is_err());
    }
    let mut permuted: Vec<_> = g
        .geometry()
        .cells()
        .iter()
        .map(|c| (c.generator.id, [0.; 3]))
        .collect();
    permuted.swap(0, 1);
    assert!(
        KinematicStage3::from_curl(
            SharedFaceCurl3::from_validated(g.geometry()).unwrap(),
            &permuted,
            m
        )
        .is_err()
    );
    assert_eq!(slow.heun_step(&slow, &a, 1.).unwrap().potential, a);
}
