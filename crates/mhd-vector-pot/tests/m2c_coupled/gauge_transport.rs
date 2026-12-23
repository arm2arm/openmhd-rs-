use super::{domain, flow, init, model, sites};
use mhd_core::{cross, dot};
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, FaceReconstruction3, InductionCorrection3,
    MagneticReconstruction3, PeriodicMhd3,
};
use mhd_vector_pot::operators3::SharedFaceCurl3;
use moving_mesh::three_d::{
    Vec3,
    fit::FitOrder3,
    operator_mesh::{MeshFit3, MetricRadius3, MetricSupport3, OperatorMesh3},
};
use std::f64::consts::{PI, TAU};

const TOLERANCE: f64 = 2e-13;

fn gradient(stencil: &MeshFit3, value: impl Fn(usize) -> f64) -> Vec3 {
    let baseline = value(stencil.owners[0]);
    std::array::from_fn(|axis| {
        stencil.fit.coefficients()[axis + 1]
            .iter()
            .zip(&stencil.owners)
            .map(|(&coefficient, &owner)| coefficient * (value(owner) - baseline))
            .sum()
    })
}

fn radius(volume: f64) -> f64 {
    (3. * volume / (4. * PI)).cbrt()
}

fn predictor_sound_speed_squared(state: &CellState3, b: Vec3, volume: f64) -> f64 {
    let [mass, px, py, pz, energy] = state.conserved;
    let density = mass / volume;
    let velocity = [px, py, pz].map(|p| p / mass);
    let pressure =
        (5. / 3. - 1.) * (energy / volume - 0.5 * (density * dot(velocity, velocity) + dot(b, b)));
    assert!(pressure > 0. && density > 0.);
    (5. / 3.) * pressure / density
}

fn stencil(
    mesh: &OperatorMesh3,
    metric: &MetricSupport3<'_>,
    owner: usize,
    magnetic: MagneticReconstruction3,
) -> MeshFit3 {
    match magnetic {
        MagneticReconstruction3::Topological => mesh.fit(owner, FitOrder3::Quadratic).unwrap(),
        MagneticReconstruction3::PeriodicMetric
        | MagneticReconstruction3::PeriodicMetricCompact => metric.fit(owner).unwrap(),
        MagneticReconstruction3::PeriodicMetricCubic
        | MagneticReconstruction3::PeriodicMetricCubicWide => unreachable!("quadratic control"),
    }
}

fn check(magnetic: MagneticReconstruction3, dt: f64, amplitude: f64) {
    check_methods(
        CoupledMethods3 {
            magnetic,
            ..CoupledMethods3::default()
        },
        dt,
        amplitude,
    );
}

