//! Reciprocal PM impulses on dyadic gravity clocks at fixed scale factor.
//! Bin zero has one step per block. A pair uses the shorter of the two
//! intervals, even when only one member is in the fast bin.
use super::{ComovingParticle, Error, ValidatedGeometry3, VolumeCic, VolumeForces};
use crate::ParticleId;
use moving_mesh::three_d::operator_mesh::CellId;
use std::collections::BTreeSet;

/// A fixed schedule for one block. Rebuild after edits, reordering or a
/// change of bin. Positions, cell masses and volumes may evolve between kicks.
#[derive(Clone, Debug)]
pub struct VolumeKickBins {
    gas: Vec<CellId>,
    dark: Vec<ParticleId>,
    levels: Vec<u8>,
    depth: u8,
}

/// Equivalent acceleration to multiply by half a *finest* interval.
/// Slower pairs contribute only on their own boundaries, weighted by
/// their stride. These rows are not the instantaneous physical field.
#[derive(Debug, PartialEq)]
pub struct VolumeKick {
    pub weighted: VolumeForces,
    /// Number of masked PM solves at this boundary, before any diagnostics.
    pub solves: usize,
}

impl VolumeKickBins {
    pub fn new(
        geometry: &ValidatedGeometry3,
        gas_levels: &[u8],
        particles: &[ComovingParticle],
        particle_levels: &[u8],
    ) -> Result<Self, Error> {
        if gas_levels.len() != geometry.cells().len()
            || particle_levels.len() != particles.len()
            || gas_levels.is_empty()
        {
            return Err(Error::Invalid("volume gravity bin inventory"));
        }
        let levels: Vec<_> = gas_levels.iter().chain(particle_levels).copied().collect();
        let depth = levels.iter().copied().max().unwrap_or(0);
        if depth > 16 {
            return Err(Error::Invalid("volume gravity depth above sixteen"));
        }
        let gas = geometry.cells().iter().map(|c| c.generator.id).collect();
        let dark: Vec<_> = particles.iter().map(ComovingParticle::id).collect();
        let mut seen = BTreeSet::new();
        for &id in &dark {
            if !seen.insert(id) {
                return Err(Error::DuplicateParticle(id));
            }
        }
        Ok(Self {
            gas,
            dark,
            levels,
            depth,
        })
    }

    pub fn depth(&self) -> u8 {
        self.depth
    }

    pub fn intervals(&self) -> u32 {
        1 << self.depth
    }

    fn check(
        &self,
        geometry: &ValidatedGeometry3,
        particles: &[ComovingParticle],
        tick: u32,
    ) -> Result<(), Error> {
        if tick > self.intervals()
            || !self
                .gas
                .iter()
                .copied()
                .eq(geometry.cells().iter().map(|c| c.generator.id))
            || !self
                .dark
                .iter()
                .copied()
                .eq(particles.iter().map(ComovingParticle::id))
        {
            return Err(Error::Invalid("volume gravity clock or identities"));
        }
        Ok(())
    }
}

impl VolumeCic<'_> {
    /// Evaluate one boundary using current geometry, masses and positions.
    /// Source groups are disjoint. At an interior boundary, all bins
    /// slower than the slowest active bin have identical target weights
    /// and share a single solve. No subtraction of nearly equal fields.
    pub fn block_kick(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        bins: &VolumeKickBins,
        tick: u32,
    ) -> Result<VolumeKick, Error> {
        self.validate(geometry, masses)?;
        bins.check(geometry, particles, tick)?;
        let depth = bins.depth;
        let active = depth.saturating_sub(tick.trailing_zeros() as u8);
        let group = |level: u8| if level < active { 0 } else { level };
        let sources: BTreeSet<_> = bins.levels.iter().map(|&level| group(level)).collect();
        if sources.len() == 1 {
            // The deepest level is always occupied and active. If it is
            // the only level the ordinary field is already the right kick.
            return Ok(VolumeKick {
                weighted: self.forces(geometry, masses, particles, gravity)?,
                solves: 1,
            });
        }
        let mut weighted = VolumeForces {
            gas: vec![[0.; 3]; masses.len()],
            particles: vec![[0.; 3]; particles.len()],
        };
        let mut mask = vec![0.; masses.len()];
        for &source in &sources {
            let include = |i: usize, mass: f64| {
                if group(bins.levels[i]) == source {
                    mass
                } else {
                    0.
                }
            };
            for (i, v) in mask.iter_mut().enumerate() {
                *v = include(i, masses[i]);
            }
            let point_masses = particles
                .iter()
                .enumerate()
                .map(|(i, p)| include(i + masses.len(), p.mass()));
            let field = self.gather(&mask, particles, point_masses, gravity)?;
            let target = weighted.gas.iter_mut().chain(&mut weighted.particles);
            let acceleration = field.gas.iter().chain(&field.particles);
            for ((out, a), &bin) in target.zip(acceleration).zip(&bins.levels) {
                let pair = bin.max(source);
                if pair >= active {
                    let stride = f64::from(1u32 << (depth - pair));
                    for (value, g) in out.iter_mut().zip(a) {
                        *value += stride * g;
                        if !value.is_finite() {
                            return Err(Error::Nonrepresentable("weighted volume gravity kick"));
                        }
                    }
                }
            }
        }
        Ok(VolumeKick {
            weighted,
            solves: sources.len(),
        })
    }
}
