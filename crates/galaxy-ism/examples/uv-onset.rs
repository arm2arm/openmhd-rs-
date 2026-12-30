//! Compare ordinary and effective pressures at a single frozen epoch.
use galaxy_ism::{
    IsmError,
    closure::{
        Closure, Parameters, ThresholdGas,
        onset::{Inventory, Target, pressure_roots, regulation_roots},
    },
    constants::{GAMMA, density_from_hydrogen, hydrogen_per_cm3},
    cooling::{CoolingModel, Primordial},
    photo::PhotoRates,
    radiation::Background,
    source::{Cell, Interstellar, Regime},
};
use std::error::Error;

fn emit(name: &str, k: i32, scan: &Inventory) {
    println!("scan {name} {k} {} {}", scan.roots.len(), scan.gaps);
    for root in &scan.roots {
        println!(
            "root {name} {k} {:.17e} {:.17e} {:.17e} {:.17e} {}",
            root.low, root.value, root.high, root.residual, root.direction
        );
    }
}

fn probe(
    gas: &Primordial,
    closure: Closure,
    factor: f64,
    relative: f64,
) -> Result<Regime, IsmError> {
    let density = closure.threshold() * factor;
    let equilibrium = closure.equilibrium(density, gas)?;
    let cell = Cell {
        gas: density,
        volume: 1.0,
        cold: 0.0,
        metals: 0.0,
        thermal: density * relative * equilibrium.energy,
    };
    Interstellar {
        closure,
        cooling: gas,
    }
    .regime(&cell)
}

fn report(
    gas: &Primordial,
    parameters: Parameters,
    name: &str,
    onset: f64,
    ladder: bool,
) -> Result<(), IsmError> {
    let closure = Closure::new(parameters, onset)?;
    let n_h = hydrogen_per_cm3(onset);
    let at = probe(gas, closure, 1.0, 1.0 - 1e-8)?;
    let above = probe(gas, closure, 1.0 + 1e-7, 1.0 - 1e-8)?;
    let warm = probe(gas, closure, 1.0 + 1e-7, 1.0 + 1e-8)?;
    let ordinary = gas.energy(onset, 1.0e4)?;
    let roots = gas.thermal_equilibria(onset)?;
    println!(
        "join {name} {n_h:.17e} {ordinary:.17e} {:.17e} {} {at:?} {above:?} {warm:?}",
        parameters.threshold_energy(),
        roots.len()
    );
    for root in roots {
        let t = root.temperature;
        let energy = gas.energy(onset, t)?;
        let e = gas.evaluate(onset, t)?.exchange();
        let residual = e.net() / (e.cooling + e.heating).max(1.0e-81);
        println!(
            "thermal {name} {t:.17e} {energy:.17e} {residual:.17e} {}",
            root.stable
        );
    }
    let cap = density_from_hydrogen(1.0e4);
    for k in 0..=if ladder { 256 } else { 0 } {
        let rho = (onset * libm::exp10(3.0 * f64::from(k) / 256.0)).min(cap);
        let inventory = regulation_roots(&closure, gas, rho)?;
        emit(name, k, &inventory);
        let eq = closure.equilibrium(rho, gas)?;
        let h = 1.0 - eq.cold_fraction;
        let hot_t = gas.exchange(rho * h, eq.hot_energy)?.temperature;
        let effective = eq.pressure / ((GAMMA - 1.0) * rho);
        println!(
            "eos {name} {k} {:.17e} {h:.17e} {hot_t:.17e} {effective:.17e} {:.17e}",
            hydrogen_per_cm3(rho),
            eq.pressure
        );
        if rho >= cap {
            break;
        }
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args().skip(1);
    let field = match args.next().as_deref() {
        Some("synthetic") => Background::synthetic(0.01)?,
        Some("zero") => Background::zero(),
        _ => return Err("select synthetic or zero".into()),
    };
    let a: f64 = args.next().ok_or("missing scale factor")?.parse()?;
    if args.next().is_some() {
        return Err("unexpected argument".into());
    }
    let gas = Primordial::new(field.rates_at(a)?, a.recip() - 1.0)?.with_cold_gas();
    let p = Parameters {
        threshold_gas: ThresholdGas::Ionized,
        ..Parameters::default()
    };
    let dark = Primordial::new(PhotoRates::ZERO, 0.0)?.with_cold_gas();
    report(&gas, p, "fixed", p.threshold(&dark)?, false)?;
    report(&gas, p, "published", p.published_threshold(&gas)?, false)?;
    report(&gas, p, "ionized", p.threshold(&gas)?, false)?;
    for (name, target) in [("atomic", Target::Atomic), ("thermal", Target::Thermal)] {
        let scan = pressure_roots(&p, &gas, target)?;
        emit(name, -1, &scan);
        if let Some(root) = scan.single() {
            report(&gas, p, name, root.value, true)?;
        }
    }
    Ok(())
}
