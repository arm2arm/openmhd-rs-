//! Separate population, interpolation, sign and implicit source controls.

use super::*;
use crate::{
    closure::{Closure, Parameters},
    constants::{BOLTZMANN, PROTON},
    source::{Cell, Interstellar},
};

fn small() -> Axes {
    Axes {
        densities: vec![1e-26, 1e-16],
        temperatures: vec![100., 500., 2000.],
        redshifts: vec![0., 63.],
        metallicities: vec![0., 0.003],
    }
}

#[test]
fn carbon_domain() {
    for (field, value) in [
        ("density", 1e-26_f64.next_down()),
        ("density", 1e-16_f64.next_up()),
        ("temperature", 100_f64.next_down()),
        ("temperature", 2000_f64.next_up()),
        ("metallicity", 0.003_f64.next_up()),
        ("redshift", 63_f64.next_up()),
    ] {
        let mut axes = small();
        let axis = match field {
            "density" => &mut axes.densities,
            "temperature" => &mut axes.temperatures,
            "metallicity" => &mut axes.metallicities,
            _ => &mut axes.redshifts,
        };
        if value < axis[0] {
            axis.insert(0, value);
        } else {
            axis.push(value);
        }
        assert!(
            matches!(CoolingTable::cold_carbon(axes), Err(TableError::Outside(key)) if key == field)
        );
    }
    let law = CoolingTable::cold_carbon(small()).unwrap();
    identity(&law);
    let mut invalid = small();
    invalid.temperatures[0] = f64::NAN;
    assert!(CoolingTable::cold_carbon(invalid).is_err());
    let plain = CoolingTable::new(small(), law.samples.clone(), law.provenance().clone()).unwrap();
    assert_eq!(law.verify(plain.identity()), Err(TableError::WrongTable));
    let mut bad = law.samples.clone();
    bad[0].heating = 1e-31;
    assert!(matches!(
        CoolingTable::new(small(), bad, law.provenance().clone()),
        Err(TableError::IncompatibleUv)
    ));
    assert!(law.bind(UV, 0., 0.).is_err());
    assert!(law.bind(NONE, 63_f64.next_up(), 0.).is_err());
    assert!(law.bind(NONE, 0., 0.003_f64.next_up()).is_err());
    let at = law.bind(NONE, 0., 0.003).unwrap();
    assert!(at.evaluate(1e-26_f64.next_down(), 100.).is_err());
    assert!(at.evaluate(1e-26, 2000_f64.next_up()).is_err());
    let energy = at.energy(1e-26, 100.).unwrap();
    assert!(matches!(
        at.exchange(1e-26, energy.next_down()),
        Err(IsmError::OutsideRateDomain { .. })
    ));
}

#[test]
fn carbon_primordial() {
    let axes = small();
    let law = CoolingTable::cold_carbon(axes.clone()).unwrap();
    identity(&law);
    for &z in &axes.redshifts {
        let direct = Primordial::new(PhotoRates::ZERO, z)
            .unwrap()
            .with_cold_gas();
        let at = law.bind(NONE, z, 0.).unwrap();
        for &rho in &axes.densities {
            for &t in &axes.temperatures {
                let state = at.evaluate(rho, t).unwrap();
                let reference = direct.evaluate(rho, t).unwrap();
                assert_eq!(state.carbon_line, 0.);
                assert_eq!(
                    state.sample.electrons.to_bits(),
                    (reference.species.electrons * 1e6).to_bits()
                );
                assert_eq!(state.sample.energy.to_bits(), reference.energy.to_bits());
                assert_eq!(
                    state.exchange().cooling.to_bits(),
                    reference.exchange().cooling.to_bits()
                );
                assert_eq!(
                    state.exchange().heating.to_bits(),
                    reference.exchange().heating.to_bits()
                );
            }
        }
    }
}

