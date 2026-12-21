//! Reciprocal PM impulses on dyadic gravity clocks at fixed scale factor.
//! Bin zero has one step per block. A pair uses the shorter of the two
//! intervals, even when only one member is in the fast bin.
mod distributed;
use super::{ComovingParticle, Error, ValidatedGeometry3, VolumeCic, VolumeForces};
use crate::ParticleId;
use crate::Vec3;
pub use distributed::SlabKicks;
use moving_mesh::three_d::operator_mesh::CellId;
use std::collections::{BTreeMap, BTreeSet};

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
/// The weights depend on the clock integrator. These rows need not
/// be the instantaneous physical field.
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

    pub(super) fn check(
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
        if bins.uniform() {
            return Ok(VolumeKick {
                weighted: self.forces(geometry, masses, particles, gravity)?,
                solves: 1,
            });
        }
        let mut rows = vec![[0.; 3]; bins.levels.len()];
        let solves = self.visit_pairs(masses, particles, gravity, bins, tick, |i, level, a| {
            let stride = f64::from(1u32 << (bins.depth - level));
            for (value, g) in rows[i].iter_mut().zip(a) {
                *value += stride * g;
            }
        })?;
        finish(rows, masses.len(), solves)
    }

    // One callback per contributing source group and target, tagged with
    // the clock of the interaction. Never materialize the matrix of pairs.
    fn visit_pairs(
        &self,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        bins: &VolumeKickBins,
        tick: u32,
        add: impl FnMut(usize, u8, Vec3),
    ) -> Result<usize, Error> {
        let mut mask = vec![0.; masses.len()];
        bins.visit(
            tick,
            0..masses.len(),
            0..particles.len(),
            |group| {
                group.fill(&mut mask, masses);
                let point_masses = particles
                    .iter()
                    .enumerate()
                    .map(|(i, p)| group.mass(masses.len() + i, p.mass()));
                self.gather(&mask, particles, point_masses, gravity)
            },
            add,
        )
    }
}

struct Group<'a> {
    bins: &'a VolumeKickBins,
    active: u8,
    source: u8,
}

impl Group<'_> {
    fn mass(&self, index: usize, value: f64) -> f64 {
        if self.bins.group(index, self.active) == self.source {
            value
        } else {
            0.
        }
    }

    fn fill(&self, mask: &mut [f64], masses: &[f64]) {
        for (i, v) in mask.iter_mut().enumerate() {
            *v = self.mass(i, masses[i]);
        }
    }
}

impl VolumeKickBins {
    fn group(&self, i: usize, active: u8) -> u8 {
        if self.levels[i] < active {
            0
        } else {
            self.levels[i]
        }
    }

    // Every rank visits the same sources in the same order. Only targets
    // in the two supplied catalogue ranges accumulate the field.
    fn visit<E>(
        &self,
        tick: u32,
        gas: std::ops::Range<usize>,
        dark: std::ops::Range<usize>,
        mut solve: impl FnMut(&Group<'_>) -> Result<VolumeForces, E>,
        mut add: impl FnMut(usize, u8, Vec3),
    ) -> Result<usize, E> {
        let active = self.depth.saturating_sub(tick.trailing_zeros() as u8);
        let sources: BTreeSet<_> = (0..self.levels.len())
            .map(|i| self.group(i, active))
            .collect();
        for &source in &sources {
            let field = solve(&Group {
                bins: self,
                active,
                source,
            })?;
            debug_assert_eq!(field.gas.len(), gas.len());
            debug_assert_eq!(field.particles.len(), dark.len());
            let indices = gas.clone().chain(dark.clone().map(|j| self.gas.len() + j));
            for (i, (global, a)) in indices
                .zip(field.gas.into_iter().chain(field.particles))
                .enumerate()
            {
                let pair = self.levels[global].max(source);
                if pair >= active {
                    add(i, pair, a);
                }
            }
        }
        Ok(sources.len())
    }
}

fn finish(mut gas: Vec<Vec3>, count: usize, solves: usize) -> Result<VolumeKick, Error> {
    if gas.iter().flatten().any(|a| !a.is_finite()) {
        return Err(Error::Nonrepresentable("weighted volume gravity kick"));
    }
    let particles = gas.split_off(count);
    Ok(VolumeKick {
        weighted: VolumeForces { gas, particles },
        solves,
    })
}

impl VolumeKickBins {
    fn uniform(&self) -> bool {
        self.levels.iter().all(|&x| x == self.depth)
    }

