//! The least density and temperature of a disc with layers.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Floor, Gravity, Initial, ShearingBox},
};
use std::f64::consts::TAU;

const FLOOR: Floor = Floor {
    density: 1e-4,
    temperature: 0.05,
};
const DT: f64 = 1. / 256.;

/// A Gaussian layer with a wave and an atmosphere of the given density and temperature.
fn disc(thin: f64, cold: f64) -> ShearingBox {
    let config = Config {
        cells: [12, 12, 24],
        lengths: [4., 4., 6.],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean: [0.; 3],
        vertical_speed: 0.,
    };
    let disc = Disc {
        gravity: Gravity::Stratified { g: 0.1, nu: 1. },
        beta: Some(10.),
        regularize: true,
    };
    ShearingBox::new_disc(config, disc, |[x, y, z]| {
        let layer = (-0.5 * (z - 3.).powi(2)).exp();
        let density = layer + thin;
        Initial {
            density,
            pressure: 0.8 * layer + cold * thin,
            peculiar: [0.2 * (TAU * y / 4.).sin(), 0.1 * (TAU * x / 4.).cos(), 0.],
            potential: [0.; 3],
            phi: 0.,
        }
    })
    .unwrap()
}

fn mass(sim: &ShearingBox) -> f64 {
    let state = &sim.snapshot().state;
    state.iter().map(|cell| cell.conserved[0]).sum()
}

fn same(a: &ShearingBox, b: &ShearingBox) -> bool {
    let mut cells = a.snapshot().state.iter().zip(&b.snapshot().state);
    cells.all(|(a, b)| a.conserved == b.conserved)
}

fn step(sim: &mut ShearingBox, count: usize) {
    for _ in 0..count {
        sim.step_trace_contact_with_limits(DT, &mut [None; 3])
            .unwrap();
    }
}

/// Most of the atmosphere is thinner or colder than this floor.
fn cut(mut sim: ShearingBox) -> ShearingBox {
    let thick = Floor {
        density: 0.05,
        temperature: 0.7,
    };
    sim.set_floor(thick).unwrap();
    sim
}

#[test]
fn thin_and_cold_gas_is_lifted_without_new_mass() {
    let before = disc(1e-6, 0.01);
    let mut sim = cut(before.clone());
    let total = mass(&before);
    let lifted = sim.snapshot().exchange;
    assert!(lifted.moved > 0.01 * total);
    for (new, old) in sim
        .primitives()
        .unwrap()
        .iter()
        .zip(before.primitives().unwrap())
    {
        assert!(new.density > 0.05 * 0.9 && new.pressure > 0.69 * new.density);
        if old.density > 0.06 && old.pressure > 0.71 * old.density {
            // Only its share of the moved mass is gone.
            let share = 1. / (1. + lifted.moved / total);
            assert!((new.density / old.density - share).abs() < 1e-12);
            assert!((new.pressure / old.pressure - share).abs() < 1e-12);
            for k in 0..3 {
                assert!((new.velocity[k] - old.velocity[k]).abs() < 1e-12);
            }
        }
    }
    step(&mut sim, 40);
    let ex = sim.snapshot().exchange;
    assert!(ex.moved > lifted.moved);
    assert!((mass(&sim) - total).abs() < 1e-12 * total);
    // The budget of all five sums includes what the floor has added.
    let open = sim.diagnostics().unwrap().budget;
    assert!(open.iter().all(|x| x.abs() < 1e-11 * total), "{open:?}");
}

#[test]
fn a_floor_out_of_reach_changes_nothing() {
    let mut free = disc(1e-2, 0.5);
    let mut held = free.clone();
    held.set_floor(FLOOR).unwrap();
    step(&mut free, 10);
    step(&mut held, 10);
    assert!(same(&free, &held));
    assert_eq!(held.snapshot().exchange.moved, 0.);
}

#[test]
fn a_restart_keeps_the_floor() {
    let mut sim = cut(disc(1e-6, 0.01));
    step(&mut sim, 5);
    let mut other = ShearingBox::restart(&sim.checkpoint().unwrap()).unwrap();
    assert_eq!(sim.snapshot().floor, other.snapshot().floor);
    step(&mut sim, 5);
    step(&mut other, 5);
    assert!(same(&sim, &other));
    assert_eq!(sim.snapshot().exchange, other.snapshot().exchange);
}

#[test]
fn only_layers_without_a_field_take_a_floor() {
    let none = Floor {
        density: 0.,
        ..FLOOR
    };
    let mut sim = disc(1e-2, 0.5);
    assert!(sim.set_floor(none).is_err());
    let field = |sim: &mut ShearingBox| sim.add_field([0., 0., 0.1], |_| [0.; 3]);
    let mut held = sim.clone();
    held.set_floor(FLOOR).unwrap();
    assert!(field(&mut held).is_err());
    field(&mut sim).unwrap();
    assert!(sim.set_floor(FLOOR).is_err());
}

/// The density falls by a factor of a thousand from one cell to the next, and cold gas
/// rains on this surface with more than ten times its speed of sound.
#[test]
fn rain_does_not_drain_the_surface_of_a_polytrope() {
    let config = Config {
        cells: [4, 4, 32],
        lengths: [1., 1., 6.],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean: [0.; 3],
        vertical_speed: 0.,
    };
    let disc = Disc {
        gravity: Gravity::Stratified { g: 0., nu: 1. },
        beta: None,
        regularize: true,
    };
    let mut sim = ShearingBox::new_disc(config, disc, |[_, _, z]| {
        let density = (1. - (z - 3.).powi(2) / 3.).max(0.).powf(1.5).max(1e-4);
        Initial {
            density,
            pressure: 0.6 * density.powf(5. / 3.).max(1e-6),
            peculiar: [0.; 3],
            potential: [0.; 3],
            phi: 0.,
        }
    })
    .unwrap();
    sim.set_floor(Floor {
        temperature: 0.01,
        ..FLOOR
    })
    .unwrap();
    for _ in 0..192 {
        sim.step_trace_contact_with_limits(1. / 64., &mut [None; 3])
            .unwrap();
    }
    let gas = sim.primitives().unwrap();
    let hottest = gas.iter().map(|q| q.pressure / q.density);
    let fastest = gas.iter().map(|q| q.velocity[2].abs());
    let densest = gas.iter().map(|q| q.density).fold(0., f64::max);
    // Rain from the walls falls with up to 3 / Omega. A strong shock turns this
    // into a temperature of 3 / 16 of its square.
    assert!(fastest.fold(0., f64::max) < 3.);
    assert!(hottest.fold(0., f64::max) < 3.4);
    assert!((densest - 1.).abs() < 0.05, "{densest}");
}
