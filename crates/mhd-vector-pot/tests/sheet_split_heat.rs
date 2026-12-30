//! The step of a sheet whose heat is conducted in steps of its own.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::TAU;

const SIDE: f64 = 6.0;

/// Waves of all variables that stay smooth for a while.
fn waves(cells: [usize; 2], conductivity: f64, field: f64) -> ShearingBox {
    let config = Config {
        cells: [cells[0], cells[1], 1],
        lengths: [SIDE, SIDE, 1.0],
        orbit: OrbitalShear3 {
            rate: 1.0,
            shear: 1.5,
        },
        gamma: 2.0,
        mean: [0.0, field, 0.0],
        vertical_speed: 0.0,
    };
    let disc = Disc {
        gravity: Gravity::Sheet(0.2),
        beta: Some(5.0),
        regularize: true,
    };
    let law = Transport {
        viscosity: 0.01,
        conductivity,
        resistivity: 0.0,
    };
    ShearingBox::new_with_transport(config, disc, law, |[x, y, _]| {
        let (a, b) = (TAU * x / SIDE, TAU * y / SIDE);
        Initial {
            density: 1.0 + 0.2 * (a + b).sin(),
            pressure: 0.6 + 0.2 * (a - b).sin(),
            peculiar: [0.1 * b.sin(), 0.1 * (a - b).cos(), 0.0],
            potential: [0.0, 0.0, field * b.sin()],
            phi: 0.0,
        }
    })
    .unwrap()
}

type Step = fn(&mut ShearingBox, f64) -> Result<(), String>;

const SPLIT: Step = |sim, dt| sim.step_split_heat(dt, &mut [None; 3]);
const JOINT: Step = |sim, dt| sim.step_trace_contact_with_limits(dt, &mut [None; 3]);

fn run(mut sim: ShearingBox, step: Step, end: f64, steps: usize) -> Vec<f64> {
    for _ in 0..steps {
        step(&mut sim, end / steps as f64).unwrap();
    }
    let row = |q: &mhd_core::Primitive| {
        let [vx, vy, _] = q.velocity;
        let [bx, by, _] = q.magnetic;
        [q.density, q.pressure, vx, vy, bx, by]
    };
    sim.primitives().unwrap().iter().flat_map(row).collect()
}

fn distance(a: &[f64], b: &[f64]) -> f64 {
    let square = |(a, b): (&f64, &f64)| (a - b).powi(2);
    (a.iter().zip(b).map(square).sum::<f64>() / a.len() as f64).sqrt()
}

#[test]
fn shorter_split_steps_approach_the_joint_step() {
    for field in [0.0, 0.1] {
        let (start, end) = (|| waves([24, 24], 0.3, field), 0.25);
        let exact = run(start(), JOINT, end, 512);
        let errors = [8, 16, 32].map(|steps| distance(&run(start(), SPLIT, end, steps), &exact));
        assert!(errors[2] < 1e-5, "{errors:?}");
        for pair in errors.windows(2) {
            assert!(pair[0] / pair[1] > 3.5, "{errors:?}");
        }
    }
}

#[test]
fn without_conduction_both_steps_are_the_same() {
    let end = 0.25;
    let [a, b] = [JOINT, SPLIT].map(|step| run(waves([24, 40], 0.0, 0.1), step, end, 32));
    assert_eq!(a, b);
}

#[test]
fn conduction_does_not_limit_the_split_step() {
    // A cell of 0.15 with a conductivity of 0.3 loses its heat within 0.02.
    let (mut sim, dt) = (waves([40, 40], 0.3, 0.1), 1.0 / 64.0);
    let before = sim.checkpoint().unwrap();
    let mut limits = [None; 3];
    let error = JOINT(&mut sim, dt).unwrap_err();
    assert!(error.contains("transport bound"), "{error}");
    assert_eq!(sim.checkpoint().unwrap(), before);
    for _ in 0..64 {
        sim.step_split_heat(dt, &mut limits).unwrap();
    }
    assert!(limits.iter().flatten().all(|s| s.conductance == 0.0));
    assert_eq!(sim.snapshot().transport.conductivity, 0.3);
    let budget = sim.diagnostics().unwrap().budget;
    assert!(budget.iter().all(|x| x.abs() < 1e-12), "{budget:?}");
    // It can go on from a file, and a failed step changes nothing.
    let bytes = sim.checkpoint().unwrap();
    let mut again = ShearingBox::restart(&bytes).unwrap();
    for bad in [0.1, 0.0, -dt, f64::NAN] {
        assert!(sim.step_split_heat(bad, &mut limits).is_err());
        assert_eq!(sim.checkpoint().unwrap(), bytes);
    }
    for sim in [&mut sim, &mut again] {
        sim.step_split_heat(dt, &mut limits).unwrap();
    }
    assert_eq!(sim.checkpoint().unwrap(), again.checkpoint().unwrap());
}

#[test]
fn the_team_does_not_change_the_split_step() {
    let [a, b] = [1, 4].map(|threads| {
        with_threads(threads, || run(waves([24, 40], 0.3, 0.1), SPLIT, 0.25, 32)).unwrap()
    });
    assert_eq!(a, b);
}