    /// Start a block of held pair forces. Keep the history private to
    /// the trial and discard it if the gas or a particle update fails.
    pub fn held_kicks(&self) -> HeldVolumeKicks<'_> {
        HeldVolumeKicks {
            bins: self,
            next: 0,
            law: None,
            held: BTreeMap::new(),
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
struct ForceLaw {
    side: usize,
    length: f64,
    offset: Vec3,
    gravity: f64,
    split_softening: Option<f64>,
    band: Option<(usize, super::CicWindow)>,
    interlaced: bool,
}

/// Opt-in slow-force sampling for one block, in fixed physical units.
/// Between two samples of a slow interaction use its opening force at
/// every fine step, then correct its accumulated impulse at the close.
/// Always store force, since the receiving gas mass can change.
/// History costs one vector per target per populated slow level.
pub struct HeldVolumeKicks<'a> {
    bins: &'a VolumeKickBins,
    next: u32,
    law: Option<ForceLaw>,
    held: BTreeMap<u8, Vec<Vec3>>,
}

impl HeldVolumeKicks<'_> {
    /// Call in order from zero through `bins.intervals()`, once per
    /// distinct boundary. Use the same result for both half kicks at an
    /// interior boundary. A failed evaluation leaves this history intact.
    pub fn evaluate(
        &mut self,
        weights: &VolumeCic<'_>,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        tick: u32,
    ) -> Result<VolumeKick, Error> {
        let bins = self.bins;
        let law = self.boundary(weights, gravity, tick)?;
        let kick = if bins.uniform() {
            weights.block_kick(geometry, masses, particles, gravity, bins, tick)?
        } else {
            weights.validate(geometry, masses)?;
            bins.check(geometry, particles, tick)?;
            let mut terms = Terms::new(bins.levels.len());
            let solves =
                weights.visit_pairs(masses, particles, gravity, bins, tick, |i, level, a| {
                    terms.add(bins.depth, i, level, a)
                })?;
            let kick = self.close(&mut terms, masses, particles, tick, solves)?;
            self.held.append(&mut terms.fresh);
            kick
        };
        self.law = Some(law);
        self.next += 1;
        Ok(kick)
    }

    fn boundary(
        &self,
        weights: &VolumeCic<'_>,
        gravity: f64,
        tick: u32,
    ) -> Result<ForceLaw, Error> {
        let law = ForceLaw {
            side: weights.mesh.side,
            length: weights.mesh.box_length,
            offset: weights.offset,
            gravity,
            split_softening: weights.mesh.comoving_softening(),
            band: weights.band(),
            interlaced: weights.interlaces_particles(),
        };
        if tick != self.next || self.law.is_some_and(|old| old != law) {
            return Err(Error::Invalid("held gravity clock or force law"));
        }
        Ok(law)
    }

    fn close(
        &self,
        terms: &mut Terms,
        masses: &[f64],
        particles: &[ComovingParticle],
        tick: u32,
        solves: usize,
    ) -> Result<VolumeKick, Error> {
        let bins = self.bins;
        let mut rows = std::mem::take(&mut terms.rows);
        let fresh = &mut terms.fresh;
        let mass = |i: usize| {
            if i < masses.len() {
                masses[i]
            } else {
                particles[i - masses.len()].mass()
            }
        };
        for (level, forces) in &self.held {
            if !fresh.contains_key(level) {
                for (i, force) in forces.iter().enumerate() {
                    for (a, f) in rows[i].iter_mut().zip(force) {
                        *a += f / mass(i);
                    }
                }
            }
        }
        for (&level, field) in fresh {
            let stride = 1u32 << (bins.depth - level);
            // Across s intervals of width h, replace s*h*F0 with
            // s*h*(F0+F1)/2. At the final boundary only one h/2
            // impulse remains. Interior boundaries share two halves.
            let correction =
                f64::from(stride - 1) * if tick == bins.intervals() { 1. } else { 0.5 };
            let old = self.held.get(&level);
            for (i, force) in field.iter_mut().enumerate() {
                let m = mass(i);
                for (k, f) in force.iter_mut().enumerate() {
                    *f *= m;
                    let applied = match old {
                        Some(prev) => *f + correction * (*f - prev[i][k]),
                        None => *f,
                    };
                    rows[i][k] += applied / m;
                }
            }
        }
        finish(rows, masses.len(), solves)
    }
}

// Staged forces for this boundary only. The history is untouched until
// the whole solve, including the peer error vote, has succeeded.
struct Terms {
    rows: Vec<Vec3>,
    fresh: BTreeMap<u8, Vec<Vec3>>,
}

impl Terms {
    fn new(n: usize) -> Self {
        Self {
            rows: vec![[0.; 3]; n],
            fresh: BTreeMap::new(),
        }
    }

    fn add(&mut self, depth: u8, i: usize, level: u8, a: Vec3) {
        let n = self.rows.len();
        let out = if level == depth {
            &mut self.rows[i]
        } else {
            &mut self.fresh.entry(level).or_insert_with(|| vec![[0.; 3]; n])[i]
        };
        for (value, g) in out.iter_mut().zip(a) {
            *value += g;
        }
    }
}
