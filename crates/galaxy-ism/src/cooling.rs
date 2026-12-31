//! Cooling and heating of primordial gas in ionization equilibrium.

use crate::{
    IsmError,
    constants::{
        BOLTZMANN, CMB_TEMPERATURE, ELECTRON, GAMMA, HELIUM, HYDROGEN, LIGHT, PROTON, THOMSON,
        radiation_constant,
    },
    ionization::{Species, equilibrium},
    photo::PhotoRates,
    rates::cooling_coefficients,
    root::bracketed,
};
use libm::{exp, log};

/// Lowest temperature of the atomic rates, K.
pub const COLDEST: f64 = 1.0e3;
/// Lowest temperature with [`Primordial::with_cold_gas`], K.
pub const COLDEST_EXTENDED: f64 = 1.0e-2;
/// Highest temperature of the atomic rates, K.
pub const HOTTEST: f64 = 1.0e8;
/// Highest temperature with [`Primordial::with_hot_gas`], K.
pub const HOTTEST_EXTENDED: f64 = 1.0e10;
/// Relativistic growth of free-free emission per kelvin: Rybicki & Lightman (1979), Eq. (5.25).
const RELATIVISTIC: f64 = 4.4e-10;

/// Energy gained and lost per volume and time, both not negative, J m^-3 s^-1.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Exchange {
    pub cooling: f64,
    pub heating: f64,
    /// Temperature of the gas, K.
    pub temperature: f64,
}

impl Exchange {
    /// Net loss: positive if the gas cools.
    pub fn net(&self) -> f64 {
        self.cooling - self.heating
    }
}

/// A source of cooling and heating rates.
pub trait CoolingModel {
    /// Rates at a density, kg/m^3, and a specific thermal energy, J/kg.
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError>;
    /// Specific thermal energy, J/kg, at a density and temperature.
    fn energy(&self, density: f64, temperature: f64) -> Result<f64, IsmError>;
}

/// Every channel at one density and temperature.
#[derive(Clone, Copy, Debug)]
pub struct Evaluation {
    /// Atomic cooling channels in the order of [`crate::rates::CHANNELS`], J m^-3 s^-1.
    pub channels: [f64; 10],
    /// Heating by the ultraviolet background, J m^-3 s^-1.
    pub photoheating: f64,
    /// Exchange with the microwave background, positive for a loss, J m^-3 s^-1.
    pub microwave: f64,
    pub species: Species,
    pub temperature: f64,
    /// Specific thermal energy, J/kg.
    pub energy: f64,
}

impl Evaluation {
    /// Sums the losses and the gains separately.
    pub fn exchange(&self) -> Exchange {
        Exchange {
            cooling: self.channels.iter().sum::<f64>() + self.microwave.max(0.0),
            heating: self.photoheating + (-self.microwave).max(0.0),
            temperature: self.temperature,
        }
    }
}

/// Energy lost to the microwave background by Compton scattering, J m^-3 s^-1.
///
/// Cen (1992), Eq. (17), with a black body of temperature `T0 (1 + z)`. The
/// electron density is in `m^-3`. The result is negative if the gas is colder
/// than the radiation.
pub fn microwave_loss(electrons: f64, redshift: f64, temperature: f64) -> f64 {
    let radiation = CMB_TEMPERATURE * (1.0 + redshift);
    let energy_density = radiation_constant() * radiation.powi(4);
    4.0 * THOMSON * energy_density * BOLTZMANN / (ELECTRON * LIGHT)
        * electrons
        * (temperature - radiation)
}

/// Primordial gas under a given ultraviolet and microwave background.
#[derive(Clone, Copy)]
pub struct Primordial {
    photo: PhotoRates,
    redshift: f64,
    coldest: f64,
    hottest: f64,
}

impl Primordial {
    /// Fixes the background radiation.
    pub fn new(photo: PhotoRates, redshift: f64) -> Result<Self, IsmError> {
        if !photo.is_valid() {
            return Err(IsmError::InvalidInput("photoionization rate"));
        }
        if !(redshift.is_finite() && redshift >= 0.0) {
            return Err(IsmError::InvalidInput("redshift"));
        }
        Ok(Self {
            photo,
            redshift,
            coldest: COLDEST,
            hottest: HOTTEST,
        })
    }

    /// Accepts gas down to 0.01 K (`kwh96-extended-cold-v1`).
    ///
    /// The same formulas are used outside the interval of their sources. The
    /// collisional terms vanish there, and only recombination and the
    /// backgrounds remain. Molecules are not included.
    pub fn with_cold_gas(self) -> Self {
        Self {
            coldest: COLDEST_EXTENDED,
            ..self
        }
    }

    /// Accepts gas up to 10¹⁰ K (`kwh96-extended-hot-v1`), such as gas heated by a black hole.
    ///
    /// Above 10⁸ K the gas is ionized and loses energy by free-free emission alone. The
    /// published formula continues there with the relativistic growth `1 + 4.4e-10 T`,
    /// counted from 10⁸ K so that the rates have no jump. This is up to 5% below the
    /// full growth. Below 10⁸ K nothing changes.
    pub fn with_hot_gas(self) -> Self {
        Self {
            hottest: HOTTEST_EXTENDED,
            ..self
        }
    }

    fn nuclei(density: f64) -> (f64, f64) {
        let protons = density / PROTON * 1.0e-6;
        (HYDROGEN * protons, HELIUM * protons / 4.0)
    }