// Independently solve the two population equations with the CMB photon
// occupation and sum gas excitation and de-excitation events separately.
// H/He is neutral to much better than the registered errors here.
fn population(rho: f64, t: f64, z: f64, metal: f64) -> [f64; 6] {
    let hydrogen = 0.76 * (1. - metal) * rho / PROTON;
    let helium = 0.24 * (1. - metal) * rho / (4. * PROTON);
    let ions = metal * rho / (12. * PROTON);
    let u = 1.5 * BOLTZMANN * t * (hydrogen + helium + 2. * ions) / rho;
    let down = hydrogen * 7.6e-16 * (0.01 * t).powf(0.14) + ions * 8.7e-14 * (2000. / t).powf(0.37);
    let up = down * 2. * (-91.25 / t).exp();
    let photons = 1. / (91.25 / (CMB_TEMPERATURE * (1. + z))).exp_m1();
    let ratio = (up + 2. * 2.3e-6 * photons) / (down + 2.3e-6 * (1. + photons));
    let lower = ions / (1. + ratio);
    let upper = ratio * lower;
    let line = (up * lower - down * upper) * BOLTZMANN * 91.25;
    let cmb = microwave_loss(ions, z, t);
    [u, ions, line, cmb, line + cmb, rho * u / (line + cmb).abs()]
}

fn compare(law: &CoolingTable, rho: f64, t: f64, z: f64, metal: f64, limit: f64) {
    let at = law.bind(NONE, z, metal).unwrap();
    let state = at.evaluate(rho, t).unwrap();
    let net = state.exchange().net();
    assert_eq!(state.sample.heating, 0.);
    let u = state.sample.energy;
    let inv = at.from_energy(rho, u).unwrap();
    let roundtrip = error(inv.temperature, t, 2e-12);
    let line = state.carbon_line;
    let cmb = state.microwave;
    let ne = state.sample.electrons;
    let seconds = rho * u / net.abs();
    println!(
        "STATE {rho:e} {t:e} {z:e} {metal:e} {u:e} {ne:e} {line:e} {cmb:e} {net:e} {seconds:e} {roundtrip:e}"
    );
    for (value, reference) in [u, ne, line, cmb, net, seconds]
        .into_iter()
        .zip(population(rho, t, z, metal))
    {
        error(value, reference, limit);
    }
}

#[test]
fn carbon_nodes() {
    let axes = small();
    let law = CoolingTable::cold_carbon(axes.clone()).unwrap();
    identity(&law);
    for &z in &axes.redshifts {
        for &rho in &axes.densities {
            for &t in &axes.temperatures {
                compare(&law, rho, t, z, 0.003, 1e-11);
            }
        }
    }
}

#[test]
fn carbon_interior() {
    let densities = [1e-23, 1e-19, 4e-18];
    let temperatures = [106., 177., 470., 1800.];
    let wide = |x: f64| [0.98 * x, 1.02 * x];
    let law = CoolingTable::cold_carbon(Axes {
        densities: densities.into_iter().flat_map(wide).collect(),
        temperatures: temperatures.into_iter().flat_map(wide).collect(),
        redshifts: vec![3., 3.5, 44.25, 44.75],
        metallicities: vec![0., 0.001, 0.002, 0.003],
    })
    .unwrap();
    identity(&law);
    for z in [3.25, 44.5] {
        for metal in [0.0005, 0.0025] {
            for rho in densities {
                for t in temperatures {
                    compare(&law, rho, t, z, metal, 0.003);
                }
            }
        }
    }
}

#[test]
fn carbon_equilibrium() {
    let law = CoolingTable::cold_carbon(small()).unwrap();
    identity(&law);
    let rho = 3e-21;
    let z = 51.5;
    let radiation = CMB_TEMPERATURE * (1. + z);
    let at = law.bind(NONE, z, 0.0012).unwrap();
    for offset in [-1., -1e-9, 0., 1e-9, 1.] {
        let t = radiation + offset;
        let s = at.evaluate(rho, t).unwrap();
        let inverse = at.from_energy(rho, s.sample.energy).unwrap();
        error(inverse.temperature, t, 2e-12);
        assert_eq!(
            law.bind(NONE, z, 0.)
                .unwrap()
                .evaluate(rho, t)
                .unwrap()
                .carbon_line,
            0.
        );
        println!(
            "BALANCE {offset:e} {t:e} {:e} {:e} {:e} {:e}",
            s.carbon_line,
            s.microwave,
            s.exchange().net(),
            inverse.exchange().net()
        );
        if offset == 0. {
            assert_eq!(s.carbon_line, 0.);
            assert_eq!(s.microwave, 0.);
        } else {
            for term in [
                s.carbon_line,
                s.microwave,
                s.exchange().net(),
                inverse.exchange().net(),
            ] {
                assert!(term * offset > 0.);
            }
        }
    }
}

