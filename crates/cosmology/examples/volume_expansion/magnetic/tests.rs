use super::*;

#[test]
fn registered_cases() -> Result<()> {
    for regime in ["static", "expanding"] {
        for field in ["zero", "guide"] {
            for (seed, steps) in [("uniform", "2"), ("offset", "2"), ("offset", "4")] {
                let case = Case::parse(&[regime, seed, field, steps])?;
                assert_eq!(case.guide, field == "guide");
                assert_eq!(case.setup.expanding, regime == "expanding");
                assert_eq!(case.setup.offset, seed == "offset");
                assert_eq!(case.setup.steps.to_string(), steps);
                assert_eq!(case.setup.restart, steps == "4");
                assert_eq!(case.setup.pm, 30);
                assert!(!case.setup.refine);
            }
        }
    }
    for bad in [
        &["static", "uniform", "zero", "4"][..],
        &["expanding", "uniform", "zero", "2", "--refine"],
        &["expanding", "offset", "zero", "8"],
        &["expanding", "offset", "axial", "2"],
        &["static", "offset", "guide"],
        &["static", "unknown", "guide", "2"],
    ] {
        assert!(Case::parse(bad).is_err());
    }
    Ok(())
}

#[test]
fn paired_material_and_harmonic_energy() -> Result<()> {
    let case = Case::parse(&["expanding", "offset", "guide", "2"])?;
    let guide = Evolution::initial(case)?;
    let zero = Evolution::initial(Case {
        guide: false,
        ..case
    })?;
    let legacy = State::new(case.setup)?;
    let b = [0., 0.125 * MG.sqrt(), 0.];
    let mut excess = 0.;
    let fixed = legacy.gas.synchronized();
    assert_eq!(
        fixed.checkpoint_bytes(b"")?,
        zero.gas.checkpoint_bytes(b"")?
    );
    assert_eq!(guide.points, legacy.points);
    assert_eq!(zero.points, legacy.points);
    for (i, c) in guide.gas.geometry().cells().iter().enumerate() {
        let q = guide.gas.cells()[i];
        let h = zero.gas.cells()[i];
        assert_eq!(q.conserved[..4], h.conserved[..4]);
        assert_eq!(q.potential, [0.; 3]);
        assert_eq!(q.phi, 0.);
        assert_eq!(guide.gas.field()[i], b);
        assert!(
            (guide.gas.primitives()[i].pressure - zero.gas.primitives()[i].pressure).abs() < 1e-15
        );
        let delta = q.conserved[4] - h.conserved[4];
        assert!((delta - 0.5 * c.volume * dot(b, b)).abs() < 1e-15);
        excess += delta;
    }
    assert!((excess - 0.5 * dot(b, b)).abs() < 1e-15);
    let sample = guide.sample()?;
    assert!((sample.eg - zero.sample()?.eg - excess).abs() < 1e-15);
    Ok(())
}

#[test]
fn source_order_and_kick_work() -> Result<()> {
    let case = Case::parse(&["expanding", "offset", "guide", "2"])?;
    let mut state = Evolution::initial(case)?;
    let t = case.setup.interval(0)?;
    let mid = (t.a * t.b).sqrt();
    let mut kick = Kick::default();
    let g = [0.125, -0.5, 0.25];
    let before = state.gas.cells().to_vec();
    kick.gas(&mut state.gas, &[g; N], t.k0)?;
    let mut text = String::new();
    let w0 = source(&mut state.gas, t.a, mid, 1, "open", &mut text)?;
    // No drift in this source-only identity. The comoving guide stays uniform.
    let w1 = source(&mut state.gas, mid, t.b, 1, "close", &mut text)?;
    kick.gas(&mut state.gas, &[g; N], t.k1)?;
    let m = 0.5 * case.bc().powi(2);
    assert!((w0 - (mid - t.a) * m).abs() < 1e-17);
    assert!((w1 - (t.b - mid) * m).abs() < 1e-17);
    assert_eq!(text.lines().count(), 2 * (N + 1));
    assert_eq!(state.gas.time(), 0.);
    let mut de = 0.;
    for (x, y) in before.iter().zip(state.gas.cells()) {
        for (k, v) in g.into_iter().enumerate() {
            let dp = y.conserved[k + 1] - x.conserved[k + 1];
            assert!((dp - x.conserved[0] * (t.k0 + t.k1) * v).abs() < 1e-17);
        }
        de += y.conserved[4] - x.conserved[4];
    }
    assert!(kick.error < 1e-15);
    assert!((de - kick.work - w0 - w1).abs() < 1e-15);
    Ok(())
}

#[test]
fn magnetic_checkpoint_identity() -> Result<()> {
    let case = Case::parse(&["expanding", "offset", "guide", "4"])?;
    let state = Evolution::initial(case)?;
    let mut bytes = state.save()?;
    let copy = Evolution::restore(case, &bytes)?;
    assert_eq!(copy.sample()?.text, state.sample()?.text);
    for changed in [
        Case::parse(&["expanding", "offset", "zero", "4"])?,
        Case::parse(&["expanding", "offset", "guide", "2"])?,
        Case::parse(&["static", "offset", "guide", "4"])?,
    ] {
        assert!(Evolution::restore(changed, &bytes).is_err());
    }
    let j = bytes.len() / 2;
    bytes[j] ^= 1;
    assert!(Evolution::restore(case, &bytes).is_err());
    Ok(())
}

