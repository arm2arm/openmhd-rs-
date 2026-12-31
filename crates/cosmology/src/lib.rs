//! Collisionless periodic reference in comoving length and scale factor.
//! The momentum per unit mass is q = a² dx/dt = a v_pec.

mod background;
mod block;
mod distributed;
mod domain;
mod mesh;
mod periodic_reference;
mod plane_gravity;
mod split;

pub use background::FlatLambdaCdm;
pub use block::{
    BlockStepReport, BlockStepSample, CrossingReport, ShortAdvance, ShortClock, ShortLevel,
};
pub use distributed::DistributedPm;
pub use domain::{DistributedTreePm, TreePmBalance, TreePmLoad, TreePmSeconds};
pub use galaxy_types::{EntityId, ParticleId};
pub use mesh::{
    BetweenVolumes, CicAnchor, CicBalance, CicOrigin, CicWindow, FaceMomentum, HeldVolumeKicks,
    MeshEnergy, ParticleMesh, RemapReport, ShortCross, ShortGas, SlabBinding, SlabKicks, SlabWork,
    TreePmKick, TreePmKicks, VolumeCic, VolumeEnergy, VolumeForces, VolumeInteractions, VolumeKick,
    VolumeKickBins, VolumeShort, VolumeSnapshot, VolumeStreamWork, VolumeTreePm, slab_range,
};
pub use mhd_core::Vec3;
pub use periodic_reference::periodic_point_pair;
pub use plane_gravity::{PlaneField, PlaneGravity, periodic_plane_gravity};
pub use split::tree::{
    Matter, Multipole, OwnPull, Pull, ShortForces, isolated_own_pull, isolated_pull,
    isolated_share, isolated_share_with_lanes,
};

use std::fmt;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    Invalid(&'static str),
    Nonrepresentable(&'static str),
    DuplicateParticle(ParticleId),
    Allocation,
}

impl fmt::Display for Error {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Invalid(what) => write!(out, "invalid {what}"),
            Self::Nonrepresentable(what) => write!(out, "nonrepresentable {what}"),
            Self::DuplicateParticle(id) => write!(out, "duplicate particle {}", id.entity()),
            Self::Allocation => write!(out, "particle-mesh allocation failed"),
        }
    }
}

impl std::error::Error for Error {}

fn positive(value: f64, name: &'static str) -> Result<f64, Error> {
    if value.is_finite() && value > 0.0 {
        Ok(value)
    } else {
        Err(Error::Invalid(name))
    }
}

fn finite_vector(vector: Vec3, name: &'static str) -> Result<Vec3, Error> {
    if vector.into_iter().all(f64::is_finite) {
        Ok(vector)
    } else {
        Err(Error::Nonrepresentable(name))
    }
}

