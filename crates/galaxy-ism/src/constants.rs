//! Physical constants in SI units: CODATA 2022 and Fixsen (2009).

/// Boltzmann constant, J/K (exact).
pub const BOLTZMANN: f64 = 1.380_649e-23;
/// Planck constant, J s (exact).
pub const PLANCK: f64 = 6.626_070_15e-34;
/// Speed of light, m/s (exact).
pub const LIGHT: f64 = 299_792_458.0;
/// Proton mass, kg.
pub const PROTON: f64 = 1.672_621_925_95e-27;
/// Electron mass, kg.
pub const ELECTRON: f64 = 9.109_383_713_9e-31;
/// Thomson cross section, m^2.
pub const THOMSON: f64 = 6.652_458_705_1e-29;
/// Present temperature of the microwave background, K.
pub const CMB_TEMPERATURE: f64 = 2.725_48;

/// Hydrogen mass fraction of the primordial gas.
pub const HYDROGEN: f64 = 0.76;
/// Helium mass fraction of the primordial gas.
pub const HELIUM: f64 = 0.24;
/// Adiabatic index of the gas.
pub const GAMMA: f64 = 5.0 / 3.0;
/// One thousand million Julian years, s.
pub const GIGAYEAR: f64 = 1.0e9 * 365.25 * 86_400.0;

/// Radiation constant `8 pi^5 k^4 / (15 h^3 c^3)`, J m^-3 K^-4.
pub fn radiation_constant() -> f64 {
    let hc = PLANCK * LIGHT;
    8.0 * std::f64::consts::PI.powi(5) * (BOLTZMANN / hc).powi(3) * BOLTZMANN / 15.0
}

/// Hydrogen nuclei per cubic centimetre in gas of the given density, kg/m^3.
pub fn hydrogen_per_cm3(density: f64) -> f64 {
    HYDROGEN * density / PROTON * 1.0e-6
}

/// Density, kg/m^3, of gas with the given hydrogen nuclei per cubic centimetre.
pub fn density_from_hydrogen(per_cm3: f64) -> f64 {
    PROTON * per_cm3 * 1.0e6 / HYDROGEN
}
