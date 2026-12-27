use super::{domain, flow, init, model, sites};
use mhd_vector_pot::moving3::{
    PeriodicMhd3,
    ledger::{FaceExposure3, HeunFaceLedger3},
};
use moving_mesh::three_d::{FaceKey3, Image3};

fn uniform() -> PeriodicMhd3 {
    let sites = sites();
    PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), init).unwrap()
}

fn near(a: f64, b: f64, tolerance: f64) {
    assert!(
        (a - b).abs() <= tolerance,
        "{a:e} vs {b:e} (tolerance {tolerance:e})"
    );
}

#[test]
fn recorded_mass_rates_use_stage_areas_and_the_moving_face_frame() {
    let mut sim = uniform();
    let old = sim.geometry().faces().to_vec();
    let velocity = flow(&sites());
    let fluid = model().reference_velocity;
    let dt = 1. / 256.;
    let (_, ledger) = sim.step_with_face_ledger(dt).unwrap();
    assert_eq!(ledger.interval(), [0., dt]);
    assert_eq!(ledger.faces().len(), old.len());
    let mut varying = 0;
    let mut periodic = 0;
    let mut error = 0.0_f64;
    for (a, b) in old.iter().zip(sim.geometry().faces()) {
        let FaceKey3::Interior { lo, hi, hi_image } = a.key else {
            panic!("periodic face");
        };
        let row = ledger.faces()[&a.key];
        assert_eq!(a.key, b.key);
        assert_eq!(row.old.area.to_bits(), a.area.to_bits());
        assert_eq!(row.predictor.area.to_bits(), b.area.to_bits());
        for (f, s) in [(a, row.old), (b, row.predictor)] {
            // A product-plane face moves normally at the average of its two plane speeds.
            let expected: f64 = (0..3)
                .map(|k| (fluid[k] - 0.5 * (velocity[&lo][k] + velocity[&hi][k])) * f.normal[k])
                .sum();
            near(s.rate[0], f.area * expected, 3e-13);
            error = error.max((s.rate[0] - f.area * expected).abs());
        }
        varying += usize::from((row.old.rate[0] - row.predictor.rate[0]).abs() > 1e-7);
        periodic += usize::from(hi_image != Image3::ZERO);
    }
    assert!(varying > 0 && periodic > 0);
    println!(
        "MASS_RATES faces={} varying={varying} periodic={periodic} max_error={error:.17e}",
        old.len()
    );
}

#[test]
fn physical_flux_and_independent_gcl_reconstruct_all_eight_corrected_exchanges() {
    let mut ordinary = uniform();
    let mut observed = uniform();
    let q = init(&ordinary.geometry().cells()[0])
        .unwrap()
        .conserved
        .map(|v| v / ordinary.geometry().cells()[0].volume);
    let magnetic = model().mean_field;
    let dt = 1. / 256.;
    let control = ordinary.step(dt).unwrap();
    let (actual, ledger) = observed.step_with_face_ledger(dt).unwrap();
    assert_eq!(
        ordinary.checkpoint_bytes(b"").unwrap(),
        observed.checkpoint_bytes(b"").unwrap()
    );
    assert_eq!(control.predictor.exchanges, actual.predictor.exchanges);
    assert_eq!(control.corrector.exchanges, actual.corrector.exchanges);
    let mut largest = 0.0_f64;
    for (&key, row) in ledger.faces() {
        let full = ledger.exposure(key, 0., dt).unwrap();
        largest = largest.max(row.swept_volume_correction.abs());
        for (k, value) in q.into_iter().chain(magnetic).enumerate() {
            near(
                row.gcl_exchange[k],
                -row.swept_volume_correction * value,
                2e-16,
            );
            near(
                full.signed[k] + row.gcl_exchange[k],
                actual.corrector.exchanges[&key][k],
                2e-16,
            );
            assert!(full.absolute_net[k] >= full.signed[k].abs() - 2e-18);
        }
        near(
            full.area_time,
            dt * (row.old.area + row.predictor.area) / 2.,
            2e-18,
        );
    }
    assert!(
        largest > 1e-13,
        "the control must exercise a nonzero GCL correction: {largest:e}"
    );
    println!("GCL max_swept_volume_correction={largest:.17e}");
}

