use super::*;
use mhd_vector_pot::benchmarks::{harmonic::tetra_harmonic, oblique3::ObliqueWave3};

fn near(x: f64, y: f64) {
    assert!((x - y).abs() < 3e-14, "{x:.17e} vs {y:.17e}");
}

fn seam_cell() -> (SupportedGeometry3, CellRef3) {
    let center = [31. / 32., 5. / 16., 1. / 8.];
    let width = [1. / 8., 3. / 32., 5. / 64.];
    let mut seeds = sites();
    for (i, g) in seeds.iter_mut().enumerate() {
        let index = [i % 3, (i / 3) % 3, i / 9];
        g.position =
            std::array::from_fn(|k| (center[k] + (index[k] as f64 - 1.) * width[k]).rem_euclid(1.));
    }
    let support = HalfSpaceOracle3::try_supported_product(domain(), &seeds)
        .unwrap()
        .unwrap();
    let g = support.geometry();
    let i = g
        .cells()
        .iter()
        .position(|c| c.generator.id == seeds[13].id)
        .unwrap();
    let owner = g.cell_ref(i).unwrap();
    (support, owner)
}

#[test]
fn seam_cell_matches_independent_analytic_momentum_potential_and_mean_field() {
    // Measured reference: tests/reference/m2c_oblique_wave/a79e223d68/travelling.json, seam-box at time zero.
    let (mesh, owner) = seam_cell();
    let wave = ObliqueWave3::Travelling;
    let q = wave.sample(mesh.geometry(), owner, 0.).unwrap();
    let volume = 15. / 16384.;
    let velocity = [
        0.014853089615930685,
        0.06627503008543977,
        -0.04913438326227007,
    ];
    let potential = [
        0.0007536719111607313,
        0.0033629116822371306,
        -0.0024931650918783308,
    ];
    let magnetic = [0.2821143315283551, 0.6007975139102886, 0.7526493424750031];
    near(mesh.geometry().cell(owner).unwrap().volume, volume);
    for k in 0..3 {
        near(q.state.conserved[k + 1] / volume, velocity[k]);
        near(q.state.potential[k], potential[k]);
        near(q.mean_field[k], magnetic[k]);
    }
    let gas = wave
        .model()
        .unwrap()
        .eos
        .recover(q.state.conserved.map(|x| x / volume), q.mean_field)
        .unwrap();
    near(gas.pressure, 0.10198187899831432);
    assert!(gas.pressure > 0.1);
    near(q.state.conserved[4] / volume, 0.66);
}

#[test]
fn travelling_and_standing_clocks_match_the_quarter_period_reference() {
    let (mesh, owner) = seam_cell();
    let t = ObliqueWave3::end_time() / 4.;
    let standing = ObliqueWave3::Standing;
    let before = standing.sample(mesh.geometry(), owner, 0.).unwrap();
    let still = standing.sample(mesh.geometry(), owner, t).unwrap();
    assert_eq!(before.state.conserved, still.state.conserved);
    assert_eq!(before.mean_field, still.mean_field);
    let moved = ObliqueWave3::Travelling
        .sample(mesh.geometry(), owner, t)
        .unwrap();
    for (actual, want) in moved.mean_field.into_iter().zip([
        0.34666291504022884,
        0.509481802002603,
        0.7920102892428356,
    ]) {
        near(actual, want);
    }
    assert_ne!(moved.state.potential, still.state.potential);
    near(still.state.conserved[4] / still.state.conserved[0], 1.16);
}

#[test]
fn low_beta_wave_changes_only_the_analytic_thermal_energy() {
    let (mesh, owner) = seam_cell();
    let geometry = mesh.geometry();
    let cell = geometry.cell(owner).unwrap();
    let regular = ObliqueWave3::Travelling;
    let low_beta = ObliqueWave3::TravellingLowBeta;
    let time = 1. / 16.;
    for boost in [[0.; 3], [10., 7., -3.]] {
        let q = regular
            .sample_boosted(geometry, owner, time, boost)
            .unwrap();
        let cold = low_beta
            .sample_boosted(geometry, owner, time, boost)
            .unwrap();
        assert_eq!(cold.state.conserved[..4], q.state.conserved[..4]);
        assert_eq!(cold.state.potential, q.state.potential);
        assert_eq!(cold.state.phi, q.state.phi);
        assert_eq!(cold.mean_field, q.mean_field);
        near(
            (q.state.conserved[4] - cold.state.conserved[4]) / cell.volume,
            (0.1 - 0.00505) / (2. / 3.),
        );
        let gas = low_beta
            .model()
            .unwrap()
            .eos
            .recover(
                cold.state.conserved.map(|value| value / cell.volume),
                cold.mean_field,
            )
            .unwrap();
        assert!(gas.pressure > 0.0 && gas.pressure < 0.02);
    }
}

