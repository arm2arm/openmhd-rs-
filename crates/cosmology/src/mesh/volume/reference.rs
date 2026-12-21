//! Matched long and short gravity for one synchronized volume map.
use super::{ComovingParticle, Error, ValidatedGeometry3, VolumeCic, VolumeForces, positive};
use crate::split::tree::{self, Multipole, Opening};

/// A single instantaneous field, with no pending kicks. Both potential
/// arrays are mass derivatives at fixed geometry of `energy()`.
#[derive(Debug, PartialEq)]
pub struct VolumeTreePm {
    pub acceleration: VolumeForces,
    pub gas_potential: Vec<f64>,
    pub particle_potential: Vec<f64>,
    /// Full Gaussian PM binding, before removing only the point self term.
    pub deposited: f64,
    pub particle_diagonal: f64,
    /// Three disjoint short energies. The cross interaction enters once.
    pub short_gas: f64,
    pub short_cross: f64,
    pub short_points: f64,
    /// Charged short work. The map has a separate CIC node budget.
    pub evaluations: usize,
}

impl VolumeTreePm {
    pub fn energy(&self) -> f64 {
        self.deposited - self.particle_diagonal
            + self.short_gas
            + self.short_cross
            + self.short_points
    }
}

// Reserve the input count, all 27 image tests per gas–particle pair,
// and all possible unordered particle pairs before invoking the kernels.
fn reserve(gas: usize, points: usize, limit: usize) -> Result<usize, Error> {
    let cross = gas
        .checked_mul(points)
        .and_then(|n| n.checked_mul(27))
        .ok_or(Error::Allocation)?;
    let pairs = points
        .checked_mul(points.saturating_sub(1))
        .ok_or(Error::Allocation)?
        / 2;
    limit
        .checked_sub(gas)
        .and_then(|n| n.checked_sub(points))
        .and_then(|n| n.checked_sub(cross))
        .and_then(|n| n.checked_sub(pairs))
        .ok_or(Error::Allocation)
}

impl VolumeCic<'_> {
    /// Opt-in snapshot for the matched CIC Gaussian split. Always open
    /// all point pairs, independently of any configured tree approximation.
    /// Refinement applies to both gas integrals. The short budget includes
    /// the pair search and the work counts of both volume rules.
    /// The PM spectral force need not be a position derivative.
    pub fn treepm_reference(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        refinement: u32,
        max_evaluations: usize,
    ) -> Result<VolumeTreePm, Error> {
        self.validate(geometry, masses)?;
        positive(gravity, "TreePM gravity")?;
        let split = self
            .mesh
            .split
            .as_ref()
            .ok_or(Error::Invalid("expected a Gaussian long map"))?;
        let mut left = reserve(masses.len(), particles.len(), max_evaluations)?;
        let points = if particles.is_empty() {
            None
        } else {
            Some(tree::calculate(
                split,
                self.mesh.box_length,
                particles,
                gravity,
                Opening::new(0., Multipole::Quadrupole)?,
                None,
                None,
            )?)
        };
        let cross = self.short_cross(geometry, masses, particles, gravity, refinement, left)?;
        left = left
            .checked_sub(cross.evaluations)
            .ok_or(Error::Allocation)?;
        let gas = self.short_gas(geometry, masses, gravity, refinement, left)?;
        left = left.checked_sub(gas.evaluations).ok_or(Error::Allocation)?;

        let mut acceleration = self.forces(geometry, masses, particles, gravity)?;
        let mut pm = self.energy(geometry, masses, particles, gravity)?;
        // energy() has already removed the particle self potential. The
        // scalar PM diagonal is subtracted only in VolumeTreePm::energy.
        for (i, a) in acceleration.gas.iter_mut().enumerate() {
            pm.gas_potential[i] += gas.potential[i] + cross.gas_potential[i];
            for (k, v) in a.iter_mut().enumerate() {
                *v += gas.acceleration[i][k] + cross.acceleration.gas[i][k];
            }
        }
        let mut short_points = 0.;
        if let Some(tree) = points {
            short_points = tree.energy;
            for (i, a) in acceleration.particles.iter_mut().enumerate() {
                pm.particle_potential[i] += tree.potential[i] + cross.particle_potential[i];
                for (k, v) in a.iter_mut().enumerate() {
                    *v += tree.acceleration[i][k] + cross.acceleration.particles[i][k];
                }
            }
        }
        if !acceleration
            .gas
            .iter()
            .chain(&acceleration.particles)
            .flatten()
            .all(|v| v.is_finite())
            || !pm
                .gas_potential
                .iter()
                .chain(&pm.particle_potential)
                .all(|v| v.is_finite())
        {
            return Err(Error::Nonrepresentable("combined TreePM field"));
        }
        let out = VolumeTreePm {
            acceleration,
            gas_potential: pm.gas_potential,
            particle_potential: pm.particle_potential,
            deposited: pm.deposited,
            particle_diagonal: pm.particle_diagonal,
            short_gas: gas.energy,
            short_cross: cross.energy,
            short_points,
            evaluations: max_evaluations.checked_sub(left).ok_or(Error::Allocation)?,
        };
        if !out.energy().is_finite() {
            return Err(Error::Nonrepresentable("combined TreePM binding"));
        }
        Ok(out)
    }
}

#[test]
fn rejects_unrepresentable_pair_counts() {
    for (gas, points) in [(usize::MAX, 1), (1, usize::MAX), (1, usize::MAX / 32)] {
        assert_eq!(reserve(gas, points, usize::MAX), Err(Error::Allocation));
    }
}
