use crate::split::ShortRange;
use crate::{ComovingParticle, ComovingSystem, Error, FlatLambdaCdm, ParticleMesh, Vec3};
use crate::{finite_vector, positive, wrap};
use rayon::prelude::*;

/// Work at one synchronized coarse endpoint. Bin zero uses the coarse
/// interval, and every increment in bin number halves the interval.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BlockStepReport {
    pub particles_per_bin: Vec<usize>,
    pub pair_kicks_per_bin: Vec<u64>,
    pub finest_intervals: u32,
    pub mesh_evaluations: u8,
}

impl ComovingSystem {
    /// Advance the Gaussian-split gravity system with adaptive block steps.
    ///
    /// Use the synchronized starting acceleration to choose dyadic bins in
    /// ln(a). A pair follows the faster of its two particle clocks, with
    /// reciprocal kicks on both particles. The mesh force has one coarse
    /// kick at each endpoint. Bins can change at the next coarse endpoint.
    /// Any failed substep leaves the synchronized input state intact.
    pub fn block_step_to(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport, Error> {
        self.advance_block(scale_end, eta, maximum_bin, false)
    }

    /// Advance the same dyadic clock, summing same-position kick factors
    /// before evaluating the short-range force for each active bin.
    /// Pair counts describe the actual, combined force evaluations.
    pub fn block_step_fused_to(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
    ) -> Result<BlockStepReport, Error> {
        self.advance_block(scale_end, eta, maximum_bin, true)
    }

    fn advance_block(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
        fuse_kicks: bool,
    ) -> Result<BlockStepReport, Error> {
        positive(eta, "block timestep accuracy")?;
        if maximum_bin > 16 {
            return Err(Error::Invalid("block timestep depth above sixteen"));
        }
        let softening = self.mesh.comoving_softening().ok_or(Error::Invalid(
            "block timestep without Gaussian-split gravity",
        ))?;
        let start = self.scale_factor.ln();
        let end = positive(scale_end, "ending scale factor")?.ln();
        let width = positive(end - start, "advancing block timestep interval")?;
        let ceiling_hubble = self.background.hubble(scale_end)?;
        let log_limit_scale = ceiling_hubble.ln()
            + 0.5 * (std::f64::consts::LN_2 + eta.ln() + softening.ln() + 3.0 * start);
        let mut bins = vec![Vec::new(); usize::from(maximum_bin) + 1];
        let mut particle_bins = Vec::with_capacity(self.particles.len());
        for (index, &[x, y, z]) in self.force.iter().enumerate() {
            let norm = x.hypot(y).hypot(z);
            let mut bin = 0;
            if norm > 0.0 {
                positive(norm, "initial acceleration for block timestep")?;
                let limit = log_limit_scale - 0.5 * norm.ln();
                let mut log_interval = width.ln();
                while log_interval > limit {
                    if bin == maximum_bin {
                        return Err(Error::Invalid("block timestep requires a finer bin"));
                    }
                    bin += 1;
                    log_interval -= std::f64::consts::LN_2;
                }
            }
            particle_bins.push(bin);
            bins[usize::from(bin)].push(index);
        }
        let finest = particle_bins.iter().copied().max().unwrap_or(0);
        bins.truncate(usize::from(finest) + 1);
        let (first_kick, _, last_kick) = self.background.log_step_factors(start, end)?;
        let gravity = self.background.gravitational_constant();
        let mesh_evaluations = if self.block_mesh_force.is_some() {
            1
        } else {
            2
        };
        let uncached;
        let mesh_at_start = if let Some(force) = &self.block_mesh_force {
            force
        } else {
            uncached = self.mesh.mesh_forces(&self.particles, gravity)?;
            &uncached
        };
        let mut next = self.particles.clone();
        mesh_kick(&mut next, mesh_at_start, first_kick)?;
        let mut integrator = BlockIntegrator {
            background: self.background,
            mesh: &self.mesh,
            particles: &mut next,
            particle_bins: &particle_bins,
            bins: &bins,
            pair_kicks: vec![0; bins.len()],
            pending_kicks: vec![0.0; bins.len()],
            fuse_kicks,
        };
        integrator.advance(0, start, end)?;
        integrator.flush_kicks()?;
        let report = BlockStepReport {
            particles_per_bin: bins.iter().map(Vec::len).collect(),
            pair_kicks_per_bin: integrator.pair_kicks,
            finest_intervals: 1 << finest,
            mesh_evaluations,
        };
        let mesh_at_end = self.mesh.mesh_forces(&next, gravity)?;
        mesh_kick(&mut next, &mesh_at_end, last_kick)?;
        let force = self.mesh.complete_forces(&next, gravity, &mesh_at_end)?;
        self.scale_factor = scale_end;
        self.particles = next;
        self.force = force;
        self.block_mesh_force = Some(mesh_at_end);
        Ok(report)
    }
}

fn mesh_kick(particles: &mut [ComovingParticle], force: &[Vec3], factor: f64) -> Result<(), Error> {
    for (particle, acceleration) in particles.iter_mut().zip(force) {
        for (momentum, a) in particle.canonical_momentum.iter_mut().zip(acceleration) {
            *momentum += factor * a;
        }
        finite_vector(particle.canonical_momentum, "block mesh momentum")?;
    }
    Ok(())
}

struct BlockIntegrator<'a> {
    background: FlatLambdaCdm,
    mesh: &'a ParticleMesh,
    particles: &'a mut [ComovingParticle],
    particle_bins: &'a [u8],
    bins: &'a [Vec<usize>],
    pair_kicks: Vec<u64>,
    pending_kicks: Vec<f64>,
    fuse_kicks: bool,
}

