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
        let mut state = State::initial(case, Grid::Original)?;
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
    let mut state = State::initial(Case::Guide, Grid::Original)?;
    let mut bytes = state.checkpoint()?;
    let restored = State::restore(Case::Guide, Grid::Original, &bytes)?;
    assert_eq!(restored.dm, state.dm);
    assert!(restored.checkpoint()? == bytes);
    assert!(State::restore(Case::Zero, Grid::Original, &bytes).is_err());
    let index = bytes.len() / 2;
    bytes[index] ^= 1;
    assert!(State::restore(Case::Guide, Grid::Original, &bytes).is_err());
    // Valid digests must not hide a mismatched physical clock or reordered particles.
    state.j = 1;
    assert!(State::restore(Case::Guide, Grid::Original, &state.checkpoint()?).is_err());
    state.j = 0;
    state.dm.swap(0, 1);
    assert!(State::restore(Case::Guide, Grid::Original, &state.checkpoint()?).is_err());
    Ok(())
}

#[test]
fn kick_matches_mean_velocity() -> Result<()> {
    let mut state = State::initial(Case::Guide, Grid::Original)?;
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
        let state = State::initial(case, Grid::Original)?;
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
    let state = State::initial(case, Grid::Original)?;
    let bytes = state.checkpoint()?;
    let copy = State::restore(case, Grid::Original, &bytes)?;
    assert!(copy.checkpoint()? == bytes);
    assert_eq!(copy.dm, state.dm);
    for other in [
        "guide 32",
        "warm-zero 8 32",
        "warm-guide 16 32",
        "warm-guide 8 64",
    ] {
        assert!(State::restore(parse(other)?, Grid::Original, &bytes).is_err());
    }
    Ok(())
}

#[test]
fn matched_grid_selection() -> Result<()> {
    for (flag, expected) in [
        ("--fixed-linear", Grid::FixedLinear),
        ("--planes", Grid::Planes),
    ] {
        let args = [flag, "warm-guide", "8", "32"].map(str::to_string);
        let (grid, case) = Grid::parse(&args)?;
        assert_eq!(grid, expected);
        assert_eq!(case, parse("warm-guide 8 32")?);
        assert_eq!(grid.face(), FaceReconstruction3::LimitedLinear);
        assert!(Grid::parse(&args[..3]).is_err());
        let mut duplicate = vec![flag.to_string()];
        duplicate.extend(args);
        assert!(Grid::parse(&duplicate).is_err());
    }
    let (base, case) = Grid::parse(&["guide", "32"].map(str::to_string))?;
    assert_eq!(base, Grid::Original);
    assert_eq!(base.header(case), "EXPANDING_GUIDE_V1");
    assert_eq!(base.face(), FaceReconstruction3::CartesianDriftHlld);
    assert!(Grid::parse(&["--other", "guide", "32"].map(str::to_string)).is_err());
    Ok(())
}

#[test]
fn matched_initial_catalogue_and_policy() -> Result<()> {
    let case = parse("warm-guide 8 32")?;
    let fixed = State::initial(case, Grid::FixedLinear)?;
    let planes = State::initial(case, Grid::Planes)?;
    assert_eq!(fixed.catalogue()?, planes.catalogue()?);
    assert_eq!(fixed.gas.field(), planes.gas.field());
    for (a, b) in fixed.gas.cells().iter().zip(planes.gas.cells()) {
        assert_eq!(a.conserved, b.conserved);
        assert_eq!(a.potential, b.potential);
        assert_eq!(a.phi, b.phi);
    }
    for state in [fixed, planes] {
        let bytes = state.checkpoint()?;
        for grid in [Grid::Original, Grid::FixedLinear, Grid::Planes] {
            assert_eq!(
                State::restore(case, grid, &bytes).is_ok(),
                state.grid == grid
            );
        }
    }
    Ok(())
}

#[test]
fn moving_gas_kicks_and_restart() -> Result<()> {
    moving_restart(Grid::Planes)
}

#[test]
fn compact_motion_and_restart() -> Result<()> {
    moving_restart(Grid::PlanesCompact)
}

#[test]
fn product_motion_and_restart() -> Result<()> {
    moving_restart(Grid::PlanesProduct)
}

#[test]
fn half_softening_motion_and_restart() -> Result<()> {
    moving_restart(Grid::PlanesProductE32)
}

#[test]
fn half_softening_catalogue_and_geometry() -> Result<()> {
    compare_geometry(
        ["--fixed-product-e32", "--planes-product-e32"],
        FaceReconstruction3::ProductHlld,
    )
}

