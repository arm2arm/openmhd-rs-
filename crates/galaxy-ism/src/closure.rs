//! Two-phase closure of Springel & Hernquist (2003): parameters, equilibrium
//! and star formation threshold. Equation numbers refer to that paper.

pub mod onset;

use crate::{
    IsmError,
    constants::{BOLTZMANN, GAMMA, GIGAYEAR, HELIUM, HYDROGEN, PROTON, density_from_hydrogen},
    cooling::CoolingModel,
    root::bracketed,
};
use libm::{exp10, log10, pow, sqrt};

/// Hydrogen nuclei per cubic centimetre between which a threshold is searched.
const DENSITY_NODES: usize = 1536;

/// Ionization assumed for ordinary gas of 1e4 K where it joins the two phases.
///
/// It sets the energy at the threshold and so changes the threshold density by
/// a factor of five.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ThresholdGas {
    /// The choice of `ISM_STAR_FORMATION_SPEC.md`.
    Neutral,
    /// The choice that reproduces the 0.13 per cm^3 of Vogelsberger et al. (2013).
    Ionized,
}

/// Parameters of the model.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Parameters {
    /// Part of the new stellar mass that explodes and returns at once.
    pub returned_fraction: f64,
    /// Evaporation strength `A0` at the threshold.
    pub evaporation: f64,
    /// Star formation time at the threshold, s.
    pub formation_time: f64,
    /// Temperature of the cold clouds, K.
    pub cloud_temperature: f64,
    /// Temperature equivalent of the supernova energy, K.
    pub supernova_temperature: f64,
    /// Mass of new metals per mass locked into stars.
    pub metal_yield: f64,
    /// Largest metal fraction accepted. The cooling law has no metals.
    pub largest_metal_fraction: f64,
    /// Ionization of the gas at the threshold.
    pub threshold_gas: ThresholdGas,
}

impl Default for Parameters {
    fn default() -> Self {
        Self {
            returned_fraction: 0.1,
            evaporation: 1000.0,
            formation_time: 2.1 * GIGAYEAR,
            cloud_temperature: 1000.0,
            supernova_temperature: 1.0e8,
            metal_yield: 0.02,
            largest_metal_fraction: crate::metals::LARGEST_METAL_FRACTION,
            threshold_gas: ThresholdGas::Neutral,
        }
    }
}

/// Specific thermal energy of neutral gas, J/kg.
pub fn neutral_energy(temperature: f64) -> f64 {
    BOLTZMANN * temperature * (HYDROGEN + HELIUM / 4.0) / ((GAMMA - 1.0) * PROTON)
}

fn ionized_energy(temperature: f64) -> f64 {
    BOLTZMANN * temperature * (2.0 * HYDROGEN + 0.75 * HELIUM) / ((GAMMA - 1.0) * PROTON)
}

impl Parameters {
    /// Checks the ranges that the equations need.
    pub fn validate(&self) -> Result<(), IsmError> {
        let positive = [
            self.formation_time,
            self.cloud_temperature,
            self.supernova_temperature,
        ];
        if positive
            .iter()
            .any(|value| !(value.is_finite() && *value > 0.0))
            || !(self.returned_fraction > 0.0 && self.returned_fraction < 1.0)
            || !(self.evaporation.is_finite() && self.evaporation >= 0.0)
            || !(self.metal_yield.is_finite() && self.metal_yield >= 0.0)
            || self.supernova_gain() <= 0.0
        {
            return Err(IsmError::InvalidInput("two-phase parameter"));
        }
        Ok(())
    }

    /// Specific energy of the cold clouds, J/kg (neutral gas).
    pub fn cloud_energy(&self) -> f64 {
        neutral_energy(self.cloud_temperature)
    }

    /// Supernova energy per returned mass, J/kg (fully ionized gas).
    pub fn supernova_energy(&self) -> f64 {
        ionized_energy(self.supernova_temperature)
    }

    /// Supernova energy per mass locked into stars, J/kg: Eq. (2).
    pub fn supernova_energy_per_star(&self) -> f64 {
        self.returned_fraction * self.supernova_energy() / (1.0 - self.returned_fraction)
    }

    /// Net heating per formed mass, J/kg: the bracket of Eq. (14).
    pub fn supernova_gain(&self) -> f64 {
        self.returned_fraction * self.supernova_energy()
            - (1.0 - self.returned_fraction) * self.cloud_energy()
    }

