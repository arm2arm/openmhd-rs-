mod component;
pub use component::{ShortAdvance, ShortClock, ShortLevel};
mod crossing;
pub use crossing::CrossingReport;
mod trace;
pub use trace::BlockStepSample;

use crate::split::ShortRange;
use crate::{
    ComovingParticle, ComovingSystem, Error, FlatLambdaCdm, ParticleId, ParticleMesh, Vec3,
};
use crate::{finite_vector, positive, wrap};
use rayon::prelude::*;
use std::sync::Arc;

/// Work at one synchronized coarse endpoint. Bin zero uses the coarse
/// interval, and every increment in bin number halves the interval.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BlockStepReport {
    pub particles_per_bin: Vec<usize>,
    /// Scheduled pair kicks, counting each half kick in a fused impulse.
    pub pair_kicks_per_bin: Vec<u64>,
    pub finest_intervals: u32,
    pub mesh_evaluations: u8,
}

// A force at a synchronized boundary depends only on positions and fixed
// masses. Keep the two terms separate: subtracting the PM field from a
// rounded total would change the kick. Never reuse a partial bin as a total.
pub(super) struct Endpoint {
    history: Option<crossing::History>,
    long: Vec<Vec3>,
    tree: Option<Arc<TreeImpulse>>,
}

struct TreeImpulse {
    acceleration: Vec<Vec3>,
    covered_pairs: u64,
    exact_pairs: u64,
    accepted_groups: u64,
}

impl TreeImpulse {
    fn ensure<'a>(
        slot: &'a mut Option<Arc<Self>>,
        mesh: &ParticleMesh,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<&'a Self, Error> {
        match slot {
            Some(force) => Ok(force),
            None => Ok(slot.insert(Self::evaluate(mesh, particles, gravity)?)),
        }
    }

    fn evaluate(
        mesh: &ParticleMesh,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<Arc<Self>, Error> {
        let field = mesh.tree_short(particles, gravity)?;
        Ok(Arc::new(Self {
            acceleration: field.acceleration,
            covered_pairs: field.covered_pairs,
            exact_pairs: field.exact_pairs,
            accepted_groups: field.accepted_groups,
        }))
    }
}

impl Endpoint {
    pub(super) fn initial(
        mesh: &ParticleMesh,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Result<(Vec<Vec3>, Option<Self>), Error> {
        if mesh.opening.is_none() {
            return Ok((mesh.forces(particles, gravity)?, None));
        }
        let long = mesh.mesh_forces(particles, gravity)?;
        let tree = TreeImpulse::evaluate(mesh, particles, gravity)?;
        let force = ParticleMesh::combine_tree(&tree.acceleration, &long)?;
        Ok((
            force,
            Some(Self {
                long,
                tree: Some(tree),
                history: None,
            }),
        ))
    }
}

/// Dyadic bin in ln(a) from the synchronized starting acceleration.
pub(crate) struct BinRule {
    log_width: f64,
    log_limit_scale: f64,
    maximum: u8,
}

impl BinRule {
    pub(crate) fn new(
        background: FlatLambdaCdm,
        scale_start: f64,
        scale_end: f64,
        eta: f64,
        softening: f64,
        maximum: u8,
    ) -> Result<Self, Error> {
        positive(eta, "block timestep accuracy")?;
        if maximum > 16 {
            return Err(Error::Invalid("block timestep depth above sixteen"));
        }
        let start = scale_start.ln();
        let end = positive(scale_end, "ending scale factor")?.ln();
        let width = positive(end - start, "advancing block timestep interval")?;
        let ceiling_hubble = background.hubble(scale_end)?;
        Ok(Self {
            log_width: width.ln(),
            log_limit_scale: ceiling_hubble.ln()
                + 0.5 * (std::f64::consts::LN_2 + eta.ln() + softening.ln() + 3.0 * start),
            maximum,
        })
    }

