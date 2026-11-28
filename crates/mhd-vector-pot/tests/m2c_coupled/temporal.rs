use super::*;

#[test]
fn partition_reference_integrates_uniform_field_volume_work_on_each_deforming_cell() {
    let s = sites();
    let mut sim = PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let volumes: Vec<_> = sim.geometry().cells().iter().map(|c| c.volume).collect();
    let initial = model().mean_field;
    let density = 0.5 * mhd_core::dot(initial, initial);
    let report = sim.step_rk4_gcl_partition_reference(1. / 256.).unwrap();
    assert_eq!(report.transfers.len(), volumes.len());
    let mut largest = 0.0_f64;
    for ((v, c), power) in volumes
        .iter()
        .zip(sim.geometry().cells())
        .zip(report.transfers)
    {
        let expected = density * (c.volume - v);
        largest = largest.max(expected.abs());
        assert!(
            (power[0] - expected).abs() < 2e-14,
            "volume {expected:e}, channels {power:?}"
        );
        assert!(
            power[1].abs() < 2e-14 && power[2].abs() < 2e-14,
            "uniform channels {power:?}"
        );
    }
    assert!(largest > 1e-9);
    assert!(report.residuals.into_iter().all(|r| r <= 1e-9));
}

#[test]
fn partition_reference_matches_independent_cell_energy_and_keeps_original_rk4_state() {
    let s = sites();
    let create = || PeriodicMhd3::new(domain(), &s, flow(&s), model(), active).unwrap();
    let mut sim = create();
    let mut original = create();
    let energy = |s: &PeriodicMhd3| {
        s.geometry()
            .cells()
            .iter()
            .zip(s.field())
            .map(|(c, &b)| 0.5 * c.volume * mhd_core::dot(b, b))
            .collect::<Vec<_>>()
    };
    let before = energy(&sim);
    let dt = 1. / 4096.;
    let original_residuals = original.step_rk4_reference(dt).unwrap();
    let report = sim.step_rk4_partition_reference(dt).unwrap();
    assert_eq!(report.residuals, original_residuals);
    assert_eq!(
        sim.checkpoint_bytes(b"powers").unwrap(),
        original.checkpoint_bytes(b"powers").unwrap()
    );
    let mut active_channels = [0.0_f64; 3];
    for ((e0, e1), p) in before.into_iter().zip(energy(&sim)).zip(report.transfers) {
        assert!((e1 - e0 - p.iter().sum::<f64>()).abs() < 2e-13);
        for (a, v) in active_channels.iter_mut().zip(p) {
            *a = a.max(v.abs());
        }
    }
    assert!(
        active_channels.iter().all(|&x| x > 1e-13),
        "{active_channels:?}"
    );
}

#[test]
fn partition_reference_rejects_invalid_time_without_committing_trial_state() {
    let s = sites();
    let mut sim = PeriodicMhd3::new(domain(), &s, flow(&s), model(), active).unwrap();
    let bytes = sim.checkpoint_bytes(b"rejected power").unwrap();
    for dt in [0., f64::NAN, 128.] {
        assert!(sim.step_rk4_partition_reference(dt).is_err());
        assert!(sim.step_rk4_gcl_partition_reference(dt).is_err());
        assert_eq!(sim.checkpoint_bytes(b"rejected power").unwrap(), bytes);
    }
}
use mhd_vector_pot::moving3::Result;

fn active(c: &CellGeometry3) -> Result<CellState3> {
    let mut s = init(c)?;
    let phase = std::f64::consts::TAU * (c.generator.position[0] + c.generator.position[1]);
    s.potential = [
        0.001 * phase.cos(),
        -0.002 * phase.sin(),
        0.003 * phase.cos(),
    ];
    s.phi = 0.002 * phase.sin();
    Ok(s)
}

