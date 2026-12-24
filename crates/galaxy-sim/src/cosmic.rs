//! Gas and dark matter in a periodic box of an expanding universe.
//!
//! Positions x are comoving. The velocity is u = a² dx/dt, the momentum per
//! mass that `cosmology` uses, and the clock is s with ds = dt / a². Densities
//! are masses per comoving volume and thermal energies are a² times physical
//! ones. For a gas with γ = 5/3 the expansion then drops out of the equations
//! of the gas (Martel & Shapiro 1998, MNRAS 297, 467), so [`Gas`] solves them
//! as they are. Gravity pulls with du/dt = g / a, where g is the acceleration
//! in the comoving box.

use crate::{
    gas::{Gas, GasError, OWED},
    vector::{Vec3, dot, scale, shift},
};
use cosmology::{
    ComovingParticle, DistributedTreePm, EntityId, FlatLambdaCdm, Multipole, ParticleId,
    ParticleMesh,
};
use mhd_parallel::layout::LocalLayout;
use rayon::prelude::*;
use std::num::NonZeroUsize;

/// The only ratio of specific heats for which the expansion drops out.
pub const GAMMA: f64 = 5.0 / 3.0;

/// See [`Gas::faint`].
pub const FAINT: f64 = 0.1;

type Field<'a> = DistributedTreePm<'a, LocalLayout>;

/// Growth of the scale factor after which `step` finds the potential energy.
pub const WEIGHED: f64 = 1.05;

/// How accurately gravity and time steps are computed.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Accuracy {
    /// Cells of the gravity mesh along the box.
    pub mesh: usize,
    /// Comoving softening length of all matter.
    pub softening: f64,
    /// Opening angle of the tree.
    pub opening: f64,
    /// Longest step in ln(a).
    pub longest: f64,
    /// Part of the softening that gravity may move matter from rest in a step.
    pub fall: f64,
    /// Part of a cell that a signal may cross in a step of the gas.
    pub courant: f64,
    /// Most steps of the gas in one step of gravity.
    pub gas_steps: u32,
    /// Physical heat per mass up to which [`Gas::cool`] protects the gas.
    pub cool: f64,
}

/// A particle of dark matter.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Dark {
    pub mass: f64,
    pub position: Vec3,
    /// u = a² dx/dt.
    pub velocity: Vec3,
}

/// Reasons for which a step fails.
#[derive(Clone, Debug, PartialEq)]
pub enum CosmicError {
    Gas(GasError),
    Gravity(String),
    /// The box is not a periodic cube, or γ is not 5/3.
    Setup(&'static str),
}

impl std::fmt::Display for CosmicError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gas(error) => error.fmt(formatter),
            Self::Gravity(error) => write!(formatter, "gravity: {error}"),
            Self::Setup(what) => write!(formatter, "setup: {what}"),
        }
    }
}

impl std::error::Error for CosmicError {}

impl From<GasError> for CosmicError {
    fn from(error: GasError) -> Self {
        Self::Gas(error)
    }
}

/// Energies in the units of u², see [`Universe::energy`].
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Energy {
    pub thermal: f64,
    /// Energy that the gas has not yet received as heat. See [`Gas::faint`].
    pub owed: f64,
    /// Gas and dark matter.
    pub kinetic: f64,
    /// Of the comoving box, without the factor a.
    pub potential: f64,
}

/// All matter of the box.
pub struct Universe {
    pub background: FlatLambdaCdm,
    pub accuracy: Accuracy,
    pub gas: Gas,
    pub dark: Vec<Dark>,
    /// Scale factor.
    pub a: f64,
    pub steps: u64,
    /// Steps of the gas that were refused and repeated with half the length.
    pub repeated: u64,
    /// Integral of a dW, where W is the potential energy of the comoving box.
    /// Thermal, owed and kinetic energy plus this stay constant.
    pub released: f64,
    /// Smallest cell size over signal speed at the last step of the gas.
    pace: f64,
    /// g of the cells, then of the dark matter.
    pull: Vec<Vec3>,
    potential: f64,
    /// Scale factor for which `potential` was found.
    weighed: f64,
}