fn wrap(position: f64, length: f64) -> f64 {
    let wrapped = position.rem_euclid(length);
    // Floating-point rem_euclid can round a tiny negative displacement to L.
    if wrapped == length { 0.0 } else { wrapped }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ComovingParticle {
    id: ParticleId,
    mass: f64,
    position: Vec3,
    canonical_momentum: Vec3,
}

impl ComovingParticle {
    pub fn from_peculiar_velocity(
        id: ParticleId,
        mass: f64,
        position: Vec3,
        velocity: Vec3,
        scale_factor: f64,
    ) -> Result<Self, Error> {
        positive(scale_factor, "initial scale factor")?;
        Self::from_canonical_momentum(id, mass, position, velocity.map(|v| scale_factor * v))
    }

    /// Restore a synchronized comoving state from its stored specific momentum.
    pub fn from_canonical_momentum(
        id: ParticleId,
        mass: f64,
        position: Vec3,
        canonical_momentum: Vec3,
    ) -> Result<Self, Error> {
        Ok(Self {
            id,
            mass: positive(mass, "particle mass")?,
            position: finite_vector(position, "particle position")?,
            canonical_momentum: finite_vector(
                canonical_momentum,
                "initial canonical momentum per mass",
            )?,
        })
    }

    pub fn id(&self) -> ParticleId {
        self.id
    }

    pub fn mass(&self) -> f64 {
        self.mass
    }

    pub fn position(&self) -> Vec3 {
        self.position
    }

    /// Specific canonical momentum q = a v_pec.
    pub fn canonical_momentum(&self) -> Vec3 {
        self.canonical_momentum
    }
}

/// A synchronized kick–drift–kick state with a cached force at its endpoint.
pub struct ComovingSystem {
    background: FlatLambdaCdm,
    mesh: ParticleMesh,
    scale_factor: f64,
    particles: Vec<ComovingParticle>,
    force: Vec<Vec3>,
    block_mesh_force: Option<block::Endpoint>,
    block_short_range: Option<std::sync::Arc<split::ShortRange>>,
}

impl ComovingSystem {
    pub fn new(
        background: FlatLambdaCdm,
        mesh: ParticleMesh,
        scale_factor: f64,
        mut particles: Vec<ComovingParticle>,
    ) -> Result<Self, Error> {
        background.hubble(scale_factor)?;
        particles.sort_unstable_by_key(ComovingParticle::id);
        for pair in particles.windows(2) {
            if pair[0].id == pair[1].id {
                return Err(Error::DuplicateParticle(pair[0].id));
            }
        }
        let expected_mass = positive(
            background.mean_density_today() * mesh.box_length().powi(3),
            "comoving box mass",
        )?;
        let actual_mass = particles.iter().map(ComovingParticle::mass).sum::<f64>();
        // Permit interchange rounding while checking the declared background.
        if !actual_mass.is_finite() || (actual_mass / expected_mass - 1.0).abs() > 1e-6 {
            return Err(Error::Invalid(
                "particle mass sum for the declared cosmology",
            ));
        }
        for particle in &mut particles {
            particle.position = particle.position.map(|x| wrap(x, mesh.box_length()));
        }
        let (force, block_mesh_force) =
            block::Endpoint::initial(&mesh, &particles, background.gravitational_constant())?;
        Ok(Self {
            background,
            mesh,
            scale_factor,
            particles,
            force,
            block_mesh_force,
            block_short_range: None,
        })
    }

    pub fn particles(&self) -> &[ComovingParticle] {
        &self.particles
    }

    /// Scale-independent g = -grad_x(a Φ), used in the kick integral.
    pub fn forces(&self) -> &[Vec3] {
        &self.force
    }

    pub fn scale_factor(&self) -> f64 {
        self.scale_factor
    }

    /// Limit a synchronized step using the common softening and the largest
    /// cached force norm. Return the selected epoch and the norm of g used.
    pub fn acceleration_limited_epoch(&self, ceiling: f64, eta: f64) -> Result<(f64, f64), Error> {
        positive(eta, "acceleration timestep accuracy")?;
        let softening = self.mesh.comoving_softening().ok_or(Error::Invalid(
            "acceleration timestep without comoving softening",
        ))?;
        let log_start = self.scale_factor.ln();
        let log_ceiling = positive(ceiling, "acceleration timestep ceiling")?.ln();
        let log_interval = positive(
            log_ceiling - log_start,
            "advancing acceleration timestep ceiling",
        )?;
        let h = self.background.hubble(ceiling)?;
        let g_max = self
            .force
            .iter()
            .map(|&[x, y, z]| x.hypot(y).hypot(z))
            .fold(0.0, f64::max);
        if g_max == 0.0 {
            return Ok((ceiling, g_max));
        }
        positive(g_max, "maximum cached force norm")?;
        // The physical acceleration is |g| / a² and the physical softening
        // is a ε. H decreases toward the ceiling, so use H(ceiling) to
        // convert the nominal time limit to a conservative log-scale limit.
        let log_limit = h.ln()
            + 0.5
                * (std::f64::consts::LN_2 + eta.ln() + softening.ln() + 3.0 * log_start
                    - g_max.ln());
        if log_limit >= log_interval.ln() {
            return Ok((ceiling, g_max));
        }
        let epoch = (log_start + log_limit.exp()).exp().min(ceiling);
        if epoch <= self.scale_factor {
            return Err(Error::Nonrepresentable(
                "advancing acceleration-limited step",
            ));
        }
        Ok((epoch, g_max))
    }

    /// Advance with symmetric kicks about the midpoint in ln(a).
    pub fn step_to(&mut self, scale_end: f64) -> Result<(), Error> {
        let (first_kick, drift, last_kick) =
            self.background.step_factors(self.scale_factor, scale_end)?;
        let mut next = self.kick_drift(first_kick, drift)?;
        let force = self
            .mesh
            .forces(&next, self.background.gravitational_constant())?;
        Self::finish_kick(&mut next, &force, last_kick)?;
        self.commit_step(scale_end, next, force);
        Ok(())
    }

    fn kick_drift(&self, first_kick: f64, drift: f64) -> Result<Vec<ComovingParticle>, Error> {
        let box_length = self.mesh.box_length();
        mhd_parallel::map(self.particles.len(), |i| {
            let mut particle = self.particles[i];
            for axis in 0..3 {
                particle.canonical_momentum[axis] += first_kick * self.force[i][axis];
                particle.position[axis] = wrap(
                    particle.position[axis] + drift * particle.canonical_momentum[axis],
                    box_length,
                );
            }
            finite_vector(particle.canonical_momentum, "half-kicked momentum per mass")?;
            finite_vector(particle.position, "drifted position")?;
            Ok(particle)
        })
        .into_iter()
        .collect()
    }

    fn finish_kick(
        next: &mut [ComovingParticle],
        force: &[Vec3],
        last_kick: f64,
    ) -> Result<(), Error> {
        if next.len() != force.len() {
            return Err(Error::Invalid("endpoint acceleration count"));
        }
        for (particle, acceleration) in next.iter_mut().zip(force) {
            for (momentum, g) in particle.canonical_momentum.iter_mut().zip(acceleration) {
                *momentum += last_kick * g;
            }
            finite_vector(
                particle.canonical_momentum,
                "endpoint canonical momentum per mass",
            )?;
        }
        Ok(())
    }

    fn commit_step(&mut self, scale_end: f64, next: Vec<ComovingParticle>, force: Vec<Vec3>) {
        self.scale_factor = scale_end;
        self.particles = next;
        self.force = force;
        self.block_mesh_force = None;
        self.block_short_range = None;
    }
}