#[test]
fn volume_restart_binds_work_policy_and_seed() -> Result<()> {
    let base = Case::parse(&["expanding", "offset", "guide", "4"])?;
    let work = Case::parse(&["expanding", "offset", "guide", "4", "--volume-work"])?;
    let axes = Case::parse(&["expanding", "axes", "guide", "4", "--volume-work"])?;
    let shear = Case::parse(&["expanding", "axes", "guide", "4"])?;
    for case in [work, axes, base, shear] {
        let run = Evolution::initial(case)?;
        let bytes = run.save()?;
        for target in [base, work, axes, shear] {
            assert_eq!(Evolution::restore(target, &bytes).is_ok(), case == target);
        }
    }
    for bad in [
        &["expanding", "axes", "zero", "2"][..],
        &["static", "axes", "guide", "2"],
        &[
            "expanding",
            "offset",
            "guide",
            "4",
            "--volume-work",
            "--volume-work",
        ],
    ] {
        assert!(Case::parse(bad).is_err());
    }
    Ok(())
}

#[test]
fn moving_work_preserves_momentum_field_and_closure_on_rejection() -> Result<()> {
    let case = Case::parse(&["expanding", "axes", "guide", "4", "--volume-work"])?;
    let mut run = Evolution::initial(case)?;
    run.gas
        .step_with_motion(MOTION, case.setup.interval(0)?.drift, 100_000)?;
    let gas = &mut run.gas;
    let (old, q, field, velocity, time) = (
        gas.cells().to_vec(),
        gas.primitives().to_vec(),
        gas.field().to_vec(),
        gas.generator_velocities().clone(),
        gas.time(),
    );
    assert!(velocity.values().any(|&v| norm(v) > 1e-4));
    let bytes = gas.checkpoint_bytes(b"work")?;
    let (mut reference, _) = PeriodicMhd3::from_checkpoint(&bytes)?;
    let g = [[-0.25, 0.5, -0.75]; N];
    let dt = 1. / 4096.;
    assert!(gas.kick_fixed_mhd_with_work(&g, dt, &[0.; N]).is_err());
    assert!(
        gas.kick_synchronized_mhd_with_work(&g, dt, &[0.; N - 1])
            .is_err()
    );
    for last in [f64::NAN, f64::INFINITY, -1.] {
        let mut invalid = [1e-10; N];
        invalid[N - 1] = last;
        assert!(
            gas.kick_synchronized_mhd_with_work(&g, dt, &invalid)
                .is_err()
        );
        assert_eq!(gas.checkpoint_bytes(b"work")?, bytes);
    }
    reference.kick_synchronized_mhd(&g, dt)?;
    let heat: [f64; N] = from_fn(|j| (j as f64 - 13.) * 1e-10);
    let work: [f64; N] =
        from_fn(|j| reference.cells()[j].conserved[4] - old[j].conserved[4] + heat[j]);
    gas.kick_synchronized_mhd_with_work(&g, dt, &work)?;
    assert_eq!(gas.time(), time);
    assert_eq!(gas.generator_velocities(), &velocity);
    assert_eq!(gas.field(), field);
    for j in 0..N {
        let c = gas.cells()[j];
        assert_eq!(c.conserved[..4], reference.cells()[j].conserved[..4]);
        assert_eq!(c.potential, old[j].potential);
        assert_eq!(c.phi, old[j].phi);
        assert!((c.conserved[4] - old[j].conserved[4] - work[j]).abs() < 1e-15);
        let dp = (GAMMA - 1.) * heat[j] / gas.geometry().cells()[j].volume;
        assert!((gas.primitives()[j].pressure - q[j].pressure - dp).abs() < 1e-12);
    }
    let bytes = gas.checkpoint_bytes(b"accepted")?;
    let (mut copy, _) = PeriodicMhd3::from_checkpoint(&bytes)?;
    for state in [&mut *gas, &mut copy] {
        state.step_with_motion(MOTION, case.setup.interval(1)?.drift, 100_000)?;
    }
    assert_eq!(
        gas.checkpoint_bytes(b"next")?,
        copy.checkpoint_bytes(b"next")?
    );
    Ok(())
}

#[test]
fn failed_late_volume_check_restores_both_species_and_budget() -> Result<()> {
    let case = Case::parse(&["expanding", "offset", "guide", "2", "--volume-work"])?;
    let mut run = Evolution::initial(case)?;
    let pm = ParticleMesh::gaussian_split(case.setup.pm, 1., SOFTENING)?;
    let before = run.save()?;
    let mut old = run.sample()?;
    old.eg += 1.;
    let mut budget = Budget::default();
    let err = run
        .advance(&pm, &old, &mut budget)
        .err()
        .ok_or("accepted an invalid work ledger")?;
    assert!(err.to_string().contains("remaining particle work"), "{err}");
    assert!(budget.start.is_none());
    assert_eq!(budget.end, 0.);
    assert_eq!(budget.sums.transported, 0.);
    assert_eq!(run.save()?, before);
    Ok(())
}
