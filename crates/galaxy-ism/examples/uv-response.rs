//! Frozen-epoch response of dense cosmological gas. See ultraviolet/onset/volume.
use galaxy_ism::{
    IsmError,
    closure::{
        Closure, Parameters, ThresholdGas,
        onset::{Target, pressure_roots},
    },
    constants::hydrogen_per_cm3,
    cooling::{CoolingModel, Primordial},
    photo::PhotoRates,
    radiation::Background,
    source::{Cell, Interstellar},
    wind::Wind,
};
use std::io::{self, BufRead};

const A: f64 = 0.205;
const MYR: f64 = 31_557_600e6;

fn original() -> Parameters {
    Parameters {
        threshold_gas: ThresholdGas::Ionized,
        ..Parameters::default()
    }
}

fn wind() -> Wind {
    Wind::new(0.25, 2.).unwrap()
}

fn run(
    model: &Interstellar<'_, Primordial>,
    mut cell: Cell,
    calls: u32,
) -> Result<[f64; 12], IsmError> {
    let dt = MYR / f64::from(calls);
    let mut budget = [0.; 12];
    for i in 0..calls {
        let out = model.advance(&cell, f64::from(i) * dt, dt)?;
        let t = out.transfers;
        budget[0] += t.formed;
        budget[1] += out.stars.iter().map(|s| s.mass).sum::<f64>();
        budget[2] += out.stars.iter().map(|s| s.metals).sum::<f64>();
        budget[3] += t.cooled;
        budget[4] += t.heated;
        budget[5] += wind().credit(original(), 0.9 * t.formed)?;
        budget[6] += out.steps as f64;
        budget[7] += out.refused as f64;
        cell = out.cell;
    }
    budget[8..].copy_from_slice(&[cell.gas, cell.cold, cell.metals, cell.thermal]);
    Ok(budget)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let p = wind().thermal(original())?;
    let dark = Primordial::new(PhotoRates::ZERO, 0.)?;
    let fixed = p.threshold(&dark)?;
    let mut cells = Vec::new();
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut fields = line.split_whitespace();
        let id = fields.next().ok_or("missing index")?.parse::<usize>()?;
        let values = fields
            .map(str::parse::<f64>)
            .collect::<Result<Vec<_>, _>>()?;
        let &[gas, cold, metals, thermal, volume] = values.as_slice() else {
            return Err("expected kg, kg, kg, J and cubic metres".into());
        };
        let cell = Cell {
            gas,
            cold,
            metals,
            thermal,
            volume,
        };
        cells.push((id, cell));
    }
    let backgrounds = [
        ("zero", Background::zero()),
        ("synthetic", Background::synthetic(0.05)?),
    ];
    for (name, field) in backgrounds {
        let gas = Primordial::new(field.rates_at(A)?, A.recip() - 1.)?.with_cold_gas();
        let atomic = pressure_roots(&p, &gas, Target::Atomic)?
            .single()
            .ok_or("unresolved atomic match")?;
        for (rule, rho) in [
            ("fixed", fixed),
            ("ionized", p.threshold(&gas)?),
            ("atomic", atomic.value),
        ] {
            let closure = Closure::new(p, rho)?;
            let energy = closure.equilibrium(rho, &gas)?.energy;
            let info = [
                rho,
                hydrogen_per_cm3(rho),
                energy / p.threshold_energy() - 1.,
                energy / gas.energy(rho, 1e4)? - 1.,
            ];
            println!("JOIN {name} {rule} {info:?}");
            let model = Interstellar {
                closure,
                cooling: &gas,
            };
            for &(id, cell) in &cells {
                let phase = model.regime(&cell)?;
                for calls in [1, 4, 8] {
                    let result = run(&model, cell, calls)?;
                    println!("CELL {name} {rule} {id} {phase:?} {calls} {result:?}");
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_ism::constants::density_from_hydrogen;

    #[test]
    fn wind_share_changes_the_calibration() {
        let gas = Primordial::new(PhotoRates::ZERO, 0.).unwrap();
        let p = wind().thermal(original()).unwrap();
        let threshold = p.threshold(&gas).unwrap();
        assert!((threshold / 1.080066913079277e-22 - 1.).abs() < 1e-12);
        assert!(threshold < original().threshold(&gas).unwrap());
    }

    #[test]
    fn dilute_clouds_exit_without_forming_stars() {
        let gas = Primordial::new(PhotoRates::ZERO, 0.)
            .unwrap()
            .with_cold_gas();
        let p = wind().thermal(original()).unwrap();
        let density = density_from_hydrogen(0.001);
        let cell = Cell {
            gas: 1e36,
            cold: 1e34,
            metals: 0.,
            thermal: 1e36 * gas.energy(density, 2e4).unwrap(),
            volume: 1e36 / density,
        };
        let model = Interstellar {
            closure: Closure::new(p, p.threshold(&gas).unwrap()).unwrap(),
            cooling: &gas,
        };
        for calls in [1, 4, 8] {
            let budget = run(&model, cell, calls).unwrap();
            assert_eq!(budget[0], 0.);
            assert_eq!(budget[5], 0.);
            assert_eq!(budget[8], cell.gas);
            assert_eq!(budget[9], 0.);
        }
    }
}