    /// The specific energy of gas with a given number of free particles per nucleon mass.
    fn specific_energy(particles: f64, density: f64, temperature: f64) -> f64 {
        BOLTZMANN * temperature * (particles * 1.0e6 / density) / (GAMMA - 1.0)
    }

    /// Ion densities, `cm^-3`, at a density, kg/m^3, and temperature, K.
    pub fn species(&self, density: f64, temperature: f64) -> Result<Species, IsmError> {
        if !(density.is_finite() && density > 0.0) {
            return Err(IsmError::InvalidInput("density"));
        }
        if !(self.coldest..=self.hottest).contains(&temperature) {
            return Err(IsmError::InvalidInput("temperature"));
        }
        let (hydrogen, helium) = Self::nuclei(density);
        equilibrium(hydrogen, helium, temperature, &self.photo)
    }

    /// Every channel at a density and temperature.
    pub fn evaluate(&self, density: f64, temperature: f64) -> Result<Evaluation, IsmError> {
        let species = self.species(density, temperature)?;
        let energy = Self::specific_energy(species.particles(), density, temperature);
        Ok(self.assemble(species, temperature, energy))
    }

    pub(super) fn assemble(&self, species: Species, temperature: f64, energy: f64) -> Evaluation {
        let s = &species;
        let targets = [
            s.hi,
            s.heii,
            s.hi,
            s.hei,
            s.heii,
            s.hii,
            s.heii,
            s.heiii,
            s.heii,
            s.hii + s.heii + 4.0 * s.heiii,
        ];
        let mut coefficients = cooling_coefficients(temperature);
        if temperature > HOTTEST {
            coefficients[9] *= 1.0 + RELATIVISTIC * (temperature - HOTTEST);
        }
        // 1 erg/cm^3 is 0.1 J/m^3.
        let channels =
            std::array::from_fn(|index| 0.1 * coefficients[index] * s.electrons * targets[index]);
        let [hi, hei, heii] = self.photo.heating;
        Evaluation {
            channels,
            photoheating: 0.1 * (s.hi * hi + s.hei * hei + s.heii * heii),
            microwave: microwave_loss(s.electrons * 1.0e6, self.redshift, temperature),
            species,
            temperature,
            energy,
        }
    }

    /// The temperature, K, of gas with a density and specific energy.
    ///
    /// The number of free particles lies between that of neutral and of fully
    /// ionized gas, which brackets the temperature.
    pub fn temperature(&self, density: f64, energy: f64) -> Result<f64, IsmError> {
        if !(density.is_finite() && density > 0.0) {
            return Err(IsmError::InvalidInput("density"));
        }
        if !(energy.is_finite() && energy > 0.0) {
            return Err(IsmError::InvalidInput("thermal energy"));
        }
        let outside = IsmError::OutsideRateDomain { density, energy };
        let (hydrogen, helium) = Self::nuclei(density);
        let ionized = Self::specific_energy(2.0 * hydrogen + 3.0 * helium, density, 1.0);
        let neutral = Self::specific_energy(hydrogen + helium, density, 1.0);
        let low = (energy / ionized * (1.0 - 1.0e-12)).max(self.coldest);
        let high = energy / neutral * (1.0 + 1.0e-12);
        let mismatch = |logarithm: f64| {
            let temperature = exp(logarithm);
            let species = equilibrium(hydrogen, helium, temperature, &self.photo)?;
            Ok(Self::specific_energy(species.particles(), density, temperature) / energy - 1.0)
        };
        // The usual interval comes first, so that hot gas changes nothing below it.
        for limit in [HOTTEST, self.hottest] {
            let high = high.min(limit);
            if low <= high
                && let Some(logarithm) = bracketed(mismatch, log(low), log(high), 0.0)?
            {
                return Ok(exp(logarithm).clamp(self.coldest, limit));
            }
        }
        Err(outside)
    }

    /// Temperatures at which heating balances cooling, from cold to hot.
    ///
    /// The search uses `scanned-root-inventory-v1`: 1280 equal intervals of
    /// `log10 T` between 1e3 and 1e8 K, each refined where the net loss changes
    /// its sign.
    pub fn thermal_equilibria(&self, density: f64) -> Result<Vec<ThermalRoot>, IsmError> {
        let net = |logarithm: f64| {
            let temperature = libm::exp10(logarithm).clamp(COLDEST, HOTTEST);
            let exchange = self.evaluate(density, temperature)?.exchange();
            Ok::<_, IsmError>(exchange.net() / (exchange.cooling + exchange.heating).max(1.0e-81))
        };
        let node = |index: usize| 3.0 + index as f64 / 256.0;
        let mut roots = Vec::new();
        let mut left = net(node(0))?;
        for index in 1..=1280 {
            let right = net(node(index))?;
            if (left > 0.0) != (right > 0.0) {
                let root = bracketed(net, node(index - 1), node(index), 0.0)?
                    .ok_or(IsmError::NotConverged("thermal equilibrium"))?;
                roots.push(ThermalRoot {
                    temperature: libm::exp10(root),
                    stable: right > 0.0,
                });
            }
            left = right;
        }
        Ok(roots)
    }
}

/// A temperature at which heating balances cooling.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ThermalRoot {
    pub temperature: f64,
    /// Whether hotter gas cools and colder gas heats up towards it.
    pub stable: bool,
}

impl CoolingModel for Primordial {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        let temperature = self.temperature(density, energy)?;
        Ok(self.evaluate(density, temperature)?.exchange())
    }

    fn energy(&self, density: f64, temperature: f64) -> Result<f64, IsmError> {
        Ok(self.evaluate(density, temperature)?.energy)
    }
}
