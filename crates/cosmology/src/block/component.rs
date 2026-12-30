//! Reciprocal short forces between members of one collisionless component.
//! The caller owns both long kicks and all interactions with other species.
use super::*;
use mhd_core::dot;
use std::array::from_fn;

/// Bin zero spans the parent interval. Each deeper level halves Δ ln a.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum ShortClock {
    /// Select rates using the full synchronized acceleration, including other species.
    Adaptive { eta: f64, maximum_bin: u8 },
    /// Control with a common bin on every short pair.
    Uniform(u8),
}

impl ShortClock {
    pub fn validate(self) -> Result<(), Error> {
        let maximum = match self {
            Self::Adaptive { eta, maximum_bin } => {
                positive(eta, "short clock accuracy")?;
                maximum_bin
            }
            Self::Uniform(b) => b,
        };
        if maximum > 16 {
            return Err(Error::Invalid("short clock depth above sixteen"));
        }
        Ok(())
    }
}

/// Work for one short pair clock over the parent interval, in comoving units.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct ShortLevel {
    pub particles: usize,
    /// Number of individual pair half kicks, including fused contributions.
    pub pair_kicks: u64,
    pub kinetic: f64,
    pub force_work: f64,
    /// Sum of absolute force work across particles and impulse applications.
    pub absolute_work: f64,
    /// Sum of absolute differences between measured ΔT and force work.
    pub discrepancy: f64,
    /// Largest norm of the total mass-weighted acceleration of a kick.
    pub net_force: f64,
    /// Sum of norms of the residual total momentum changes across kicks.
    pub impulse_error: f64,
}

/// Updated particles after the last short impulse, before the closing parent kick.
pub struct ShortAdvance {
    pub particles: Vec<ComovingParticle>,
    pub particle_bins: Vec<u8>,
    pub levels: Vec<ShortLevel>,
}

pub(super) fn kick(
    particles: &mut [ComovingParticle],
    force: &[Vec3],
    factor: f64,
    level: Option<&mut ShortLevel>,
) -> Result<(), Error> {
    let Some(level) = level else {
        return mesh_kick(particles, force, factor);
    };
    let before: Vec<_> = particles
        .iter()
        .map(ComovingParticle::canonical_momentum)
        .collect();
    mesh_kick(particles, force, factor)?;
    let mut net = [0.; 3];
    let mut residual = [0.; 3];
    for ((p, &g), old) in particles.iter().zip(force).zip(before) {
        let q = p.canonical_momentum;
        let change = 0.5 * p.mass * (dot(q, q) - dot(old, old));
        let work = 0.5 * p.mass * factor * dot(g, from_fn(|i| old[i] + q[i]));
        level.kinetic += change;
        level.force_work += work;
        level.absolute_work += work.abs();
        level.discrepancy += (change - work).abs();
        for d in 0..3 {
            net[d] += p.mass * g[d];
            residual[d] += p.mass * (q[d] - old[d]);
        }
    }
    let norm = |v: Vec3| v[0].hypot(v[1]).hypot(v[2]);
    finite_vector(net, "short clock net force")?;
    level.net_force = level.net_force.max(norm(net));
    level.impulse_error += norm(residual);
    finite_vector(
        [level.kinetic, level.force_work, level.absolute_work],
        "short clock work",
    )?;
    finite_vector(
        [level.net_force, level.discrepancy, level.impulse_error],
        "short clock residual",
    )?;
    Ok(())
}

impl ParticleMesh {
    /// Drift a subset of the matter budget with its own reciprocal, fully opened
    /// short tree. Accept the sorted particles *after* the long opening kick
    /// and one full synchronized acceleration per particle in the same order.
    /// The latter selects bins only. There is no mesh or other-species impulse
    /// here. The caller must apply both ends of those interactions separately.
    /// No state is committed on a rejected step.
    pub fn advance_short_blocks(
        &self,
        background: FlatLambdaCdm,
        epochs: [f64; 2],
        particles: &[ComovingParticle],
        synchronized: &[Vec3],
        clock: ShortClock,
    ) -> Result<ShortAdvance, Error> {
        clock.validate()?;
        if self.opening.is_none_or(|o| o.theta != 0.) {
            return Err(Error::Invalid("expected a fully opened short tree"));
        }
        if particles.is_empty()
            || particles.len() != synchronized.len()
            || particles.windows(2).any(|p| p[0].id >= p[1].id)
            || particles.iter().any(|p| {
                p.position
                    .iter()
                    .any(|&x| !(0.0..self.box_length()).contains(&x))
            })
        {
            return Err(Error::Invalid("unsorted or incomplete short clock state"));
        }
        let [a, b] = epochs;
        background.step_factors(a, b)?;
        let eps = self
            .comoving_softening()
            .ok_or(Error::Invalid("short clock split"))?;
        for &g in synchronized {
            finite_vector(g, "synchronized acceleration")?;
        }
        let particle_bins = match clock {
            ShortClock::Adaptive { eta, maximum_bin } => {
                let rule = BinRule::new(background, a, b, eta, eps, maximum_bin)?;
                synchronized
                    .iter()
                    .map(|&g| rule.bin(g))
                    .collect::<Result<Vec<_>, _>>()?
            }
            ShortClock::Uniform(k) => vec![k; particles.len()],
        };
        let count = usize::from(*particle_bins.iter().max().unwrap_or(&0)) + 1;
        let mut bins = vec![Vec::new(); count];
        for (i, &bin) in particle_bins.iter().enumerate() {
            bins[usize::from(bin)].push(i);
        }
        let mut next = particles.to_vec();
        let mut levels = vec![ShortLevel::default(); count];
        let mut solver = BlockIntegrator {
            background,
            mesh: self,
            particles: &mut next,
            particle_bins: &particle_bins,
            bins: &bins,
            pair_kicks: vec![0; count],
            short_range: None,
            tree: None,
            tree_work: None,
            component_work: Some(&mut levels),
            pending_kicks: vec![(0., 0); count],
            traces: Vec::new(),
        };
        solver.advance(0, a.ln(), b.ln())?;
        solver.flush_kicks()?;
        let kicks = solver.pair_kicks;
        for ((record, owners), count) in levels.iter_mut().zip(bins).zip(kicks) {
            record.particles = owners.len();
            record.pair_kicks = count;
        }
        Ok(ShortAdvance {
            particles: next,
            particle_bins,
            levels,
        })
    }
}

#[cfg(test)]
mod tests;