#[test]
fn softening_changes_gravity_and_binds_the_checkpoint() -> Result<()> {
    let case = parse("warm-guide 8 32")?;
    for (old, half) in [
        (Grid::FixedProduct, Grid::FixedProductE32),
        (Grid::PlanesProduct, Grid::PlanesProductE32),
    ] {
        assert_eq!((old.softening(), half.softening()), (1. / 16., 1. / 32.));
        let a = State::initial(case, old)?;
        let b = State::initial(case, half)?;
        assert_eq!(a.catalogue()?, b.catalogue()?);
        assert_eq!(a.gas.field(), b.gas.field());
        assert!(State::restore(case, old, &b.checkpoint()?).is_err());
        assert!(State::restore(case, half, &a.checkpoint()?).is_err());
        let force = |state: &State| -> Result<_> {
            let mesh = ParticleMesh::gaussian_split_tsc(case.pm(), 1., state.grid.softening())?
                .with_octree(0., Multipole::Quadrupole)?;
            Ok(state.field(&mesh)?.acceleration)
        };
        assert!(
            force(&a)?
                .iter()
                .zip(force(&b)?)
                .any(|(x, y)| (x[0] - y[0]).abs() > 1e-12)
        );
    }
    Ok(())
}

fn moving_restart(grid: Grid) -> Result<()> {
    let case = parse("warm-guide 8 32")?;
    let mesh = ParticleMesh::gaussian_split_tsc(case.pm(), 1., grid.softening())?
        .with_octree(0., Multipole::Quadrupole)?;
    let mut state = State::initial(case, grid)?;
    let initial = state.field(&mesh)?;
    let (new, data) = state.advance(&mesh, &initial)?;
    assert!(data[4] > 0. && data[4] <= 1.);
    assert!(data[17] < 1e-12 && data[18] < 1e-9);
    assert!(data[19] > 1e-10 && data[20] > 1e-10);
    let bytes = state.checkpoint()?;
    let mut restored = State::restore(case, grid, &bytes)?;
    assert_eq!(
        restored.gas.generator_velocities(),
        state.gas.generator_velocities()
    );
    for other in [
        Grid::FixedLinear,
        Grid::FixedCompact,
        Grid::Planes,
        Grid::PlanesCompact,
        Grid::FixedProduct,
        Grid::PlanesProduct,
        Grid::FixedProductE32,
        Grid::PlanesProductE32,
    ] {
        if grid != other {
            assert!(State::restore(case, other, &bytes).is_err());
        }
    }
    let rebuilt = restored.field(&mesh)?;
    let (_, a) = state.advance(&mesh, &new)?;
    let (_, b) = restored.advance(&mesh, &rebuilt)?;
    assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
    assert!(state.checkpoint()? == restored.checkpoint()?);
    Ok(())
}

#[test]
fn compact_catalogue_and_geometry() -> Result<()> {
    compare_geometry(
        ["--fixed-compact", "--planes-compact"],
        FaceReconstruction3::CompactCellAveragesHlld,
    )
}

#[test]
fn product_catalogue_and_geometry() -> Result<()> {
    compare_geometry(
        ["--fixed-product", "--planes-product"],
        FaceReconstruction3::ProductHlld,
    )
}

fn compare_geometry(flags: [&str; 2], face: FaceReconstruction3) -> Result<()> {
    let case = parse("warm-zero 8 32")?;
    let linear = State::initial(case, Grid::FixedLinear)?;
    for (flag, moving) in flags.into_iter().zip([false, true]) {
        let args = [flag, "warm-zero", "8", "32"].map(str::to_string);
        let (grid, parsed) = Grid::parse(&args)?;
        assert_eq!(parsed, case);
        assert_eq!(grid.moving(), moving);
        assert_eq!(grid.face(), face);
        let mut state = State::initial(case, grid)?;
        assert_eq!(linear.catalogue()?, state.catalogue()?);
        assert_eq!(linear.gas.field(), state.gas.field());
        let bytes = state.checkpoint()?;
        assert!(State::restore(case, Grid::FixedLinear, &bytes).is_err());
        assert!(State::restore(case, grid, &bytes)?.checkpoint()? == bytes);
        let (_, dt, _) = case.clock(0)?;
        let (report, _) = grid.drift(&mut state.gas, dt)?;
        let [gcl, _, volume, speed] = grid::motion(&state.gas, &report)?;
        assert!(gcl < 1e-12);
        assert_eq!(volume > 1e-10, moving);
        assert_eq!(speed > 1e-10, moving);
        assert!(state.gas.field().iter().all(|b| *b == [0.; 3]));
    }
    Ok(())
}

#[test]
fn fixed_and_moving_flux_limits() -> Result<()> {
    let case = parse("warm-zero 8 32")?;
    for grid in [Grid::FixedLinear, Grid::Planes] {
        let mut state = State::initial(case, grid)?;
        let bytes = state.checkpoint()?;
        assert!(grid.drift(&mut state.gas, 100.).is_err());
        assert!(state.checkpoint()? == bytes);
        let (_, dt, _) = case.clock(0)?;
        let (report, _) = grid.drift(&mut state.gas, dt)?;
        let [gcl, _, volume, speed] = grid::motion(&state.gas, &report)?;
        assert!(gcl < 1e-12);
        assert_eq!(volume > 1e-10, grid == Grid::Planes);
        assert_eq!(speed > 1e-10, grid == Grid::Planes);
        let work = state.expand(START, case.epoch(1))?;
        assert_eq!(work.integral, 0.);
        assert_eq!(work.work, 0.);
        assert!(state.gas.field().iter().all(|b| *b == [0.; 3]));
    }
    Ok(())
}
