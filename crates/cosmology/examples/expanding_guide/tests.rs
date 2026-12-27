use super::*;

fn parse(s: &str) -> Result<Case> {
    Case::parse(&s.split_whitespace().map(str::to_string).collect::<Vec<_>>())
}

#[test]
fn registered_cases() {
    assert_eq!(parse("guide 32").unwrap(), Case::Guide);
    assert_eq!(parse("zero 32").unwrap(), Case::Zero);
    for line in [
        "",
        "guide",
        "warm 32",
        "guide 16",
        "zero 64",
        "guide 032",
        "zero 32 extra",
    ] {
        assert!(parse(line).is_err());
    }
    assert_eq!(Case::Guide.epoch(0), START);
    assert_eq!(Case::Guide.epoch(32), END);
    assert_eq!(wrap(-1e-25), 0.);
    let time: f64 = (0..32).map(|i| Case::Guide.clock(i).unwrap().1).sum();
    assert!((time - 2. * (START.sqrt().recip() - END.sqrt().recip())).abs() < 1e-13);
}

#[test]
fn source_preserves_uniform_material() -> Result<()> {
    for case in [Case::Zero, Case::Guide] {
        let mut state = State::initial(case)?;
        let dm = state.dm.clone();
        let initial: Vec<_> = state.gas.cells().iter().map(|u| u.conserved).collect();
        let change = state.expand(START, END)?;
        let expected = 0.5 * case.guide().powi(2);
        assert!((change.integral - expected).abs() < 1e-14);
        assert!((change.work - (END - START) * expected).abs() < 1e-14);
        assert!(change.pressure_error < 1e-10 && change.flux_error < 1e-13);
        assert_eq!(state.dm, dm);
        for (u, v) in initial.iter().zip(state.gas.cells()) {
            assert_eq!(u[..4], v.conserved[..4]);
            assert!(((v.conserved[4] - u[4]) * case.cells() as f64 - change.work).abs() < 1e-13);
        }
        let reverse = state.expand(END, START)?;
        assert!((change.work + reverse.work).abs() < 1e-14);
    }
    Ok(())
}

#[test]
fn restart_seals_clock_and_species() -> Result<()> {
    let mut state = State::initial(Case::Guide)?;
    let mut bytes = state.checkpoint()?;
    let restored = State::restore(Case::Guide, &bytes)?;
    assert_eq!(restored.dm, state.dm);
    assert!(restored.checkpoint()? == bytes);
    assert!(State::restore(Case::Zero, &bytes).is_err());
    let index = bytes.len() / 2;
    bytes[index] ^= 1;
    assert!(State::restore(Case::Guide, &bytes).is_err());
    // Valid digests must not hide a mismatched physical clock or reordered particles.
    state.j = 1;
    assert!(State::restore(Case::Guide, &state.checkpoint()?).is_err());
    state.j = 0;
    state.dm.swap(0, 1);
    assert!(State::restore(Case::Guide, &state.checkpoint()?).is_err());
    Ok(())
}

#[test]
fn kick_matches_mean_velocity() -> Result<()> {
    let mut state = State::initial(Case::Guide)?;
    let before = state.gas.field().to_vec();
    let g = [0.125, -0.25, 0.0625];
    let dt = 1. / 64.;
    let acceleration = vec![g; 2 * state.case.cells()];
    let kick = state.kick(&acceleration, dt)?;
    let w = 0.5 * dt * dt * dot(g, g);
    assert!((kick.gas - GAS * w).abs() < 1e-14 && (kick.dm - (1. - FB) * RHO * w).abs() < 1e-14);
    assert!(kick.error < 1e-14 && (state.gravity - RHO * w).abs() < 1e-14);
    let inverse: Vec<_> = acceleration.iter().map(|v| v.map(|x| -x)).collect();
    state.kick(&inverse, dt)?;
    assert!(state.gravity.abs() < 1e-14);
    assert_eq!(state.gas.field(), before);
    assert!(
        state
            .gas
            .primitives()
            .iter()
            .all(|u| (u.pressure / PRESSURE - 1.).abs() < 1e-10)
    );
    assert!(state.dm.iter().all(|p| p.canonical_momentum() == [0.; 3]));
    Ok(())
}