#[test]
fn projected_initial_curl_moves_towards_the_cell_averages_and_preserves_integrals() {
    let seeds = sites();
    let wave = ObliqueWave3::Travelling;
    let methods = CoupledMethods3 {
        magnetic: MagneticReconstruction3::PeriodicMetricCubic,
        induction: InductionTransport3::DirectionalUpwind,
        ..CoupledMethods3::default()
    };
    let anchor = wave.model().unwrap();
    let raw = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &seeds,
        flow(&seeds),
        anchor,
        methods,
        |g, cell| Ok(wave.sample(g, cell, 0.)?.state),
    )
    .unwrap();
    let projected = PeriodicMhd3::from_conserved_integrals_with_projected_field(
        domain(),
        &seeds,
        flow(&seeds),
        anchor,
        methods,
        |g, cell| {
            let sample = wave.sample(g, cell, 0.)?;
            Ok((sample.state, sample.mean_field))
        },
    )
    .unwrap();
    let error = |sim: &PeriodicMhd3| {
        let geometry = sim.geometry();
        geometry
            .cells()
            .iter()
            .zip(sim.field())
            .enumerate()
            .map(|(i, (cell, actual))| {
                let expected = wave
                    .sample(geometry, geometry.cell_ref(i).unwrap(), 0.)
                    .unwrap();
                cell.volume
                    * actual
                        .iter()
                        .zip(expected.mean_field)
                        .map(|(x, y)| (x - y).powi(2))
                        .sum::<f64>()
            })
            .sum::<f64>()
    };
    assert!(error(&projected) < error(&raw));
    for (before, after) in raw.cells().iter().zip(projected.cells()) {
        assert_eq!(before.conserved, after.conserved);
        assert_eq!(before.phi, after.phi);
    }
}

#[test]
fn boosted_wave_transforms_cell_integrals_across_the_periodic_seam() {
    let (mesh, owner) = seam_cell();
    let base = mesh.geometry();
    let t = 1. / 16.;
    for boost in [[2., -1., 0.5], [10., 7., -3.]] {
        let sites: Vec<_> = base
            .cells()
            .iter()
            .map(|c| {
                let mut generator = c.generator;
                for (p, b) in generator.position.iter_mut().zip(boost) {
                    *p = (*p + b * t).rem_euclid(1.);
                }
                generator
            })
            .collect();
        let moved = HalfSpaceOracle3::try_supported_product(domain(), &sites)
            .unwrap()
            .unwrap();
        let geometry = moved.geometry();
        let target = geometry.cell_ref(owner.index() as usize).unwrap();
        assert_eq!(
            base.cell(owner).unwrap().generator.id,
            geometry.cell(target).unwrap().generator.id
        );
        for wave in [ObliqueWave3::Travelling, ObliqueWave3::Standing] {
            let q = wave.sample(base, owner, t).unwrap();
            let shifted = wave.sample_boosted(geometry, target, t, boost).unwrap();
            let mass = q.state.conserved[0];
            near(shifted.state.conserved[0], mass);
            let mut undo_work = 0.;
            for (k, b) in boost.into_iter().enumerate() {
                near(shifted.mean_field[k], q.mean_field[k]);
                near(shifted.state.potential[k], q.state.potential[k]);
                near(
                    shifted.state.conserved[k + 1] / mass - b,
                    q.state.conserved[k + 1] / mass,
                );
                undo_work += b * (shifted.state.conserved[k + 1] / mass - 0.5 * b);
            }
            near(
                shifted.state.conserved[4] / mass - undo_work,
                q.state.conserved[4] / mass,
            );
        }
    }
}

#[test]
fn skew_tetrahedron_oblique_projection_matches_independent_harmonic_bounds() {
    // Same four dyadic vertices as the certified skew-tetrahedron export.
    let vertices = [
        [50., 7., 20.],
        [63., 8., 23.],
        [56., 17., 19.],
        [51., 12., 31.],
    ];
    let phases = vertices.map(|v| (v[0] + 2. * v[1] + 3. * v[2]) / 64.);
    let offsets = phases.map(|x| x - phases[0]);
    let [s, c] = tetra_harmonic(phases[0], offsets).unwrap();
    near(s, 0.7606035675258245);
    near(c, -0.21550609586550468);
    let [s, c] = tetra_harmonic(phases[0] + 0.25, offsets).unwrap();
    near(s, -0.21550609586550473);
    near(c, -0.7606035675258245);
}

