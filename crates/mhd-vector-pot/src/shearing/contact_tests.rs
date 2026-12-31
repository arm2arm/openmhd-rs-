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

/// A cold gas on epicycles. The first stage raises the kinetic energy per mass by
/// (2 rate v dt)^2 / 2, at the cost of a heat of 0.006. That is too much with a step
/// of 1/16, and not with half of it.
fn cold_box() -> ShearingBox {
    let orbit = OrbitalShear3 {
        rate: 4.,
        shear: 0.,
    };
    ShearingBox::new_disc(Config { orbit, ..config() }, disc(), |_| Initial {
        pressure: 0.012,
        peculiar: [0.25, 0., 0.],
        ..gas(2.)
    })
    .unwrap()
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
                repaired: 0,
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
            // The local adjacent-density ratio is bounded by the global one.
            assert!(
                r.transport > 0.
                    && r.transport
                        <= 2. * (2. * law.viscosity * r.high / r.low) + r.conductance / r.low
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
    assert_eq!(reject(law, 0., "invalid shearing time step"), [None; 3]);
}

fn compare_accepted_step(original: &ShearingBox, result: &ShearingBox, step: &ContactStep) {
    let mut native = original.clone();
    let expected = native.step_contact_with_work(step.dt).unwrap();
    assert_eq!(step.work, expected);
    assert_eq!(native.checkpoint().unwrap(), result.checkpoint().unwrap());
    let mut limits = [None; 3];
    original
        .clone()
        .step_contact_with_limits(step.dt, &mut limits)
        .unwrap();
    assert_eq!(limits, step.limits.map(Some));
}

#[test]
fn dyadic_acceptance_matches_native_contact() {
    let mut sim = ShearingBox::new_with_transport(
        Config {
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            ..config()
        },
        Disc {
            beta: Some(20.),
            ..disc()
        },
        Transport {
            viscosity: 0.001,
            conductivity: 0.06,
            resistivity: 0.,
        },
        |[x, _, _]| Initial {
            peculiar: [0.125, 0., 0.],
            ..gas(if x < 0. { 1. } else { 1.5 })
        },
    )
    .unwrap();
    // A caller can disable retries or change to a finer aligned cap. The
    // experiment's lower clock limit is a caller choice.
    for (cap, depth) in [(DT, 0), (DT, 8), (1. / 131072., 0)] {
        let start = sim.clone();
        let step = sim.step_contact_dyadic(cap, depth).unwrap();
        assert_eq!(step.dt, cap);
        assert!(step.rejected.is_empty());
        compare_accepted_step(&start, &sim, &step);
    }
}

#[test]
fn dyadic_retries_second_stage_face_failure() {
    // The same laminar heating that rejects the second Euler evaluation
    // in the fixed-clock control. The smaller trial restarts at t = 0.
    let mut sim = ShearingBox::new_with_transport(
        Config {
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: 1.5,
            },
            ..config()
        },
        disc(),
        Transport {
            viscosity: 2.,
            resistivity: 1.,
            conductivity: 0.,
        },
        |_| gas(2.),
    )
    .unwrap();
    let original = sim.clone();
    let cap = 1. / 16.;
    let step = sim.step_contact_dyadic(cap, 1).unwrap();
    let [failed] = step.rejected.as_slice() else {
        panic!("expected exactly one rejected interval");
    };
    let mut limits = [None; 3];
    assert_eq!(
        original
            .clone()
            .step_contact_with_limits(cap, &mut limits)
            .unwrap_err(),
        "step exceeds shearing face CFL bound"
    );
    assert_eq!(failed.dt, cap);
    assert_eq!(failed.reason.as_str(), "face");
    assert_eq!(failed.limits, limits);
    assert_eq!(
        limits.map(|slot| slot.map(|r| r.time)),
        [Some(0.), Some(cap), None]
    );
    let expected: String = mhd_io::digest(&[&original.checkpoint().unwrap()])
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect();
    assert_eq!(failed.before, expected);
    assert_eq!(failed.after, expected);
    assert_eq!(step.dt, cap / 2.);
    assert_eq!(sim.snapshot().time, step.dt);
    compare_accepted_step(&original, &sim, &step);
}

