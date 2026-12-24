//! Cooling and ionization against the independent references in `benchmarks/g3/one-zone`.

use galaxy_ism::{
    IsmError,
    constants::{CMB_TEMPERATURE, density_from_hydrogen},
    cooling::{Primordial, microwave_loss},
    photo::PhotoRates,
    rates::{cooling_coefficients, reactions},
};

const COEFFICIENTS: &str =
    include_str!("../../../benchmarks/g3/one-zone/reference/coefficients.csv");
const IONIZATION: &str = include_str!("../../../benchmarks/g3/one-zone/reference/ionization.csv");
const MICROWAVE: &str = include_str!("../../../benchmarks/g3/one-zone/reference/microwave.csv");

/// The made-up background of `oracle.py`.
const SYNTHETIC: PhotoRates = PhotoRates {
    ionization: [4e-14, 2e-14, 1e-17],
    heating: [3e-25, 2e-25, 1e-27],
};

fn background(name: &str) -> Primordial {
    let photo = if name == "none" {
        PhotoRates::ZERO
    } else {
        SYNTHETIC
    };
    Primordial::new(photo, 0.0).unwrap()
}

fn numbers(line: &str, skip: usize) -> Vec<f64> {
    line.split(',')
        .skip(skip)
        .map(|field| field.parse().unwrap())
        .collect()
}

fn agrees(value: f64, expected: f64, relative: f64, absolute: f64, what: &str) -> f64 {
    let error = (value - expected).abs();
    assert!(
        error <= relative * expected.abs() + absolute,
        "{what}: {value:e} {expected:e}"
    );
    error / (expected.abs() + absolute)
}

#[test]
fn coefficients_match_eighty_digit_values() {
    let mut worst = 0.0_f64;
    for line in COEFFICIENTS.lines().skip(1) {
        let row = numbers(line, 0);
        let r = reactions(row[0]);
        let reactions = [
            r.recombine_hii,
            r.recombine_heii,
            r.dielectronic_heii,
            r.recombine_heiii,
            r.ionize_hi,
            r.ionize_hei,
            r.ionize_heii,
        ];
        for (value, expected) in cooling_coefficients(row[0])
            .iter()
            .chain(&reactions)
            .zip(&row[1..])
        {
            worst = worst.max(agrees(*value, *expected, 1e-10, 1e-300, line));
        }
    }
    println!("coefficients: largest relative error {worst:.1e}");
}

#[test]
fn ions_energy_and_net_cooling_match_eighty_digit_values() {
    let mut worst = [0.0_f64; 3];
    for line in IONIZATION.lines().skip(1) {
        let gas = background(line.split(',').next().unwrap());
        let row = numbers(line, 1);
        let density = density_from_hydrogen(row[0]);
        let result = gas.evaluate(density, row[1]).unwrap();
        let s = result.species;
        let (nuclei, helium) = (s.hi + s.hii, s.hei + s.heii + s.heiii);
        agrees(nuclei, row[0], 1e-12, 0.0, "hydrogen nuclei");
        agrees(helium, row[0] * 0.06 / 0.76, 1e-12, 0.0, "helium nuclei");
        assert!((s.electrons - s.ion_charge()).abs() <= 1e-12 * (nuclei + 2.0 * helium));
        for (value, expected) in [s.electrons, s.hi, s.hii, s.hei, s.heii, s.heiii]
            .iter()
            .zip(&row[5..])
        {
            assert!(*value >= 0.0);
            worst[0] = worst[0].max(agrees(*value, *expected, 1e-10, 1e-300, line));
        }
        agrees(result.energy, row[2], 1e-12, 0.0, "energy");
        let exchange = result.exchange();
        worst[1] = worst[1].max(agrees(exchange.cooling, row[3], 1e-10, 1e-300, line));
        worst[1] = worst[1].max(agrees(exchange.heating, row[4], 1e-10, 1e-300, line));
        let temperature = gas.temperature(density, result.energy).unwrap();
        worst[2] = worst[2].max(agrees(temperature, row[1], 1e-10, 0.0, "temperature"));
    }
    println!(
        "ions {:.1e}, cooling and heating {:.1e}, temperature from energy {:.1e}",
        worst[0], worst[1], worst[2]
    );
}

#[test]
fn energy_grows_with_temperature_so_the_temperature_is_unique() {
    for name in ["none", "synthetic"] {
        let gas = background(name);
        for hydrogen in [1e-8, 1e-6, 1e-3, 1.0, 1e2] {
            let density = density_from_hydrogen(hydrogen);
            let mut last = 0.0;
            for index in 0..=1280 {
                let temperature = 10.0_f64
                    .powf(3.0 + f64::from(index) / 256.0)
                    .clamp(1e3, 1e8);
                let energy = gas.evaluate(density, temperature).unwrap().energy;
                assert!(energy > last, "{name} {hydrogen} {temperature}");
                last = energy;
            }
        }
    }
}

#[test]
fn microwave_exchange_has_the_right_size_sign_and_zero() {
    for line in MICROWAVE.lines().skip(1) {
        let row = numbers(line, 0);
        let loss = microwave_loss(1e6, row[0], row[1]);
        // Near balance, the rounded temperature of the file limits the comparison.
        let radiation = CMB_TEMPERATURE * (1.0 + row[0]);
        let scale = microwave_loss(1e6, row[0], 2.0 * radiation);
        agrees(loss, row[2], 1e-12, 1e-12 * scale, line);
        assert_eq!(microwave_loss(0.0, row[0], row[1]), 0.0);
        assert_eq!(microwave_loss(1e6, row[0], radiation), 0.0);
        // The published approximation for hot gas has nearly the same size.
        if row[1] >= 1e3 {
            let published = 5.41e-37 * row[1] * (1.0 + row[0]).powi(4);
            assert!(
                (loss / published - 1.0).abs() < 0.05,
                "{}",
                loss / published
            );
        }
    }
}

#[test]
fn values_outside_the_rate_interval_are_refused() {
    let gas = background("none");
    for density in [0.0, -1.0, f64::NAN, f64::INFINITY] {
        assert_eq!(
            gas.evaluate(density, 1e4).err(),
            Some(IsmError::InvalidInput("density"))
        );
        assert!(gas.temperature(density, 1e8).is_err());
    }
    let density = density_from_hydrogen(1.0);
    for temperature in [999.0, 1.001e8, f64::NAN] {
        assert!(gas.evaluate(density, temperature).is_err());
    }
    for energy in [1e5, 1e15] {
        assert_eq!(
            gas.temperature(density, energy),
            Err(IsmError::OutsideRateDomain { density, energy })
        );
    }
    for energy in [0.0, -1.0, f64::NAN] {
        assert!(matches!(
            gas.temperature(density, energy),
            Err(IsmError::InvalidInput(_))
        ));
    }
    assert!(Primordial::new(PhotoRates::ZERO, -0.1).is_err());
    let negative = PhotoRates {
        ionization: [-1.0, 0.0, 0.0],
        heating: [0.0; 3],
    };
    assert!(Primordial::new(negative, 0.0).is_err());
}

#[test]
fn a_background_gives_one_stable_thermal_equilibrium() {
    let density = density_from_hydrogen(1e-3);
    let roots = background("synthetic").thermal_equilibria(density).unwrap();
    assert_eq!(roots.len(), 1, "{roots:?}");
    assert!(
        roots[0].stable && (5e3..5e4).contains(&roots[0].temperature),
        "{roots:?}"
    );
    // Without it, the gas loses energy at every temperature.
    assert!(
        background("none")
            .thermal_equilibria(density)
            .unwrap()
            .is_empty()
    );
}