#[test]
fn two_active_steps_reproduce_cell_gas_and_induction_budgets() {
    let sites = sites();
    let mut sim = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), |c| {
        let mut q = init(c)?;
        let phase =
            std::f64::consts::TAU * (c.generator.position[0] + 2. * c.generator.position[2]);
        q.potential = [
            0.001 * phase.sin(),
            -0.002 * phase.cos(),
            0.0015 * phase.sin(),
        ];
        Ok(q)
    })
    .unwrap();
    for dt in [1. / 512., 1. / 1024.] {
        let mut expected: std::collections::BTreeMap<_, [f64; 8]> = sim
            .geometry()
            .cells()
            .iter()
            .zip(sim.cells())
            .zip(sim.field())
            .map(|((c, s), b)| {
                (
                    c.generator.id,
                    std::array::from_fn(|k| {
                        if k < 5 {
                            s.conserved[k]
                        } else {
                            c.volume * b[k - 5]
                        }
                    }),
                )
            })
            .collect();
        let (report, ledger) = sim.step_with_face_ledger(dt).unwrap();
        let [a, b] = ledger.interval();
        let mut changing = 0;
        for (&key, row) in ledger.faces() {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                panic!("periodic face")
            };
            let physical = ledger.exposure(key, a, b).unwrap().signed;
            changing +=
                usize::from((5..8).any(|k| (row.old.rate[k] - row.predictor.rate[k]).abs() > 1e-7));
            for (k, p) in physical.into_iter().enumerate() {
                let transfer = p + row.gcl_exchange[k];
                if lo != hi {
                    expected.get_mut(&lo).unwrap()[k] -= transfer;
                    expected.get_mut(&hi).unwrap()[k] += transfer;
                }
            }
        }
        let mut error = 0.0_f64;
        for (i, c) in sim.geometry().cells().iter().enumerate() {
            for (k, value) in expected[&c.generator.id].into_iter().enumerate() {
                let actual = if k < 5 {
                    sim.cells()[i].conserved[k]
                } else {
                    c.volume * report.corrector.target_field[i][k - 5]
                };
                error = error.max((actual - value).abs());
            }
        }
        assert!(
            changing > 0,
            "the second Riemann evaluation must sample an evolving field"
        );
        assert!(error <= 5e-14, "cell-integrated residual {error:e}");
        println!(
            "ACTIVE_BUDGET t={b:.17e} faces={} varying_induction={changing} max_error={error:.17e}",
            ledger.faces().len()
        );
    }
}

#[test]
fn finer_bins_split_at_step_boundaries_and_keep_periodic_images_separate() {
    let dt = 1. / 256.;
    let mut sim = uniform();
    let (_, a) = sim.step_with_face_ledger(dt).unwrap();
    let (_, b) = sim.step_with_face_ledger(dt / 2.).unwrap();
    let steps = [a, b];
    let (&key, _) = steps[0].faces().iter().next().unwrap();
    let (start, end) = (dt / 4., dt + dt / 4.);
    let x = steps[0].exposure(key, start, dt).unwrap();
    let y = steps[1].exposure(key, dt, end).unwrap();
    let z = HeunFaceLedger3::exposure_across(&steps, key, start, end).unwrap();
    for k in 0..8 {
        near(z.signed[k], x.signed[k] + y.signed[k], 1e-18);
        near(
            z.absolute_net[k],
            x.absolute_net[k] + y.absolute_net[k],
            1e-18,
        );
    }
    near(z.area_time, x.area_time + y.area_time, 1e-18);
    let FaceKey3::Interior { lo, hi, .. } = key else {
        panic!("periodic face")
    };
    let absent = FaceKey3::Interior {
        lo,
        hi,
        hi_image: Image3([12, -8, 4]),
    };
    assert!(!steps[0].faces().contains_key(&absent) && !steps[1].faces().contains_key(&absent));
    assert_eq!(
        HeunFaceLedger3::exposure_across(&steps, absent, start, end).unwrap(),
        FaceExposure3::default()
    );
    assert_eq!(
        HeunFaceLedger3::exposure_across(&steps, key, dt, dt).unwrap(),
        FaceExposure3::default()
    );
}

#[test]
fn invalid_bins_and_mixed_trajectories_are_rejected() {
    let dt = 1. / 256.;
    let mut sim = uniform();
    let (_, a) = sim.step_with_face_ledger(dt).unwrap();
    let (&key, _) = a.faces().iter().next().unwrap();
    for (p, q) in [
        (dt, 0.),
        (-dt, dt),
        (0., 2. * dt),
        (f64::NAN, 0.),
        (0., f64::INFINITY),
    ] {
        assert!(a.exposure(key, p, q).is_err());
    }
    let cp = sim.checkpoint_bytes(b"fork").unwrap();
    let (mut fork, _) = PeriodicMhd3::from_checkpoint(&cp).unwrap();
    let (_, b) = fork.step_with_face_ledger(dt).unwrap();
    assert_eq!(a.interval()[1], b.interval()[0]);
    assert!(HeunFaceLedger3::exposure_across(&[a, b], key, 0., 2. * dt).is_err());
    assert!(HeunFaceLedger3::exposure_across(&[], key, 0., 0.).is_err());
    let old = sim.checkpoint_bytes(b"fork").unwrap();
    assert!(sim.step_with_face_ledger(-dt).is_err());
    assert_eq!(sim.checkpoint_bytes(b"fork").unwrap(), old);
}