fn conductive_contact() -> ShearingBox {
    // V = 1, rho = 2, gamma = 2. Conductance 200 gives transport
    // rate 100 and face rate 4. A 1/16 cap needs exactly three halvings.
    ShearingBox::new_with_transport(
        config(),
        disc(),
        Transport {
            conductivity: 50.,
            ..Transport::default()
        },
        |_| gas(2.),
    )
    .unwrap()
}

#[test]
fn dyadic_records_every_transport_halving() {
    let mut sim = conductive_contact();
    let original = sim.clone();
    let step = sim.step_contact_dyadic(1. / 16., 3).unwrap();
    assert_eq!(step.dt, 1. / 128.);
    assert_eq!(step.rejected.len(), 3);
    for (failure, dt) in step.rejected.iter().zip([1. / 16., 1. / 32., 1. / 64.]) {
        assert_eq!(failure.dt, dt);
        assert_eq!(failure.reason.as_str(), "transport");
        assert_eq!(failure.before, step.rejected[0].before);
        assert_eq!(failure.after, failure.before);
        let [Some(row), None, None] = failure.limits else {
            panic!("transport must reject on the first evaluation");
        };
        assert_eq!((row.time, row.transport), (0., 100.));
        assert!(dt * row.transport > 0.9);
    }
    compare_accepted_step(&original, &sim, &step);
}

#[test]
fn dyadic_rejects_invalid_or_exhausted_clock() {
    let mut sim = conductive_contact();
    let before = sim.checkpoint().unwrap();
    for depth in [0, 2] {
        let error = sim.step_contact_dyadic(1. / 16., depth).unwrap_err();
        assert!(error.contains("exhausted") && error.contains("transport bound"));
        assert_eq!(sim.checkpoint().unwrap(), before);
    }
    for cap in [
        0.,
        -DT,
        f64::INFINITY,
        f64::NAN,
        DT.next_up(),
        f64::from_bits(1),
    ] {
        assert!(sim.step_contact_dyadic(cap, 0).is_err());
        assert_eq!(sim.checkpoint().unwrap(), before);
    }
    assert!(sim.step_contact_dyadic(DT, u32::MAX).is_err());
    assert_eq!(sim.checkpoint().unwrap(), before);

    sim.step_contact(DT).unwrap();
    let before = sim.checkpoint().unwrap();
    // t = DT is not a multiple of 2 DT. At depth 52 the endpoint
    // still advances by one ulp, but its half stage would round away.
    assert!(
        sim.step_contact_dyadic(2. * DT, 1)
            .unwrap_err()
            .contains("aligned")
    );
    assert!(
        sim.step_contact_dyadic(DT, 52)
            .unwrap_err()
            .contains("half stage")
    );
    assert_eq!(sim.checkpoint().unwrap(), before);
}

#[test]
fn dyadic_never_retries_other_errors() {
    let mut sim = cold_box();
    let before = sim.checkpoint().unwrap();
    // The first trial runs out of heat, which is no retryable check. Halving
    // would work, so a permissive retry would be observable.
    sim.clone().step_contact_with_work(1. / 32.).unwrap();
    let expected = sim.clone().step_contact_with_work(1. / 16.).unwrap_err();
    assert!(
        expected.contains("positive density and pressure"),
        "{expected}"
    );
    assert_eq!(sim.step_contact_dyadic(1. / 16., 4).unwrap_err(), expected);
    assert_eq!(sim.checkpoint().unwrap(), before);
    let mut invalid = ShearingBox::new_disc(
        config(),
        Disc {
            regularize: false,
            ..disc()
        },
        |_| gas(2.),
    )
    .unwrap();
    let before = invalid.checkpoint().unwrap();
    let expected = invalid.clone().step_contact_with_work(DT).unwrap_err();
    assert_eq!(invalid.step_contact_dyadic(DT, 4).unwrap_err(), expected);
    assert_eq!(invalid.checkpoint().unwrap(), before);
}

