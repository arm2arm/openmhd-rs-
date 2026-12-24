//! Random star particles (`smooth-regulation-random-stars-v1`).
//!
//! Cooling, evaporation, supernova heating and new metals follow the smooth
//! solution. The mass that a step locks into stars stays in the cell until a
//! particle is drawn, as in Eq. (39) of Springel & Hernquist (2003).

use crate::{
    IsmError,
    cooling::CoolingModel,
    source::{Advance, Cell, Interstellar},
};
use galaxy_types::CellId;
use sha2::{Digest, Sha256};

/// A reproducible random number in `[0, 1)`.
///
/// It depends only on its arguments, so the order of cells, threads and
/// processes does not matter.
pub fn uniform(seed: &[u8; 32], cell: CellId, step: u128, draw: u64) -> f64 {
    let digest = Sha256::new()
        .chain_update(b"openmhd-sf-uniform-v1\0")
        .chain_update(seed)
        .chain_update(cell.entity().namespace().to_le_bytes())
        .chain_update(cell.entity().counter().to_le_bytes())
        .chain_update(step.to_le_bytes())
        .chain_update(draw.to_le_bytes())
        .finalize();
    let mut bytes = [0; 8];
    bytes.copy_from_slice(&digest[..8]);
    (u64::from_le_bytes(bytes) >> 11) as f64 / (1_u64 << 53) as f64
}

/// A new star particle. The caller gives it the position and velocity of the gas.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StarParticle {
    /// Mass, kg.
    pub mass: f64,
    /// Mass of metals, kg.
    pub metals: f64,
    /// Thermal energy that left the gas with the particle, J.
    pub thermal: f64,
}

/// Rules for drawing star particles.
#[derive(Clone, Copy, Debug)]
pub struct RandomStars {
    seed: [u8; 32],
    target: f64,
}

/// Result of advancing one cell with random star particles.
#[derive(Clone, Debug)]
pub struct Outcome {
    pub cell: Cell,
    pub star: Option<StarParticle>,
    /// Mass that the smooth solution locked into stars, kg. It is the mean mass
    /// of the particles drawn from this state.
    pub expected: f64,
    /// The smooth solution.
    pub smooth: Advance,
}

impl RandomStars {
    /// Sets the seed of the run and the wanted particle mass, kg.
    pub fn new(seed: [u8; 32], target: f64) -> Result<Self, IsmError> {
        if !(target.is_finite() && target > 0.0) {
            return Err(IsmError::InvalidInput("star particle mass"));
        }
        Ok(Self { seed, target })
    }

    /// Mass and probability of a particle whose mean mass is `expected`.
    pub fn plan(&self, gas: f64, expected: f64) -> (f64, f64) {
        let mass = self.target.min(0.5 * gas).max(expected);
        (mass, expected / mass)
    }

    /// Advances a cell and draws at most one particle at the end.
    ///
    /// `step` must not repeat for the same cell in one run.
    pub fn advance<C: CoolingModel>(
        &self,
        model: &Interstellar<'_, C>,
        cell: &Cell,
        id: CellId,
        step: u128,
        start: f64,
        duration: f64,
    ) -> Result<Outcome, IsmError> {
        let smooth = model.advance(cell, start, duration)?;
        let expected: f64 = smooth.stars.iter().map(|star| star.mass).sum();
        let mut next = smooth.cell;
        if expected == 0.0 {
            return Ok(Outcome {
                cell: next,
                star: None,
                expected,
                smooth,
            });
        }
        // The locked mass returns to the clouds with its energy and metals.
        next.gas += expected;
        if next.cold > 0.0 {
            next.cold += expected;
        }
        next.thermal += expected * model.closure.parameters().cloud_energy();
        next.metals += smooth.stars.iter().map(|star| star.metals).sum::<f64>();
        let (mass, probability) = self.plan(next.gas, expected);
        let star = (uniform(&self.seed, id, step, 0) < probability).then(|| {
            let part = mass / next.gas;
            let star = StarParticle {
                mass,
                metals: part * next.metals,
                thermal: part * next.thermal,
            };
            next.gas -= star.mass;
            next.cold *= 1.0 - part;
            next.thermal -= star.thermal;
            next.metals -= star.metals;
            star
        });
        Ok(Outcome {
            cell: next,
            star,
            expected,
            smooth,
        })
    }
}