#[test]
fn entropy_follows_mass_on_deforming_uniform_gas() {
    use mhd_vector_pot::moving3::MeshMotion3;
    let sites = sites();
    let mut sim = PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), |c| {
        let mut state = init(c)?;
        state.conserved[4] += c.volume / (model().eos.gamma() - 1.);
        Ok(state)
    })
    .unwrap();
    let original = sim.checkpoint_bytes(b"").unwrap();
    let dt = 1. / 256.;
    assert!(
        sim.step_with_face_entropy(MeshMotion3::Prescribed, -dt, 100_000)
            .is_err()
    );
    assert_eq!(sim.checkpoint_bytes(b"").unwrap(), original);
    let (step, ledger) = sim
        .step_with_face_entropy(MeshMotion3::Prescribed, dt, 100_000)
        .unwrap();
    assert_eq!(step.corrector.exchanges.len(), ledger.faces.len());
    let specific = 2_f64.ln();
    let mut peak_gcl = 0_f64;
    for (key, face) in &ledger.faces {
        for transported in face.transported {
            near(
                transported,
                step.corrector.exchanges[key][0] * specific,
                3e-15,
            );
        }
        near(
            face.entropy_correction,
            -specific * face.volume_correction,
            3e-15,
        );
        peak_gcl = peak_gcl.max(face.entropy_correction.abs());
    }
    assert!(peak_gcl > 1e-13);
    for cell in ledger.cells.values() {
        for s in cell.specific {
            near(s, specific, 3e-12);
        }
    }
    println!(
        "CONSTANT faces={} peak_gcl={peak_gcl:.17e}",
        ledger.faces.len()
    );
}

#[test]
fn entropy_transports_replay_both_mass_flux_stages() {
    use mhd_vector_pot::moving3::MeshMotion3;
    use std::collections::BTreeMap;
    let start = || {
        let sites = sites();
        PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), |c| {
            let mut state = init(c)?;
            state.conserved[4] += c.generator.position[0] * c.volume;
            Ok(state)
        })
        .unwrap()
    };
    let mut plain = start();
    let mut sim = start();
    let dt = 1. / 256.;
    let control = plain
        .step_with_motion(MeshMotion3::Prescribed, dt, 100_000)
        .unwrap();
    let (step, ledger) = sim
        .step_with_face_entropy(MeshMotion3::Prescribed, dt, 100_000)
        .unwrap();
    assert_eq!(
        plain.checkpoint_bytes(b"").unwrap(),
        sim.checkpoint_bytes(b"").unwrap()
    );
    assert_eq!(step.corrector.exchanges, control.corrector.exchanges);
    let mut sums = BTreeMap::new();
    let mut different = 0;
    let mut signs = [0; 2];
    for (&key, face) in &ledger.faces {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            panic!("periodic face")
        };
        let mut expected = [face.entropy_correction; 2];
        for (stage, mass) in face.mass_rates.into_iter().enumerate() {
            let sign = usize::from(mass < 0.);
            signs[sign] += usize::from(mass != 0.);
            let s = [lo, hi].map(|id| ledger.cells[&id].specific[stage]);
            expected[0] += dt * mass * s[sign] / 2.;
            expected[1] += dt * mass * (s[0] + s[1]) / 4.;
        }
        for (j, value) in expected.into_iter().enumerate() {
            near(value, face.transported[j], 1e-16);
            sums.entry(lo).or_insert([0.; 2])[j] -= value;
            sums.entry(hi).or_insert([0.; 2])[j] += value;
        }
        different += usize::from((expected[0] - expected[1]).abs() > 1e-10);
    }
    assert!(different > 0 && !signs.contains(&0));
    for (id, cell) in &ledger.cells {
        for (actual, expected) in cell.transported.into_iter().zip(sums[id]) {
            near(actual, expected, 1e-15);
        }
    }
    for j in 0..2 {
        near(
            ledger.cells.values().map(|c| c.transported[j]).sum(),
            0.,
            1e-15,
        );
    }
    println!(
        "VARIABLE faces={} different={different} signs={signs:?}",
        ledger.faces.len()
    );
}