    pub(crate) fn bin(&self, [x, y, z]: Vec3) -> Result<u8, Error> {
        let norm = x.hypot(y).hypot(z);
        let mut bin = 0;
        if norm > 0.0 {
            positive(norm, "initial acceleration for block timestep")?;
            let limit = self.log_limit_scale - 0.5 * norm.ln();
            let mut log_interval = self.log_width;
            while log_interval > limit {
                if bin == self.maximum {
                    return Err(Error::Invalid("block timestep requires a finer bin"));
                }
                bin += 1;
                log_interval -= std::f64::consts::LN_2;
            }
        }
        Ok(bin)
    }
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
        self.block_step_to_traced(scale_end, eta, maximum_bin, &[])
            .map(|(report, _)| report)
    }

    /// As [`Self::block_step_to`], also return samples in increasing ID order.
    /// Unknown or duplicate IDs fail before advancing. An empty selection
    /// disables tracing. No sample or new state is published on a failed step.
    pub fn block_step_to_traced(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
        ids: &[ParticleId],
    ) -> Result<(BlockStepReport, Vec<BlockStepSample>), Error> {
        self.block_with_clock(scale_end, eta, maximum_bin, ids, None)
    }

    /// Experimental direct or reciprocal TreePM Gaussian-split clock. As [`Self::block_step_to_traced`],
    /// but hold a slowing pair's previously fastest bin for one PM interval
    /// if its distance crossed the softening radius in either direction.
    /// Only consecutive calls with equal ln(a) widths, eta and maximum bin
    /// share opening history. Restarting from particles starts a fresh history.
    pub fn block_step_to_crossing(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
        ids: &[ParticleId],
    ) -> Result<(BlockStepReport, Vec<BlockStepSample>, CrossingReport), Error> {
        let mut crossing = CrossingReport::default();
        let (work, samples) =
            self.block_with_clock(scale_end, eta, maximum_bin, ids, Some(&mut crossing))?;
        Ok((work, samples, crossing))
    }

