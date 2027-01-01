//! Manufactured metal dependence during one-zone source integration.
//! The table describes no atomic species. See the #547 feedback protocol.
use super::{CoolingTable, Sample, UV, grid, identity, metadata};
use crate::{
    closure::{Closure, Parameters},
    source::{Cell, Interstellar, Regime},
};

const DURATION: f64 = 2e12;
const HOT: f64 = 1.5e9;
const VOLUME: f64 = 1e30;

fn law() -> CoolingTable {
    let mut axes = grid();
    axes.densities = vec![1e-26, 2e-25, 5e-25];
    axes.temperatures = vec![5e4, 1.25e5, 2e5, 5e5];
    let mut nodes = Vec::new();
    for &z in &axes.redshifts {
        for &metal in &axes.metallicities {
            for &rho in &axes.densities {
                for &t in &axes.temperatures {
                    let unit = 1e-31 * (rho / 1e-25) * (2. + z);
                    nodes.push(Sample {
                        energy: 1e4 * t,
                        electrons: 0.,
                        cooling: unit * (1. + 100. * metal) * (t / 1e5),
                        heating: unit * (2. + 25. * metal),
                    });
                }
            }
        }
    }
    let mut label = metadata();
    label.version = "feedback-v1".into();
    CoolingTable::new(axes, nodes, label).unwrap()
}

fn relative(value: f64, expected: f64) -> f64 {
    assert!(value.is_finite() && expected.is_finite() && expected > 0.);
    (value / expected - 1.).abs()
}

fn trajectory(table: &CoolingTable, dense: bool, z: f64, metal: f64, n: u32) -> (f64, f64) {
    let closure = Closure::new(Parameters::default(), 2e-25).unwrap();
    let p = closure.parameters();
    let gas = VOLUME * if dense { 3e-25 } else { 1.5e-25 };
    let cold = if dense { 0.4 * gas } else { 0. };
    let initial = Cell {
        gas,
        cold,
        metals: metal * gas,
        thermal: cold * p.cloud_energy() + (gas - cold) * HOT,
        volume: VOLUME,
    };
    let mut cell = initial;
    let dt = DURATION / f64::from(n);
    let mut formed = 0.;
    let (mut channel, mut balance) = (0_f64, 0_f64);
    let phase = match (dense, metal > 0.) {
        (false, _) => Regime::Ordinary,
        (true, false) => Regime::Clouds,
        (true, true) => Regime::Condensing,
    };
    for i in 0..n {
        let opening = cell.metals / cell.gas;
        if dense && i > 0 {
            assert!(opening > metal);
        }
        let cooling = table.bind(UV, z, opening).unwrap();
        let hot = cell.hot_energy(p.cloud_energy());
        let loss = cooling.from_energy(cell.hot() / VOLUME, hot).unwrap();
        let direction = loss.exchange().net().signum();
        assert_eq!(direction, if metal == 0. { -1. } else { 1. });
        let model = Interstellar {
            closure,
            cooling: &cooling,
        };
        assert_eq!(model.regime(&cell).unwrap(), phase);
        let step = model.advance(&cell, f64::from(i) * dt, dt).unwrap();
        assert_eq!((step.steps, step.refused), (1, 0));
        assert!(step.events.is_empty());
        let next = step.cell;
        assert_eq!(next.volume, VOLUME);
        assert_eq!(model.regime(&next).unwrap(), phase);
        let t = step.transfers;
        assert!(next.gas > next.cold && next.cold >= 0. && next.thermal > 0.);
        assert!(next.metals >= 0. && next.metals <= 0.02 * next.gas);

        // Independent formula in integrated units. The final hot mass
        // multiplies heating, while the final hot energy sets emission.
        let k = (z + 2.) * 1e-6 * dt;
        let hot_energy = next.thermal - next.cold * p.cloud_energy();
        let emitted = k * (1. + opening * 100.) * hot_energy / 1e9;
        let absorbed = k * (2. + opening * 25.) * (next.gas - next.cold);
        channel = channel.max(relative(t.cooled, emitted));
        channel = channel.max(relative(t.heated, absorbed));
        assert!(channel <= 1e-9, "channel {channel:e}");
        if metal == 0. {
            assert!(t.heated > t.cooled);
        } else {
            assert!(t.cooled > t.heated);
        }

        let locked = step.stars.iter().map(|s| s.mass).sum::<f64>();
        let in_stars = step.stars.iter().map(|s| s.metals).sum::<f64>();
        let injected = t.formed * p.returned_fraction * p.supernova_energy();
        if dense {
            assert!(injected > 0. && locked > 0. && in_stars > 0. && t.evaporated > 0.);
            assert_eq!(t.condensed > 0., metal > 0.);
        } else {
            assert!(step.stars.is_empty());
            assert_eq!((t.formed, t.evaporated, t.condensed), (0., 0., 0.));
        }
        let errors = [
            (next.gas + locked - cell.gas) / gas,
            (locked - (1. - p.returned_fraction) * t.formed) / gas,
            (next.cold + t.formed + t.evaporated - t.condensed - cell.cold) / gas,
            (next.metals + in_stars - cell.metals - p.metal_yield * locked) / gas,
            (next.thermal + t.cooled + locked * p.cloud_energy()
                - cell.thermal
                - t.heated
                - injected)
                / initial.thermal,
        ];
        for residual in errors {
            assert!(residual.is_finite() && residual.abs() < 1e-10);
            balance = balance.max(residual.abs());
        }
        formed += t.formed;
        cell = next;
    }
    let u = cell.thermal / cell.gas;
    let abundance = cell.metals / cell.gas;
    println!(
        "STEP {n} {formed:e} {:e} {abundance:e} {channel:e} {balance:e}",
        cell.thermal
    );
    if dense {
        (formed, cell.thermal)
    } else {
        assert!(if metal == 0. { u > HOT } else { u < HOT });
        let m = 100. * metal;
        let equilibrium = 1e9 * (2. + m / 4.) / (1. + m);
        let exponent = -1e-15 * (2. + z) * (1. + m) * DURATION;
        let exact = equilibrium + (HOT - equilibrium) * exponent.exp();
        let error = relative(u, exact);
        println!("EXACT {n} {exact:e} {error:e}");
        (0., error)
    }
}

fn study(dense: bool, z: f64, metal: f64) {
    let table = law();
    identity(&table);
    let rows = [1, 2, 4, 8].map(|n| trajectory(&table, dense, z, metal, n));
    if dense {
        let mass = relative(rows[2].0, rows[3].0);
        let thermal = relative(rows[2].1, rows[3].1);
        println!("CHANGE {mass:e} {thermal:e}");
        assert!(mass < 0.01 && thermal < 0.01);
    } else {
        assert!(rows.windows(2).all(|p| p[0].1 >= 1.8 * p[1].1));
        assert!(rows[3].1 < 1e-4);
    }
}

#[test]
fn ordinary_z1_pristine() {
    study(false, 1., 0.);
}

#[test]
fn ordinary_z1_enriched() {
    study(false, 1., 0.015);
}

#[test]
fn ordinary_z3_pristine() {
    study(false, 3., 0.);
}

#[test]
fn ordinary_z3_enriched() {
    study(false, 3., 0.015);
}

#[test]
fn dense_z1_pristine() {
    study(true, 1., 0.);
}

#[test]
fn dense_z1_enriched() {
    study(true, 1., 0.015);
}

#[test]
fn dense_z3_pristine() {
    study(true, 3., 0.);
}

#[test]
fn dense_z3_enriched() {
    study(true, 3., 0.015);
}
