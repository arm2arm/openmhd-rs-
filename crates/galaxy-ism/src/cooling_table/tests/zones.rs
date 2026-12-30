//! Separate hot-continuum checks and ordinary one-zone integrations.

use super::*;
use crate::{
    closure::{Closure, Parameters},
    constants::{BOLTZMANN, PROTON},
    source::{Cell, Interstellar},
};

const RHO: f64 = 2.45e-25;
const T: f64 = 4.5e7;
const Z: f64 = 1.25;

fn hot_axes() -> Axes {
    Axes {
        densities: vec![2.4e-25, 2.5e-25],
        temperatures: vec![4e7, 4.2e7, 4.4e7, 4.6e7, 4.8e7],
        redshifts: vec![0., 2.],
        metallicities: vec![0., 0.01, 0.02],
    }
}

fn direct(z: f64) -> Primordial {
    Primordial::new(PhotoRates::ZERO, z).unwrap()
}

#[test]
fn hot_knots_and_feedback_bounds() {
    let axes = hot_axes();
    let law = CoolingTable::hot_carbon(axes.clone()).unwrap();
    identity(&law);
    for &z in &axes.redshifts {
        for &rho in &axes.densities {
            for &t in &axes.temperatures {
                let state = law.bind(NONE, z, 0.).unwrap().evaluate(rho, t).unwrap();
                let reference = direct(z).evaluate(rho, t).unwrap();
                assert_eq!(state.exchange(), reference.exchange());
                assert_eq!(state.sample.energy, reference.energy);
                assert_eq!(state.sample.electrons, reference.species.electrons * 1e6);
            }
        }
    }
    assert!(law.bind(UV, Z, 0.).is_err());
    let mut hot = axes.clone();
    hot.temperatures = vec![2e7, 1e8];
    let feedback = CoolingTable::hot_carbon(hot.clone()).unwrap();
    let at = feedback.bind(NONE, Z, 0.015).unwrap();
    assert!(at.evaluate(RHO, 1e8).is_ok());
    assert!(at.evaluate(RHO, 1e8_f64.next_up()).is_err());
    assert!(at.evaluate(RHO, 1e3).is_err());
    hot.temperatures.push(1e9);
    assert!(CoolingTable::hot_carbon(hot).is_err());
    let mut dense = axes;
    dense.densities.push(1e-19);
    assert!(CoolingTable::hot_carbon(dense).is_err());
}

/// Independent composition calculation. Evaluate primordial gas at the
/// diluted density, work in cm^-3, and add carbon particles explicitly.
fn reference(metal: f64) -> (f64, f64, f64) {
    let h = direct(Z).evaluate(RHO * (1. - metal), T).unwrap();
    let carbon = metal * RHO / (12. * PROTON) / 1e6;
    let ne = h.species.electrons + 6. * carbon;
    let energy = h.energy * (1. - metal) + 1.5 * BOLTZMANN * T * 7. * carbon * 1e6 / RHO;
    let hydrogen_helium = h.channels.iter().sum::<f64>() * ne / h.species.electrons;
    let gaunt = 1.1 + 0.34 * (-(5.5 - T.log10()).powi(2) / 3.).exp();
    let carbon_loss = 0.1 * 1.42e-27 * T.sqrt() * gaunt * ne * (36. * carbon);
    let loss = hydrogen_helium + carbon_loss + microwave_loss(1e6 * ne, Z, T);
    (energy, ne * 1e6, loss)
}

fn hot_control(metal: f64) {
    let law = CoolingTable::hot_carbon(hot_axes()).unwrap();
    identity(&law);
    let (u, ne, loss) = reference(metal);
    let state = law.bind(NONE, Z, metal).unwrap().evaluate(RHO, T).unwrap();
    let rates = state.exchange();
    assert_eq!(rates.heating, 0.);
    let time = RHO * state.sample.energy / rates.net();
    for (field, actual, expected) in [
        ("energy", state.sample.energy, u),
        ("electrons", state.sample.electrons, ne),
        ("cooling", rates.net(), loss),
        ("seconds", time, RHO * u / loss),
    ] {
        let relative = error(actual, expected, 0.002);
        println!("HOT {metal} {field} {actual:e} {expected:e} {relative:e}");
    }
}

#[test]
fn hot_zero_metal() {
    hot_control(0.);
}

#[test]
fn hot_enriched() {
    hot_control(0.015);
}

