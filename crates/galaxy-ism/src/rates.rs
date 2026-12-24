//! Atomic coefficients of Katz, Weinberg & Hernquist (1996), Tables 1 and 2.
//!
//! Temperatures are in kelvin. The coefficients keep the published cgs units:
//! `cm^3/s` for ionization and recombination and `erg cm^3/s` for cooling. The
//! dielectronic cooling term uses the negative exponent of Black (1981,
//! Table 3), recorded as `kwh96-dielectronic-sign-correction-v1`: the published
//! table prints a positive one.

use libm::{exp, log10, pow, sqrt};

/// Names of the cooling channels in the order of [`cooling_coefficients`].
pub const CHANNELS: [&str; 10] = [
    "exc_hi",
    "exc_heii",
    "ion_hi",
    "ion_hei",
    "ion_heii",
    "rec_hii",
    "rec_heii",
    "rec_heiii",
    "dielectronic_heii",
    "free_free",
];

/// Ionization and recombination coefficients, `cm^3/s`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Reactions {
    pub recombine_hii: f64,
    pub recombine_heii: f64,
    pub dielectronic_heii: f64,
    pub recombine_heiii: f64,
    pub ionize_hi: f64,
    pub ionize_hei: f64,
    pub ionize_heii: f64,
}

fn dielectronic(temperature: f64) -> f64 {
    exp(-470_000.0 / temperature) * (1.0 + 0.3 * exp(-94_000.0 / temperature))
        / (temperature * sqrt(temperature))
}

/// Table 2: ionization and recombination at one temperature.
pub fn reactions(temperature: f64) -> Reactions {
    let t = temperature;
    let root = sqrt(t);
    let collision = root / (1.0 + sqrt(t * 1.0e-5));
    let recombination = pow(t * 1.0e-3, -0.2) / (root * (1.0 + pow(t * 1.0e-6, 0.7)));
    Reactions {
        recombine_hii: 8.4e-11 * recombination,
        recombine_heii: 1.5e-10 * pow(t, -0.6353),
        dielectronic_heii: 1.9e-3 * dielectronic(t),
        recombine_heiii: 3.36e-10 * recombination,
        ionize_hi: 5.85e-11 * collision * exp(-157_809.1 / t),
        ionize_hei: 2.38e-11 * collision * exp(-285_335.4 / t),
        ionize_heii: 5.68e-12 * collision * exp(-631_515.0 / t),
    }
}

/// Table 1: cooling coefficients at one temperature, in the order of [`CHANNELS`].
pub fn cooling_coefficients(temperature: f64) -> [f64; 10] {
    let t = temperature;
    let root = sqrt(t);
    let damping = 1.0 + sqrt(t * 1.0e-5);
    let recombination = root * pow(t * 1.0e-3, -0.2) / (1.0 + pow(t * 1.0e-6, 0.7));
    let offset = 5.5 - log10(t);
    let gaunt = 1.1 + 0.34 * exp(-offset * offset / 3.0);
    [
        7.50e-19 * exp(-118_348.0 / t) / damping,
        5.54e-17 * pow(t, -0.397) * exp(-473_638.0 / t) / damping,
        1.27e-21 * root * exp(-157_809.1 / t) / damping,
        9.38e-22 * root * exp(-285_335.4 / t) / damping,
        4.95e-22 * root * exp(-631_515.0 / t) / damping,
        8.70e-27 * recombination,
        1.55e-26 * pow(t, 0.3647),
        3.48e-26 * recombination,
        1.24e-13 * dielectronic(t),
        1.42e-27 * gaunt * root,
    ]
}
