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