impl BlockIntegrator<'_> {
    fn advance(&mut self, bin: usize, start: f64, end: f64) -> Result<(), Error> {
        let (first, drift, last) = self.background.log_step_factors(start, end)?;
        self.schedule_kick(bin, first)?;
        if bin + 1 == self.bins.len() {
            self.flush_kicks()?;
            let length = self.mesh.box_length();
            let move_particle = |p: &mut ComovingParticle| -> Result<(), Error> {
                let position =
                    std::array::from_fn(|i| p.position[i] + drift * p.canonical_momentum[i]);
                p.position =
                    finite_vector(position, "block drift position")?.map(|x| wrap(x, length));
                Ok(())
            };
            if mhd_parallel::team_size() > 1 {
                self.particles.par_iter_mut().try_for_each(move_particle)?;
            } else {
                self.particles.iter_mut().try_for_each(move_particle)?;
            }
        } else {
            let midpoint = (start + end) / 2.0;
            self.advance(bin + 1, start, midpoint)?;
            self.advance(bin + 1, midpoint, end)?;
        }
        self.schedule_kick(bin, last)
    }

    fn schedule_kick(&mut self, bin: usize, factor: f64) -> Result<(), Error> {
        if self.bins[bin].is_empty() {
            return Ok(());
        }
        if self.fuse_kicks {
            self.pending_kicks[bin] =
                positive(self.pending_kicks[bin] + factor, "grouped kick integral")?;
            return Ok(());
        }
        let short = self
            .mesh
            .short_range(self.particles)?
            .ok_or(Error::Invalid(
                "block timestep without Gaussian-split gravity",
            ))?;
        self.kick_pairs(&short, bin, factor)
    }

    fn flush_kicks(&mut self) -> Result<(), Error> {
        if !self.fuse_kicks {
            return Ok(());
        }
        // All queued kicks use the same positions. Momentum updates can
        // be combined within each bin and share one spatial index until
        // the next drift. Apply bins in a fixed order.
        let short = self
            .mesh
            .short_range(self.particles)?
            .ok_or(Error::Invalid(
                "block timestep without Gaussian-split gravity",
            ))?;
        for bin in 0..self.bins.len() {
            let factor = std::mem::take(&mut self.pending_kicks[bin]);
            if factor > 0.0 {
                self.kick_pairs(&short, bin, factor)?;
            }
        }
        Ok(())
    }

    fn kick_pairs(&mut self, short: &ShortRange<'_>, bin: usize, factor: f64) -> Result<(), Error> {
        let active = &self.bins[bin];
        let scaled_gravity = self.background.gravitational_constant() * factor;
        let mut count = 0_u64;
        // Compute disjoint owner lists in parallel and apply impulses in
        // owner order. Limit temporary storage to a batch of owners.
        for batch in active.chunks(128) {
            let impulses = mhd_parallel::map(batch.len(), |i| {
                let owner = batch[i];
                let mut pairs = Vec::new();
                short.for_each_within(
                    owner,
                    |other| {
                        let other_bin = usize::from(self.particle_bins[other]);
                        other_bin < bin || (other_bin == bin && owner < other)
                    },
                    |other, displacement, radial| {
                        pairs.push((other, displacement.map(|x| x * (scaled_gravity * radial))));
                    },
                );
                pairs
            });
            for (&owner, pairs) in batch.iter().zip(impulses) {
                count = count
                    .checked_add(pairs.len() as u64)
                    .ok_or(Error::Nonrepresentable("block pair count"))?;
                for (other, impulse) in pairs {
                    let owner_mass = self.particles[owner].mass;
                    let other_mass = self.particles[other].mass;
                    for (axis, value) in impulse.into_iter().enumerate() {
                        self.particles[owner].canonical_momentum[axis] += other_mass * value;
                        self.particles[other].canonical_momentum[axis] -= owner_mass * value;
                    }
                }
            }
        }
        self.pair_kicks[bin] = self.pair_kicks[bin]
            .checked_add(count)
            .ok_or(Error::Nonrepresentable("block pair count"))?;
        Ok(())
    }
}
