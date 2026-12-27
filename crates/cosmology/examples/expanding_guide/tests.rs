use super::*;

#[test]
fn registered_cases() {
    let parse =
        |s: &str| Case::parse(&s.split_whitespace().map(str::to_string).collect::<Vec<_>>());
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
    assert_eq!(epoch(0), START);
    assert_eq!(epoch(STEPS), END);
    assert_eq!(wrap(-1e-25), 0.);
    let time: f64 = (0..STEPS).map(|i| clock(i).unwrap().1).sum();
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
            assert!(((v.conserved[4] - u[4]) * CELLS as f64 - change.work).abs() < 1e-13);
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
    let acceleration = vec![g; 2 * CELLS];
    let kick = state.kick(&acceleration, dt)?;
    let w = 0.5 * dt * dt * dot(g, g);
    assert!(
        (kick.gas - GAS * w).abs() < 1e-14
            && (kick.dm - POINT_MASS * CELLS as f64 * w).abs() < 1e-14
    );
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
