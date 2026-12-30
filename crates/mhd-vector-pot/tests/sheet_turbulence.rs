//! The step without the power accounting, thread teams and a later start of the
//! cooling, for a razor-thin sheet with motions near the speed of sound.
use mhd_vector_pot::{
    moving3::{CellState3, OrbitalShear3},
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport, stress::Sample},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::TAU;

const DT: f64 = 1.0 / 256.0;

fn stirred(beta: Option<f64>) -> ShearingBox {
    let config = Config {
        cells: [24, 40, 1],
        lengths: [6.0, 6.0, 1.0],
        orbit: OrbitalShear3 {
            rate: 1.0,
            shear: 1.5,
        },
        gamma: 2.0,
        mean: [0.0; 3],
        vertical_speed: 0.0,
    };
    let disc = Disc {
        gravity: Gravity::Sheet(0.2),
        beta,
        regularize: true,
    };
    let law = Transport {
        viscosity: 0.01,
        conductivity: 0.06,
        resistivity: 0.0,
    };
    ShearingBox::new_with_transport(config, disc, law, |[x, y, _]| {
        let (a, b) = (TAU * x / 6.0, TAU * y / 6.0);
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

#[test]
fn the_step_without_accounting_and_any_team_give_the_same_bits() {
    let mut accounted = stirred(Some(5.0));
    let mut limits = Vec::new();
    for _ in 0..24 {
        let step = accounted
            .step_trace_contact_dyadic(DT, 0, |_| Ok(()))
            .unwrap();
        limits.push(step.limits.map(Some));
    }
    let expected = accounted.checkpoint().unwrap();
    for threads in [1, 3] {
        let (state, seen) = with_threads(threads, || {
            let mut sim = stirred(Some(5.0));
            let mut seen = Vec::new();
            for _ in 0..24 {
                let mut limits = [None; 3];
                sim.step_trace_contact_with_limits(DT, &mut limits).unwrap();
                seen.push(limits);
            }
            (sim.checkpoint().unwrap(), seen)
        })
        .unwrap();
        assert!(state == expected, "{threads} threads change the state");
        assert_eq!(seen, limits);
    }
}

#[test]
fn a_step_that_is_too_long_changes_nothing() {
    let mut sim = stirred(None);
    let before = sim.checkpoint().unwrap();
    let mut limits = [None; 3];
    let error = sim.step_trace_contact_with_limits(0.125, &mut limits);
    assert!(error.is_err());
    assert!(sim.checkpoint().unwrap() == before);
}

#[test]
fn cooling_can_start_later() {
    let mut sim = stirred(None);
    let run = |sim: &mut ShearingBox| {
        let before = sim.snapshot().exchange.cooled;
        for _ in 0..8 {
            let mut limits = [None; 3];
            sim.step_trace_contact_with_limits(DT, &mut limits).unwrap();
        }
        sim.diagnostics().unwrap();
        sim.snapshot().exchange.cooled - before
    };
    assert_eq!(run(&mut sim), 0.0);
    sim.set_cooling(Some(5.0)).unwrap();
    let heat = |sim: &ShearingBox| {
        let volume = sim.mesh().volume();
        let gas = sim.primitives().unwrap();
        gas.iter().map(|q| volume * q.pressure).sum::<f64>()
    };
    let first = heat(&sim);
    let lost = run(&mut sim);
    let expected = 0.5 * (first + heat(&sim)) * 8.0 * DT / 5.0;
    assert!((lost / expected - 1.0).abs() < 1e-3, "{lost} {expected}");
    // It survives a restart, and a time that makes no sense is refused.
    let copy = ShearingBox::restart(&sim.checkpoint().unwrap()).unwrap();
    assert_eq!(copy.snapshot().disc.beta, Some(5.0));
    for wrong in [0.0, -1.0, f64::NAN, f64::INFINITY] {
        assert!(sim.set_cooling(Some(wrong)).is_err());
        assert_eq!(sim.snapshot().disc.beta, Some(5.0));
    }
    sim.set_cooling(None).unwrap();
    assert_eq!(run(&mut sim), 0.0);
}

#[test]
fn a_finer_grid_takes_over_the_gas() {
    // The image passes by 1.5 widths of the box per unit of time.
    let mut sim = stirred(Some(5.0));
    assert!(sim.finer().is_ok());
    for step in 1..=128 {
        sim.step_trace_contact_with_limits(1.0 / 192.0, &mut [None; 3])
            .unwrap();
        // The lattice is oblique on the way.
        if step == 100 {
            assert!(sim.finer().unwrap_err().contains("whole number"));
        }
    }
    let fine = sim.finer().unwrap();
    let (a, b) = (sim.snapshot(), fine.snapshot());
    assert_eq!(b.config.cells, [48, 80, 1]);
    assert_eq!((b.time, b.disc.beta), (0.0, Some(5.0)));
    let sum = |s: &[_], f: fn(&CellState3) -> f64| s.iter().map(f).sum::<f64>();
    for f in [(|c| c.conserved[0]) as fn(&CellState3) -> f64, |c| {
        c.conserved[1]
    }] {
        assert!((sum(&a.state, f) - sum(&b.state, f)).abs() < 1e-11);
    }
    // Averages over the box agree. Gravity sees the steps between the cells.
    let [a, b] = [&sim, &fine].map(|s| Sample::measure(s).unwrap());
    for (x, y, most) in [
        (a.pressure, b.pressure, 1e-12),
        (a.toomre, b.toomre, 1e-12),
        (a.stress.reynolds, b.stress.reynolds, 1e-12),
        (a.potential, b.potential, 0.05 * a.potential.abs()),
        (
            a.stress.gravity,
            b.stress.gravity,
            0.05 * a.stress.gravity.abs(),
        ),
    ] {
        assert!((x - y).abs() <= most, "{x} {y}");
    }
    let mut fine = fine;
    fine.step_trace_contact_with_limits(1.0 / 384.0, &mut [None; 3])
        .unwrap();
}

#[test]
fn a_finer_grid_takes_over_the_field() {
    let mut sim = stirred(None);
    for _ in 0..128 {
        sim.step_trace_contact_with_limits(1.0 / 192.0, &mut [None; 3])
            .unwrap();
    }
    // The columns of the lattice do not line up now: each is 5/3 cells past the last.
    let k = TAU / 6.0;
    let wave = |x: f64, y: f64| (k * (x + y)).sin() + 0.5 * (k * (2.0 * x - y)).cos();
    sim.add_field([0.0, 0.3, 0.0], |[x, y, _]| {
        [0.0, 0.0, 0.4 / k * wave(x, y)]
    })
    .unwrap();
    let error = |sim: &ShearingBox| {
        let gas = sim.primitives().unwrap();
        let sum: f64 = (0..gas.len())
            .map(|i| {
                let [x, y, _] = sim.mesh().position(i);
                let (a, b) = (k * (x + y), k * (2.0 * x - y));
                let expected = [
                    0.4 * (a.cos() + 0.5 * b.sin()),
                    0.3 - 0.4 * (a.cos() - b.sin()),
                ];
                let [bx, by, _] = gas[i].magnetic;
                (bx - expected[0]).powi(2) + (by - expected[1]).powi(2)
            })
            .sum();
        (sum / gas.len() as f64).sqrt()
    };
    let mut fine = sim.finer().unwrap();
    let errors = [&sim, &fine].map(error);
    println!("{errors:?}");
    assert!(errors[1] < 0.3 * errors[0] && errors[1] < 0.004);
    let heat = |sim: &ShearingBox| {
        let gas = sim.primitives().unwrap();
        gas.iter().map(|q| q.pressure).sum::<f64>() / gas.len() as f64
    };
    assert!((heat(&sim) - heat(&fine)).abs() < 1e-12);
    for _ in 0..8 {
        fine.step_trace_contact_with_limits(1.0 / 384.0, &mut [None; 3])
            .unwrap();
    }
    fine.diagnostics().unwrap();
}