#[test]
fn warm_cases_and_clocks() -> Result<()> {
    for name in ["warm-zero", "warm-guide"] {
        for n in [8, 16] {
            for steps in [32, 64] {
                let case = parse(&format!("{name} {n} {steps}"))?;
                assert!(case.warm());
                assert_eq!(case.name(), name);
                assert_eq!(case.guide() != 0., name == "warm-guide");
                assert_eq!((case.side(), case.pm(), case.steps()), (n, 4 * n, steps));
                assert_eq!(case.epoch(0), START);
                assert_eq!(case.epoch(steps), END);
                let mut drift = 0.;
                for j in 0..steps {
                    let ratio = case.epoch(j + 1) / case.epoch(j);
                    assert!((ratio.ln() * steps as f64 - (END / START).ln()).abs() < 1e-13);
                    drift += case.clock(j)?.1;
                }
                assert!((drift - 2. * (START.sqrt().recip() - END.sqrt().recip())).abs() < 1e-13);
            }
        }
    }
    for invalid in [
        "warm-zero 32",
        "warm-guide 8 16",
        "warm-guide 08 32",
        "warm-zero 32 64",
        "warm-zero 8 32 guide",
        "zero 8 32",
        "guide 16 32",
    ] {
        assert!(parse(invalid).is_err());
    }
    Ok(())
}

#[test]
fn warm_signed_modes_and_material() -> Result<()> {
    let amplitude = 1e-3 * (PI / 8.).sin() / (PI / 8.);
    for name in ["warm-zero", "warm-guide"] {
        let case = parse(&format!("{name} 8 32"))?;
        let state = State::initial(case)?;
        let points = state.catalogue()?;
        for (i, u) in state.gas.primitives().iter().enumerate() {
            let phase = TAU * ((i % 8) as f64 + 0.5) / 8.;
            let ratio = 1. + amplitude * phase.cos();
            assert!((u.density / GAS - ratio).abs() < 1e-12);
            assert!((u.pressure / PRESSURE - ratio.powf(GAMMA)).abs() < 1e-12);
            assert!((u.velocity[0] + START.sqrt() * amplitude * phase.sin() / TAU).abs() < 1e-14);
            assert_eq!(u.magnetic, [0., START.sqrt() * case.guide(), 0.]);
            let label = (i % 8) as f64 / 8.;
            let dx = -1e-3 * (TAU * label).sin() / TAU;
            assert_eq!(state.dm[i].position()[0], wrap(label + dx));
            assert_eq!(
                state.dm[i].canonical_momentum(),
                [START.sqrt() * dx, 0., 0.]
            );
        }
        let m = observe::modes(&state, &points, 1);
        assert!((m[0] - amplitude).abs() < 1e-13);
        assert!((m[2] - 1e-3).abs() < 2e-10); // 2 J_1(δ) = δ − δ³/8 + …
        assert!((m[5] + START.sqrt() * amplitude / TAU).abs() < 1e-14);
        assert!((m[8] / PRESSURE - GAMMA * amplitude).abs() < 1e-10);
        for k in [1, 3, 4, 6, 7, 9] {
            assert!(m[k].abs() < 1e-13);
        }
        for r in [2, 3] {
            let harmonic = observe::modes(&state, &points, r);
            // Neither the displaced point density nor P* is a pure sinusoid.
            for k in [0, 1, 4, 5, 6, 7] {
                assert!(harmonic[k].abs() < 1e-13);
            }
        }
    }
    Ok(())
}

#[test]
fn warm_restart_identity() -> Result<()> {
    let case = parse("warm-guide 8 32")?;
    let state = State::initial(case)?;
    let bytes = state.checkpoint()?;
    let copy = State::restore(case, &bytes)?;
    assert!(copy.checkpoint()? == bytes);
    assert_eq!(copy.dm, state.dm);
    for other in [
        "guide 32",
        "warm-zero 8 32",
        "warm-guide 16 32",
        "warm-guide 8 64",
    ] {
        assert!(State::restore(parse(other)?, &bytes).is_err());
    }
    Ok(())
}