#[test]
fn cleaning_limits_only_what_it_cleans() {
    let step = |phi| {
        let start = Initial { phi, ..gas(2.) };
        let mut sim = ShearingBox::new_disc(config(), disc(), |_| start).unwrap();
        sim.step(1. / 8.)
    };
    assert_eq!(step(0.), Ok(()));
    assert!(step(1e-3).unwrap_err().contains("cleaning bound"));
}

#[test]
fn dyadic_terminal_attempts_reach_the_observer() {
    let mut sim = conductive_contact();
    let before = sim.checkpoint().unwrap();
    let mut rejected = Vec::new();
    let result = sim.step_contact_dyadic_traced(1. / 16., 2, |record| {
        rejected.push(record.clone());
        Ok(())
    });
    assert!(result.unwrap_err().contains("exhausted"));
    assert_eq!(rejected.len(), 3);
    for (r, dt) in rejected.iter().zip([1. / 16., 1. / 32., 1. / 64.]) {
        assert_eq!(r.dt, dt);
        assert_eq!(r.before, r.after);
        assert_eq!(r.reason.as_str(), "transport");
        assert!(matches!(r.limits, [Some(_), None, None]));
    }
    assert_eq!(sim.checkpoint().unwrap(), before);
    let error = sim.step_contact_dyadic_traced(1. / 16., 3, |_| Err("output failed".into()));
    assert_eq!(error.unwrap_err(), "output failed");
    assert_eq!(sim.checkpoint().unwrap(), before);
    let mut sim = cold_box();
    let before = sim.checkpoint().unwrap();
    rejected.clear();
    let result = sim.step_contact_dyadic_traced(1. / 16., 4, |r| {
        rejected.push(r.clone());
        Ok(())
    });
    assert!(
        result
            .unwrap_err()
            .contains("positive density and pressure")
    );
    assert_eq!(rejected.len(), 1);
    assert_eq!(rejected[0].reason.as_str(), "error");
    assert!(matches!(rejected[0].limits, [Some(_), None, None]));
    assert_eq!(sim.checkpoint().unwrap(), before);
}

#[test]
fn trace_jump_preserves_plateaux_and_reverses() {
    // At a step the centred slopes continue each value a quarter of
    // the jump. At a resolved linear ramp both traces meet in the middle.
    for (a, b) in [(1., 1.25), (1., 2.), (1., 8.), (5., 1.)] {
        let d = (b - a) / 4.;
        let full = unresolved_jump(a, b, a, b);
        assert_eq!(unresolved_jump(a, b, a + d, b - d), full);
        assert_eq!(unresolved_jump(a, b, a + 2. * d, b - 2. * d), 0.);
        for t in [0., 0.5, 1., 1.75, 2., 3., 4.] {
            let (left, right) = (a + t * d, b - t * d);
            let jump = unresolved_jump(a, b, left, right);
            assert!((0. ..=full).contains(&jump));
            assert_eq!(jump, unresolved_jump(b, a, right, left));
            assert_eq!(jump, unresolved_jump(4. * a, 4. * b, 4. * left, 4. * right));
        }
    }
}

#[test]
fn trace_contact_advects_resolved_slope() {
    // Rows 0..4 have densities .5,1,1.5,2,2.5. At row 2 the
    // reconstructed upwind fluxes use 1.25 and 1.75, with no blend.
    let sim = ShearingBox::new_disc(config(), disc(), |[_, y, _]| Initial {
        peculiar: [0., 0.25, 0.],
        ..gas(0.5 * (1. + y.floor()))
    })
    .unwrap();
    let rate = |kind| {
        config()
            .rates(sim.mesh(), sim.snapshot(), sim.eos, DT, kind, None)
            .unwrap()
    };
    let new = rate(AverageFlux::TraceContact);
    let old = rate(AverageFlux::Contact);
    let exact = 0.25 * (1.25 - 1.75);
    let expected = 0.25 * ((1.25 - 0.16 * 0.25) - (1.75 - 0.25 / 49.));
    assert!((new.cells[16].conserved[0] - exact).abs() < 1e-14);
    assert!((old.cells[16].conserved[0] - expected).abs() < 1e-14);
    assert!(totals(&new.cells)[0].abs() < 1e-14);
}

