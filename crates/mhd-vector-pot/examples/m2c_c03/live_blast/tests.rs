use super::*;

#[test]
fn registered_blast_cases() -> Result<()> {
    for mode in ["seed", "fixed", "planes", "boost"] {
        for side in ["8", "16"] {
            let args = [mode, side, "4"].map(String::from);
            let case = Case::parse(&args)?;
            if mode == "seed" {
                assert_eq!(case.steps(), 0);
            } else {
                assert_eq!(case.steps(), 16 * case.n as usize);
                assert_eq!(case.time(case.steps()), 0.02);
                for j in 1..=case.steps() {
                    let t = case.time(j - 1);
                    let dt = case.time(j) - t;
                    assert!(dt > 0.);
                    assert_eq!(t + dt, case.time(j));
                }
            }
        }
    }
    for args in [
        "rigid 8 4",
        "planes 32 4",
        "seed 8 1",
        "boost 8 4 extra",
        "fixed 16",
    ] {
        let args = args
            .split_whitespace()
            .map(String::from)
            .collect::<Vec<_>>();
        assert!(Case::parse(&args).is_err());
    }
    Ok(())
}

#[test]
fn analytic_blast_seed_and_boost() -> Result<()> {
    let seed = Case { mode: "seed", n: 8 }.initial()?;
    let boost = Case {
        mode: "boost",
        n: 8,
    }
    .initial()?;
    let shift = [2., -1., 0.5];
    let b = 10. / 2_f64.sqrt();
    let mut hot = 0;
    for (i, c) in seed.geometry().cells().iter().enumerate() {
        let xyz = [i % 8, i / 8 % 8, i / 64].map(|j| (j as f64 + 0.5) / 8.);
        let r2 = xyz.map(|x| (x - 0.5).powi(2)).into_iter().sum::<f64>();
        let p = if r2 < 1. / 64. {
            hot += 1;
            100.
        } else {
            1.
        };
        assert_eq!(c.generator.position, xyz);
        for (sim, v) in [(&seed, [0.; 3]), (&boost, shift)] {
            let q = sim.cells()[i];
            assert_eq!(sim.field()[i], [b, 0., b]);
            assert_eq!(q.potential, [0.; 3]);
            assert_eq!(q.phi, 0.);
            assert_eq!(q.conserved[0], 1. / 512.);
            assert_eq!(sim.generator_velocities()[&c.generator.id], v);
            assert_eq!(sim.primitives()[i].velocity, v);
            assert!((sim.primitives()[i].pressure - p).abs() < 1e-12);
            let expected = 1.5 * p + 50. + 0.5 * dot(v, v);
            assert!((512. * q.conserved[4] - expected).abs() < 1e-12);
        }
    }
    assert_eq!(hot, 8);
    Ok(())
}

#[test]
fn planes_respond_to_pressure() -> Result<()> {
    let case = Case {
        mode: "planes",
        n: 8,
    };
    let mut sim = case.initial()?;
    let initial = totals(sim.cells());
    advance(case, &mut sim, 1, initial)?;
    assert!(sim.generator_velocities().values().all(|w| *w == [0.; 3]));
    let mut means = [[0.; 8]; 3];
    for (i, q) in sim.primitives().iter().enumerate() {
        for (axis, k) in [i % 8, i / 8 % 8, i / 64].into_iter().enumerate() {
            means[axis][k] += q.velocity[axis] / 64.;
        }
    }
    let record = advance(case, &mut sim, 2, initial)?;
    assert_eq!(std::str::from_utf8(&record)?.lines().count(), 1 + 3 * 8 + 2);
    assert!(sim.geometry().cells().iter().any(|c| c.volume != 1. / 512.));
    for (i, c) in sim.geometry().cells().iter().enumerate() {
        let w = sim.generator_velocities()[&c.generator.id];
        for (axis, k) in [i % 8, i / 8 % 8, i / 64].into_iter().enumerate() {
            assert_eq!(w[axis], means[axis][k]);
        }
    }
    Ok(())
}

#[test]
fn blast_checkpoint_identity() -> Result<()> {
    let case = Case {
        mode: "boost",
        n: 8,
    };
    let mut sim = case.initial()?;
    let initial = totals(sim.cells());
    advance(case, &mut sim, 1, initial)?;
    let bytes = case.save(&sim, 1)?;
    assert!(case.restore(&bytes, 2).is_err());
    assert!(
        Case {
            mode: "planes",
            ..case
        }
        .restore(&bytes, 1)
        .is_err()
    );
    let mut replay = case.restore(&bytes, 1)?;
    let mut native = case.restore(&bytes, 1)?;
    let expected = advance(case, &mut sim, 2, initial)?;
    assert_eq!(advance(case, &mut replay, 2, initial)?, expected);
    native.step_with_motion(
        case.motion(),
        case.time(2) - case.time(1),
        PATH_IMAGE_BUDGET,
    )?;
    let endpoint = case.save(&sim, 2)?;
    assert_eq!(case.save(&replay, 2)?, endpoint);
    assert_eq!(case.save(&native, 2)?, endpoint);
    Ok(())
}