fn trajectory(t: f64, z: f64, n: usize) {
    let rho = 2e-23;
    let metal = 0.002;
    let make = || {
        CoolingTable::cold_carbon(Axes {
            densities: vec![rho, 3e-23],
            temperatures: (400..=2000).map(|i| f64::from(i) / 4.).collect(),
            redshifts: vec![3., 60.],
            metallicities: vec![0., metal],
        })
        .unwrap()
    };
    let law = make();
    identity(&law);
    let at = law.bind(NONE, z, metal).unwrap();
    let initial = at.evaluate(rho, t).unwrap();
    let u0 = initial.sample.energy;
    let dt = 0.1 * rho * u0 / initial.exchange().net().abs() / n as f64;
    let volume = 2_f64.powi(100);
    let gas = volume * rho;
    let opening = Cell {
        volume,
        gas,
        metals: gas * metal,
        thermal: gas * u0,
        cold: 0.,
    };
    let radiation = CMB_TEMPERATURE * (1. + z);
    let integrate = |cooling: &BoundCooling<'_>, start: Cell, first: usize| {
        let model = Interstellar {
            closure: Closure::new(Parameters::default(), 1e-20).unwrap(),
            cooling,
        };
        let mut cell = start;
        let mut half = start;
        let (mut cooled, mut heated, mut balance) = (0., 0., 0_f64);
        for i in first..n {
            if i == n / 2 {
                half = cell;
            }
            let step = model.advance(&cell, i as f64 * dt, dt).unwrap();
            assert_eq!((step.steps, step.refused), (1, 0));
            assert!(step.stars.is_empty() && step.events.is_empty());
            assert_eq!(
                (step.cell.gas, step.cell.metals, step.cell.cold),
                (opening.gas, opening.metals, 0.)
            );
            assert!((cell.thermal - step.cell.thermal) * (t - radiation) > 0.);
            cell = step.cell;
            let current = cooling.from_energy(rho, cell.thermal / gas).unwrap();
            assert!((current.temperature - radiation) * (t - radiation) > 0.);
            cooled += step.transfers.cooled;
            heated += step.transfers.heated;
            balance = balance
                .max(((cell.thermal + cooled - heated - start.thermal) / opening.thermal).abs());
        }
        assert!(balance <= 1e-10);
        (cell, half, balance, cooled / gas, heated / gas)
    };
    let (end, half, balance, cooled, heated) = integrate(&at, opening, 0);
    let regenerated = make();
    regenerated.verify(law.identity()).unwrap();
    let resumed = regenerated.bind(NONE, z, metal).unwrap();
    let (replay, ..) = integrate(&resumed, half, n / 2);
    assert_eq!(end, replay);
    assert_eq!(end.thermal.to_bits(), replay.thermal.to_bits());
    println!(
        "HISTORY {rho:e} {t:e} {z:e} {metal:e} {n} {:e} {u0:e} {:e} {balance:e} {cooled:e} {heated:e}",
        dt * n as f64,
        end.thermal / gas
    );
}

#[test]
fn zone_carbon_cool_8() {
    trajectory(400., 3., 8);
}

#[test]
fn zone_carbon_cool_16() {
    trajectory(400., 3., 16);
}

#[test]
fn zone_carbon_cool_32() {
    trajectory(400., 3., 32);
}

#[test]
fn zone_carbon_heat_8() {
    trajectory(110., 60., 8);
}

#[test]
fn zone_carbon_heat_16() {
    trajectory(110., 60., 16);
}

#[test]
fn zone_carbon_heat_32() {
    trajectory(110., 60., 32);
}