#[test]
fn coupled_initialization_keeps_integrated_wave_energy_with_the_actual_discrete_curl() {
    let wave = ObliqueWave3::Standing;
    let seeds = sites();
    let model = wave.model().unwrap();
    let sim =
        PeriodicMhd3::from_conserved_integrals(domain(), &seeds, flow(&seeds), model, |g, c| {
            Ok(wave.sample(g, c, 0.)?.state)
        })
        .unwrap();
    let mut total_energy = 0.;
    let mut max_field_difference = 0_f64;
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        let actual = sim.cells()[i];
        let sampled = wave
            .sample(sim.geometry(), sim.geometry().cell_ref(i).unwrap(), 0.)
            .unwrap();
        assert_eq!(actual.conserved, sampled.state.conserved);
        assert_eq!(actual.potential, sampled.state.potential);
        near(actual.conserved[4] / cell.volume, 1.16);
        let gas = model
            .eos
            .recover(actual.conserved.map(|q| q / cell.volume), sim.field()[i])
            .unwrap();
        near(gas.pressure, sim.primitives()[i].pressure);
        assert!(gas.pressure > 0.);
        for (b, reference) in sim.field()[i].iter().zip(sampled.mean_field) {
            max_field_difference = max_field_difference.max((b - reference).abs());
        }
        total_energy += actual.conserved[4];
    }
    near(total_energy, 1.16);
    assert!(
        max_field_difference > 1e-5,
        "the coarse discrete curl and analytic average must be distinguishable"
    );
}

#[test]
fn diagnosed_induction_rate_matches_the_stationary_wave_predictor() {
    let wave = ObliqueWave3::Travelling;
    let seeds = sites();
    let model = wave.model().unwrap();
    let velocity = seeds.iter().map(|g| (g.id, [0.; 3])).collect();
    let mut sim =
        PeriodicMhd3::from_conserved_integrals(domain(), &seeds, velocity, model, |g, c| {
            Ok(wave.sample(g, c, 0.)?.state)
        })
        .unwrap();
    let epoch = sim.geometry().epoch();
    let field = sim.field().to_vec();
    let diagnostic = sim.induction_rate_diagnostics().unwrap();
    assert_eq!(sim.time(), 0.);
    assert_eq!(sim.geometry().epoch(), epoch);
    assert_eq!(sim.field(), field);
    assert!(diagnostic.correction.iter().flatten().any(|&v| v != 0.));
    assert!(diagnostic.geometry.iter().flatten().all(|&v| v == 0.));
    let dt = 1. / 4096.;
    let (_, predictor) = sim.step_with_certified_predictor(dt, 100_000).unwrap();
    for (i, old) in field.iter().enumerate() {
        for (k, &b) in old.iter().enumerate() {
            let estimate = b + dt * (diagnostic.raw[i][k] + diagnostic.correction[i][k]);
            near(predictor.field[i][k], estimate);
        }
    }
}

#[test]
fn donor_comparison_replays_the_raw_rates_and_keeps_the_accepted_wave() {
    check_donor_comparison(CoupledMethods3::default());
}

#[test]
fn compact_residual_donor_comparison_preserves_the_physical_target() {
    check_donor_comparison(CoupledMethods3 {
        face: FaceReconstruction3::CompactCellAverages,
        correction: InductionCorrection3::RefineResidual,
        ..CoupledMethods3::default()
    });
}

