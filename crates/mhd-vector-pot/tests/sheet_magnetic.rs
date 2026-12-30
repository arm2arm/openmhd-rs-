//! The trace-contact step of a razor-thin sheet with a magnetic field, and a field
//! that enters a gas already in motion.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::TAU;

fn config(cells: [usize; 2], lengths: [f64; 2]) -> Config {
    Config {
        cells: [cells[0], cells[1], 1],
        lengths: [lengths[0], lengths[1], 1.0],
        orbit: OrbitalShear3 {
            rate: 1.0,
            shear: 1.5,
        },
        gamma: 2.0,
        mean: [0.0; 3],
        vertical_speed: 0.0,
    }
}

fn disc(beta: Option<f64>) -> Disc {
    Disc {
        gravity: Gravity::Sheet(0.2),
        beta,
        regularize: true,
    }
}

fn step(sim: &mut ShearingBox, dt: f64) {
    let mut limits = [None; 3];
    sim.step_trace_contact_with_limits(dt, &mut limits).unwrap();
}

/// Random-looking motions near the speed of sound.
fn stirred() -> ShearingBox {
    let law = Transport {
        viscosity: 0.01,
        conductivity: 0.06,
        resistivity: 0.0,
    };
    let side = 6.0;
    let config = config([24, 40], [side; 2]);
    ShearingBox::new_with_transport(config, disc(Some(5.0)), law, |[x, y, _]| {
        let (a, b) = (TAU * x / side, TAU * y / side);
        Initial {
            density: 1.0 + 0.5 * (a + b).sin() + 0.2 * (2.0 * a - b).cos(),
            pressure: 0.6 + 0.2 * (a - 2.0 * b).sin(),
            peculiar: [0.6 * b.sin(), 0.5 * (a - b).cos(), 0.0],
            potential: [0.0; 3],
            phi: 0.0,
        }
    })
    .unwrap()
}

const DT: f64 = 1.0 / 256.0;

/// With gamma = 2 and B along the orbit in proportion to the density, radial motions
/// are those of a gas without field and with the pressure p + B²/2. This also
/// holds in shocks, because the energy per volume of such a gas is its pressure.
/// Mean difference of the density and of both velocities after a wave has
/// steepened and collapsed, and the largest compression.
fn radial_difference(n: usize, steps: usize) -> [f64; 2] {
    let length = 8.0;
    let k = TAU / length;
    let (part, field) = (0.4, 0.8);
    let config = config([n, 4], [length, 4.0 * length / n as f64]);
    let start = |x: f64| Initial {
        density: 1.0 + part * (k * x).sin(),
        pressure: 0.15,
        peculiar: [0.9 * (k * x).cos(), 0.0, 0.0],
        potential: [0.0, 0.0, field * part * (k * x).cos() / k],
        phi: 0.0,
    };
    let magnetic = Config {
        mean: [0.0, field, 0.0],
        ..config
    };
    let mut magnetic = ShearingBox::new_disc(magnetic, disc(None), |[x, ..]| start(x)).unwrap();
    let gas = magnetic.primitives().unwrap();
    let mut cells = gas.iter();
    let mut plain = ShearingBox::new_disc(config, disc(None), |[x, ..]| {
        let b = cells.next().unwrap().magnetic;
        Initial {
            pressure: 0.15 + 0.5 * (b[0] * b[0] + b[1] * b[1]),
            potential: [0.0; 3],
            ..start(x)
        }
    })
    .unwrap();
    let dt = 2.0 / steps as f64;
    for _ in 0..steps {
        step(&mut magnetic, dt);
        step(&mut plain, dt);
    }
    magnetic.diagnostics().unwrap();
    let (a, b) = (magnetic.primitives().unwrap(), plain.primitives().unwrap());
    let mut sum = 0.0;
    let mut densest: f64 = 0.0;
    for (a, b) in a.iter().zip(&b) {
        sum += (a.density - b.density).abs();
        sum += (a.velocity[0] - b.velocity[0]).abs() + (a.velocity[1] - b.velocity[1]).abs();
        densest = densest.max(a.density);
    }
    [sum / a.len() as f64, densest]
}

#[test]
fn a_field_along_the_orbit_acts_as_a_pressure() {
    let results = [(32, 128), (64, 256), (128, 512)].map(|(n, steps)| {
        let result = radial_difference(n, steps);
        println!("MAGNETIC_PRESSURE {n} {result:?}");
        result
    });
    assert!(results[2][1] > 2.0, "no strong compression");
    assert!(results[2][0] < 0.01);
    assert!(results[2][0] < 0.65 * results[1][0] && results[1][0] < 0.65 * results[0][0]);
}

