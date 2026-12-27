//! Frozen controls in benchmarks/discs/sheet-transport/PROTOCOL.md.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport},
};
use std::f64::consts::TAU;

fn config() -> Config {
    Config {
        cells: [8, 8, 1],
        lengths: [1.; 3],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 2.,
        mean: [0.; 3],
        vertical_speed: 0.,
    }
}

fn rest(_: [f64; 3]) -> Initial {
    Initial {
        density: 1.,
        pressure: 0.5,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}

fn close(got: f64, expected: f64) {
    assert!((got - expected).abs() <= 1e-11, "{got} vs {expected}");
}

fn check(sim: &ShearingBox) {
    let d = sim.diagnostics().unwrap();
    assert!(d.minimum_pressure > 0. && d.minimum_density > 0.);
    for value in d.budget {
        close(value, 0.);
    }
    for value in d.mean {
        close(value, 0.);
    }
    close(d.centred, 0.);
    assert!(d.face.is_finite() && d.face_rms.is_finite());
}

#[test]
fn laminar_viscous_heating_matches_seam_work() {
    let transport = Transport {
        viscosity: 0.01,
        ..Transport::default()
    };
    let mut sim =
        ShearingBox::new_with_transport(config(), Disc::default(), transport, rest).unwrap();
    for _ in 0..96 {
        sim.step(1. / 128.).unwrap();
    }
    let ex = sim.snapshot().exchange;
    let heat = 0.75 * 0.01 * 1.5_f64.powi(2);
    close(ex.viscous_heat, heat);
    close(ex.seam[4], heat);
    assert_eq!(ex.ohmic_heat, 0.);
    for (i, p) in sim.primitives().unwrap().into_iter().enumerate() {
        close(p.pressure, 0.5 + heat);
        close(p.velocity[1], -1.5 * sim.mesh().position(i)[0]);
    }
    check(&sim);
    println!("SHEET_LAMINAR {} {}", ex.viscous_heat, ex.seam[4]);
}

#[test]
fn circular_modes_thermalize_without_external_work() {
    let c = Config {
        cells: [16, 16, 1],
        orbit: OrbitalShear3 {
            rate: 0.,
            shear: 0.,
        },
        ..config()
    };
    let wave = 16. * (TAU / 16.).sin();
    let amplitude = 0.2;
    let dt = 1. / 512.;
    let beta = 0.02;
    let z = -dt * beta * wave * wave;
    let decay = (1. + z + z * z / 2. + z * z * z / 6.).powi(32);
    let loss = 0.5 * amplitude * amplitude * (1. - decay * decay);
    for magnetic in [false, true] {
        let k = Transport {
            viscosity: if magnetic { 0. } else { beta },
            resistivity: if magnetic { beta } else { 0. },
            conductivity: 0.,
        };
        let mut sim = ShearingBox::new_with_transport(c, Disc::default(), k, |x| {
            let (s, co) = (TAU * x[0]).sin_cos();
            let mode = [0., amplitude * s, amplitude * co];
            let mut initial = rest(x);
            if magnetic {
                initial.potential = mode.map(|b| b / wave);
            } else {
                initial.peculiar = mode;
            }
            initial
        })
        .unwrap();
        for _ in 0..32 {
            sim.step(dt).unwrap();
        }
        let ex = sim.snapshot().exchange;
        close(ex.seam[4], 0.);
        for (i, p) in sim.primitives().unwrap().into_iter().enumerate() {
            let (s, co) = (TAU * sim.mesh().position(i)[0]).sin_cos();
            let mode = if magnetic { p.magnetic } else { p.velocity };
            close(mode[1], amplitude * decay * s);
            close(mode[2], amplitude * decay * co);
            close(p.pressure, 0.5 + loss);
        }
        let (measured, inactive) = if magnetic {
            (ex.ohmic_heat, ex.viscous_heat)
        } else {
            (ex.viscous_heat, ex.ohmic_heat)
        };
        // SSPRK integrates the power, while the actual loss uses the square
        // of the final field. Their finite-step difference is third order.
        assert!((measured - loss).abs() < 1e-10);
        assert_eq!(inactive, 0.);
        check(&sim);
        println!("SHEET_DECAY {magnetic} {loss} {measured}");
    }
}

fn wave([x, y, _]: [f64; 3]) -> Initial {
    let a = TAU * (x + y);
    Initial {
        density: 1. + 0.01 * a.cos(),
        pressure: 0.5 + 0.02 * a.sin(),
        peculiar: [0.003 * a.cos(), 0.004 * a.sin(), 0.005 * a.cos()],
        potential: [0., 0., 0.002 * a.sin()],
        phi: 0.,
    }
}

#[test]
fn diffusion_restart_boost_and_rollback() {
    let disc = Disc {
        gravity: Gravity::Sheet(0.05),
        beta: Some(5.),
        regularize: false,
    };
    let law = Transport {
        resistivity: 0.013,
        viscosity: 0.011,
        conductivity: 0.02,
    };
    let make = |vertical_speed, law| {
        ShearingBox::new_with_transport(
            Config {
                vertical_speed,
                ..config()
            },
            disc,
            law,
            wave,
        )
        .unwrap()
    };
    let mut sim = make(0., law);
    let mut boosted = make(0.25, law);
    let step = |sim: &mut ShearingBox| {
        for _ in 0..6 {
            sim.step(1. / 256.).unwrap();
        }
    };
    step(&mut sim);
    step(&mut boosted);
    let mut bytes = sim.checkpoint().unwrap();
    let mut resumed = ShearingBox::restart(&bytes).unwrap();
    assert_eq!(resumed.snapshot().transport, law);
    step(&mut sim);
    step(&mut boosted);
    step(&mut resumed);
    assert_eq!(sim.checkpoint().unwrap(), resumed.checkpoint().unwrap());
    bytes[100] ^= 1;
    assert!(ShearingBox::restart(&bytes).is_err());
    let ex = sim.snapshot().exchange;
    assert!(ex.ohmic_heat > 0. && ex.viscous_heat > 0. && ex.cooled > 0.);
    for (a, b) in sim
        .primitives()
        .unwrap()
        .into_iter()
        .zip(boosted.primitives().unwrap())
    {
        close(a.density, b.density);
        close(a.pressure, b.pressure);
        for k in 0..3 {
            close(a.magnetic[k], b.magnetic[k]);
            close(
                a.velocity[k] + if k == 2 { 0.25 } else { 0. },
                b.velocity[k],
            );
        }
    }
    check(&sim);
    check(&boosted);
    let d = sim.diagnostics().unwrap();
    println!(
        "SHEET_MIXED {} {} {} {} {}",
        ex.ohmic_heat, ex.viscous_heat, ex.cooled, d.centred, d.face
    );
    for k in [
        Transport {
            viscosity: 10.,
            ..Transport::default()
        },
        Transport {
            resistivity: 10.,
            ..Transport::default()
        },
        Transport {
            conductivity: 10.,
            ..Transport::default()
        },
    ] {
        let mut fast = make(0., k);
        let before = fast.checkpoint().unwrap();
        let err = fast.step(1. / 256.).unwrap_err();
        assert!(err.contains("transport bound"), "{err}");
        assert_eq!(before, fast.checkpoint().unwrap());
    }
}

#[test]
fn ideal_defaults_and_invalid_coefficients() {
    let mut a = ShearingBox::new(config(), wave).unwrap();
    let mut b =
        ShearingBox::new_with_transport(config(), Disc::default(), Transport::default(), wave)
            .unwrap();
    a.step(1. / 256.).unwrap();
    b.step(1. / 256.).unwrap();
    assert_eq!(a.checkpoint().unwrap(), b.checkpoint().unwrap());
    for x in [-1., f64::NAN, f64::INFINITY] {
        for law in [
            Transport {
                resistivity: x,
                ..Transport::default()
            },
            Transport {
                viscosity: x,
                ..Transport::default()
            },
            Transport {
                conductivity: x,
                ..Transport::default()
            },
        ] {
            assert!(ShearingBox::new_with_transport(config(), Disc::default(), law, rest).is_err());
        }
    }
    let k = Transport {
        conductivity: 0.02,
        ..Transport::default()
    };
    for c in [
        Config {
            cells: [8, 8, 4],
            ..config()
        },
        Config {
            lengths: [1., 1., 2.],
            ..config()
        },
    ] {
        assert!(ShearingBox::new_with_transport(c, Disc::default(), k, rest).is_err());
    }
}