fn check_donor_comparison(methods: CoupledMethods3) {
    let wave = ObliqueWave3::Travelling;
    let seeds = sites();
    let velocity = seeds.iter().map(|g| (g.id, [2., -1., 0.5])).collect();
    let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &seeds,
        velocity,
        wave.model().unwrap(),
        methods,
        |g, c| Ok(wave.sample(g, c, 0.)?.state),
    )
    .unwrap();
    let state = sim.checkpoint_bytes(b"donor comparison").unwrap();
    let epoch = sim.geometry().epoch();
    let compared = sim.induction_donor_diagnostics().unwrap();
    assert_eq!(sim.geometry().epoch(), epoch);
    assert_eq!(sim.checkpoint_bytes(b"donor comparison").unwrap(), state);
    let mut transport_change = 0.0_f64;
    for (i, target) in compared.finite_volume.iter().enumerate() {
        for (k, &target_value) in target.iter().enumerate() {
            let common = compared.guide_cleaning[i][k]
                + compared.electromotive[i][k]
                + compared.distortion[i][k];
            near(
                compared.baseline.raw[i][k],
                common + compared.baseline_transport[i][k],
            );
            near(
                compared.low_dissipation_raw[i][k],
                common + compared.low_dissipation_transport[i][k],
            );
            near(compared.baseline.target[i][k], target_value);
            assert!(compared.low_dissipation_correction[i][k].is_finite());
            transport_change = transport_change.max(
                (compared.baseline_transport[i][k] - compared.low_dissipation_transport[i][k])
                    .abs(),
            );
        }
    }
    assert!(transport_change > 1e-8);
}

#[test]
fn irregular_periodic_cells_integrate_the_oblique_mode_and_preserve_the_guide_field() {
    let mut seeds = Vec::new();
    for (i, line) in include_str!("../fixtures/m2c_shared_jitter.bits")
        .lines()
        .enumerate()
    {
        let mut values = line
            .split_whitespace()
            .map(|s| f64::from_bits(u64::from_str_radix(s, 16).unwrap()));
        seeds.push(Generator3 {
            id: SampleKey3::from_words(73, i as u64, Image3::ZERO).owner,
            position: std::array::from_fn(|_| values.next().unwrap()),
            winding: Image3::ZERO,
        });
        assert!(values.next().is_none());
    }
    let g = HalfSpaceOracle3::build_motion_epoch(domain(), &seeds).unwrap();
    let wave = ObliqueWave3::Travelling;
    let mut mass = 0.;
    let mut momentum = [0.; 3];
    let mut magnetic = [0.; 3];
    for (i, c) in g.cells().iter().enumerate() {
        let q = wave
            .sample(&g, g.cell_ref(i).unwrap(), ObliqueWave3::end_time() / 4.)
            .unwrap();
        mass += q.state.conserved[0];
        for k in 0..3 {
            momentum[k] += q.state.conserved[k + 1];
            magnetic[k] += c.volume * q.mean_field[k];
        }
    }
    near(mass, 1.);
    for (k, want) in wave.model().unwrap().mean_field.into_iter().enumerate() {
        near(momentum[k], 0.);
        near(magnetic[k], want);
    }
}

#[test]
fn metric_curl_tangent_reconstructs_smooth_motion_and_preserves_its_mean() {
    use mhd_vector_pot::operators3::{MovingSharedFaceCurl3, SharedFaceCurl3};

    let seeds = sites();
    let w = flow(&seeds);
    let geometry = |t| {
        let moved: Vec<_> = seeds
            .iter()
            .map(|g| Generator3 {
                position: std::array::from_fn(|k| g.position[k] + t * w[&g.id][k]),
                ..*g
            })
            .collect();
        HalfSpaceOracle3::try_supported_product(domain(), &moved)
            .unwrap()
            .unwrap()
    };
    let base = geometry(0.);
    let rates = PrescribedPolygonRates3::build(&base, &w).unwrap();
    let curl = MovingSharedFaceCurl3::assemble_metric(&base, &rates).unwrap();
    let samples: Vec<Vec3> = (0..seeds.len())
        .map(|i| std::array::from_fn(|k| (((i + 3 * k) * (i + 1)) % 17) as f64 / 17.))
        .collect();
    let field = curl.field().apply(&samples).unwrap();
    let tangent = curl.apply(&base, &rates, &samples).unwrap();
    let peak = tangent.iter().flatten().map(|v| v.abs()).fold(0., f64::max);
    assert!(peak > 1e-4);
    let errors = [1. / 1024., 1. / 2048., 1. / 4096., 1. / 8192.].map(|h| {
        let field_at = |t| {
            SharedFaceCurl3::from_validated_metric(geometry(t).geometry())
                .unwrap()
                .apply(&samples)
                .unwrap()
        };
        let low = field_at(-h);
        let high = field_at(h);
        let error = low
            .iter()
            .flatten()
            .zip(high.iter().flatten())
            .zip(tangent.iter().flatten())
            .map(|((l, r), d)| ((r - l) / (2. * h) - d).abs() / peak)
            .fold(0., f64::max);
        println!("METRIC_CURL_RATE {h:.17e} {error:.17e}");
        error
    });
    assert!(errors.windows(2).all(|p| p[0] > 3. * p[1]), "{errors:?}");
    assert!(errors[3] <= 1e-7, "{errors:?}");
    let mean: Vec3 = std::array::from_fn(|k| {
        base.geometry()
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let key = base.geometry().cell_ref(i).unwrap();
                let dv = rates.cells_and_faces().cell(key).unwrap().volume_rate;
                dv * field[i][k] + c.volume * tangent[i][k]
            })
            .sum()
    });
    assert!(mean.iter().all(|v| v.abs() <= 1e-12), "{mean:?}");
}