#[test]
fn observed_predictor_uses_ordinary_step_and_differs_from_the_corrector() {
    let sites = sites();
    let make = || PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), active).unwrap();
    let (mut probe, mut ordinary) = (make(), make());
    let dt = 1. / 256.;
    let (actual, predicted) = probe.step_with_predictor(dt).unwrap();
    let baseline = ordinary.step(dt).unwrap();
    assert_eq!(
        probe.checkpoint_bytes(b"trial").unwrap(),
        ordinary.checkpoint_bytes(b"trial").unwrap()
    );
    assert_eq!(actual.predictor.exchanges, baseline.predictor.exchanges);
    assert_eq!(predicted.cells.len(), sites.len());
    assert_eq!(predicted.field.len(), sites.len());
    assert!(
        predicted
            .cells
            .iter()
            .zip(probe.cells())
            .any(|(p, s)| (p.phi - s.phi).abs() > 1e-12)
    );
    assert!(
        predicted
            .field
            .iter()
            .flatten()
            .zip(probe.field().iter().flatten())
            .any(|(a, b)| (a - b).abs() > 1e-12)
    );
    assert_eq!(predicted.gauge_offset, probe.gauge_offset());
}

#[test]
fn rk4_rigid_uniform_solution_advances_gauge_and_lifted_origin() {
    let sites = sites();
    let m = model();
    let rigid = sites.iter().map(|g| (g.id, m.reference_velocity)).collect();
    let mut sim = PeriodicMhd3::new(domain(), &sites, rigid, m, init).unwrap();
    let dt = 1. / 256.;
    for _ in 0..2 {
        assert!(
            sim.step_rk4_reference(dt)
                .unwrap()
                .iter()
                .all(|r| r.is_finite() && *r <= 1e-9)
        );
    }
    assert_eq!(sim.time(), 2. * dt);
    let rate = mhd_core::cross(m.reference_velocity, m.mean_field);
    for (k, v) in rate.into_iter().enumerate() {
        let lifted = sim.origin().position[k] + sim.origin().winding.0[k] as f64;
        assert!((lifted - 2. * dt * m.reference_velocity[k]).abs() < 2e-14);
        assert!((sim.gauge_offset()[k] - 2. * dt * v).abs() < 2e-14);
    }
    assert_eq!(sim.origin().winding.0, [0, -1, 0]);
    for q in sim.primitives() {
        assert!((q.density - 1.).abs() < 5e-12 && (q.pressure - 1.).abs() < 5e-12);
        for k in 0..3 {
            assert!((q.velocity[k] - m.reference_velocity[k]).abs() < 5e-12);
            assert!((q.magnetic[k] - m.mean_field[k]).abs() < 5e-12);
        }
    }
}

#[test]
fn rk4_rejects_invalid_steps_and_nonseparable_trajectory_atomically() {
    // This generic, nondegenerate initial mesh has a valid instantaneous
    // velocity at every vertex, but its finite deformation is unsupported.
    let coordinates = include_str!("../fixtures/m2c_shared_jitter.bits");
    let irregular: Vec<_> = coordinates
        .lines()
        .zip(sites())
        .map(|(line, mut site)| {
            let words: Vec<_> = line
                .split_whitespace()
                .map(|w| f64::from_bits(u64::from_str_radix(w, 16).unwrap()))
                .collect();
            site.position = words.try_into().unwrap();
            site
        })
        .collect();
    assert_eq!(irregular.len(), 27);
    let mut sim = PeriodicMhd3::new(domain(), &irregular, flow(&irregular), model(), init).unwrap();
    let epoch = sim.geometry().epoch();
    let before = sim.checkpoint_bytes(b"reference").unwrap();
    for (dt, expected) in [
        (f64::NAN, "invalid RK4 timestep"),
        (-1., "invalid RK4 timestep"),
        (0., "invalid RK4 timestep"),
        (2. * sim.timestep_limit(), "invalid RK4 timestep"),
        (1. / 4096., "event resolution"),
    ] {
        let error = sim.step_rk4_reference(dt).unwrap_err();
        assert!(error.to_string().contains(expected), "{error}");
        assert_eq!(sim.geometry().epoch(), epoch);
        assert_eq!(sim.checkpoint_bytes(b"reference").unwrap(), before);
    }
}