#[test]
fn trace_contact_keeps_the_expansion_fallback() {
    let sim = ShearingBox::new_disc(config(), disc(), |[_, y, _]| Initial {
        pressure: if y < 4. { 2. } else { 1. },
        peculiar: [0., if y < 4. { -3. } else { 1. }, 0.],
        ..gas(1.)
    })
    .unwrap();
    let rate = config()
        .rates(
            sim.mesh(),
            sim.snapshot(),
            sim.eos,
            DT,
            AverageFlux::TraceContact,
            None,
        )
        .unwrap();
    assert!((rate.cells[3 * 8].conserved[0] + 2.5).abs() < 1e-14);
}

#[test]
fn trace_contact_rolls_back_and_rejects_magnetic_input() {
    let mut sim = conductive_contact();
    let initial = sim.checkpoint().unwrap();
    let mut calls = 0;
    let mut report = |r: &ContactRejection| {
        calls += 1;
        assert_eq!(r.before, r.after);
        assert_eq!(r.reason, ContactRejectionReason::Transport);
        Ok(())
    };
    assert!(
        sim.step_trace_contact_dyadic(1. / 16., 2, &mut report)
            .is_err()
    );
    assert_eq!(sim.checkpoint().unwrap(), initial);
    let step = sim
        .step_trace_contact_dyadic(1. / 16., 3, &mut report)
        .unwrap();
    assert_eq!(calls, 6);
    assert_eq!(step.dt, DT);
    let mut control = conductive_contact();
    control.step_contact(DT).unwrap();
    assert_eq!(sim.checkpoint().unwrap(), control.checkpoint().unwrap());
    let mut magnetic = ShearingBox::new_disc(
        Config {
            mean: [0., 1., 0.],
            ..config()
        },
        disc(),
        |_| gas(1.),
    )
    .unwrap();
    let before = magnetic.checkpoint().unwrap();
    let err = magnetic
        .step_trace_contact_dyadic(DT, 4, |r| {
            assert_eq!(r.reason, ContactRejectionReason::Other);
            Ok(())
        })
        .unwrap_err();
    assert!(err.contains("nonmagnetic"));
    assert_eq!(magnetic.checkpoint().unwrap(), before);
}

#[test]
fn trace_contact_restart_on_sliding_faces() {
    let c = Config {
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        ..config()
    };
    let law = Transport {
        viscosity: 0.001,
        conductivity: 0.06,
        resistivity: 0.,
    };
    let mut sim = ShearingBox::new_with_transport(
        c,
        Disc {
            beta: Some(20.),
            ..disc()
        },
        law,
        |[x, y, _]| Initial {
            peculiar: [0.125, 0.2 * (x + y).sin(), 0.],
            ..gas(0.5 + 0.25 * (x + 3.5) + 0.05 * y)
        },
    )
    .unwrap();
    let mut legacy = sim.clone();
    for _ in 0..4 {
        let mut restart = ShearingBox::restart(&sim.checkpoint().unwrap()).unwrap();
        let step = sim
            .step_trace_contact_dyadic(DT, 0, |_| Err("unexpected retry".into()))
            .unwrap();
        let work = restart
            .observe_step(DT, AverageFlux::TraceContact, None)
            .unwrap();
        assert_eq!(step.work, work);
        assert_eq!(sim.checkpoint().unwrap(), restart.checkpoint().unwrap());
        let d = sim.diagnostics().unwrap();
        assert!(d.budget.iter().all(|v| v.abs() < 1e-10));
        assert!(d.minimum_density > 0. && d.minimum_pressure > 0.);
        legacy.step_contact(DT).unwrap();
    }
    assert_ne!(sim.checkpoint().unwrap(), legacy.checkpoint().unwrap());
    // The branch choice is an instruction per interval, never hidden state.
    let mut reset = ShearingBox::restart(&sim.checkpoint().unwrap()).unwrap();
    reset.step_contact_with_work(DT).unwrap();
    sim.step_contact(DT).unwrap();
    assert_eq!(sim.checkpoint().unwrap(), reset.checkpoint().unwrap());
}