fn check_methods(methods: CoupledMethods3, dt: f64, amplitude: f64) {
    let magnetic = methods.magnetic;
    let seeds = sites();
    let gas = model();
    let mut evolved = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &seeds,
        flow(&seeds),
        gas,
        methods,
        |geometry, reference| {
            let cell = geometry.cell(reference)?;
            let [x, y, z] =
                std::array::from_fn(|k| cell.generator.position[k] + cell.centroid_offset[k]);
            let state = init(cell)?;
            Ok(CellState3 {
                phi: amplitude
                    * ((TAU * (x + y)).sin() + 0.5 * (TAU * (y - z)).cos()
                        - 0.25 * (TAU * (x + 2. * z)).sin()),
                ..state
            })
        },
    )
    .unwrap();
    let control = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &seeds,
        flow(&seeds),
        gas,
        methods,
        |geometry, reference| init(geometry.cell(reference)?),
    )
    .unwrap();
    let before = evolved.cells().to_vec();
    let start = OperatorMesh3::from_validated(evolved.geometry()).unwrap();
    let width = if magnetic == MagneticReconstruction3::PeriodicMetricCompact {
        MetricRadius3::TwoAndAHalfWidths
    } else {
        MetricRadius3::FourWidths
    };
    let initial_fits = MetricSupport3::with_radius(&start, width).unwrap();

    // The two stages share A, gas and the guide field. The recorded
    // magnetic source difference must equal the face curl of the cleaning
    // gradient reconstructed from the initial scalar samples.
    let raw = evolved.induction_donor_diagnostics().unwrap();
    let zero = control.induction_donor_diagnostics().unwrap();
    let curl = match magnetic {
        MagneticReconstruction3::Topological => SharedFaceCurl3::from_validated(evolved.geometry()),
        MagneticReconstruction3::PeriodicMetric => {
            SharedFaceCurl3::from_validated_metric(evolved.geometry())
        }
        MagneticReconstruction3::PeriodicMetricCompact => {
            SharedFaceCurl3::from_validated_metric_radius(evolved.geometry(), width)
        }
        MagneticReconstruction3::PeriodicMetricCubic
        | MagneticReconstruction3::PeriodicMetricCubicWide => unreachable!("quadratic control"),
    }
    .unwrap();
    let alternate = match magnetic {
        MagneticReconstruction3::Topological => MagneticReconstruction3::PeriodicMetric,
        MagneticReconstruction3::PeriodicMetric
        | MagneticReconstruction3::PeriodicMetricCompact => MagneticReconstruction3::Topological,
        MagneticReconstruction3::PeriodicMetricCubic
        | MagneticReconstruction3::PeriodicMetricCubicWide => unreachable!("quadratic control"),
    };
    let gradient_field = |method| {
        (0..before.len())
            .map(|i| {
                gradient(&stencil(&start, &initial_fits, i, method), |j| {
                    before[j].phi
                })
            })
            .collect::<Vec<_>>()
    };
    let cleaning_gradient = gradient_field(magnetic);
    let gradient_signal = cleaning_gradient
        .iter()
        .flatten()
        .map(|v| v.abs())
        .fold(0., f64::max);
    let expected_curl = curl.apply(&cleaning_gradient).unwrap();
    let alternate_curl = curl.apply(&gradient_field(alternate)).unwrap();

    let mut curl_error = 0.0_f64;
    let mut curl_signal = 0.0_f64;
    let mut wrong_stencil_error = 0.0_f64;
    let observed = raw
        .guide_cleaning
        .iter()
        .zip(&zero.guide_cleaning)
        .flat_map(|(a, b)| a.iter().zip(b).map(|(a, b)| a - b));
    for ((measured, expected), wrong) in observed
        .zip(expected_curl.into_iter().flatten())
        .zip(alternate_curl.into_iter().flatten())
    {
        curl_error = curl_error.max((measured - expected).abs());
        curl_signal = curl_signal.max(expected.abs());
        wrong_stencil_error = wrong_stencil_error.max((measured - wrong).abs());
    }

    assert!(evolved.gauge_rates(f64::NAN, None).is_err());
    let baseline = evolved.gauge_rates(dt, None).unwrap();
    let direct = evolved.induction_rate_diagnostics().unwrap();
    let (first, opening) = evolved.gauge_and_screen_rates(dt, None).unwrap();
    let (report, mut predicted) = evolved.step_with_predictor(dt).unwrap();
    let (second, incoming) = evolved
        .gauge_and_screen_rates(dt, Some(&predicted))
        .unwrap();
    assert_eq!(opening.len(), before.len());
    assert_eq!(incoming.len(), before.len());
    assert_eq!(first.len(), before.len());
    assert_eq!(second.len(), before.len());
    for (i, start) in before.iter().enumerate() {
        for k in 0..3 {
            let a = first[i];
            assert_eq!(
                a.correction[k].to_bits(),
                baseline[i].correction[k].to_bits()
            );
            let check = opening[i];
            assert_eq!(check.geometry[k].to_bits(), direct.geometry[i][k].to_bits());
            assert!((check.target[k] - direct.target[i][k]).abs() <= TOLERANCE);
            assert!(
                (check.defect[k] - (check.target[k] - check.geometry[k] - direct.raw[i][k])).abs()
                    <= TOLERANCE
            );
            let star = incoming[i];
            assert!(
                [star.target[k], star.geometry[k], star.defect[k]]
                    .into_iter()
                    .all(f64::is_finite)
            );
            let b = second[i];
            let euler = start.potential[k] + dt * a.raw[k] + a.correction[k];
            let heun = start.potential[k]
                + 0.5 * dt * (a.raw[k] + b.raw[k])
                + 0.5 * a.correction[k]
                + b.correction[k];
            assert!((euler - predicted.cells[i].potential[k]).abs() <= TOLERANCE);
            assert!((heun - evolved.cells()[i].potential[k]).abs() <= TOLERANCE);
            assert!((a.guide_cleaning[k] - cleaning_gradient[i][k]).abs() <= TOLERANCE);
        }
    }
    let field = predicted.field[0];
    predicted.field[0][0] += 1.;
    assert!(evolved.gauge_rates(dt, Some(&predicted)).is_err());
    assert!(
        evolved
            .gauge_and_screen_rates(dt, Some(&predicted))
            .is_err()
    );
    predicted.field[0] = field;
    let finish = OperatorMesh3::from_validated(evolved.geometry()).unwrap();
    let endpoint_fits = MetricSupport3::with_radius(&finish, width).unwrap();
    let mut predictor_error = 0.0_f64;
    let mut corrector_error = 0.0_f64;
    let mut frozen_source_error = 0.0_f64;
    let mut frozen_radius_error = 0.0_f64;
    let mut omitted_divergence_error = 0.0_f64;
    let mut volume_change = 0.0_f64;
    for (i, initial) in before.iter().enumerate() {
        let a = &start.cells()[i];
        let b = &finish.cells()[i];
        assert_eq!(a.id, b.id);
        volume_change = volume_change.max((a.volume - b.volume).abs());
        let old_radius = radius(a.volume);
        let new_radius = radius(b.volume);
        // The initial A vanishes and the gas is uniform with p = rho = 1.
        let old_rate = -0.15 * (5.0_f64 / 3.).sqrt() * initial.phi / old_radius;
        let star = &predicted.cells[i];
        predictor_error = predictor_error.max((star.phi - (initial.phi + dt * old_rate)).abs());
        let stencil = stencil(&finish, &endpoint_fits, i, magnetic);
        let divergence: f64 = (0..3)
            .map(|k| gradient(&stencil, |owner| predicted.cells[owner].potential[k])[k])
            .sum();
        let cs2 = predictor_sound_speed_squared(star, predicted.field[i], b.volume);
        let damping = 0.15 * cs2.sqrt() * star.phi;
        let new_rate = cs2 * divergence - damping / new_radius;
        let heun = |rate| initial.phi + 0.5 * dt * (old_rate + rate);
        let want = heun(new_rate);
        corrector_error = corrector_error.max((evolved.cells()[i].phi - want).abs());
        frozen_source_error = frozen_source_error.max((want - heun(old_rate)).abs());
        frozen_radius_error =
            frozen_radius_error.max((want - heun(cs2 * divergence - damping / old_radius)).abs());
        omitted_divergence_error =
            omitted_divergence_error.max((want - heun(-damping / new_radius)).abs());
    }
    assert!(
        volume_change > 1e-5 && gradient_signal > 1e-4,
        "{magnetic:?} volume difference {volume_change:e}, gradient signal {gradient_signal:e}"
    );
    assert!(
        curl_signal > 1e-6 && wrong_stencil_error > 1e-6,
        "{magnetic:?} curl signal {curl_signal:e}, alternate stencil difference {wrong_stencil_error:e}"
    );
    assert!(
        curl_error <= TOLERANCE && predictor_error <= TOLERANCE && corrector_error <= TOLERANCE,
        "{magnetic:?} cleaning curl error {curl_error:e}, predictor error {predictor_error:e}, corrector error {corrector_error:e}"
    );
    assert!(
        frozen_source_error > 1e-10
            && frozen_radius_error > 1e-10
            && omitted_divergence_error > 1e-10,
        "{magnetic:?} frozen-source difference {frozen_source_error:e}, frozen-radius difference {frozen_radius_error:e}, omitted-divergence difference {omitted_divergence_error:e}"
    );

    let expected_gauge = cross(gas.reference_velocity, gas.mean_field).map(|v| dt * v);
    assert_eq!(predicted.gauge_offset, expected_gauge);
    assert_eq!(evolved.gauge_offset(), expected_gauge);
    let mut mean_drift = 0.0_f64;
    for stage in [&report.predictor, &report.corrector] {
        assert!(stage.min_pressure > 0. && stage.min_density > 0.);
        assert!(stage.max_gcl_residual <= 1e-12 && stage.solve.true_residual <= 1e-9);
        for (actual, expected) in stage.mean_field.into_iter().zip(gas.mean_field) {
            mean_drift = mean_drift.max((actual - expected).abs());
        }
    }
    assert!(mean_drift <= 1e-9);
    println!(
        "GAUGE_STEP profile={magnetic:?} cells={} dt={dt:.17e} amplitude={amplitude:.17e} volume_change={volume_change:.17e} gradient_signal={gradient_signal:.17e} curl_signal={curl_signal:.17e} curl_error={curl_error:.17e} wrong_stencil={wrong_stencil_error:.17e} predictor_error={predictor_error:.17e} corrector_error={corrector_error:.17e} stale_source={frozen_source_error:.17e} stale_radius={frozen_radius_error:.17e} omitted_divergence={omitted_divergence_error:.17e} mean_drift={mean_drift:.17e}",
        before.len()
    );
}

#[test]
fn nonconstant_cleaning_uses_both_geometries_and_preserves_mean_field() {
    check(MagneticReconstruction3::Topological, 1. / 256., 0.002);
}

#[test]
fn nonconstant_cleaning_on_the_periodic_metric_stencil() {
    // The four-width support changes at 1/256 on these cells.
    // Use a shorter deforming interval and a stronger resolved cleaning mode.
    check(MagneticReconstruction3::PeriodicMetric, 1. / 1024., 0.2);
}

#[test]
fn nonconstant_cleaning_on_the_compact_metric_stencil() {
    check(
        MagneticReconstruction3::PeriodicMetricCompact,
        1. / 1024.,
        0.2,
    );
}

#[test]
fn nonconstant_cleaning_with_the_wave_ladder_methods() {
    check_methods(
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCompact,
            face: FaceReconstruction3::CompactCellAverages,
            correction: InductionCorrection3::MeshScaledResidualOnePass,
            ..CoupledMethods3::default()
        },
        1. / 1024.,
        0.2,
    );
}