#[test]
fn rk4_moves_nonuniform_fields_conservatively_on_deforming_cells() {
    let sites = sites();
    let mut sim = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), active).unwrap();
    let before = sim.cells().to_vec();
    let b0 = sim.field().to_vec();
    sim.step_rk4_reference(1. / 512.).unwrap();
    assert!(
        before
            .iter()
            .zip(sim.cells())
            .any(|(a, b)| (a.phi - b.phi).abs() > 1e-9)
    );
    assert!(
        b0.iter()
            .flatten()
            .zip(sim.field().iter().flatten())
            .any(|(a, b)| (a - b).abs() > 1e-9)
    );
    for k in 0..5 {
        let drift: f64 = before
            .iter()
            .zip(sim.cells())
            .map(|(a, b)| b.conserved[k] - a.conserved[k])
            .sum();
        assert!(drift.abs() < 1e-12);
    }
}

#[test]
fn historical_endpoint_reduces_to_current_heun_on_a_fixed_metric() {
    let sites = sites();
    let fixed = sites
        .iter()
        .map(|g| (g.id, [0.; 3]))
        .collect::<BTreeMap<_, _>>();
    let make = || PeriodicMhd3::new(domain(), &sites, fixed.clone(), model(), active).unwrap();
    let (mut tangent, mut finite) = (make(), make());
    for _ in 0..2 {
        let (_, p) = tangent.step_with_predictor(1. / 512.).unwrap();
        let (report, q) = finite.step_finite_endpoint_control(1. / 512.).unwrap();
        assert!(
            report.corrector.solve.rhs_norm > 0. && report.corrector.solve.true_residual < 1e-9
        );
        for (x, y) in p
            .field
            .iter()
            .flatten()
            .zip(q.field.iter().flatten())
            .chain(
                tangent
                    .field()
                    .iter()
                    .flatten()
                    .zip(finite.field().iter().flatten()),
            )
        {
            assert!((x - y).abs() < 5e-12);
        }
        for (x, y) in tangent.cells().iter().zip(finite.cells()) {
            assert!((x.phi - y.phi).abs() < 5e-12);
            assert!(
                x.conserved
                    .iter()
                    .zip(y.conserved)
                    .all(|(a, b)| (a - b).abs() < 5e-12)
            );
            assert!(
                x.potential
                    .iter()
                    .zip(y.potential)
                    .all(|(a, b)| (a - b).abs() < 5e-12)
            );
        }
    }
}

#[test]
fn historical_endpoint_changes_on_a_deforming_metric_with_the_same_first_gas_exchange() {
    let sites = sites();
    let make = || PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), active).unwrap();
    let (mut tangent, mut finite) = (make(), make());
    let (r, p) = tangent.step_with_predictor(1. / 256.).unwrap();
    let (s, q) = finite.step_finite_endpoint_control(1. / 256.).unwrap();
    assert_eq!(r.predictor.exchanges, s.predictor.exchanges);
    assert_eq!(r.predictor.target_field, s.predictor.target_field);
    assert!(
        p.cells
            .iter()
            .zip(&q.cells)
            .all(|(a, b)| a.conserved == b.conserved)
    );
    assert!(
        p.field
            .iter()
            .flatten()
            .zip(q.field.iter().flatten())
            .any(|(a, b)| (a - b).abs() > 1e-12)
    );
    assert!(
        tangent
            .field()
            .iter()
            .flatten()
            .zip(finite.field().iter().flatten())
            .any(|(a, b)| (a - b).abs() > 1e-12)
    );
    assert!(s.predictor.solve.true_residual < 1e-9 && s.corrector.solve.true_residual < 1e-9);
}

