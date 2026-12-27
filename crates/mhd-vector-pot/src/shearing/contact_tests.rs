use super::*;

const DT: f64 = 1. / 128.;

fn config() -> Config {
    Config {
        cells: [8, 8, 1],
        lengths: [8., 8., 1.],
        orbit: OrbitalShear3 {
            rate: 0.,
            shear: 0.,
        },
        gamma: 2.,
        mean: [0.; 3],
        vertical_speed: 0.,
    }
}

fn disc() -> Disc {
    Disc {
        gravity: Gravity::Sheet(0.2),
        beta: None,
        regularize: true,
    }
}

fn gas(density: f64) -> Initial {
    Initial {
        density,
        pressure: 1.,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}

#[test]
fn stationary_contacts_keep_their_density() {
    // Alternate y rows so the only density mode is the omitted azimuthal
    // Nyquist mode. There is no gravitational acceleration, and every y face
    // has a stationary contact with a tangential jump and blend weight one.
    let mut trial = ShearingBox::new_disc(config(), disc(), |[_, y, _]| {
        let even = (y as usize).is_multiple_of(2);
        Initial {
            peculiar: [if even { 0.25 } else { -0.25 }, 0., 0.],
            ..gas(if even { 1. } else { 3. })
        }
    })
    .unwrap();
    let mut legacy = trial.clone();
    let initial = trial.snapshot().clone();
    trial.step_contact(DT).unwrap();
    legacy.step(DT).unwrap();
    for (a, b) in trial.snapshot().state.iter().zip(&initial.state) {
        for (now, old) in a.conserved.into_iter().zip(b.conserved) {
            assert!((now - old).abs() < 1e-14);
        }
    }
    assert!(legacy.snapshot().state[0].conserved[0] > initial.state[0].conserved[0]);
    assert!(legacy.snapshot().state[0].conserved[1] < initial.state[0].conserved[1]);
    assert_eq!(totals(&trial.snapshot().state), initial.initial);
}

#[test]
fn strong_expansion_keeps_the_two_wave_fallback() {
    let sim = ShearingBox::new_disc(config(), disc(), |[_, y, _]| Initial {
        pressure: if y < 4. { 2. } else { 1. },
        peculiar: [0., if y < 4. { -3. } else { 1. }, 0.],
        ..gas(1.)
    })
    .unwrap();
    // At y=4 the pressure ratio gives full weight to the average solve.
    // Its outer signals are -5 and 3, and the star pressure is negative.
    // The HLL mass flux is (3*(-3) - (-5)*1)/8 = -1/2, whereas symmetric
    // Rusanov would give -1. The uniform inflow face at y=3 carries -3.
    let rate = config()
        .rates(
            sim.mesh(),
            sim.snapshot(),
            sim.eos,
            DT,
            AverageFlux::Contact,
            None,
        )
        .unwrap();
    assert!((rate.cells[3 * 8].conserved[0] + 2.5).abs() < 1e-14);
}

#[test]
fn partial_blend_uses_cell_averages_and_the_original_sensor() {
    let sim = ShearingBox::new_disc(config(), disc(), |[_, y, _]| Initial {
        peculiar: [0., 0.25, 0.],
        ..gas(if y < 4. { 1. } else { 1.5 })
    })
    .unwrap();
    let rate = config()
        .rates(
            sim.mesh(),
            sim.snapshot(),
            sim.eos,
            DT,
            AverageFlux::Contact,
            None,
        )
        .unwrap();
    // Unit-area faces, upwind state at y=4. The centred slope gives a
    // left trace of 1.125, the cell average is 1, and the sensor is 1/5.
    // The inflow at y=3 has density 1 after the original trace clamp.
    let outflow = 0.25 * (0.84 * 1.125 + 0.16 * 1.);
    assert!((rate.cells[3 * 8].conserved[0] - (0.25 - outflow)).abs() < 1e-14);
    assert!(totals(&rate.cells)[0].abs() < 1e-14);
}

#[test]
fn inactive_blend_keeps_legacy_bytes() {
    let mut trial = ShearingBox::new_disc(config(), disc(), |[_, y, _]| Initial {
        peculiar: [0., 0.25, 0.],
        ..gas(if y < 4. { 1. } else { 1.125 })
    })
    .unwrap();
    let mut legacy = trial.clone();
    trial.step_contact(DT).unwrap();
    legacy.step(DT).unwrap();
    assert_eq!(trial.checkpoint().unwrap(), legacy.checkpoint().unwrap());
}

#[test]
fn stage_observation_and_restart_preserve_the_per_step_choice() {
    let mut c = config();
    c.orbit = OrbitalShear3 {
        rate: 1.,
        shear: 1.5,
    };
    let law = Transport {
        viscosity: 0.001,
        conductivity: 0.06,
        resistivity: 0.,
    };
    let mut observed = ShearingBox::new_with_transport(
        c,
        Disc {
            beta: Some(20.),
            ..disc()
        },
        law,
        |[x, _, _]| Initial {
            peculiar: [0.125, if x < 0. { -0.25 } else { 0.25 }, 0.],
            ..gas(if x < 0. { 1. } else { 1.5 })
        },
    )
    .unwrap();
    let mut plain = observed.clone();
    let stages = observed.step_contact_with_work(DT).unwrap();
    assert_eq!(stages.map(|w| w.time), [0., DT, DT / 2.]);
    assert!((stages[0].face - stages[0].riemann).abs() > 1e-12);
    plain.step_contact(DT).unwrap();
    let bytes = observed.checkpoint().unwrap();
    assert_eq!(bytes, plain.checkpoint().unwrap());
    let mut resumed = ShearingBox::restart(&bytes).unwrap();
    resumed.step_contact(DT).unwrap();
    observed.step_contact_with_work(DT).unwrap();
    assert_eq!(
        observed.checkpoint().unwrap(),
        resumed.checkpoint().unwrap()
    );
    // A regular step still selects the old blend after the experimental call.
    plain.step(DT).unwrap();
    let mut other = ShearingBox::restart(&bytes).unwrap();
    other.step_with_work(DT).unwrap();
    assert_eq!(plain.checkpoint().unwrap(), other.checkpoint().unwrap());
    assert_ne!(plain.checkpoint().unwrap(), resumed.checkpoint().unwrap());
}

#[test]
fn rejected_contact_steps_are_atomic() {
    let reject = |c, d, seed, dt| {
        let mut sim = ShearingBox::new_disc(c, d, |_| seed).unwrap();
        let original = sim.checkpoint().unwrap();
        assert!(sim.step_contact(dt).is_err());
        assert_eq!(sim.checkpoint().unwrap(), original);
        assert!(sim.step_contact_with_work(dt).is_err());
        assert_eq!(sim.checkpoint().unwrap(), original);
    };
    let c = config();
    let d = disc();
    let p = gas(1.);
    reject(
        c,
        Disc {
            regularize: false,
            ..d
        },
        p,
        DT,
    );
    reject(
        c,
        Disc {
            gravity: Gravity::None,
            ..d
        },
        p,
        DT,
    );
    reject(
        Config {
            vertical_speed: 0.5,
            ..c
        },
        d,
        p,
        DT,
    );
    reject(
        Config {
            mean: [0., 0., 1.],
            ..c
        },
        d,
        p,
        DT,
    );
    reject(
        c,
        d,
        Initial {
            potential: [0., 0., 1.],
            ..p
        },
        DT,
    );
    reject(c, d, Initial { phi: 0.1, ..p }, DT);
    // Valid scope, but the SSPRK rate evaluation must reject an unsafe step.
    reject(c, d, p, 1.);
}

#[test]
fn stage_limits_match_uniform_rates() {
    // At rest, c_s = 1. Each 2 x 1 cell has four incident faces of
    // total area six and volume two. All cells tie for the maximum.
    let c = Config {
        lengths: [16., 8., 1.],
        ..config()
    };
    let law = Transport {
        viscosity: 0.125,
        conductivity: 0.25,
        resistivity: 0.25,
    };
    // Conductance = 2 kappa (1/2 + 2). The dissipative rate is
    // (1/4 + 1)(eta + 2 nu) + conductance/(V rho) = 15/16.
    for (model, transport, conductance) in [(Transport::default(), 0., 0.), (law, 15. / 16., 1.25)]
    {
        let mut sim = ShearingBox::new_with_transport(c, disc(), model, |_| gas(2.)).unwrap();
        let mut limits = [None; 3];
        sim.step_contact_with_limits(DT, &mut limits).unwrap();
        assert_eq!(
            limits,
            [0., DT, DT / 2.].map(|time| Some(StageLimit {
                time,
                cell: 0,
                signal: 3.,
                transport,
                low: 2.,
                high: 2.,
                conductance,
            }))
        );
    }
}

#[test]
fn stage_limits_preserve_contact_trajectory() {
    let c = Config {
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        ..config()
    };
    let law = Transport {
        viscosity: 0.125,
        conductivity: 0.25,
        resistivity: 0.,
    };
    let mut observed = ShearingBox::new_with_transport(
        c,
        Disc {
            beta: Some(20.),
            ..disc()
        },
        law,
        |[x, _, _]| Initial {
            peculiar: [0.125, 0., 0.],
            ..gas(if x == 0.5 { 1. } else { 2. })
        },
    )
    .unwrap();
    let mut control = observed.clone();
    let mut limits = [None; 3];
    for start in [0., DT] {
        let stages = control.step_contact_with_work(DT).unwrap();
        observed.step_contact_with_limits(DT, &mut limits).unwrap();
        assert_eq!(
            control.checkpoint().unwrap(),
            observed.checkpoint().unwrap()
        );
        let rows = limits.map(Option::unwrap);
        assert_eq!(rows.map(|s| s.time), stages.map(|s| s.time));
        assert_eq!(rows[0].time, start);
        if start == 0. {
            assert_eq!((rows[0].low, rows[0].high), (1., 2.));
            // Only the isolated light column sees the faster sound
            // speed on all four faces. Its upwind neighbour is denser.
            assert_eq!(rows[0].cell, 4);
            assert!(rows[1].low > rows[0].low);
        }
        for r in rows {
            assert_eq!(
                r.transport,
                2. * (2. * law.viscosity * r.high / r.low) + r.conductance / r.low
            );
            assert!(DT * (r.signal + r.transport) < 0.9);
        }
    }
}

#[test]
fn stage_limits_expose_combined_rejection_and_clear_stale_rows() {
    // Laminar shear heats the uniform gas in the first Euler stage.
    // With dt = 1/16, P rises from 1 to 25/16. The wave speed grows
    // from 1 to 5/4, using up the remaining face CFL allowance.
    let c = Config {
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        ..config()
    };
    let law = Transport {
        viscosity: 2.,
        resistivity: 1.,
        conductivity: 0.,
    };
    let make = |law| ShearingBox::new_with_transport(c, disc(), law, |_| gas(2.)).unwrap();
    let dt = 1. / 16.;
    let mut limits = [None; 3];
    make(law).step_contact_with_limits(DT, &mut limits).unwrap();
    assert!(limits.iter().all(Option::is_some));
    let mut reject = |law, dt, message: &str| {
        let mut sim = make(law);
        let original = sim.checkpoint().unwrap();
        let expected = sim.clone().step_contact_with_work(dt).unwrap_err();
        assert_eq!(expected, message);
        assert_eq!(
            sim.step_contact_with_limits(dt, &mut limits).unwrap_err(),
            expected
        );
        assert_eq!(sim.checkpoint().unwrap(), original);
        limits
    };
    let [Some(first), Some(second), None] = reject(law, dt, "step exceeds shearing face CFL bound")
    else {
        panic!("lost the rejected stage or retained a stale observation");
    };
    assert_eq!((first.time, second.time), (0., dt));
    assert_eq!((first.transport, second.transport), (10., 10.));
    assert!(dt * (first.transport + first.signal) < 0.9);
    assert!(dt * second.transport < 0.9 && dt * second.signal < 0.9);
    assert!(dt * (second.transport + second.signal) > 0.9);

    let stronger = Transport {
        conductivity: 4.,
        ..law
    };
    let [Some(first), None, None] = reject(stronger, dt, "step exceeds shearing transport bound")
    else {
        panic!("expected only the first transport check");
    };
    assert_eq!(first.transport, 18.);
    assert_eq!(
        reject(law, 1. / 8., "step exceeds shearing cleaning bound"),
        [None; 3]
    );
    assert_eq!(reject(law, 0., "invalid shearing time step"), [None; 3]);
}
