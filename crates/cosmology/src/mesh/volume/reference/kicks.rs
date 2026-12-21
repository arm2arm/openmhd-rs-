//! Matched TreePM gravity at dyadic gas and particle boundaries.
use super::super::{
    ComovingParticle, Error, ParticleMesh, ValidatedGeometry3, VolumeForces, VolumeKickBins,
    positive,
};

/// Mixed long field and finest-clock short field, in units of acceleration.
/// Apply the result for a half finest interval at each adjoining drift.
#[derive(Debug, PartialEq)]
pub struct TreePmKick {
    pub weighted: VolumeForces,
    /// Number of masked long force evaluations. Excludes binding diagnostics.
    pub long_solves: usize,
    pub short_evaluations: usize,
    /// Instantaneous binding at block endpoints, including gas self energy
    /// and excluding the PM point self term. No clock weights enter this sum.
    pub binding: Option<f64>,
}

/// A nonexpanding gravity block. Keep it private to the transaction and
/// start a fresh block after synchronization, adaptation or reordering.
/// Both volume short integrals and the fully opened particle octree run
/// on the finest clock. Each long pair uses the faster member's clock.
pub struct TreePmKicks<'a> {
    mesh: &'a ParticleMesh,
    bins: &'a VolumeKickBins,
    gravity: f64,
    refinement: u32,
    max_nodes: usize,
    max_evaluations: usize,
    next: u32,
}

impl<'a> TreePmKicks<'a> {
    /// The geometry and short work budgets are per force boundary.
    pub fn new(
        mesh: &'a ParticleMesh,
        bins: &'a VolumeKickBins,
        gravity: f64,
        refinement: u32,
        max_nodes: usize,
        max_evaluations: usize,
    ) -> Result<Self, Error> {
        positive(gravity, "TreePM gravity")?;
        if mesh.split.is_none() || !matches!(mesh.assignment, crate::mesh::Assignment::Cic) {
            return Err(Error::Invalid("expected a Gaussian CIC split"));
        }
        Ok(Self {
            mesh,
            bins,
            gravity,
            refinement,
            max_nodes,
            max_evaluations,
            next: 0,
        })
    }

    /// Supply the current masses, geometry and particle states at each
    /// successive boundary, including zero and the closing boundary.
    /// A failed evaluation leaves this clock unchanged.
    pub fn evaluate(
        &mut self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        tick: u32,
    ) -> Result<TreePmKick, Error> {
        if self.next != tick {
            return Err(Error::Invalid("TreePM boundary out of order"));
        }
        self.bins.check(geometry, particles, tick)?;
        let map = self.mesh.treepm_volume_long(geometry, self.max_nodes)?;
        let short = map.short_terms(
            geometry,
            masses,
            particles,
            self.gravity,
            self.refinement,
            self.max_evaluations,
        )?;
        let mut long =
            map.block_kick(geometry, masses, particles, self.gravity, self.bins, tick)?;
        short.add_force(&mut long.weighted)?;
        let binding = if tick == 0 || tick == self.bins.intervals() {
            let pm = map.energy(geometry, masses, particles, self.gravity)?;
            let value = pm.deposited - pm.particle_diagonal
                + short.gas.energy
                + short.cross.energy
                + short.point_energy();
            if !value.is_finite() {
                return Err(Error::Nonrepresentable("combined TreePM binding"));
            }
            Some(value)
        } else {
            None
        };
        self.next += 1;
        Ok(TreePmKick {
            weighted: long.weighted,
            long_solves: long.solves,
            short_evaluations: short.evaluations,
            binding,
        })
    }
}