#[test]
fn partition_reference_balanced_three_axis_free_stream_removes_internal_geometry_defect() {
    let s = sites();
    let create = || PeriodicMhd3::new(domain(), &s, flow(&s), model(), init).unwrap();
    let mut original = create();
    let mut balanced = create();
    let dt = 1. / 256.;
    let half = 0.5 * dt;
    // At the central generator each Cartesian cell width grows as l(t)=l(0)(1+t).
    let centre = original
        .geometry()
        .cells()
        .iter()
        .find(|c| c.generator.position == [0.4375; 3])
        .unwrap();
    let width = 0.5_f64 * (0.8125 - 0.125);
    assert!((centre.volume - width.powi(3)).abs() < 1e-15);
    let defect = centre.volume * (3. * half * half + half * half * half);
    assert!(defect > 1e-7);
    let summarize = |q: PartitionQuadrature3| {
        q.transfers.iter().fold([0.0_f64; 3], |a, p| {
            std::array::from_fn(|k| a[k].max(p[k].abs()))
        })
    };
    let legacy = summarize(original.step_rk4_partition_reference(dt).unwrap());
    let current = summarize(balanced.step_rk4_gcl_partition_reference(dt).unwrap());
    println!("UNIFORM_VOLUME {defect:.17e} ORIGINAL {legacy:?} BALANCED {current:?}");
    assert!(legacy[1].max(legacy[2]) > 2e-14);
    assert!(current[1].max(current[2]) < 2e-14);
    for (gas, b) in balanced.primitives().iter().zip(balanced.field()) {
        assert!((gas.pressure - 1.).abs() < 2e-13 && (gas.density - 1.).abs() < 2e-13);
        for (actual, expected) in b.iter().zip(model().mean_field) {
            assert!((actual - expected).abs() < 2e-13);
        }
    }
}

#[test]
fn partition_reference_balanced_nonuniform_quadrature_preserves_gas_and_active_cell_energy() {
    let s = sites();
    let stationary: BTreeMap<_, _> = s.iter().map(|g| (g.id, [0.; 3])).collect();
    let energy = |sim: &PeriodicMhd3| {
        sim.geometry()
            .cells()
            .iter()
            .zip(sim.field())
            .map(|(c, b)| 0.5 * c.volume * mhd_core::dot(*b, *b))
            .collect::<Vec<_>>()
    };
    for (fixed, motion) in [(true, stationary), (false, flow(&s))] {
        let create = || PeriodicMhd3::new(domain(), &s, motion.clone(), model(), active).unwrap();
        let mut plain = create();
        let mut powered = create();
        let before = energy(&powered);
        let totals = |sim: &PeriodicMhd3| {
            sim.cells().iter().fold([0.; 5], |q, c| {
                std::array::from_fn(|i| q[i] + c.conserved[i])
            })
        };
        let q0 = totals(&powered);
        let dt = 1. / 4096.;
        let residuals = plain.step_rk4_gcl_reference(dt).unwrap();
        let report = powered.step_rk4_gcl_partition_reference(dt).unwrap();
        assert_eq!(report.residuals, residuals);
        assert_eq!(
            plain.checkpoint_bytes(b"balanced").unwrap(),
            powered.checkpoint_bytes(b"balanced").unwrap()
        );
        if fixed {
            let mut legacy = create();
            let other = legacy.step_rk4_partition_reference(dt).unwrap();
            assert_eq!(report.transfers, other.transfers);
            assert_eq!(
                legacy.checkpoint_bytes(b"balanced").unwrap(),
                powered.checkpoint_bytes(b"balanced").unwrap()
            );
        }
        let q1 = totals(&powered);
        for (old, new) in q0.into_iter().zip(q1) {
            assert!((new - old).abs() < 2e-13);
        }
        let mut largest = [0.0_f64; 3];
        for ((e0, e1), power) in before
            .into_iter()
            .zip(energy(&powered))
            .zip(&report.transfers)
        {
            assert!((e1 - e0 - power.iter().sum::<f64>()).abs() < 2e-13);
            for (a, x) in largest.iter_mut().zip(power) {
                *a = a.max(x.abs());
            }
        }
        assert!(largest[1..].iter().all(|&p| p > 1e-13));
        if !fixed {
            assert!(largest[0] > 1e-13);
        }
    }
}