fn initial(rho: f64, energy: f64, metal: f64) -> Cell {
    let volume = 1e30;
    let gas = volume * rho;
    Cell {
        volume,
        gas,
        metals: metal * gas,
        thermal: gas * energy,
        cold: 0.,
    }
}

struct History {
    last: Cell,
    halfway: Cell,
    balance: f64,
}

fn advance(
    cooling: &impl CoolingModel,
    opening: Cell,
    dt: f64,
    first: usize,
    count: usize,
) -> History {
    let model = Interstellar {
        closure: Closure::new(Parameters::default(), 1e-20).unwrap(),
        cooling,
    };
    let mut cell = opening;
    let mut halfway = opening;
    let (mut cooled, mut heated, mut balance) = (0., 0., 0_f64);
    for i in first..first + count {
        let result = model.advance(&cell, i as f64 * dt, dt).unwrap();
        assert_eq!((result.steps, result.refused), (1, 0));
        assert!(result.stars.is_empty() && result.events.is_empty());
        assert_eq!(result.cell.gas, opening.gas);
        assert_eq!(result.cell.metals, opening.metals);
        assert_eq!(result.cell.cold, 0.);
        assert!(result.cell.thermal < cell.thermal && result.cell.thermal > 0.);
        cooled += result.transfers.cooled;
        heated += result.transfers.heated;
        cell = result.cell;
        balance = balance.max(((cell.thermal + cooled - heated) / opening.thermal - 1.).abs());
        if i + 1 == first + count / 2 {
            halfway = cell;
        }
    }
    assert!(balance <= 1e-10);
    History {
        last: cell,
        halfway,
        balance,
    }
}

fn trajectory(m: f64, n: usize) {
    let law = table();
    identity(&law);
    let bound = law.bind(UV, 1., 0.01 * m).unwrap();
    let start = initial(1.5e-25, 4e8, m * 0.01);
    let dt = 0.25e14 / (3. * (1. + m)) / n as f64;
    let path = advance(&bound, start, dt, 0, n);
    let rebuilt = table();
    rebuilt.verify(law.identity()).unwrap();
    let resumed = rebuilt.bind(UV, 1., 0.01 * m).unwrap();
    let replay = advance(&resumed, path.halfway, dt, n / 2, n / 2);
    assert_eq!(path.last, replay.last);
    assert_eq!(path.last.thermal.to_bits(), replay.last.thermal.to_bits());
    let eq = (2. + m / 4.) / (1. + m);
    let exact = 1e8 * (eq + (4. - eq) * (-0.25_f64).exp());
    let energy = path.last.thermal / path.last.gas;
    let relative = (energy / exact - 1.).abs();
    if n == 32 {
        assert!(relative <= 1e-3);
    }
    println!(
        "PATH {m} {n} {energy:e} {exact:e} {relative:e} {:e}",
        path.balance
    );
}

#[test]
fn zone_zero_8() {
    trajectory(0., 8);
}

#[test]
fn zone_zero_16() {
    trajectory(0., 16);
}

#[test]
fn zone_zero_32() {
    trajectory(0., 32);
}

#[test]
fn zone_enriched_8() {
    trajectory(0.5, 8);
}

#[test]
fn zone_enriched_16() {
    trajectory(0.5, 16);
}

#[test]
fn zone_enriched_32() {
    trajectory(0.5, 32);
}

fn hot_path(metal: f64) {
    let law = CoolingTable::hot_carbon(hot_axes()).unwrap();
    identity(&law);
    let (u, _, loss) = reference(metal);
    let cooling = law.bind(NONE, Z, metal).unwrap();
    let dt = 0.02 * RHO * u / loss / 8.;
    let start = initial(RHO, u, metal);
    let path = advance(&cooling, start, dt, 0, 8);
    if metal == 0. {
        let control = advance(&direct(Z), start, dt, 0, 8);
        let relative = error(path.last.thermal, control.last.thermal, 0.002);
        println!("DIRECT {relative:e} {:e}", control.balance);
    }
    println!(
        "HOT_PATH {metal} {:e} {:e} {:e} {:e}",
        dt * 8.,
        u,
        path.last.thermal / path.last.gas,
        path.balance
    );
}

#[test]
fn zone_hot_zero() {
    hot_path(0.);
}

#[test]
fn zone_hot_enriched() {
    hot_path(0.015);
}