    fn block_with_clock(
        &mut self,
        scale_end: f64,
        eta: f64,
        maximum_bin: u8,
        ids: &[ParticleId],
        mut crossing: Option<&mut CrossingReport>,
    ) -> Result<(BlockStepReport, Vec<BlockStepSample>), Error> {
        let selected = trace::select(&self.particles, ids)?;
        positive(eta, "block timestep accuracy")?;
        if maximum_bin > 16 {
            return Err(Error::Invalid("block timestep depth above sixteen"));
        }
        let softening = self.mesh.comoving_softening().ok_or(Error::Invalid(
            "block timestep without Gaussian-split gravity",
        ))?;
        let rule = BinRule::new(
            self.background,
            self.scale_factor,
            scale_end,
            eta,
            softening,
            maximum_bin,
        )?;
        let (start, end) = (self.scale_factor.ln(), scale_end.ln());
        let mut bins = vec![Vec::new(); usize::from(maximum_bin) + 1];
        let mut particle_bins = Vec::with_capacity(self.particles.len());
        for &force in &self.force {
            particle_bins.push(rule.bin(force)?);
        }
        let history = crossing
            .as_deref_mut()
            .map(|report| {
                crossing::History::prepare(
                    self,
                    &mut particle_bins,
                    eta,
                    maximum_bin,
                    end - start,
                    report,
                )
            })
            .transpose()?;
        for (index, &bin) in particle_bins.iter().enumerate() {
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
        let mesh_at_start = if let Some(endpoint) = &self.block_mesh_force {
            &endpoint.long
        } else {
            uncached = self.mesh.mesh_forces(&self.particles, gravity)?;
            &uncached
        };
        let mut next = self.particles.clone();
        mesh_kick(&mut next, mesh_at_start, first_kick)?;
        let traces = selected
            .into_iter()
            .map(|i| trace::ShortTrace::new(i, next[i].canonical_momentum, bins.len()))
            .collect();
        let mut integrator = BlockIntegrator {
            traces,
            background: self.background,
            mesh: &self.mesh,
            particles: &mut next,
            particle_bins: &particle_bins,
            bins: &bins,
            pair_kicks: vec![0; bins.len()],
            short_range: if self.mesh.opening.is_some() {
                None
            } else {
                history
                    .as_ref()
                    .map(|h| Arc::clone(&h.index))
                    .or_else(|| self.block_short_range.clone())
            },
            tree_work: crossing,
            component_work: None,
            tree: self.block_mesh_force.as_ref().and_then(|e| e.tree.clone()),
            pending_kicks: vec![(0.0, 0); bins.len()],
        };
        integrator.advance(0, start, end)?;
        integrator.flush_kicks()?;
        let traces = integrator.traces;
        let short_range = integrator.short_range;
        let mut tree = integrator.tree;
        let report = BlockStepReport {
            particles_per_bin: bins.iter().map(Vec::len).collect(),
            pair_kicks_per_bin: integrator.pair_kicks,
            finest_intervals: 1 << finest,
            mesh_evaluations,
        };
        let mesh_at_end = self.mesh.mesh_forces(&next, gravity)?;
        mesh_kick(&mut next, &mesh_at_end, last_kick)?;
        let force = if self.mesh.opening.is_some() {
            let impulse = TreeImpulse::ensure(&mut tree, &self.mesh, &next, gravity)?;
            ParticleMesh::combine_tree(&impulse.acceleration, &mesh_at_end)?
        } else {
            ParticleMesh::complete_forces_with_index(
                &next,
                gravity,
                &mesh_at_end,
                short_range.as_deref(),
            )?
        };
        let samples = traces
            .into_iter()
            .map(|t| {
                let i = t.index;
                BlockStepSample {
                    bin: particle_bins[i],
                    start: self.particles[i],
                    end: next[i],
                    start_force: self.force[i],
                    end_force: force[i],
                    start_mesh_force: mesh_at_start[i],
                    end_mesh_force: mesh_at_end[i],
                    after_opening: t.opening,
                    before_closing: t.previous,
                    short_impulses: t.impulses,
                }
            })
            .collect();
        self.scale_factor = scale_end;
        self.particles = next;
        self.force = force;
        self.block_mesh_force = Some(Endpoint {
            long: mesh_at_end,
            history,
            tree,
        });
        self.block_short_range = short_range;
        Ok((report, samples))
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
    short_range: Option<Arc<ShortRange>>,
    tree: Option<Arc<TreeImpulse>>,
    tree_work: Option<&'a mut CrossingReport>,
    component_work: Option<&'a mut [ShortLevel]>,
    pending_kicks: Vec<(f64, u64)>,
    traces: Vec<trace::ShortTrace>,
}

impl BlockIntegrator<'_> {
    fn advance(&mut self, bin: usize, start: f64, end: f64) -> Result<(), Error> {
        let (first, drift, last) = self.background.log_step_factors(start, end)?;
        self.queue_kick(bin, first);
        if bin + 1 == self.bins.len() {
            self.flush_kicks()?;
            let length = self.mesh.box_length();
            let move_particle = |p: &mut ComovingParticle| -> Result<bool, Error> {
                let position =
                    std::array::from_fn(|i| p.position[i] + drift * p.canonical_momentum[i]);
                let position =
                    finite_vector(position, "block drift position")?.map(|x| wrap(x, length));
                let changed = position.map(f64::to_bits) != p.position.map(f64::to_bits);
                p.position = position;
                Ok(changed)
            };
            let changed = if mhd_parallel::team_size() > 1 {
                self.particles
                    .par_iter_mut()
                    .map(move_particle)
                    .try_reduce(|| false, |left, right| Ok(left || right))?
            } else {
                self.particles.iter_mut().try_fold(false, |changed, p| {
                    move_particle(p).map(|moved| changed || moved)
                })?
            };
            if changed {
                self.short_range = None;
                self.tree = None;
            }
        } else {
            let midpoint = (start + end) / 2.0;
            self.advance(bin + 1, start, midpoint)?;
            self.advance(bin + 1, midpoint, end)?;
        }
        self.queue_kick(bin, last);
        Ok(())
    }

    fn queue_kick(&mut self, bin: usize, factor: f64) {
        let (sum, count) = &mut self.pending_kicks[bin];
        *sum += factor;
        *count += 1;
    }

    fn flush_kicks(&mut self) -> Result<(), Error> {
        // Between drifts, each pair sees one geometry and belongs to one
        // bin. Combine that bin's closing and opening factors before computing
        // reciprocal impulses. Flush before a drift uses the new momentum or
        // the PM endpoint changes the bin assignments.
        for bin in 0..self.bins.len() {
            let (factor, count) = std::mem::take(&mut self.pending_kicks[bin]);
            if count > 0 {
                self.kick_pairs(bin, factor, count)?;
                for t in &mut self.traces {
                    t.observe(bin, self.particles[t.index].canonical_momentum)?;
                }
            }
        }
        Ok(())
    }

    fn kick_pairs(&mut self, bin: usize, factor: f64, multiplicity: u64) -> Result<(), Error> {
        let active = &self.bins[bin];
        if active.is_empty() {
            return Ok(());
        }
        if self.mesh.opening.is_some() {
            if active.len() == self.particles.len() {
                // All pairs belong to this clock, including when the only
                // occupied bin is finer than the PM bin.
                let tree = TreeImpulse::ensure(
                    &mut self.tree,
                    self.mesh,
                    self.particles,
                    self.background.gravitational_constant(),
                )?;
                component::kick(
                    self.particles,
                    &tree.acceleration,
                    factor,
                    self.component_work
                        .as_deref_mut()
                        .map(|rows| &mut rows[bin]),
                )?;
                let (covered, exact, groups) =
                    (tree.covered_pairs, tree.exact_pairs, tree.accepted_groups);
                return self.record_tree(bin, covered, exact, groups, multiplicity);
            }
            // The faster member owns the pair clock. Nodes containing
            // different pair clocks must open before applying this kick.
            let field = self.mesh.tree_bin(
                self.particles,
                self.background.gravitational_constant(),
                Some((self.particle_bins, bin as u8)),
            )?;
            component::kick(
                self.particles,
                &field.acceleration,
                factor,
                self.component_work
                    .as_deref_mut()
                    .map(|rows| &mut rows[bin]),
            )?;
            return self.record_tree(
                bin,
                field.covered_pairs,
                field.exact_pairs,
                field.accepted_groups,
                multiplicity,
            );
        }
        if self.short_range.is_none() {
            self.short_range = self.mesh.short_range(self.particles)?.map(Arc::new);
        }
        let short = self.short_range.as_deref().ok_or(Error::Invalid(
            "block timestep without Gaussian-split gravity",
        ))?;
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
        self.record_pairs(bin, count, multiplicity)
    }

    fn record_tree(
        &mut self,
        bin: usize,
        covered: u64,
        exact: u64,
        groups: u64,
        multiplicity: u64,
    ) -> Result<(), Error> {
        if let Some(work) = &mut self.tree_work {
            for (counter, count) in [
                (&mut work.tree_exact_kicks, exact),
                (&mut work.tree_group_kicks, groups),
            ] {
                *counter = count
                    .checked_mul(multiplicity)
                    .and_then(|n| counter.checked_add(n))
                    .ok_or(Error::Nonrepresentable("tree clock work"))?;
            }
        }
        self.record_pairs(bin, covered, multiplicity)
    }

    fn record_pairs(&mut self, bin: usize, count: u64, multiplicity: u64) -> Result<(), Error> {
        let scheduled = count
            .checked_mul(multiplicity)
            .ok_or(Error::Nonrepresentable("block pair count"))?;
        self.pair_kicks[bin] = self.pair_kicks[bin]
            .checked_add(scheduled)
            .ok_or(Error::Nonrepresentable("block pair count"))?;
        Ok(())
    }
}

#[cfg(test)]
mod endpoint_tests;

#[cfg(test)]
mod tree_crossings;
