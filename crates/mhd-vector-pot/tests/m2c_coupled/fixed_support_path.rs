use super::{domain, init, model, sites};
use mhd_vector_pot::{
    benchmarks::oblique3::ObliqueWave3,
    moving3::{CoupledMethods3, MagneticReconstruction3, PeriodicMhd3},
};
use moving_mesh::three_d::{
    Generator3, GeometryError3, HalfSpaceOracle3, generator_endpoints3, operator_mesh::CellId,
};
use std::collections::BTreeMap;

fn irregular_cloud() -> Vec<Generator3> {
    let mut sites = sites();
    let rows = include_str!("../fixtures/m2c_shared_jitter.bits");
    assert_eq!(rows.lines().count(), sites.len());
    for (site, line) in sites.iter_mut().zip(rows.lines()) {
        let coordinates: Vec<_> = line
            .split_whitespace()
            .map(|word| f64::from_bits(u64::from_str_radix(word, 16).unwrap()))
            .collect();
        site.position = coordinates.try_into().unwrap();
    }
    sites
}

fn irregular_model() -> PeriodicMhd3 {
    let sites = irregular_cloud();
    let motion = sites
        .iter()
        .map(|site| (site.id, site.position.map(|p| (p - 0.5) / 64.)))
        .collect();
    PeriodicMhd3::new(domain(), &sites, motion, model(), init).unwrap()
}

#[test]
fn certified_irregular_step_preserves_uniform_state() {
    let mut sim = irregular_model();
    let dt = 1. / 262_144.;
    let previous = sim.geometry().epoch();
    assert!(sim.step_with_predictor(dt).is_err());
    assert_eq!(sim.geometry().epoch(), previous);
    assert_eq!(sim.time(), 0.);
    let (step, predictor) = sim.step_with_certified_predictor(dt, 100_000).unwrap();
    assert_eq!(sim.time(), dt);
    assert_ne!(sim.geometry().epoch(), previous);
    assert_eq!(predictor.cells.len(), sim.cells().len());
    assert_eq!(predictor.field.len(), sim.field().len());
    for stage in [&step.predictor, &step.corrector] {
        assert!(stage.min_density > 0. && stage.min_pressure > 0.);
        assert!(stage.max_gcl_residual <= 1e-12 && stage.solve.true_residual <= 1e-9);
        assert_eq!(stage.exchanges.len(), sim.geometry().faces().len());
        for computed in &stage.target_field {
            for (value, expected) in computed.iter().zip(model().mean_field) {
                assert!((value - expected).abs() <= 1e-10);
            }
        }
    }
    let expected = model();
    for state in sim.primitives() {
        assert!((state.density - 1.).abs() <= 1e-10 && (state.pressure - 1.).abs() <= 1e-10);
        for (u, reference) in state.velocity.into_iter().zip(expected.reference_velocity) {
            assert!((u - reference).abs() <= 1e-10);
        }
        for (b, reference) in state.magnetic.into_iter().zip(expected.mean_field) {
            assert!((b - reference).abs() <= 1e-10);
        }
    }
}

#[test]
fn exhausted_support_budget_preserves_the_accepted_state() {
    let mut sim = irregular_model();
    let epoch = sim.geometry().epoch();
    let snapshot = sim.cells().to_vec();
    let field = sim.field().to_vec();
    let failure = sim
        .step_with_certified_predictor(1. / 262_144., 1)
        .unwrap_err();
    assert!(matches!(
        failure.downcast_ref::<GeometryError3>(),
        Some(GeometryError3::ResourceLimit(
            "continuous path image inventory"
        ))
    ));
    assert_eq!(sim.geometry().epoch(), epoch);
    assert_eq!(sim.time(), 0.);
    assert_eq!(sim.field(), field.as_slice());
    for (published, prior) in sim.cells().iter().zip(&snapshot) {
        assert_eq!(published.conserved, prior.conserved);
        assert_eq!(published.potential, prior.potential);
        assert_eq!(published.phi, prior.phi);
    }
}

#[test]
fn cubic_rk4_certification_rejects_insufficient_budget_atomically() {
    let sites = irregular_cloud();
    let motion = sites
        .iter()
        .map(|site| (site.id, site.position.map(|p| (p - 0.5) / 64.)))
        .collect();
    let wave = ObliqueWave3::Travelling;
    let mut sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &sites,
        motion,
        wave.model().unwrap(),
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetricCubic,
            ..CoupledMethods3::default()
        },
        |g, owner| Ok(wave.sample(g, owner, 0.)?.state),
    )
    .unwrap();
    let dt = 1. / 262_144.;
    let initial = sim.checkpoint_bytes(b"cubic smooth reference").unwrap();
    assert!(sim.step_rk4_reference(dt).is_err());
    let failure = sim.step_rk4_certified_reference(dt, 1).unwrap_err();
    assert!(matches!(
        failure.downcast_ref::<GeometryError3>(),
        Some(GeometryError3::ResourceLimit(
            "continuous path image inventory"
        ))
    ));
    assert_eq!(
        sim.checkpoint_bytes(b"cubic smooth reference").unwrap(),
        initial
    );
    let residuals = sim.step_rk4_certified_reference(dt, 100_000).unwrap();
    assert_eq!(sim.time(), dt);
    assert!(residuals.into_iter().all(|r| r.is_finite() && r <= 1e-9));
    assert!(
        sim.primitives()
            .iter()
            .all(|p| p.pressure > 0. && p.density > 0.)
    );
}

#[test]
fn periodic_recenter_preserves_lifted_vertex_supports() {
    let s = sites();
    let translation: BTreeMap<CellId, _> = s
        .iter()
        .map(|site| (site.id, [0.3125, -0.5, 0.1875]))
        .collect();
    let original = HalfSpaceOracle3::build_supported_periodic(domain(), &s).unwrap();
    let endpoints = generator_endpoints3(original.geometry(), &translation, 1.).unwrap();
    assert!(
        endpoints
            .iter()
            .zip(&s)
            .any(|(new, old)| new.winding != old.winding)
    );
    let rebuilt = HalfSpaceOracle3::build_supported_periodic(domain(), &endpoints).unwrap();
    assert!(original.same_periodic_vertex_supports(&rebuilt).unwrap());
    let mut perturbed = endpoints;
    perturbed[0].position[0] += 1. / 4096.;
    let different = HalfSpaceOracle3::build_supported_periodic(domain(), &perturbed).unwrap();
    assert!(!original.same_periodic_vertex_supports(&different).unwrap());
}