/// The fastest column of a sheet has almost no heat and runs into slower and warmer gas,
/// as in a turbulent disc. The other numbers are rolled ones.
fn cold_jet() -> ShearingBox {
    let density = [0.95, 0.9, 0.45, 1.65, 1.8, 0.4, 1.3, 0.9];
    let pressure = [0.35, 2.25, 0.45, 1e-5, 0.9, 2.3, 2.15, 1.8];
    let speed = [3.2, 2.25, 3.05, 4., 3.2, 3.35, 1.6, 2.9];
    ShearingBox::new_disc(config(), disc(), |[x, _, _]| {
        let i = (x + 4.) as usize;
        Initial {
            pressure: pressure[i],
            peculiar: [speed[i], 0., 0.],
            ..gas(density[i])
        }
    })
    .unwrap()
}

#[test]
fn first_order_faces_keep_a_cold_cell_warm() {
    let sim = cold_jet();
    let cold: Vec<_> = (0..64).filter(|i| i % 8 == 3).collect();
    // A shorter step does not help: the reconstructed fluxes take the heat at a rate that
    // does not depend on what is left of it.
    for part in 0..12 {
        let dt = 1. / 32. / f64::from(1 << part);
        let mut lost = Vec::new();
        let kind = AverageFlux::TraceContact;
        let failed = sim.clone().attempt(dt, kind, &[], &mut lost, None, None);
        assert!(failed.unwrap_err().contains("positive density"), "{dt}");
        assert_eq!(lost, cold);

        let (mut next, mut limits) = (sim.clone(), [None; 3]);
        next.step_trace_contact_with_limits(dt, &mut limits)
            .unwrap();
        assert!(limits.iter().all(|s| s.unwrap().repaired == cold.len()));
        assert!(next.primitives().unwrap()[3].pressure > 1e-5);
        // What a cell gets, another one loses.
        let budget = next.diagnostics().unwrap().budget;
        assert!(budget.iter().all(|x| x.abs() < 1e-11), "{budget:?}");
        assert_eq!(next.snapshot().time, dt);
    }
}

#[test]
fn first_order_faces_fill_a_hole_in_the_gas() {
    // A viscous step has to be shorter the emptier the thinnest cell is, so a run cannot
    // wait until such a cell has lost everything.
    let sim = ShearingBox::new_disc(config(), disc(), |[x, y, _]| Initial {
        peculiar: [1., 0.5, 0.],
        ..gas(if x as i32 == 1 && y as i32 == 2 {
            0.05
        } else {
            1.
        })
    })
    .unwrap();
    let thin = |sim: &ShearingBox| sim.mesh().holes(&sim.snapshot().state);
    let hole = thin(&sim);
    assert_eq!(hole.len(), 1);
    let mut lost = Vec::new();
    let kind = AverageFlux::TraceContact;
    let failed = sim.clone().attempt(DT, kind, &[], &mut lost, None, None);
    assert!(failed.unwrap_err().contains("nearly all gas"));
    assert_eq!(lost, hole);

    // It takes a few steps, and later ones need no help.
    let (mut next, mut limits) = (sim, [None; 3]);
    let mut repaired = Vec::new();
    for _ in 0..24 {
        next.step_trace_contact_with_limits(DT, &mut limits)
            .unwrap();
        repaired.push(limits[0].unwrap().repaired);
    }
    assert_eq!(repaired[0], 1);
    assert!(
        repaired[12..].iter().all(|&cells| cells == 0),
        "{repaired:?}"
    );
    assert!(thin(&next).is_empty());
    let budget = next.diagnostics().unwrap().budget;
    assert!(budget.iter().all(|x| x.abs() < 1e-11), "{budget:?}");
}