#[test]
fn a_field_can_enter_later() {
    let mut sim = stirred();
    for _ in 0..8 {
        step(&mut sim, DT);
    }
    let before = sim.primitives().unwrap();
    let old = sim.snapshot().clone();
    let potential = |[x, _, _]: [f64; 3]| [0.0, 0.0, 0.05 * (TAU * x / 6.0).cos()];
    sim.add_field([0.02, 0.1, 0.0], potential).unwrap();

    // The mean field is the one asked for at this time, and winds from here on.
    let mean = sim.diagnostics().unwrap().mean;
    for (found, wanted) in mean.iter().zip([0.02, 0.1, 0.0]) {
        assert!((found - wanted).abs() < 1e-14, "{mean:?}");
    }
    let after = sim.primitives().unwrap();
    let mut energy = 0.0;
    for (a, b) in after.iter().zip(&before) {
        assert_eq!(a.density, b.density);
        assert_eq!(a.velocity, b.velocity);
        assert!((a.pressure - b.pressure).abs() < 1e-13);
        energy += 0.5 * a.magnetic.iter().map(|x| x * x).sum::<f64>() * sim.mesh().volume();
    }
    let added = sim.snapshot().initial[4] - old.initial[4];
    assert!((added - energy).abs() < 1e-13 && energy > 0.1);
    let copy = ShearingBox::restart(&sim.checkpoint().unwrap()).unwrap();
    assert!(copy.checkpoint().unwrap() == sim.checkpoint().unwrap());
    for _ in 0..8 {
        step(&mut sim, DT);
    }
    let wound = sim.diagnostics().unwrap().mean;
    assert!((wound[1] - (0.1 - 1.5 * 8.0 * DT * 0.02)).abs() < 1e-13);

    // Taking the field away again gives the gas without it.
    let mut sim = stirred();
    let plain = sim.primitives().unwrap();
    let away = |x| potential(x).map(|a| -a);
    sim.add_field([0.0, 0.1, 0.0], potential).unwrap();
    sim.add_field([0.0, -0.1, 0.0], away).unwrap();
    for (a, b) in sim.primitives().unwrap().iter().zip(&plain) {
        assert_eq!(a.magnetic, [0.0; 3]);
        assert!((a.pressure - b.pressure).abs() < 1e-14);
    }
}

#[test]
fn turbulent_motions_with_a_field_keep_the_budgets_for_any_team() {
    let run = |threads| {
        with_threads(threads, || {
            let mut sim = stirred();
            sim.set_resistivity(0.01).unwrap();
            sim.add_field([0.0, 0.3, 0.0], |_| [0.0; 3]).unwrap();
            for _ in 0..256 {
                step(&mut sim, DT);
            }
            sim
        })
        .unwrap()
    };
    let sim = run(1);
    let end = sim.diagnostics().unwrap();
    let area = 36.0;
    assert!(end.budget.iter().all(|open| open.abs() < 1e-11 * area));
    assert!((end.mean[1] - 0.3).abs() < 1e-13 && end.mean[0].abs() < 1e-13);
    assert!(end.centred < 1e-13);
    assert!(sim.snapshot().exchange.ohmic_heat > 0.0);
    let bent = sim.primitives().unwrap();
    let radial = bent.iter().map(|q| q.magnetic[0].powi(2)).sum::<f64>() / bent.len() as f64;
    assert!(
        radial > 1e-3,
        "the motions did not bend the field: {radial}"
    );
    assert!(run(3).checkpoint().unwrap() == sim.checkpoint().unwrap());
    // Heat from the resistivity needs a resistivity.
    let mut sim = sim;
    assert!(sim.set_resistivity(0.0).is_err());
    sim.set_resistivity(0.02).unwrap();
}

#[test]
fn smooth_magnetic_waves_do_not_feel_the_choice_of_the_step() {
    let start = || {
        let mut config = config([16, 16], [4.0; 2]);
        config.mean = [0.0, 0.5, 0.0];
        ShearingBox::new_disc(config, disc(None), |[x, y, _]| {
            let phase = TAU * (x + y) / 4.0;
            Initial {
                density: 1.0 + 0.02 * phase.sin(),
                pressure: 0.5 + 0.02 * phase.sin(),
                peculiar: [0.02 * phase.cos(), 0.0, 0.0],
                potential: [0.0, 0.0, 0.01 * phase.cos()],
                phi: 0.0,
            }
        })
        .unwrap()
    };
    let (mut a, mut b) = (start(), start());
    for _ in 0..64 {
        a.step(DT).unwrap();
        step(&mut b, DT);
    }
    assert!(a.checkpoint().unwrap() == b.checkpoint().unwrap());
}

/// Rounding must not tilt it, or the cleaning would limit the step.
#[test]
fn a_field_in_the_plane_stays_there_exactly() {
    let mut sim = stirred();
    let wave = |[x, ..]: [f64; 3]| [0.0, 0.0, 0.1 * (TAU * x / 6.0).cos()];
    sim.add_field([0.0, 0.1, 0.0], wave).unwrap();
    sim.set_resistivity(0.02).unwrap();
    for _ in 0..64 {
        step(&mut sim, DT);
    }
    for cell in &sim.snapshot().state {
        assert_eq!(cell.potential[..2], [0.0; 2]);
        assert_eq!((cell.conserved[3], cell.phi), (0.0, 0.0));
        assert_ne!(cell.potential[2], 0.0);
    }
}

/// The limit of the cleaning is about a third of that of the waves. A sheet whose field
/// lies in its plane has nothing to clean, unlike one with a potential in the plane.
#[test]
fn the_cleaning_limits_the_step_only_where_there_is_something_to_clean() {
    let start = |potential: [f64; 3]| {
        let mut config = config([16, 16], [4.0; 2]);
        config.mean = [0.0, 0.5, 0.0];
        ShearingBox::new_disc(config, disc(None), |[x, _, _]| Initial {
            density: 1.0,
            pressure: 0.5,
            peculiar: [0.0; 3],
            potential: potential.map(|a| a * (TAU * x / 4.0).cos()),
            phi: 0.0,
        })
        .unwrap()
    };
    let dt = 1.0 / 32.0;
    let mut limits = [None; 3];
    let mut plane = start([0.0, 0.0, 0.01]);
    plane
        .step_trace_contact_with_limits(dt, &mut limits)
        .unwrap();
    assert!(plane.snapshot().state.iter().all(|cell| cell.phi == 0.0));
    let mut other = start([0.01, 0.0, 0.0]);
    let error = other.step_trace_contact_with_limits(dt, &mut limits);
    assert!(error.unwrap_err().contains("cleaning bound"));
}
