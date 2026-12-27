use super::Pressure;
use crate::shearing::{
    AverageFlux, Config, Disc, Gravity, Initial, OrbitalShear3, Reconstruction, ShearingBox,
    StageWork, Transport, totals,
};
use std::f64::consts::PI;

const G: f64 = 0.2;
const H: f64 = 0.5;
const K: f64 = PI / 2.;
const DT: f64 = 1. / 256.;

fn config() -> Config {
    Config {
        cells: [16, 16, 1],
        lengths: [8., 8., 1.],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean: [0.; 3],
        vertical_speed: 0.,
    }
}

fn disc() -> Disc {
    Disc {
        gravity: Gravity::Sheet(G),
        regularize: true,
        beta: None,
    }
}

fn gas(density: f64, pressure: f64) -> Initial {
    Initial {
        density,
        pressure,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}

fn peak_rate(sim: &ShearingBox, choice: AverageFlux) -> f64 {
    sim.snapshot()
        .config
        .rates(sim.mesh(), sim.snapshot(), sim.eos, DT, choice, None)
        .unwrap()
        .cells
        .iter()
        .flat_map(|cell| cell.conserved)
        .map(f64::abs)
        .fold(0., f64::max)
}

#[test]
fn static_fourier_sheet_balances_on_sliding_faces() {
    // g = -2 pi G A sin(kx). Both the fundamental and its second
    // harmonic in rho*g are resolved. Shift the crest off the seam.
    let a = 0.75;
    let initial = ShearingBox::new_disc(config(), disc(), |[x, _, _]| {
        let t = K * (x - H);
        let p = 1.
            + PI * G
                * H
                * (a * t.cos() / (0.5 * K * H).tan()
                    + 0.5 * a * a * (2. * t).cos() / (K * H).tan());
        gas(1. + a * t.cos(), p)
    })
    .unwrap();
    assert!(peak_rate(&initial, AverageFlux::TraceContact) > 1e-8);
    for time in [0., 0.125, 0.5, 2.] {
        let mut state = initial.snapshot().clone();
        state.time = time;
        let mut sim = ShearingBox::restore(state).unwrap();
        assert!(peak_rate(&sim, AverageFlux::Balanced) < 1e-11);
        let step = sim
            .step_balanced_contact_dyadic(DT, 0, |_| unreachable!())
            .unwrap();
        for w in step.work {
            assert!(w.face.abs() < 1e-11 && w.riemann.abs() < 1e-11);
        }
        for (c, old) in sim.snapshot().state.iter().zip(&initial.snapshot().state) {
            for (x, y) in c.conserved.into_iter().zip(old.conserved) {
                assert!((x - y).abs() < 1e-11);
            }
        }
    }
}

#[test]
fn coriolis_support_uses_peculiar_velocity() {
    // At integer phase all radial faces are normal to x. Use the
    // stationary tangential contacts at that instant only.
    let sim = ShearingBox::new_disc(config(), disc(), |[x, _, _]| {
        let v = -0.2 * (0.5 * K * H).tan() * (K * x).sin() / H;
        Initial {
            peculiar: [0., v, 0.],
            ..gas(1., 1. + 0.2 * (K * x).cos())
        }
    })
    .unwrap();
    assert!(peak_rate(&sim, AverageFlux::TraceContact) > 1e-8);
    assert!(peak_rate(&sim, AverageFlux::Balanced) < 1e-11);
}

#[test]
fn zero_force_keeps_the_trace_contact_trajectory() {
    // The radial Nyquist cosine has zero spectral derivative. Alternating
    // pressure and density exercise both fluxes with the sensor active.
    let mut c = config();
    c.orbit.rate = 0.;
    let mut sim = ShearingBox::new_disc(c, disc(), |[x, _, _]| {
        let even = (((x + 4.) / H) as usize).is_multiple_of(2);
        Initial {
            peculiar: [0.125, 0.25, 0.],
            ..if even { gas(1., 0.5) } else { gas(3., 1.5) }
        }
    })
    .unwrap();
    let mut old = sim.clone();
    let a = sim
        .step_balanced_contact_dyadic(DT, 0, |_| unreachable!())
        .unwrap();
    let b = old
        .step_trace_contact_dyadic(DT, 0, |_| unreachable!())
        .unwrap();
    assert_eq!(a.limits, b.limits);
    assert_eq!(a.work, b.work);
    assert_eq!(sim.checkpoint().unwrap(), old.checkpoint().unwrap());
}

#[test]
fn inadmissible_pressure_restores_both_sides_and_orders() {
    let values = [1., 3.].map(|p| [1., 0., 0., 0., p, 0., 0., 0.]);
    let mut slopes = [[[0.; 8]; 3]; 2];
    for d in &mut slopes {
        d[0][4] = 1.;
    }
    let pair = |s, r| {
        let p = |centre, source, residual| Pressure {
            centre,
            source,
            residual,
            transverse: 0.,
        };
        let traces = Reconstruction {
            values: &values,
            slopes: &slopes,
            regularize: true,
            pressure: Some(vec![p(1., s, r), p(3., 1., 1.)]),
        };
        let direct = traces.pair(0, 1, [1., 0., 0.]);
        let reverse = traces.pair(1, 0, [-1., 0., 0.]);
        assert_eq!(direct.left.pressure, reverse.right.pressure);
        assert_eq!(direct.right.pressure, reverse.left.pressure);
        assert_eq!(
            direct.low_pressure,
            [reverse.low_pressure[1], reverse.low_pressure[0]]
        );
        assert_eq!(direct.sensor_pressure, [1.5, 2.5]);
        direct
    };
    let corrected = pair(1., 3.);
    assert_eq!(corrected.low_pressure, [1.5, 2.5]);
    assert_eq!(
        [corrected.left.pressure, corrected.right.pressure],
        [2.5, 2.]
    );
    for row in [pair(-2., 1.), pair(1., -4.), pair(f64::INFINITY, 0.)] {
        assert_eq!(row.low_pressure, [1., 3.]);
        assert_eq!([row.left.pressure, row.right.pressure], [1.5, 2.5]);
    }
}

fn peculiar(sim: &ShearingBox) -> f64 {
    sim.snapshot()
        .state
        .iter()
        .enumerate()
        .map(|(i, cell)| {
            let u = sim.mesh().auxiliary(sim.mesh().position(i)[0])[1];
            let [m, _, py, _, e] = cell.conserved;
            e - u * py + 0.5 * m * u * u
        })
        .sum::<f64>()
        / 64.
}

#[test]
fn accepted_work_closes_and_preserves_observer_identity() {
    let mut sim = ShearingBox::new_with_transport(
        config(),
        Disc {
            beta: Some(20.),
            ..disc()
        },
        Transport {
            viscosity: 0.001,
            conductivity: 0.06,
            resistivity: 0.,
        },
        |[x, y, _]| Initial {
            peculiar: [0.125, 0.2 * (x + y).sin(), 0.],
            ..gas(if x > 0. { 1. } else { 2.5 }, 0.6 + 0.2 * (K * x).cos())
        },
    )
    .unwrap();
    let mut plain = sim.clone();
    let mut old = sim.clone();
    let step = sim
        .step_balanced_contact_dyadic(DT, 0, |_| unreachable!())
        .unwrap();
    let legacy = old
        .step_trace_contact_dyadic(DT, 0, |_| unreachable!())
        .unwrap();
    assert!((step.work[0].riemann - legacy.work[0].riemann).abs() > 1e-12);
    assert!((step.work[0].face - step.work[0].riemann).abs() > 1e-12);
    let loss = sim.snapshot().exchange.cooled / 64.;
    let integrate = |f: fn(StageWork) -> f64| {
        let [a, b, c] = step.work.map(f);
        DT * (a + b + 4. * c) / 6.
    };
    let lab = (totals(&sim.snapshot().state)[4] - totals(&plain.snapshot().state)[4]) / 64.;
    assert!((lab + loss - integrate(|w| w.lab)).abs() < 1e-11);
    let applied = integrate(|w| w.face + w.viscous + w.gravity_work - w.background);
    assert!((peculiar(&sim) - peculiar(&plain) + loss - applied).abs() < 1e-11);
    plain
        .advance(DT, AverageFlux::Balanced, None, None)
        .unwrap();
    assert_eq!(sim.checkpoint().unwrap(), plain.checkpoint().unwrap());
    let d = sim.diagnostics().unwrap();
    assert!(d.minimum_pressure > 0. && d.minimum_density > 0.);
    assert!(d.budget.iter().all(|v| v.abs() < 1e-10));
}
