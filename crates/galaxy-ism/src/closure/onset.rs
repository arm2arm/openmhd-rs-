//! Finite sign scans for comparing ordinary gas with a two-phase pressure.
//!
//! The experimental atomic pressure rule requires a single resolved crossing.
//! A scan can miss a tangency or two crossings in one interval. It provides
//! no interval certificate of uniqueness.

use super::{Closure, DENSITY_NODES, Parameters};
use crate::{
    IsmError,
    constants::density_from_hydrogen,
    cooling::{CoolingModel, Primordial},
    root::bracketed,
};
use libm::{exp2, exp10};

/// Ordinary gas on the single-phase side of the join.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Target {
    /// Temperature 10⁴ K, electron abundance from the equilibrium network.
    Atomic,
    /// One thermal root in [10³, 10⁸] K, with cooling on the hotter side.
    Thermal,
}

impl Target {
    /// An absent or ambiguous thermal state leaves a gap in a density scan.
    pub fn temperature(self, gas: &Primordial, density: f64) -> Result<Option<f64>, IsmError> {
        match self {
            Self::Atomic => Ok(Some(1.0e4)),
            Self::Thermal => Ok(match gas.thermal_equilibria(density)?.as_slice() {
                [root] if root.stable => Some(root.temperature),
                _ => None,
            }),
        }
    }
}

/// A sign bracket or an exact grid zero, in physical coordinates.
/// The bracket is the original scan cell before scalar refinement.
#[derive(Clone, Copy, Debug)]
pub struct Crossing {
    pub low: f64,
    pub high: f64,
    pub value: f64,
    pub residual: f64,
    /// Signs of the scaled net loss at small displacements about the root.
    /// A boundary, tangent or unresolved neighbourhood gives zero.
    pub direction: i8,
}

#[derive(Clone, Debug, Default)]
pub struct Inventory {
    pub roots: Vec<Crossing>,
    /// Grid nodes where the ordinary state or its phase split was unavailable.
    pub gaps: usize,
}

impl Inventory {
    /// Refuse missing coverage, multiplicity, marginal roots and poor solves.
    pub fn single(&self) -> Option<Crossing> {
        match self.roots.as_slice() {
            [root] if self.gaps == 0 && root.residual.abs() <= 1.0e-12 && root.direction != 0 => {
                Some(*root)
            }
            _ => None,
        }
    }
}

fn scan(
    steps: usize,
    node: impl Fn(usize) -> f64,
    physical: impl Fn(f64) -> f64,
    residual: impl Fn(f64) -> Result<Option<f64>, IsmError>,
) -> Result<Inventory, IsmError> {
    let mut inventory = Inventory::default();
    let mut previous: Option<(f64, f64)> = None;
    let sample = |x| {
        let value = residual(physical(x))?;
        if value.is_some_and(|v| !v.is_finite()) {
            return Err(IsmError::InvalidInput("nonfinite onset balance"));
        }
        Ok(value)
    };
    let required = |x| sample(x)?.ok_or(IsmError::NotConverged("gap in root bracket"));
    for i in 0..=steps {
        let x = node(i);
        let Some(y) = sample(x)? else {
            inventory.gaps += 1;
            previous = None;
            continue;
        };
        let left = previous.replace((x, y));
        let (low, root) = if y == 0.0 {
            (x, x)
        } else if let Some((old, sign)) = left
            && sign != 0.0
            && sign.is_sign_positive() != y.is_sign_positive()
        {
            (
                old,
                bracketed(required, old, x, 0.0)?.ok_or(IsmError::NotConverged("onset"))?,
            )
        } else {
            continue;
        };
        let delta = 1.0e-5;
        let direction = if root - delta < node(0) || root + delta > node(steps) {
            0
        } else {
            match (sample(root - delta)?, sample(root + delta)?) {
                (Some(a), Some(b)) if a < 0.0 && b > 0.0 => 1,
                (Some(a), Some(b)) if a > 0.0 && b < 0.0 => -1,
                _ => 0,
            }
        };
        inventory.roots.push(Crossing {
            low: physical(low),
            high: physical(x),
            value: physical(root),
            residual: required(root)?,
            direction,
        });
    }
    Ok(inventory)
}

/// Dimensionless imbalance with cooling and heating measured per *volume*.
/// The network sees only the hot gas. Supernovae consume the cold reservoir.
fn imbalance(
    gas: &impl CoolingModel,
    density: f64,
    hot_energy: f64,
    hot: f64,
    gain: f64,
) -> Result<f64, IsmError> {
    let exchange = gas.exchange(hot * density, hot_energy)?;
    let source = gain * (1.0 - hot) * density;
    let scale = (exchange.cooling + exchange.heating)
        .max(source.abs())
        .max(1.0e-81);
    Ok((exchange.net() - source) / scale)
}

/// Inventory of pressure matches in total density (kg/m³).
/// The thermal branch requires a unique stable ordinary temperature before
/// the pressure can be compared at that density.
pub fn pressure_roots(
    parameters: &Parameters,
    gas: &Primordial,
    target: Target,
) -> Result<Inventory, IsmError> {
    parameters.validate()?;
    let cold = parameters.cloud_energy();
    let hot = cold + parameters.supernova_energy() / (1.0 + parameters.evaporation);
    let gain = parameters.supernova_gain() / parameters.formation_time;
    scan(
        DENSITY_NODES,
        |i| -8.0 + i as f64 / 128.0,
        |log_n| density_from_hydrogen(exp10(log_n)),
        |density| {
            let Some(t) = target.temperature(gas, density)? else {
                return Ok(None);
            };
            let h = (gas.energy(density, t)? - cold) / (hot - cold);
            if !(h > 0.0 && h < 1.0) {
                return Ok(None);
            }
            imbalance(gas, density, hot, h, gain).map(Some)
        },
    )
}

/// Scan the regulation equation at fixed total density. The coordinate is
/// the hot mass fraction h. An upward crossing has a restoring sign in x=1−h.
pub fn regulation_roots(
    closure: &Closure,
    gas: &impl CoolingModel,
    density: f64,
) -> Result<Inventory, IsmError> {
    if !density.is_finite() || density < closure.threshold() {
        return Err(IsmError::InvalidInput("density below onset or invalid"));
    }
    let gain = closure.parameters().supernova_gain() / closure.formation_time(density);
    let energy = closure.hot_equilibrium(density);
    scan(
        1280,
        |i| -40.0 + i as f64 / 32.0,
        exp2,
        |h| imbalance(gas, density, energy, h, gain).map(Some),
    )
}