#[test]
fn cartesian_departure_curl_matches_both_rebuilt_shear_limits() {
    use mhd_vector_pot::operators3::{MovingSharedFaceCurl3, SharedFaceCurl3};

    let seeds = sites();
    let w: BTreeMap<_, _> = seeds
        .iter()
        .map(|g| (g.id, [0.125 * g.position[1], 0., 0.]))
        .collect();
    let start = HalfSpaceOracle3::try_supported_product(domain(), &seeds)
        .unwrap()
        .unwrap();
    let samples: Vec<Vec3> = (0..seeds.len())
        .map(|i| std::array::from_fn(|k| (((i + 3 * k) * (i + 1)) % 17) as f64 / 17.))
        .collect();
    let before = SharedFaceCurl3::from_validated_metric(start.geometry())
        .unwrap()
        .apply(&samples)
        .unwrap();
    let field_at = |t| {
        let moved: Vec<_> = seeds
            .iter()
            .map(|g| Generator3 {
                position: std::array::from_fn(|k| g.position[k] + t * w[&g.id][k]),
                ..*g
            })
            .collect();
        let geom = HalfSpaceOracle3::build_motion_epoch(domain(), &moved).unwrap();
        SharedFaceCurl3::from_validated_metric(&geom)
            .unwrap()
            .apply(&samples)
            .unwrap()
    };
    for (side, sign) in [(DepartureSide3::Future, 1.), (DepartureSide3::Past, -1.)] {
        let raw = CartesianDeparture3::build(&start, &w, side).unwrap();
        assert!(raw.faces().values().any(|r| !r.positive_at_epoch));
        let rates = PrescribedPolygonRates3::from_cartesian_departure(&start, &w, &raw).unwrap();
        assert!(MovingSharedFaceCurl3::assemble_metric(&start, &rates).is_err());
        let tangent = MovingSharedFaceCurl3::assemble_cartesian_departure(&start, &rates, &raw)
            .unwrap()
            .apply(&start, &rates, &samples)
            .unwrap();
        let peak = tangent.iter().flatten().map(|v| v.abs()).fold(0., f64::max);
        assert!(peak > 1e-4);
        let errors = [1. / 1024., 1. / 2048., 1. / 4096., 1. / 8192.].map(|h| {
            let near = field_at(sign * h);
            let far = field_at(sign * 2. * h);
            let error = before
                .iter()
                .flatten()
                .zip(near.iter().flatten())
                .zip(far.iter().flatten())
                .zip(tangent.iter().flatten())
                .map(|(((o, n), f), d)| ((4. * n - 3. * o - f) / (sign * 2. * h) - d).abs() / peak)
                .fold(0., f64::max);
            println!("CARTESIAN_CURL {side:?} {h:.17e} {error:.17e}");
            error
        });
        assert!(
            errors.windows(2).all(|p| p[0] > 3. * p[1]),
            "{side:?} {errors:?}"
        );
        assert!(errors[3] <= 1e-7, "{side:?} {errors:?}");
    }
}

#[test]
fn invalid_time_stale_geometry_and_negative_total_energy_are_rejected() {
    let (first, owner) = seam_cell();
    let (second, _) = seam_cell();
    let wave = ObliqueWave3::Travelling;
    assert!(wave.sample(first.geometry(), owner, f64::NAN).is_err());
    assert!(wave.sample(second.geometry(), owner, 0.).is_err());
    let seeds = sites();
    let invalid = PeriodicMhd3::from_conserved_integrals(
        domain(),
        &seeds,
        flow(&seeds),
        wave.model().unwrap(),
        |g, c| {
            let mut s = wave.sample(g, c, 0.)?.state;
            s.conserved[4] = -1.;
            Ok(s)
        },
    );
    assert!(invalid.is_err());
}
