//! Prints the equilibrium of the two gas phases against density.
//!
//! Usage: `effective_equation_of_state [FG20_TABLE [REDSHIFT]]`. Without a table
//! there is no ultraviolet background. The table is private: this program prints
//! only the resulting gas properties.

use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    constants::{GIGAYEAR, density_from_hydrogen, hydrogen_per_cm3},
    cooling::Primordial,
    photo::{PhotoRates, UvTable},
    source::{Cell, Interstellar},
};
use std::{error::Error, time::Instant};

fn main() -> Result<(), Box<dyn Error>> {
    let mut arguments = std::env::args().skip(1);
    let table = arguments.next();
    let redshift: f64 = arguments.next().map_or(Ok(0.0), |value| value.parse())?;
    let photo = match &table {
        Some(path) => {
            UvTable::fg20(&std::fs::read(path)?)?
                .at_redshift(redshift)?
                .rates
        }
        None => PhotoRates::ZERO,
    };
    let gas = Primordial::new(photo, redshift)?;
    println!(
        "# ultraviolet background: {}, redshift {redshift}",
        table.is_some()
    );
    for hydrogen in [1e-6, 1e-4, 1e-2, 1.0] {
        let roots = gas.thermal_equilibria(density_from_hydrogen(hydrogen))?;
        let list: Vec<_> = roots
            .iter()
            .map(|r| format!("{:.0}", r.temperature))
            .collect();
        println!(
            "# equilibrium temperature at {hydrogen:e} H/cm^3: [{}] K",
            list.join(", ")
        );
    }
    for threshold_gas in [ThresholdGas::Neutral, ThresholdGas::Ionized] {
        let parameters = Parameters {
            threshold_gas,
            ..Parameters::default()
        };
        let threshold = parameters.threshold(&gas)?;
        println!(
            "# {threshold_gas:?}: threshold {:.4} H/cm^3, with the published Eq. (23) {:.4}",
            hydrogen_per_cm3(threshold),
            hydrogen_per_cm3(parameters.published_threshold(&gas)?)
        );
        let closure = Closure::new(parameters, threshold)?;
        println!("gas,hydrogen_per_cm3,cold_fraction,hot_energy,energy,pressure,sfr_per_gyr");
        for index in 0..=48 {
            let density = threshold * 10.0_f64.powf(f64::from(index) / 16.0);
            let e = closure.equilibrium(density, &gas)?;
            println!(
                "{threshold_gas:?},{:.6e},{:.6},{:.6e},{:.6e},{:.6e},{:.6e}",
                hydrogen_per_cm3(density),
                e.cold_fraction,
                e.hot_energy,
                e.energy,
                e.pressure,
                closure.star_formation_rate(density, e.cold_fraction) / density * GIGAYEAR
            );
        }
        // Cost of one step of one cell in equilibrium and of ordinary hot gas.
        let model = Interstellar {
            closure,
            cooling: &gas,
        };
        for (name, factor, year) in [("two-phase", 10.0, 1e5), ("ordinary", 1e-3, 1e5)] {
            let density = factor * threshold;
            let (cold, energy) = if factor > 1.0 {
                let e = closure.equilibrium(density, &gas)?;
                (e.cold_fraction, e.energy)
            } else {
                (0.0, gas.evaluate(density, 1e6)?.energy)
            };
            let mut cell = Cell {
                gas: 1.0,
                cold,
                thermal: energy,
                metals: 0.0,
                volume: 1.0 / density,
            };
            let (start, mut steps) = (Instant::now(), 0);
            for _ in 0..2000 {
                let result = model.advance(&cell, 0.0, year * 365.25 * 86_400.0)?;
                steps += result.steps;
                cell = result.cell;
            }
            let each = start.elapsed().as_secs_f64() / 2000.0 * 1e6;
            println!("# {name}: {each:.0} microseconds per call, {steps} steps in 2000 calls");
        }
    }
    Ok(())
}
