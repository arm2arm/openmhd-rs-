//! Published equations, threshold and equilibrium of the two-phase model.

use galaxy_ism::{
    IsmError,
    closure::{Closure, Parameters, ThresholdGas},
    constants::{GAMMA, hydrogen_per_cm3},
    cooling::{CoolingModel, Exchange, Primordial},
    photo::PhotoRates,
    source::{Cell, Interstellar, Regime},
};

fn primordial() -> Primordial {
    Primordial::new(PhotoRates::ZERO, 0.0).unwrap()
}

/// Cooling that grows exactly with the density squared.
struct Quadratic(f64);

impl CoolingModel for Quadratic {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        Ok(Exchange {
            cooling: self.0 * density * density,
            heating: 0.0,
            temperature: energy,
        })
    }
    fn energy(&self, _: f64, temperature: f64) -> Result<f64, IsmError> {
        Ok(temperature)
    }
}

#[test]
fn rates_follow_the_ten_published_equations() {
    let cooling = primordial();
    let p = Parameters::default();
    let closure = Closure::new(p, 1e-24).unwrap();
    let model = Interstellar {
        closure,
        cooling: &cooling,
    };
    let (cloud, supernova, beta) = (p.cloud_energy(), p.supernova_energy(), p.returned_fraction);
    for (density, x, hot_temperature, regime) in [
        (2e-24, 0.5, 3e5, Regime::Condensing),
        (5e-23, 0.9, 2e6, Regime::Condensing),
        (2e-24, 0.3, 5e4, Regime::Clouds),
        (1e-21, 0.01, 1e7, Regime::Clouds),
    ] {
        let hot_energy = cooling
            .energy((1.0 - x) * density, hot_temperature)
            .unwrap();
        let cell = Cell {
            gas: density,
            cold: x * density,
            thermal: density * (x * cloud + (1.0 - x) * hot_energy),
            metals: 0.0,
            volume: 1.0,
        };
        let [gas, cold, thermal] = model.rates(&cell, regime).unwrap();
        let (hot, f) = (cell.hot(), f64::from(regime == Regime::Clouds));
        let loss = cooling.exchange(hot, hot_energy).unwrap().net();
        let s = cell.cold / closure.formation_time(density);
        let a = closure.evaporation(density);
        let q = (1.0 - f) * loss / (hot_energy - cloud);
        let same = |value: f64, expected: f64, scale: f64| {
            assert!(
                (value - expected).abs() <= 1e-12 * scale,
                "{value:e} {expected:e}"
            );
        };
        let stars = p.supernova_energy_per_star() * (1.0 - beta) * s;
        same(gas, -(1.0 - beta) * s, s); // (1)
        same(stars, beta * s * supernova, stars); // (2)
        same(cold, -(1.0 + a * beta) * s + q, a * s + s + q); // (3), (5)
        same(gas - cold, beta * (1.0 + a) * s - q, a * s + s + q); // (4), (6)
        let scale = loss.abs() + stars;
        same(
            thermal,
            -loss + beta * s * supernova - (1.0 - beta) * s * cloud,
            scale,
        ); // (7)
        // (9): the energy of the hot gas; (8) is the difference from (7).
        let hot_change = thermal - cold * cloud;
        let expected = beta * s * (supernova + cloud) + a * beta * s * cloud
            - (hot_energy - f * cloud) / (hot_energy - cloud) * loss;
        same(hot_change, expected, scale);
        // (10): the specific energy of the hot gas, and (11)-(12) for f = 0.
        let specific = hot_change - (gas - cold) * hot_energy;
        let expected = beta * s * (supernova - (a + 1.0) * (hot_energy - cloud)) - f * loss;
        same(specific, expected, 10.0 * scale);
        if f == 0.0 {
            let relaxed = (closure.hot_equilibrium(density) - hot_energy) * hot
                / closure.relaxation_time(density, x);
            same(specific, relaxed, 10.0 * scale);
        }
    }
}