impl Universe {
    pub fn new(
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        a: f64,
        mut gas: Gas,
        dark: Vec<Dark>,
    ) -> Result<Self, CosmicError> {
        let width = gas.domain.width;
        if !gas.domain.periodic || width != [width[0]; 3] {
            return Err(CosmicError::Setup("the box must be a periodic cube"));
        }
        if gas.gamma != GAMMA {
            return Err(CosmicError::Setup("gamma must be 5/3"));
        }
        if gas.faint == 0.0 {
            gas.trust_entropy(FAINT);
        }
        let pace = gas.prepare().courant;
        let mut universe = Self {
            background,
            accuracy,
            gas,
            dark,
            a,
            steps: 0,
            repeated: 0,
            released: 0.0,
            pace,
            pull: Vec::new(),
            potential: 0.0,
            weighed: a,
        };
        universe.attract(true)?;
        universe.released = 0.0;
        Ok(universe)
    }

    /// Solves for the gravity of all matter at the present positions.
    fn field<T>(
        &self,
        read: impl FnOnce(&Field<'_>, &[ComovingParticle]) -> Result<T, String>,
    ) -> Result<T, CosmicError> {
        let failed = |error: &dyn std::fmt::Display| CosmicError::Gravity(error.to_string());
        let gas = &self.gas;
        let cells = (0..gas.len()).map(|i| (gas.cells[i].mass, gas.domain.wrap(gas.center(i))));
        let dark = self.dark.iter().map(|p| (p.mass, p.position));
        let particles = cells
            .chain(dark)
            .enumerate()
            .map(|(i, (mass, position))| {
                let id = ParticleId::new(EntityId::new(0, i as u64));
                ComovingParticle::from_canonical_momentum(id, mass, position, [0.0; 3])
            })
            .collect::<Result<Vec<_>, _>>()
            .map_err(|error| failed(&error))?;
        let s = &self.accuracy;
        let width = gas.domain.width[0];
        let mesh = ParticleMesh::gaussian_split_tsc(s.mesh, width, s.softening)
            .and_then(|mesh| mesh.with_short_cutoff(6.0))
            .and_then(|mesh| mesh.with_octree(s.opening, Multipole::Quadrupole))
            .map_err(|error| failed(&error))?;
        let threads = NonZeroUsize::new(rayon::current_num_threads()).unwrap_or(NonZeroUsize::MIN);
        let layout = LocalLayout(threads);
        let copy = particles.clone();
        let field = DistributedTreePm::new(&layout, self.background, mesh, self.a, particles)
            .map_err(|error| failed(&error))?;
        read(&field, &copy).map_err(CosmicError::Gravity)
    }

    /// Finds g at the present positions, and with `weigh` the potential energy.
    fn attract(&mut self, weigh: bool) -> Result<(), CosmicError> {
        let (pull, potential) = self.field(|field, all| {
            let mut pull = vec![[0.0; 3]; all.len()];
            for (particle, force) in field.particles().zip(field.forces()?) {
                pull[particle.id().entity().counter() as usize] = force;
            }
            let potential = weigh.then(|| self.potential_of(field, all)).transpose()?;
            Ok((pull, potential))
        })?;
        self.pull = pull;
        if let Some(potential) = potential {
            self.account(potential);
        }
        Ok(())
    }

    /// Potential energy of the comoving box, without the factor a.
    fn potential_of(&self, field: &Field<'_>, all: &[ComovingParticle]) -> Result<f64, String> {
        let s = &self.accuracy;
        // The short part has no energy without its mesh part.
        let long = ParticleMesh::gaussian_split_tsc(s.mesh, self.gas.domain.width[0], s.softening)
            .and_then(|mesh| mesh.mesh_energy(all, self.background.gravitational_constant()))
            .map_err(|error| error.to_string())?
            .pairs();
        let short = field.particles().zip(field.short_potential()?);
        Ok(long + 0.5 * short.map(|(p, near)| p.mass() * near).sum::<f64>())
    }

    /// Takes over the potential energy at the present scale factor.
    fn account(&mut self, potential: f64) {
        self.released += 0.5 * (self.weighed + self.a) * (potential - self.potential);
        (self.potential, self.weighed) = (potential, self.a);
    }

    /// Updates the potential energy and [`Universe::released`]. This costs more
    /// than a step of gravity, so `step` does it only now and then.
    pub fn weigh(&mut self) -> Result<(), CosmicError> {
        if self.weighed < self.a {
            let potential = self.field(|field, all| self.potential_of(field, all))?;
            self.account(potential);
        }
        Ok(())
    }

    /// Thermal, owed and kinetic energy now. The potential energy is that of the
    /// last [`Universe::weigh`].
    pub fn energy(&self) -> Energy {
        let mut energy = Energy {
            potential: self.potential,
            ..Energy::default()
        };
        for cell in &self.gas.cells {
            energy.thermal += cell.thermal();
            energy.owed += cell.tracers[OWED];
            energy.kinetic += cell.energy - cell.thermal();
        }
        for p in &self.dark {
            energy.kinetic += 0.5 * p.mass * dot(p.velocity, p.velocity);
        }
        energy
    }

    /// Total momentum of gas and dark matter, and the sum of its sizes.
    pub fn momentum(&self) -> (Vec3, f64) {
        let cells = self.gas.cells.iter().map(|cell| cell.momentum);
        let dark = self.dark.iter().map(|p| scale(p.mass, p.velocity));
        cells.chain(dark).fold(([0.0; 3], 0.0), |(sum, size), p| {
            (shift(sum, 1.0, p), size + dot(p, p).sqrt())
        })
    }

    /// Accelerations g of the cells, then of the dark matter.
    pub fn pull(&self) -> &[Vec3] {
        &self.pull
    }

    /// Length in ln(a) of the longest step that all limits allow.
    fn longest(&self) -> Result<f64, CosmicError> {
        let s = &self.accuracy;
        let expansion = self
            .background
            .hubble(self.a)
            .map_err(|error| CosmicError::Gravity(error.to_string()))?;
        let strongest = self
            .pull
            .par_iter()
            .map(|g| dot(*g, *g))
            .reduce(|| 0.0, f64::max)
            .sqrt();
        // The physical acceleration is g / a² and the softening a times as long.
        let fall = expansion * (2.0 * s.fall * s.softening * self.a.powi(3) / strongest).sqrt();
        let flow = f64::from(s.gas_steps) * s.courant * self.pace * self.a * self.a * expansion;
        Ok(s.longest.min(fall).min(flow))
    }

    fn kick(&mut self, factor: f64) {
        let (cells, dark) = self.pull.split_at(self.gas.len());
        self.gas
            .cells
            .par_iter_mut()
            .zip(cells)
            .for_each(|(cell, g)| cell.kick(scale(factor, *g)));
        self.dark
            .par_iter_mut()
            .zip(dark)
            .for_each(|(p, g)| p.velocity = shift(p.velocity, factor, *g));
    }

    /// Advances by one step that ends at the scale factor `end` at the latest.
    pub fn step(&mut self, end: f64) -> Result<(), CosmicError> {
        let longest = self.longest()?;
        let next = if (end / self.a).ln() <= longest * (1.0 + 1e-9) {
            end
        } else {
            self.a * longest.exp()
        };
        let (first, drift, last) = self
            .background
            .step_factors(self.a, next)
            .map_err(|error| CosmicError::Gravity(error.to_string()))?;
        self.gas.cool = self.accuracy.cool * self.a * self.a;
        self.kick(first);
        self.flow(drift, (first + last) / drift)?;
        let domain = self.gas.domain;
        self.dark
            .par_iter_mut()
            .for_each(|p| p.position = domain.wrap(shift(p.position, drift, p.velocity)));
        self.a = next;
        self.attract(next >= WEIGHED * self.weighed || next == end)?;
        self.kick(last);
        self.steps += 1;
        Ok(())
    }

    /// Moves the gas for a time `whole` of its clock s. The pull times `strength`
    /// is the acceleration on this clock.
    fn flow(&mut self, whole: f64, strength: f64) -> Result<(), CosmicError> {
        let (mut left, mut part) = (whole, 1.0);
        while left > 0.0 {
            let prepared = self.gas.prepare();
            self.pace = prepared.courant;
            let safe = part * self.accuracy.courant * prepared.courant;
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let ds = left / count;
            let lags = match self.gas.step(&prepared, ds) {
                Ok(lags) => lags,
                Err(error) => {
                    self.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(error.into());
                    }
                    continue;
                }
            };
            // As in `system`: the work of gravity on mass that moved between
            // cells. The next step of the gas turns it into heat.
            self.gas
                .cells
                .par_iter_mut()
                .zip(lags)
                .zip(&self.pull)
                .for_each(|((cell, lag), g)| {
                    cell.tracers[OWED] += strength * dot(lag, *g);
                });
            left = if count == 1.0 { 0.0 } else { left - ds };
            part = 1.0;
        }
        Ok(())
    }
}
