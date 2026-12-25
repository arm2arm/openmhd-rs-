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
use mhd_parallel::{
    layout::LocalLayout,
    peers::{PeerLayout, current, noted, range, share},
    reduction::Reductions,
};
use rayon::prelude::*;
use std::num::NonZeroUsize;

/// The only ratio of specific heats for which the expansion drops out.
pub const GAMMA: f64 = 5.0 / 3.0;

/// See [`Gas::faint`].
pub const FAINT: f64 = 0.1;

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
    /// For each row of `pull`, the rank that found it and the work it took.
    loads: Vec<(usize, f64)>,
}

/// What gravity finds for all matter, in the order of [`Universe::pull`].
struct Found {
    pull: Vec<Vec3>,
    loads: Vec<(usize, f64)>,
    /// Potential energy of the comoving box without the factor a.
    potential: Option<f64>,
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
        if gas.domain.periodic != [true; 3] || width != [width[0]; 3] {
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
            loads: Vec::new(),
        };
        universe.attract(true)?;
        universe.released = 0.0;
        Ok(universe)
    }

    /// Finds g at the present positions, and with `weigh` the potential energy.
    fn gravity(&self, weigh: bool) -> Result<Found, CosmicError> {
        let found = if let Some(peers) = current().filter(|peers| peers.size() > 1) {
            self.solve(&PeerLayout::new(peers.clone()), weigh, |own| {
                share(&*peers, own.into_flattened())
            })
        } else {
            let threads = NonZeroUsize::new(rayon::current_num_threads());
            let layout = LocalLayout(threads.unwrap_or(NonZeroUsize::MIN));
            self.solve(&layout, weigh, |own| Ok(vec![own.into_flattened()]))
        };
        found.map_err(CosmicError::Gravity)
    }

    /// `all` collects what every rank found, in the order of the ranks.
    fn solve<L: Reductions>(
        &self,
        layout: &L,
        weigh: bool,
        all: impl FnOnce(Vec<[f64; 6]>) -> Result<Vec<Vec<f64>>, String>,
    ) -> Result<Found, String> {
        let failed = |error: cosmology::Error| error.to_string();
        let gas = &self.gas;
        let count = gas.len() + self.dark.len();
        let mass = |i: usize| match i.checked_sub(gas.len()) {
            None => gas.cells[i].mass,
            Some(k) => self.dark[k].mass,
        };
        let matter = |which: &[usize]| -> Result<Vec<ComovingParticle>, String> {
            which
                .par_iter()
                .map(|&i| {
                    let position = match i.checked_sub(gas.len()) {
                        None => gas.domain.wrap(gas.center(i)),
                        Some(k) => self.dark[k].position,
                    };
                    let id = ParticleId::new(EntityId::new(0, i as u64));
                    ComovingParticle::from_canonical_momentum(id, mass(i), position, [0.0; 3])
                })
                .collect::<Result<_, _>>()
                .map_err(failed)
        };
        let s = &self.accuracy;
        let mesh = || ParticleMesh::gaussian_split_tsc(s.mesh, gas.domain.width[0], s.softening);
        let split = mesh()
            .and_then(|mesh| mesh.with_short_cutoff(6.0))
            .and_then(|mesh| mesh.with_octree(s.opening, Multipole::Quadrupole))
            .map_err(failed)?;
        let (a, rank) = (self.a, layout.rank());
        let field = if self.loads.len() == count {
            // Each rank starts with what it had the last time.
            let mine: Vec<_> = (0..count).filter(|&i| self.loads[i].0 == rank).collect();
            let work: Vec<_> = mine.iter().map(|&i| self.loads[i].1).collect();
            let own = matter(&mine)?;
            noted("gravity", || {
                DistributedTreePm::with_work(layout, self.background, split, a, own, &work)
            })
        } else {
            let own = matter(&range(rank, layout.ranks().get(), count).collect::<Vec<_>>())?;
            noted("gravity", || {
                DistributedTreePm::new(layout, self.background, split, a, own)
            })
        }?;
        let near = if weigh {
            noted("gravity energy", || field.short_potential())?
        } else {
            vec![0.0; field.particles().len()]
        };
        let rows = field.particles().zip(field.forces()?);
        let rows = rows.zip(near.into_iter().zip(field.works()));
        let rows = rows.map(|((particle, force), (near, works))| {
            let id = particle.id().entity().counter() as f64;
            [id, force[0], force[1], force[2], near, works[0]]
        });
        let rows = rows.collect();
        let found = noted("gravity messages", || all(rows))?;
        let mut pull = vec![[0.0; 3]; count];
        let mut short = 0.0;
        let mut loads = vec![(0, 0.0); count];
        for (rank, words) in found.iter().enumerate() {
            for row in words.as_chunks::<6>().0 {
                let i = row[0] as usize;
                pull[i] = [row[1], row[2], row[3]];
                short += mass(i) * row[4];
                loads[i] = (rank, row[5]);
            }
        }
        if found.iter().map(Vec::len).sum::<usize>() != 6 * count {
            return Err("the ranks lost particles".into());
        }
        // The short part has no energy without its mesh part.
        let potential = weigh.then(|| {
            let constant = self.background.gravitational_constant();
            let all = matter(&(0..count).collect::<Vec<_>>())?;
            let long = noted("gravity energy", || {
                mesh().and_then(|mesh| mesh.mesh_energy(&all, constant))
            });
            Ok::<_, String>(long.map_err(failed)?.pairs() + 0.5 * short)
        });
        let potential = potential.transpose()?;
        Ok(Found {
            pull,
            loads,
            potential,
        })
    }

    /// Finds g at the present positions, and with `weigh` the potential energy.
    fn attract(&mut self, weigh: bool) -> Result<(), CosmicError> {
        let found = self.gravity(weigh)?;
        (self.pull, self.loads) = (found.pull, found.loads);
        if let Some(potential) = found.potential {
            self.account(potential);
        }
        Ok(())
    }

    /// Takes over the potential energy at the present scale factor.
    fn account(&mut self, potential: f64) {
        self.released += 0.5 * (self.weighed + self.a) * (potential - self.potential);
        (self.potential, self.weighed) = (potential, self.a);
    }

    /// Updates the potential energy and [`Universe::released`]. This costs more
    /// than a step of gravity, so `step` does it only now and then.
    pub fn weigh(&mut self) -> Result<(), CosmicError> {
        if self.weighed < self.a
            && let Some(potential) = self.gravity(true)?.potential
        {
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
        noted("gas", || self.flow(drift, (first + last) / drift))?;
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
                Ok(moved) => moved.lags,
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