    /// Specific energy at which the threshold joins ordinary gas of 1e4 K, J/kg.
    pub fn threshold_energy(&self) -> f64 {
        match self.threshold_gas {
            ThresholdGas::Neutral => neutral_energy(1.0e4),
            ThresholdGas::Ionized => ionized_energy(1.0e4),
        }
    }

    /// Cold mass fraction at the threshold.
    pub fn threshold_cold_fraction(&self) -> f64 {
        1.0 + (self.evaporation + 1.0) * (self.cloud_energy() - self.threshold_energy())
            / self.supernova_energy()
    }

    /// Threshold density, kg/m^3, from the published Eq. (23).
    ///
    /// The paper takes the cooling rate at the energy `u_SN / A0` and assumes
    /// that it grows with the density squared. The rate is evaluated at the
    /// density of the previous estimate until both agree.
    pub fn published_threshold(&self, cooling: &impl CoolingModel) -> Result<f64, IsmError> {
        self.validate()?;
        let x = self.threshold_cold_fraction();
        let energy = self.supernova_energy() / self.evaporation;
        let factor = x / ((1.0 - x) * (1.0 - x)) * self.supernova_gain() / self.formation_time;
        let mut density = density_from_hydrogen(0.1);
        for _ in 0..200 {
            let scaled = cooling.exchange(density, energy)?.net() / (density * density);
            if scaled <= 0.0 {
                return Err(IsmError::NoThresholdRoot);
            }
            let next = factor / scaled;
            if (next / density - 1.0).abs() < 1.0e-13 {
                return Ok(next);
            }
            density = next;
        }
        Err(IsmError::NotConverged("published threshold"))
    }

    /// Threshold density, kg/m^3, at which the equilibrium energy is exactly
    /// [`Self::threshold_energy`] (`full-rate-continuity-v1`).
    ///
    /// The search covers 1e-8 to 1e4 hydrogen nuclei per cubic centimetre with
    /// 128 nodes per decade and refuses more than one root.
    pub fn threshold(&self, cooling: &impl CoolingModel) -> Result<f64, IsmError> {
        self.validate()?;
        let x = self.threshold_cold_fraction();
        if !(x > 0.0 && x < 1.0) {
            return Err(IsmError::NoThresholdRoot);
        }
        let hot = self.cloud_energy() + self.supernova_energy() / (self.evaporation + 1.0);
        let gain = self.supernova_gain() * x / self.formation_time;
        let mismatch = |logarithm: f64| {
            let density = density_from_hydrogen(exp10(logarithm));
            Ok(cooling.exchange((1.0 - x) * density, hot)?.net() / (gain * density) - 1.0)
        };
        let node = |index: usize| -8.0 + index as f64 / 128.0;
        let mut roots = Vec::new();
        let mut left = mismatch(node(0))?;
        for index in 1..=DENSITY_NODES {
            let right = mismatch(node(index))?;
            if (left > 0.0) != (right > 0.0) {
                let root = bracketed(mismatch, node(index - 1), node(index), 0.0)?
                    .ok_or(IsmError::NotConverged("threshold"))?;
                roots.push(density_from_hydrogen(exp10(root)));
            }
            left = right;
        }
        match roots[..] {
            [] => Err(IsmError::NoThresholdRoot),
            [root] => Ok(root),
            _ => Err(IsmError::MultipleThresholdRoots(roots.len())),
        }
    }
}

/// Equilibrium of cooling and supernova heating at one density.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Equilibrium {
    /// Mass fraction of the cold clouds.
    pub cold_fraction: f64,
    /// Specific energy of the hot gas, J/kg.
    pub hot_energy: f64,
    /// Mean specific energy, J/kg.
    pub energy: f64,
    /// Pressure, Pa.
    pub pressure: f64,
    /// Star formation time of the clouds, s.
    pub formation_time: f64,
}

/// Parameters together with a threshold density.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Closure {
    parameters: Parameters,
    threshold: f64,
}

impl Closure {
    /// Fixes the threshold density, kg/m^3.
    pub fn new(parameters: Parameters, threshold: f64) -> Result<Self, IsmError> {
        parameters.validate()?;
        if !(threshold.is_finite() && threshold > 0.0) {
            return Err(IsmError::InvalidInput("threshold density"));
        }
        Ok(Self {
            parameters,
            threshold,
        })
    }

