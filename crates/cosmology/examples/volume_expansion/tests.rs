use super::*;

const TEST: Setup = Setup {
    expanding: true,
    offset: true,
    pm: 30,
    steps: 4,
    restart: false,
    refine: false,
};

#[test]
fn registered_arguments() -> Result<()> {
    for regime in ["static", "expanding"] {
        for seed in ["uniform", "offset"] {
            for n in ["30", "33"] {
                for steps in ["2", "4"] {
                    let s = Setup::parse(&[regime, seed, n, steps, "--refine", "--restart"])?;
                    assert_eq!(
                        (s.expanding, s.offset),
                        (regime == "expanding", seed == "offset")
                    );
                    assert!(s.restart && s.refine);
                    assert_eq!(
                        (s.pm.to_string(), s.steps.to_string()),
                        (n.to_owned(), steps.to_owned())
                    );
                }
            }
        }
    }
    for bad in [
        &["static", "uniform", "24", "2"][..],
        &["static", "uniform", "30", "8"],
        &["offset", "expanding", "33", "2"],
        &["static", "uniform", "30", "2", "--restart", "--restart"],
        &["static", "offset", "33", "4", "--unknown"],
    ] {
        assert!(Setup::parse(bad).is_err());
    }
    Ok(())
}

#[test]
fn eds_factors_and_impulses() -> Result<()> {
    for steps in [2, 4] {
        let c = Setup { steps, ..TEST };
        let fixed = Setup {
            expanding: false,
            ..c
        };
        assert_eq!(fixed.time(steps)?, WIDTH);
        assert!((c.time(steps)? - WIDTH).abs() < 2e-15);
        for i in 0..steps {
            let t = c.interval(i)?;
            let m = (t.a * t.b).sqrt();
            assert!((t.k0 - 2. * (m.sqrt() - t.a.sqrt())).abs() < 1e-15);
            assert!((t.k1 - 2. * (t.b.sqrt() - m.sqrt())).abs() < 1e-15);
            assert!((t.drift - 2. * (1. / t.a.sqrt() - 1. / t.b.sqrt())).abs() < 2e-15);
            assert!(t.k0 < t.k1);
            let start = [0.99, -0.5, 0.25];
            let mut p = [Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(2, 0)),
                2.,
                [0.99999, 0., 0.],
                start,
            )?];
            let a = [[1., -2., 3.]];
            let b = [[3., -4., 2.]];
            let (w0, r0) = kick_points(&mut p, &a, t.k0, t.drift)?;
            let x = p[0].position();
            let (w1, r1) = kick_points(&mut p, &b, t.k1, 0.)?;
            let q = p[0].canonical_momentum();
            assert_eq!(p[0].position(), x);
            assert!((x[0] - (0.99999 + t.drift * (start[0] + t.k0) - 1.)).abs() < 1e-15);
            assert_eq!(q, from_fn(|k| start[k] + t.k0 * a[0][k] + t.k1 * b[0][k]));
            assert!((dot(q, q) - dot(start, start) - w0 - w1).abs() < 2e-15 && r0 + r1 < 2e-15);
        }
    }
    Ok(())
}

#[test]
fn finite_volume_modes() -> Result<()> {
    let run = State::new(TEST)?;
    let sample = Sample::read(&run)?;
    let cells = run.gas.synchronized().geometry().cells();
    let mut total = [0., 0.];
    for (c, m) in cells.iter().zip(sample.mass) {
        let width = (12. * c.central_second_moment()?[0][0] / c.volume).sqrt();
        assert!((width - 1. / 3.).abs() < 1e-14);
        let x = c.generator.position[0] + c.centroid_offset[0];
        let exact = (TAU * (x + width / 2.)).sin() - (TAU * (x - width / 2.)).sin();
        let value = measure::mode(x, width, m);
        assert!((value[0] - 2. * m * exact / (TAU * width)).abs() < 1e-15);
        for k in 0..2 {
            total[k] += value[k] / MG;
        }
    }
    let s = (PI / 3.).sin() / (PI / 3.);
    assert!((total[0] - 0.08 * s * s).abs() < 1e-13 && total[1].abs() < 1e-13);
    assert_eq!(measure::mode(0., 0., 0.5), [1., 0.]);
    Ok(())
}

#[test]
fn checkpoint_identity() -> Result<()> {
    let image = State::new(TEST)?.save()?;
    assert_eq!(State::restore(TEST, &image)?.save()?, image);
    for changed in [
        Setup {
            expanding: false,
            ..TEST
        },
        Setup {
            offset: false,
            ..TEST
        },
        Setup { pm: 33, ..TEST },
        Setup { steps: 2, ..TEST },
    ] {
        assert!(State::restore(changed, &image).is_err());
    }
    let mut damaged = image;
    let n = damaged.len();
    damaged[n / 2] ^= 1;
    assert!(State::restore(TEST, &damaged).is_err());
    Ok(())
}

#[test]
fn late_rejection_rolls_back() -> Result<()> {
    let mut state = State::new(TEST)?;
    let bytes = state.save()?;
    let old = state.points.clone();
    let mut calls = 0;
    let result = state.advance(|_, trial| {
        calls += 1;
        if calls == 2 {
            assert_ne!(trial[0].position(), old[0].position());
            assert_ne!(trial[0].canonical_momentum(), old[0].canonical_momentum());
            return Err("injected late rejection".into());
        }
        // A cheap synthetic source with equal and opposite total impulses.
        let acceleration = cosmology::VolumeForces {
            gas: vec![[-MD / MG, 0., 0.]; N],
            particles: vec![[1., 0., 0.]; N],
        };
        Ok(Force {
            value: VolumeTreePm {
                acceleration,
                gas_potential: vec![0.; N],
                particle_potential: vec![0.; N],
                deposited: 0.,
                particle_diagonal: 0.,
                short_gas: 0.,
                short_cross: 0.,
                short_points: 0.,
                evaluations: 0,
            },
            nodes: 0,
            entries: 0,
            u_gas: 0.,
            gas: [-MD, 0., 0.],
            dm: [MD, 0., 0.],
            half_m_phi: 0.,
            a_max: MD / MG,
        })
    });
    assert_eq!(
        result.err().ok_or("accepted late rejection")?.to_string(),
        "injected late rejection"
    );
    assert_eq!(calls, 2);
    assert_eq!(state.save()?, bytes);
    Ok(())
}