#[test]
fn equilibrium_solves_the_quadratic_equation() {
    let p = Parameters::default();
    let closure = Closure::new(p, 1e-22).unwrap();
    for density in [1e-22, 1e-21, 1e-19] {
        // Cooling strengths for y from 1e-12 to 1e12.
        for power in -12..=12 {
            let y = 10.0_f64.powi(power);
            let strength = y * p.supernova_gain() / (density * closure.formation_time(density));
            let cooling = Quadratic(strength);
            let published = closure.published_equilibrium(density, &cooling).unwrap();
            let full = closure.equilibrium(density, &cooling).unwrap();
            let hot = 1.0 - published.cold_fraction;
            // Scaled residual of x = y (1 - x)^2 without cancellation in x.
            if hot > 1e-3 {
                let residual = published.cold_fraction - y * hot * hot;
                assert!(residual.abs() < 1e-12, "{y} {residual}");
            }
            assert!((full.energy / published.energy - 1.0).abs() < 1e-11, "{y}");
            assert!(
                (full.pressure - (GAMMA - 1.0) * density * full.energy).abs()
                    <= 1e-12 * full.pressure
            );
        }
    }
    let heating = Quadratic(-1.0);
    assert_eq!(
        closure.published_equilibrium(1e-21, &heating),
        Err(IsmError::NoEquilibrium)
    );
    assert_eq!(
        closure.equilibrium(1e-21, &heating),
        Err(IsmError::NoEquilibrium)
    );
}

#[test]
fn energy_is_continuous_at_the_threshold() {
    let cooling = primordial();
    for (gas, quoted) in [
        (ThresholdGas::Neutral, None),
        (ThresholdGas::Ionized, Some(0.13)),
    ] {
        let p = Parameters {
            threshold_gas: gas,
            ..Parameters::default()
        };
        let threshold = continuous_threshold(&cooling, p);
        if let Some(quoted) = quoted {
            assert!((threshold / quoted - 1.0).abs() < 0.05, "{threshold}");
        }
    }
}

/// Checks one threshold and returns it in hydrogen nuclei per cubic centimetre.
fn continuous_threshold(cooling: &Primordial, p: Parameters) -> f64 {
    let threshold = p.threshold(cooling).unwrap();
    let closure = Closure::new(p, threshold).unwrap();
    let at = closure.equilibrium(threshold, cooling).unwrap();
    let jump = at.energy / p.threshold_energy() - 1.0;
    assert!(jump.abs() <= 1e-8, "{jump}");
    assert!((at.cold_fraction / p.threshold_cold_fraction() - 1.0).abs() <= 1e-8);
    // The equilibrium balances cooling and supernovae.
    let mut last = 0.0;
    for index in 0..=256 {
        let density = threshold * 10.0_f64.powf(3.0 * f64::from(index) / 256.0);
        let e = closure.equilibrium(density, cooling).unwrap();
        let loss = cooling
            .exchange((1.0 - e.cold_fraction) * density, e.hot_energy)
            .unwrap();
        let gain = p.supernova_gain() * e.cold_fraction * density / e.formation_time;
        let scale = (loss.cooling + loss.heating).max(gain);
        // The hot fraction is a difference of numbers near one.
        let rounding = 4.0 * f64::EPSILON / (1.0 - e.cold_fraction);
        assert!(
            (loss.net() - gain).abs() <= (1e-12 + rounding) * scale,
            "{index}"
        );
        assert!(e.pressure > last, "pressure must grow with density");
        last = e.pressure;
    }
    let published = p.published_threshold(cooling).unwrap();
    println!(
        "{:?} gas: threshold {:.4} H/cm^3 with full rates, {:.4} with Eq. (23); cold fraction {:.4}",
        p.threshold_gas,
        hydrogen_per_cm3(threshold),
        hydrogen_per_cm3(published),
        at.cold_fraction
    );
    hydrogen_per_cm3(threshold)
}

#[test]
fn unusable_parameters_are_refused() {
    let good = Parameters::default();
    good.validate().unwrap();
    for bad in [
        Parameters {
            returned_fraction: 0.0,
            ..good
        },
        Parameters {
            returned_fraction: 1.0,
            ..good
        },
        Parameters {
            evaporation: -1.0,
            ..good
        },
        Parameters {
            formation_time: 0.0,
            ..good
        },
        Parameters {
            cloud_temperature: f64::NAN,
            ..good
        },
        Parameters {
            supernova_temperature: 1e3,
            ..good
        },
    ] {
        assert!(bad.validate().is_err(), "{bad:?}");
        assert!(Closure::new(bad, 1e-22).is_err());
    }
    assert!(Closure::new(good, 0.0).is_err());
}