    pub fn parameters(&self) -> &Parameters {
        &self.parameters
    }

    pub fn threshold(&self) -> f64 {
        self.threshold
    }

    /// Eq. (21).
    pub fn formation_time(&self, density: f64) -> f64 {
        self.parameters.formation_time * sqrt(self.threshold / density)
    }

    /// Eq. (20).
    pub fn evaporation(&self, density: f64) -> f64 {
        self.parameters.evaporation * pow(density / self.threshold, -0.8)
    }

    /// Energy to which supernovae and evaporation drive the hot gas: Eq. (11).
    pub fn hot_equilibrium(&self, density: f64) -> f64 {
        let p = &self.parameters;
        p.cloud_energy() + p.supernova_energy() / (self.evaporation(density) + 1.0)
    }

    /// Time in which the hot gas reaches that energy: Eq. (12). Infinite without clouds.
    pub fn relaxation_time(&self, density: f64, cold_fraction: f64) -> f64 {
        self.formation_time(density) * (1.0 - cold_fraction)
            / (self.parameters.returned_fraction
                * (self.evaporation(density) + 1.0)
                * cold_fraction)
    }

    fn equilibrium_from_hot(&self, density: f64, hot_fraction: f64) -> Equilibrium {
        let hot_energy = self.hot_equilibrium(density);
        let cloud = self.parameters.cloud_energy();
        let energy = cloud + hot_fraction * (hot_energy - cloud);
        Equilibrium {
            cold_fraction: 1.0 - hot_fraction,
            hot_energy,
            energy,
            pressure: (GAMMA - 1.0) * density * energy,
            formation_time: self.formation_time(density),
        }
    }

    /// Eqs. (16)-(19), which assume that cooling grows with the density squared.
    pub fn published_equilibrium(
        &self,
        density: f64,
        cooling: &impl CoolingModel,
    ) -> Result<Equilibrium, IsmError> {
        let loss = cooling
            .exchange(density, self.hot_equilibrium(density))?
            .net();
        let y = self.formation_time(density) * loss / (density * self.parameters.supernova_gain());
        if !(y.is_finite() && y >= 0.0) {
            return Err(IsmError::NoEquilibrium);
        }
        Ok(self.equilibrium_from_hot(density, 2.0 / (1.0 + 2.0 * sqrt(y + 0.25))))
    }

    /// Eq. (14) with the cooling rate at the true density of the hot gas.
    ///
    /// The search covers hot fractions from `2^-40` to one. It follows the root
    /// at which a larger cold fraction gives less cooling than heating.
    pub fn equilibrium(
        &self,
        density: f64,
        cooling: &impl CoolingModel,
    ) -> Result<Equilibrium, IsmError> {
        let hot_energy = self.hot_equilibrium(density);
        let gain = self.parameters.supernova_gain() * density / self.formation_time(density);
        let mismatch = |logarithm: f64| {
            let hot = exp10(logarithm);
            let loss = cooling.exchange(hot * density, hot_energy)?.net();
            Ok::<_, IsmError>((loss - (1.0 - hot) * gain) / gain)
        };
        let lowest = -40.0 * std::f64::consts::LOG10_2;
        let first = self
            .published_equilibrium(density, cooling)
            .map_or(-1.0, |guess| log10(1.0 - guess.cold_fraction).max(lowest));
        // Cooling wins with much hot gas and heating with little.
        let (mut low, mut high) = ((first - 0.1).max(lowest), (first + 0.1).min(0.0));
        while mismatch(low)? > 0.0 {
            if low == lowest {
                return Err(IsmError::NoEquilibrium);
            }
            low = (low - 0.5).max(lowest);
        }
        while mismatch(high)? < 0.0 {
            if high == 0.0 {
                return Err(IsmError::NoEquilibrium);
            }
            high = (high + 0.5).min(0.0);
        }
        let root = bracketed(mismatch, low, high, 0.0)?.ok_or(IsmError::NoEquilibrium)?;
        Ok(self.equilibrium_from_hot(density, exp10(root)))
    }

    /// Star formation rate per volume locked into long-lived stars, kg m^-3 s^-1: Eq. (1).
    pub fn star_formation_rate(&self, density: f64, cold_fraction: f64) -> f64 {
        (1.0 - self.parameters.returned_fraction) * cold_fraction * density
            / self.formation_time(density)
    }
}
