//! Gas, stars and dark matter under their own gravity, with star formation.
//!
//! Units: kpc, km/s and 10^10 solar masses. The unit of time is 0.978 Gyr.
//!
//! One step is a half kick, the gas step with the drift of the particles, the
//! exchange between gas and stars (including optional wind kicks), the growth
//! of black holes, the change of the mesh, and a half kick with the new gravity.
//! All matter takes the same step.

mod divided_field;
pub mod wind;

#[cfg(test)]
use crate::magnetic::carried::{
    frozen::Audit,
    stages::{Stage, crossing::Observer},
};

use crate::{
    gas::{Conserved, ENTROPY, Gas, GasError, OWED, least, sorted},
    holes::{Holes, Meal},
    magnetic::carried::{Carried, Fits, Pushes},
    vector::{Vec3, add, dot, norm, scale, shift, sub},
};
use cosmology::{Matter, isolated_own_pull};
use galaxy_ism::{
    IsmError,
    closure::{Closure, Parameters, ThresholdGas, neutral_energy},
    cooling::Primordial,
    photo::PhotoRates,
    source::{Cell, Interstellar},
    stars::RandomStars,
};
use galaxy_types::{CellId, EntityId};
use mhd_parallel::peers::{Peers, alike, current, map_dealt_rows, noted, own_range, share_joined};
use rayon::prelude::*;
use std::{num::NonZeroUsize, ops::Range};

/// Metres per kpc.
pub const LENGTH: f64 = 3.085_677_581_491_367e19;
/// Kilograms per 10^10 solar masses.
pub const MASS: f64 = 1.327_124_4e30 / 6.674_30e-11;
/// Seconds per unit of time.
pub const TIME: f64 = LENGTH / 1.0e3;
/// Joules per unit of energy.
pub const ENERGY: f64 = MASS * 1.0e6;
/// Gravitational constant: G times 10^10 solar masses, from the solar GM.
pub const GRAVITY: f64 = 1.327_124_4e30 / (LENGTH * 1.0e6);
/// Billions of years per unit of time.
pub const GIGAYEARS: f64 = TIME / galaxy_ism::constants::GIGAYEAR;

/// Fewest cells that a thread takes at once.
const GRAIN: NonZeroUsize = NonZeroUsize::new(16).unwrap();

/// Steps between two sorts of the cells.
pub(crate) const SORT: u64 = 64;

/// Kinds of particles.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Dark,
    /// Stars of the initial disk.
    Disk,
    /// Stars of the initial bulge.
    Bulge,
    /// Stars that formed during the run.
    Young,
    /// Black holes.
    Hole,
}

impl Kind {
    pub const ALL: [Self; 5] = [Self::Dark, Self::Disk, Self::Bulge, Self::Young, Self::Hole];
}

/// A particle of dark matter or stars, or a black hole.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Body {
    pub id: u64,
    pub kind: Kind,
    pub mass: f64,
    pub position: Vec3,
    pub velocity: Vec3,
    pub metals: f64,
    /// Time of formation. Zero for the initial particles.
    pub born: f64,
}

/// Numbers that stay the same during a run.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Settings {
    pub gravity: f64,
    /// Plummer-equivalent softening of all matter.
    pub softening: f64,
    /// Opening parameter of the tree.
    pub opening: f64,
    /// No longer used. Restart files keep it.
    pub lanes: usize,
    /// Part of the largest stable gas step.
    pub courant: f64,
    /// Most steps of the gas in one step of gravity and star formation.
    pub gas_steps: u32,
    /// Part of the softening that gravity may move matter from rest in a step.
    pub fall: f64,
    pub longest_step: f64,
    /// Wanted mass of a cell. Zero keeps all cells.
    pub cell_mass: f64,
    /// Volume above which cells do not merge.
    pub largest_volume: f64,
}

/// A region around the middle of the box where no cell stays larger than a given
/// volume. It holds the points with (x² + y²) / radius² + z² / height² < 1.
/// Outside, the largest size grows with the distance, so that cells that fall in
/// have split before they arrive.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Finest {
    pub radius: f64,
    pub height: f64,
    pub volume: f64,
    /// Increase of the largest size, the cube root of the volume, per unit of distance.
    pub growth: f64,
}

impl Finest {
    /// Whether every size is positive and the limit does not shrink outside.
    pub(crate) fn valid(&self) -> bool {
        let sizes = [self.radius, self.height, self.volume];
        sizes.iter().all(|x| x.is_finite() && *x > 0.0)
            && self.growth.is_finite()
            && self.growth >= 0.0
    }

    /// The largest volume of a cell at a place. The distance from the region is exact
    /// on the axis and in the middle plane, and correct to first order elsewhere.
    fn largest(&self, [x, y, z]: Vec3) -> f64 {
        let square = (x * x + y * y) / self.radius.powi(2) + (z / self.height).powi(2);
        if square < 1.0 {
            return self.volume;
        }
        let level = square.sqrt();
        let slope = x.hypot(y) / self.radius.powi(2);
        let slope = slope.hypot(z / self.height.powi(2)) / level;
        (self.volume.cbrt() + self.growth * (level - 1.0) / slope).powi(3)
    }
}

/// Star formation with cooling.
pub struct Stars {
    closure: Closure,
    cooling: Primordial,
    draws: RandomStars,
    pub(crate) wind: Option<wind::State>,
}

impl Stars {
    /// The model of `galaxy-ism` without an ultraviolet background at redshift
    /// zero, with star particles of about `mass`.
    ///
    /// The threshold is that of ionized gas. The gas may hold any fraction of
    /// metals, but they do not cool it.
    pub fn new(seed: [u8; 32], mass: f64) -> Result<Self, IsmError> {
        Self::with_wind(seed, mass, None)
    }

    pub(crate) fn original() -> Parameters {
        Parameters {
            threshold_gas: ThresholdGas::Ionized,
            largest_metal_fraction: 1.0,
            ..Parameters::default()
        }
    }

    /// Reserve part of the original supernova energy for a kinetic wind.
    /// The thermal model and its density threshold both use the remainder.
    pub fn with_wind(
        seed: [u8; 32],
        mass: f64,
        model: Option<wind::Wind>,
    ) -> Result<Self, IsmError> {
        let cooling = Primordial::new(PhotoRates::ZERO, 0.0)?
            .with_cold_gas()
            .with_hot_gas();
        let parameters = match model {
            Some(wind) => wind.thermal(Self::original())?,
            None => Self::original(),
        };
        Ok(Self {
            closure: Closure::new(parameters, parameters.threshold(&cooling)?)?,
            cooling,
            draws: RandomStars::new(seed, mass * MASS)?,
            wind: model.map(|model| wind::State {
                model,
                seed,
                target: mass,
                credits_j: Vec::new(),
                credited_j: 0.0,
                launched: wind::Launch::default(),
            }),
        })
    }

    /// Density threshold of this thermal model, kg/m³.
    pub fn threshold(&self) -> f64 {
        self.closure.threshold()
    }

    /// Kinetic feedback settings, if enabled.
    pub fn wind(&self) -> Option<wind::Wind> {
        self.wind.as_ref().map(|state| state.model)
    }

    /// Thermal energies per mass for [`Gas::floor`]: neutral gas of 10⁴ K and
    /// the clouds of the model.
    ///
    /// Without an ultraviolet background nothing heats thin gas, and expansion
    /// would cool it without limit. Atomic cooling itself stops near 10⁴ K.
    pub fn floor(&self) -> [f64; 2] {
        let clouds = self.closure.parameters().cloud_energy();
        [neutral_energy(1.0e4), clouds].map(|energy| energy * MASS / ENERGY)
    }
}

/// Reasons for which a step was impossible. A rejected wind plan rolls back
/// the stellar source transaction. Earlier hydrodynamic substeps can already
/// have advanced, so resume a failed full step from a saved state.
#[derive(Clone, Debug, PartialEq)]
pub enum SystemError {
    Gas(GasError),
    Wind(IsmError),
    Gravity(String),
    /// The box has walls and joined sides, or [`crate::voronoi::Shear`].
    Box,
    /// Splitting did not come to an end.
    Refinement,
    /// The carried magnetic field cannot be followed.
    Field(&'static str),
}

impl std::fmt::Display for SystemError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gas(error) => error.fmt(formatter),
            Self::Wind(error) => write!(formatter, "wind: {error}"),
            Self::Gravity(error) => write!(formatter, "gravity: {error}"),
            Self::Box => write!(formatter, "all sides must be of one kind"),
            Self::Refinement => write!(formatter, "cells keep splitting"),
            Self::Field(error) => write!(formatter, "magnetic field: {error}"),
        }
    }
}

impl std::error::Error for SystemError {}

impl From<GasError> for SystemError {
    fn from(error: GasError) -> Self {
        Self::Gas(error)
    }
}

/// Sums over the whole run. A restart file keeps them.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Ledger {
    /// Thermal energy that gas gained from supernovae, lost by radiation, and
    /// lost with the gas that became stars.
    pub exchanged: f64,
    /// Metals made by stars.
    pub metals: f64,
    /// Mass that the smooth star formation law locked into stars.
    pub expected: f64,
    /// Mass of star particles drawn.
    pub drawn: f64,
    /// Cell steps in which clouds were mixed into the hot gas, because mixing
    /// between cells had left no valid two-phase state, or one that stalls.
    pub mixed: u64,
    /// Cell steps without cooling, because the model refused the state.
    pub refused: u64,
    pub split: u64,
    pub merged: u64,
    /// Steps repeated with a shorter time.
    pub repeated: u64,
    /// Gas mass swallowed by black holes.
    pub accreted: f64,
    /// Heat that the gas gained from black holes.
    pub fed: f64,
    /// Thermal and kinetic energy lost with swallowed gas and in mergers of holes.
    pub swallowed: f64,
    /// Mergers of black holes.
    pub united: u64,
}

/// All matter of a run.
pub struct System {
    pub settings: Settings,
    pub stars: Option<Stars>,
    pub gas: Gas,
    /// Used when cells split and merge. Restart files hold it.
    pub finest: Option<Finest>,
    /// A transported magnetic field, optionally with force and heat.
    /// Save its companion with [`Carried::to_bytes`]. For several processes
    /// use [`System::step_divided_field`] within its fixed-count restrictions.
    pub carried: Option<Carried>,
    /// Identity of each gas cell.
    pub names: Vec<u64>,
    /// Read them with [`System::bodies`].
    pub(crate) bodies: Vec<Body>,
    pub time: f64,
    pub steps: u64,
    pub ledger: Ledger,
    pub holes: Holes,
    /// What the black holes found and took in the last step.
    pub meals: Vec<Meal>,
    /// Stable gas step found last.
    pub(crate) pace: f64,
    pub(crate) next_name: u64,
    /// Accelerations of the cells.
    pull: Vec<Vec3>,
    potential: f64,
    pub(crate) deal: Deal,
}

/// Which bodies this process moves. All processes know every body, but they keep only
/// some of them up to date between two calls of [`System::unite`].
#[derive(Clone, Default)]
pub(crate) struct Deal {
    /// The bodies of this process.
    own: Range<usize>,
    /// Bodies up to this one belong to one process. Every process moves the later ones,
    /// which are new stars, and all black holes.
    end: usize,
    /// All black holes.
    pub(crate) holes: Vec<usize>,
    /// Whether the places of all bodies are up to date here.
    united: bool,
    /// Accelerations of the bodies that this process moves. Others are old.
    pull: Vec<Vec3>,
    /// Work of gravity for the own cells and bodies.
    work: [Vec<f64>; 2],
}

impl Deal {
    /// A body left the list.
    pub(crate) fn removed(&mut self, body: usize) {
        let before = |place: usize| place - usize::from(body < place);
        self.own = before(self.own.start)..before(self.own.end);
        self.end = before(self.end);
        self.holes.retain(|&hole| hole != body);
        self.holes.iter_mut().for_each(|hole| *hole = before(*hole));
        self.pull.remove(body);
    }
}

fn lost() -> SystemError {
    SystemError::Gravity("lost contact to a process".into())
}

/// The rows of all processes one after another.
fn shared<const N: usize>(
    peers: &dyn Peers,
    rows: Vec<[f64; N]>,
) -> Result<Vec<[f64; N]>, SystemError> {
    let all = share_joined(peers, rows.into_flattened()).map_err(SystemError::Gravity)?;
    Ok(all.as_chunks().0.to_vec())
}

/// Energies and other sums.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Totals {
    pub kinetic: f64,
    pub thermal: f64,
    pub potential: f64,
    pub gas: f64,
    pub bodies: f64,
    pub metals: f64,
    /// Work of gravity that the gas has not yet received. No part of the energy.
    pub owed: f64,
    pub momentum: Vec3,
    /// Sum of the absolute momenta.
    pub momenta: f64,
}

impl Totals {
    pub fn energy(&self) -> f64 {
        self.kinetic + self.thermal + self.potential
    }
}

impl System {
    pub fn new(
        settings: Settings,
        stars: Option<Stars>,
        gas: Gas,
        bodies: Vec<Body>,
    ) -> Result<Self, SystemError> {
        let next_name = bodies.iter().map(|body| body.id + 1).max().unwrap_or(0);
        let cells = gas.len() as u64;
        let names = (next_name..next_name + cells).collect();
        Self::resume(settings, stars, gas, names, bodies, next_name + cells)
    }

    /// Continues from a stored state. The caller sets the public fields after.
    pub(crate) fn resume(
        settings: Settings,
        stars: Option<Stars>,
        gas: Gas,
        names: Vec<u64>,
        bodies: Vec<Body>,
        next_name: u64,
    ) -> Result<Self, SystemError> {
        if gas.domain
            != crate::voronoi::Domain::cube(0.0, gas.domain.periodic[0])
                .with_width(gas.domain.width)
        {
            return Err(SystemError::Box);
        }
        let mut system = Self {
            settings,
            stars,
            gas,
            finest: None,
            carried: None,
            names,
            bodies,
            time: 0.0,
            steps: 0,
            ledger: Ledger::default(),
            holes: Holes::default(),
            meals: Vec::new(),
            pace: 0.0,
            next_name,
            pull: Vec::new(),
            potential: 0.0,
            deal: Deal::default(),
        };
        let count = system.names.len();
        if let Some(wind) = system.wind_mut() {
            if !wind.credits_j.is_empty() {
                return Err(SystemError::Wind(IsmError::InvalidInput(
                    "reused wind reservoirs",
                )));
            }
            wind.credits_j = vec![0.0; count];
        }
        system.deal.united = true;
        system.deal_bodies();
        system.attract()?;
        system.pace = system.gas.prepare().courant;
        Ok(system)
    }

    pub(crate) fn wind_mut(&mut self) -> Option<&mut wind::State> {
        self.stars.as_mut()?.wind.as_mut()
    }

    /// Energy held in each moving cell, in the same order as [`System::names`].
    pub fn wind_credits_j(&self) -> Option<&[f64]> {
        Some(&self.stars.as_ref()?.wind.as_ref()?.credits_j)
    }

    /// Cumulative wind budget. The replicated state already covers all ranks.
    pub fn wind_budget(&self) -> Option<wind::Budget> {
        Some(self.stars.as_ref()?.wind.as_ref()?.budget())
    }

    /// Instantaneous rate of locking mass into long-lived stars, solar masses
    /// per year. Use the actual cold mass above the thermal model's threshold,
    /// independently of the smooth step integral and random particle draws.
    pub fn sfr_msun_per_year(&self) -> f64 {
        (0..self.gas.len())
            .map(|i| self.cell_sfr_msun_per_year(i))
            .sum()
    }

    /// Contribution of one cell to the instantaneous locked stellar mass rate.
    pub fn cell_sfr_msun_per_year(&self, i: usize) -> f64 {
        let Some(stars) = &self.stars else {
            return 0.0;
        };
        let cell = self.gas.cells[i];
        let volume = self.gas.mesh.shapes[i].volume * LENGTH.powi(3);
        let density = cell.mass * MASS / volume;
        if density <= stars.threshold() || cell.tracers[1] <= 0.0 {
            return 0.0;
        }
        let cold = cell.tracers[1] / cell.mass;
        let rate = stars.closure.star_formation_rate(density, cold) * volume;
        rate * (galaxy_ism::constants::GIGAYEAR / 1e9) / (MASS / 1e10)
    }

    /// All stars, dark matter and black holes.
    ///
    /// # Panics
    ///
    /// If several processes moved them since the last [`System::unite`].
    pub fn bodies(&self) -> &[Body] {
        assert!(self.deal.united, "the bodies are not united");
        &self.bodies
    }

    /// As [`System::bodies`]. Gravity does not know of a change before the next step.
    pub fn bodies_mut(&mut self) -> &mut [Body] {
        assert!(self.deal.united, "the bodies are not united");
        &mut self.bodies
    }

    /// Tells every process where all bodies are. All processes must call this together, before
    /// they read [`System::bodies`], the totals or the bytes of the state.
    pub fn unite(&mut self) -> Result<(), SystemError> {
        if self.deal.united {
            return Ok(());
        }
        if let Some(peers) = current().filter(|peers| peers.size() > 1) {
            let own = self.bodies[self.deal.own.clone()].par_iter();
            let own = own.map(|body| {
                let ([a, b, c], [d, e, f]) = (body.position, body.velocity);
                [a, b, c, d, e, f]
            });
            let all = shared(&*peers, own.collect())?;
            if all.len() != self.deal.end {
                return Err(lost());
            }
            let bodies = self.bodies.par_iter_mut().zip(&all);
            bodies.for_each(|(body, &[a, b, c, d, e, f])| {
                (body.position, body.velocity) = ([a, b, c], [d, e, f]);
            });
        }
        self.deal.united = true;
        Ok(())
    }

    /// Divides the united bodies among the processes.
    fn deal_bodies(&mut self) {
        let deal = &mut self.deal;
        (deal.own, deal.end) = (own_range(self.bodies.len()), self.bodies.len());
        deal.pull.resize(self.bodies.len(), [0.0; 3]);
        let all = (0..self.bodies.len()).into_par_iter();
        deal.holes = all.filter(|&i| self.bodies[i].kind == Kind::Hole).collect();
    }

    /// Divides the united bodies again. Their accelerations move with them.
    fn redeal(&mut self) -> Result<(), SystemError> {
        if let Some(peers) = current().filter(|peers| peers.size() > 1) {
            let (own, end) = (self.deal.own.clone(), self.deal.end);
            let all = shared(&*peers, self.deal.pull[own].to_vec())?;
            if all.len() != end {
                return Err(lost());
            }
            self.deal.pull[..end].copy_from_slice(&all);
        }
        self.deal_bodies();
        Ok(())
    }

    /// The bodies that every process moves and that are not among the own ones.
    fn common(&self) -> Vec<usize> {
        let deal = &self.deal;
        let holes = deal.holes.iter().copied();
        let mut common: Vec<usize> = holes.filter(|i| !deal.own.contains(i)).collect();
        common.extend(deal.end..self.bodies.len());
        common
    }

    /// Changes all bodies that this process moves.
    fn move_bodies(&mut self, change: impl Fn(&mut Body, Vec3) + Sync) {
        let common = self.common();
        let (own, pull) = (self.deal.own.clone(), &self.deal.pull);
        let bodies = self.bodies[own.clone()].par_iter_mut();
        bodies
            .zip(&pull[own])
            .for_each(|(body, pull)| change(body, *pull));
        for i in common {
            change(&mut self.bodies[i], pull[i]);
        }
        self.deal.united = current().is_none_or(|peers| peers.size() == 1);
    }

    /// Finds the gravity of all matter, for all cells and the bodies that this process moves.
    fn attract(&mut self) -> Result<(), SystemError> {
        let peers = current().filter(|peers| peers.size() > 1);
        let last = peers.as_ref().is_none_or(|p| p.rank() + 1 == p.size());
        let cells = own_range(self.gas.len());
        let (own, end, count) = (self.deal.own.clone(), self.deal.end, self.bodies.len());
        // The last process adds the bodies after the divided ones.
        let more = if last { end..count } else { count..count };
        let row = |x: Vec3, mass| [x[0], x[1], x[2], mass];
        let bodies = |range: Range<usize>| {
            let bodies = self.bodies[range].par_iter();
            bodies.map(|b| row(b.position, b.mass))
        };
        let places: Vec<_> = (cells.clone().into_par_iter())
            .map(|i| row(self.gas.center(i), self.gas.cells[i].mass))
            .chain(bodies(own.clone()))
            .chain(bodies(more.clone()))
            .collect();
        // Every process computed the cells and these bodies. Processors that round a library
        // function differently would let the states drift apart.
        let common = (0..self.gas.len()).into_par_iter();
        let common = common.map(|i| row(self.gas.center(i), self.gas.cells[i].mass));
        let common: Vec<_> = common.chain(bodies(end..count)).collect();
        if !alike(common.as_flattened()) {
            return Err(SystemError::Gravity(
                "processes with different matter".into(),
            ));
        }
        // The work of the last call, as far as it is known. It sets only who does what.
        let work = &mut self.deal.work;
        let lengths = [cells.len(), own.len() + more.len()];
        for (work, length) in work.iter_mut().zip(lengths) {
            let mean = work.iter().sum::<f64>() / work.len().max(1) as f64;
            work.resize(length, mean.round().max(1.0));
        }
        let matter = Matter {
            places: &places,
            first: cells.len(),
            work: &work.concat(),
        };
        let s = &self.settings;
        let found = isolated_own_pull(matter, s.gravity, s.softening, s.opening)
            .map_err(|error| SystemError::Gravity(error.to_string()))?;
        let mut of_cells = found.acceleration;
        let of_bodies = of_cells.split_off(cells.len());
        let deal = &mut self.deal;
        deal.work[1] = found.work[cells.len()..].to_vec();
        deal.work[0] = found.work[..cells.len()].to_vec();
        deal.pull.resize(count, [0.0; 3]);
        let (of_own, of_more) = of_bodies.split_at(own.len());
        deal.pull[own.clone()].copy_from_slice(of_own);
        deal.pull[more].copy_from_slice(of_more);
        if let Some(peers) = peers {
            of_cells = shared(&*peers, of_cells)?;
            // The holes follow each other from one process to the next one.
            let holes = deal.holes.clone();
            let mine = holes.iter().copied().filter(|i| own.contains(i));
            let mine = mine.map(|i| deal.pull[i]).chain(of_more.iter().copied());
            let all = shared(&*peers, mine.collect())?;
            if of_cells.len() != self.gas.len() || all.len() != holes.len() + count - end {
                return Err(lost());
            }
            for (i, pull) in holes.into_iter().chain(end..count).zip(all) {
                deal.pull[i] = pull;
            }
        }
        self.pull = of_cells;
        self.potential = found.energy;
        Ok(())
    }

    /// Longest step that gravity and the settings allow.
    fn fall_step(&self) -> Result<f64, SystemError> {
        let deal = &self.deal;
        let bodies = deal.pull[deal.own.clone()].par_iter();
        let pulls = self.pull.par_iter().chain(bodies);
        let pulls = pulls.chain(&deal.pull[deal.end..]);
        let mut strongest = [pulls.map(|a| dot(*a, *a)).reduce(|| 0.0, f64::max)];
        if let Some(peers) = current().filter(|peers| peers.size() > 1) {
            peers.most(&mut strongest).map_err(SystemError::Gravity)?;
        }
        let s = &self.settings;
        let fall = (2.0 * s.fall * s.softening / strongest[0].sqrt()).sqrt();
        Ok(fall.min(s.longest_step))
    }

    fn kick_gas(&mut self, dt: f64) {
        self.gas
            .cells
            .par_iter_mut()
            .zip(&self.pull)
            .for_each(|(cell, pull)| cell.kick(scale(dt, *pull)));
    }

    fn kick_bodies(&mut self, dt: f64) {
        self.move_bodies(|body, pull| body.velocity = shift(body.velocity, dt, pull));
    }

    /// Advances by one step that ends at `end` at the latest. Returns its length.
    ///
    /// Gravity kicks all matter at both ends of the step. In between, the gas
    /// takes up to [`Settings::gas_steps`] steps of its own.
    pub fn step(&mut self, end: f64) -> Result<f64, SystemError> {
        self.advance_interval(end, false)
    }

    fn advance_interval(&mut self, end: f64, divided_field: bool) -> Result<f64, SystemError> {
        if self.steps.is_multiple_of(SORT) {
            noted("sort", || self.sort())?;
        }
        let left = end - self.time;
        assert!(left >= 0.0, "the end of the step lies in the past");
        let most = f64::from(self.settings.gas_steps) * self.settings.courant * self.pace;
        let mut dt = self.fall_step()?.min(most);
        let last = dt >= left * (1.0 - 1e-12);
        if last {
            dt = left;
        }
        self.kick_gas(0.5 * dt);
        self.kick_bodies(0.5 * dt);
        noted("gas", || {
            if divided_field {
                self.flow_divided_field(dt)
            } else {
                self.flow(dt)
            }
        })?;
        self.time = if last { end } else { self.time + dt };
        self.move_bodies(|body, _| body.position = shift(body.position, dt, body.velocity));
        noted("stars", || self.form_stars(dt))?;
        noted("holes", || self.feed(dt));
        // About every fourth step of the gas.
        let pause = u64::from(4_u32.div_ceil(self.settings.gas_steps));
        if self.settings.cell_mass > 0.0 && self.steps % pause == pause - 1 {
            noted("split and merge", || self.adapt(true))?;
        }
        noted("gravity", || self.attract())?;
        self.kick_gas(0.5 * dt);
        self.kick_bodies(0.5 * dt);
        self.steps += 1;
        Ok(dt)
    }

    /// Unites the bodies and divides them again. Puts the cells in order along a
    /// Peano–Hilbert curve, so that neighbours in space belong to few processes. Later sums run in another order, which
    /// changes their last digits, so call this at fixed steps only.
    pub fn sort(&mut self) -> Result<(), SystemError> {
        let order = self.gas.sort()?;
        self.names = sorted(&order, &self.names);
        if let Some(wind) = self.wind_mut() {
            wind.credits_j = sorted(&order, &wind.credits_j);
        }
        self.pull = sorted(&order, &self.pull);
        if let Some(carried) = &mut self.carried {
            carried.sort(&order);
        }
        self.unite()?;
        if self.deal.end < self.bodies.len() {
            self.redeal()?;
        }
        Ok(())
    }

    /// Moves the gas for a time `whole`. Several processes divide it for this.
    fn flow(&mut self, whole: f64) -> Result<(), SystemError> {
        if current().is_none_or(|peers| peers.size() == 1) {
            return self.flow_here(whole);
        }
        if self.carried.is_some() {
            return Err(SystemError::Field("it needs a single process"));
        }
        self.gas = noted("gas divide", || self.gas.divide())?;
        let done = self.flow_here(whole);
        self.gas = noted("gas unite", || self.gas.unite())?;
        done
    }

    /// Moves the gas for a time `whole` in steps that it can take safely.
    fn flow_here(&mut self, whole: f64) -> Result<(), SystemError> {
        let (mut left, mut part) = (whole, 1.0);
        // The fits of the field and its force. They hold until the gas moves.
        let mut known = None;
        while left > 0.0 {
            let mut prepared = self.gas.prepare();
            if known.is_none() {
                known = self.magnetic()?;
                if let (Some(field), Some((fits, _))) = (&mut self.carried, &known) {
                    // Cells that split or merged since the gas last moved.
                    field.settle(&mut self.gas, fits);
                }
            }
            let pushes = known.as_ref().and_then(|(_, pushes)| pushes.as_ref());
            self.pace = pushes.map_or(prepared.courant, |p| p.courant.min(prepared.courant));
            let safe = part * self.settings.courant * self.pace;
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let dt = left / count;
            let signs = pushes.map(|pushes| pushes.signs);
            #[cfg(test)]
            let mut trace = self
                .carried
                .as_ref()
                .zip(known.as_ref())
                .and_then(|(f, (fits, _))| {
                    Observer::begin(
                        &self.gas,
                        &self.names,
                        fits,
                        f,
                        self.time + (whole - left),
                        dt,
                    )
                });
            #[cfg(test)]
            let mut audit = known.as_ref().and_then(|(fits, _)| {
                Audit::begin(&mut self.gas, fits, self.time + (whole - left), dt)
            });
            // A rejected moving step can enlarge the halo. Restore the
            // original layout before using the potential or gas again.
            let divided = self.gas.part().is_some() && self.carried.is_some();
            let saved = divided.then(|| self.gas.clone());
            let first = self.gas.own().start;
            let (mut rest, mut work) = (None, Vec::new());
            if let (Some(field), Some(pushes)) = (&mut self.carried, pushes) {
                rest = Some((
                    if divided {
                        Vec::new()
                    } else {
                        self.gas.cells.clone()
                    },
                    field.work,
                ));
                work = field.push(&mut self.gas, &pushes.forces, 0.5 * dt);
                #[cfg(test)]
                if let (Some(a), Some((fits, _))) = (&mut audit, &known) {
                    a.opened(
                        &mut self.gas,
                        fits,
                        field,
                        rest.as_ref().unwrap(),
                        &mut work,
                    );
                }
                #[cfg(test)]
                if let (Some(row), Some((fits, _))) = (&mut trace, &known) {
                    row.read(Stage::First, &self.gas, fits, field, &work);
                }
                prepared = self.gas.prepare();
            }
            let mut change = Vec::new();
            let before = self.carried.as_ref().zip(known.take());
            let before = before.map(|(field, (fits, pushes))| {
                let mut before = field.before_with(&self.gas, fits);
                if let Some(mut pushes) = pushes {
                    before.seep = std::mem::take(&mut pushes.seep);
                    let (now, turns) = ((&before.fits, &pushes), Some(&before.turns[..]));
                    let sites = &prepared.velocities;
                    change = field.exchange(&self.gas, now, turns, (sites, &[]), &work, 0.5 * dt);
                }
                before
            });
            #[cfg(test)]
            crate::gas::planar::arm(&self.names, self.time + (whole - left));
            #[cfg(test)]
            let mut flux = crate::gas::shock_entropy::Replay::begin(&self.gas, dt);
            let moved = match self.gas.step(&prepared, dt) {
                Ok(moved) => moved,
                Err(error) => {
                    if let (Some(field), Some((cells, work))) = (&mut self.carried, rest) {
                        if let Some(gas) = saved {
                            self.gas = gas;
                        } else {
                            self.gas.cells = cells;
                        }
                        field.work = work;
                    }
                    self.ledger.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(error.into());
                    }
                    continue;
                }
            };
            #[cfg(test)]
            if let Some(trial) = &mut flux {
                trial.verify(&self.gas);
            }
            // The kicks do the work of the momentum. The rest is that of the
            // mass that moved between the cells (Springel 2010 has a similar term).
            let (floor, pull) = (self.gas.floor, &self.pull);
            let settle_cell = |place: usize, name: usize, cell: &mut Conserved| {
                cell.tracers[OWED] += dot(moved.lags[place], pull[name]);
                settle(floor, cell);
            };
            if divided {
                let own = self.gas.own();
                change = self
                    .gas
                    .rows(|i| [change[first + (i - own.start)]])
                    .into_flattened();
                let begin = own.clone().next().map_or(0, |i| self.gas.name(i));
                self.gas.cells[own.clone()]
                    .par_iter_mut()
                    .enumerate()
                    .for_each(|(i, cell)| {
                        settle_cell(i + own.start, begin + i, cell);
                    });
                self.gas.refresh();
            } else {
                self.gas.each(settle_cell);
            }
            if let (Some(field), Some(signs)) = (&mut self.carried, signs) {
                field.watch(signs, dt).map_err(SystemError::Field)?;
            }
            if let (Some(field), Some(before)) = (&mut self.carried, &before) {
                noted("magnetic field", || field.advance(before, &self.gas, dt))
                    .map_err(SystemError::Field)?;
            }
            if self.carried.as_ref().is_some_and(|field| field.force) {
                known = self.magnetic()?;
                if let (Some(field), Some((fits, Some(pushes)))) = (&mut self.carried, &known) {
                    #[cfg(test)]
                    if let Some(row) = &mut trace {
                        row.read(Stage::Transport, &self.gas, fits, field, &[]);
                    }
                    #[cfg(test)]
                    if let Some(a) = &audit {
                        a.transported(&self.gas, fits, field);
                    }
                    let work = field.push(&mut self.gas, &pushes.forces, 0.5 * dt);
                    #[cfg(test)]
                    if let Some(row) = &mut trace {
                        row.read(Stage::Second, &self.gas, fits, field, &work);
                    }
                    field.book(&change);
                    let (now, sites) = ((fits, pushes), &moved.velocities[1]);
                    let slips = &moved.slips;
                    let change =
                        field.exchange(&self.gas, now, None, (sites, slips), &work, 0.5 * dt);
                    field.book(&change);
                    #[cfg(test)]
                    let payment = audit
                        .as_ref()
                        .and_then(|a| a.before(&self.gas, fits, field));
                    #[cfg(test)]
                    if let Some(trial) = &mut flux {
                        trial.before_heat(&self.gas);
                    }
                    field.settle(&mut self.gas, fits);
                    #[cfg(test)]
                    if let Some(a) = audit {
                        a.finish(&mut self.gas, fits, payment);
                    }
                    #[cfg(test)]
                    if let Some(mut row) = trace {
                        row.read(Stage::Heat, &self.gas, fits, field, &[]);
                        row.finish();
                    }
                }
            }
            #[cfg(test)]
            if let Some(trial) = flux {
                trial.commit(&self.gas, &self.names, self.time + (whole - left), dt);
            }
            left = if count == 1.0 { 0.0 } else { left - dt };
            part = 1.0;
        }
        Ok(())
    }

    /// The fits of the carried field and, if it acts on the gas, its force.
    fn magnetic(&self) -> Result<Option<(Fits, Option<Pushes>)>, SystemError> {
        let Some(field) = &self.carried else {
            return Ok(None);
        };
        let fits = noted("field fits", || field.fits(&self.gas)).map_err(SystemError::Field)?;
        let pushes = field
            .force
            .then(|| noted("field forces", || field.pushes(&self.gas, &fits)));
        Ok(Some((fits, pushes)))
    }

    /// Cooling, star formation and supernovae in every cell.
    fn form_stars(&mut self, dt: f64) -> Result<(), SystemError> {
        let Some(stars) = &self.stars else {
            return Ok(());
        };
        let model = Interstellar {
            closure: stars.closure,
            cooling: &stars.cooling,
        };
        let (gas, names, step) = (&self.gas, &self.names, u128::from(self.steps));
        // Dense gas costs most, and its cells lie together.
        let outcomes = map_dealt_rows(gas.len(), GRAIN, |i| {
            let q = &gas.cells[i];
            let mut cell = Cell {
                gas: q.mass * MASS,
                cold: (q.tracers[1] * MASS).max(0.0),
                thermal: q.thermal() * ENERGY,
                metals: (q.tracers[0] * MASS).max(0.0),
                volume: gas.mesh.shapes[i].volume * LENGTH.powi(3),
            };
            let cloud = stars.closure.parameters().cloud_energy();
            let mixed = cell.cold > 0.0
                && (cell.hot() <= 0.0
                    || cell.hot_energy(cloud) <= 1.001 * cloud
                    || model.stalled(&cell).unwrap_or(false));
            if mixed {
                cell.cold = 0.0;
            }
            let id = CellId::new(EntityId::new(1, names[i]));
            let result = stars.draws.advance(&model, &cell, id, step, 0.0, dt * TIME);
            // A number for each of: refused, no star, a star.
            let (kind, new, expected, star) = match &result {
                Err(_) => (0.0, cell, 0.0, None),
                Ok(outcome) => {
                    let kind = if outcome.star.is_some() { 2.0 } else { 1.0 };
                    (kind, outcome.cell, outcome.expected, outcome.star)
                }
            };
            let star = star.map_or([0.0; 2], |star| [star.mass, star.metals]);
            let parts = |cell: &Cell| [cell.cold, cell.thermal, cell.metals];
            let ([a, b, c], [d, e, f]) = (parts(&cell), parts(&new));
            let mixed = f64::from(u8::from(mixed));
            [a, b, c, d, e, f, mixed, kind, expected, star[0], star[1]]
        });
        // A wind plan can still fail after drawing the particles. Keep the
        // opening source state until all pairs have been accepted. The
        // original thermal path has no extra cell copy.
        let opening = stars.wind.as_ref().map(|_| {
            (
                self.gas.cells.clone(),
                self.bodies.len(),
                self.next_name,
                self.ledger,
            )
        });
        let mut sources = Vec::new();
        for (i, row) in outcomes.into_iter().enumerate() {
            let [
                old_cold,
                old_thermal,
                old_metals,
                cold,
                thermal,
                all_metals,
                ..,
            ] = row;
            let [.., mixed, kind, expected, star_mass, star_metals] = row;
            self.ledger.mixed += u64::from(mixed > 0.0);
            let q = &mut self.gas.cells[i];
            q.tracers[0] = old_metals / MASS;
            q.tracers[1] = old_cold / MASS;
            if kind == 0.0 {
                self.ledger.refused += 1;
                continue;
            }
            let velocity = q.velocity();
            let mut mass = q.mass;
            let mut metals = all_metals - old_metals;
            if kind == 2.0 {
                mass -= star_mass / MASS;
                metals += star_metals;
                self.ledger.drawn += star_mass / MASS;
                self.bodies.push(Body {
                    id: self.next_name,
                    kind: Kind::Young,
                    mass: star_mass / MASS,
                    position: add(self.gas.sites[i], self.gas.mesh.shapes[i].center),
                    velocity,
                    metals: star_metals / MASS,
                    born: self.time,
                });
                self.next_name += 1;
            }
            self.ledger.exchanged += (thermal - old_thermal) / ENERGY;
            self.ledger.metals += metals / MASS;
            self.ledger.expected += expected / MASS;
            if stars.wind.is_some() && expected > 0.0 {
                sources.push((i, expected));
            }
            *q = Conserved {
                mass,
                momentum: scale(mass, velocity),
                energy: 0.5 * mass * dot(velocity, velocity) + thermal / ENERGY,
                tracers: [
                    all_metals / MASS,
                    cold / MASS,
                    q.tracers[OWED],
                    q.tracers[ENTROPY],
                ],
            };
        }
        // map_dealt_rows has gathered the outcomes in cell order. Each rank
        // applies the same paired source once to the reunited gas.
        if let Some((cells, bodies, next_name, ledger)) = opening
            && let Some(wind) = self.stars.as_mut().and_then(|stars| stars.wind.as_mut())
            && let Err(error) = wind.apply(&mut self.gas, &self.names, &sources)
        {
            self.gas.cells = cells;
            self.bodies.truncate(bodies);
            self.next_name = next_name;
            self.ledger = ledger;
            return Err(SystemError::Wind(error));
        }
        Ok(())
    }

    /// Moves all matter by `place` and changes its velocity by `speed`. The box stays.
    pub fn displace(&mut self, place: Vec3, speed: Vec3) -> Result<(), SystemError> {
        if self.carried.is_some() {
            return Err(SystemError::Field("displace the matter before it"));
        }
        for site in &mut self.gas.sites {
            *site = add(*site, place);
        }
        for q in &mut self.gas.cells {
            // Heat stays. The kinetic energy grows by v·dv + dv²/2 per mass.
            q.energy += dot(q.momentum, speed) + 0.5 * q.mass * dot(speed, speed);
            q.momentum = shift(q.momentum, q.mass, speed);
        }
        for body in &mut self.bodies {
            body.position = add(body.position, place);
            body.velocity = add(body.velocity, speed);
        }
        self.gas.remesh()?;
        self.attract()?;
        self.pace = self.gas.prepare().courant;
        Ok(())
    }

    /// Splits cells without a step in time, until none is too large for
    /// [`System::finest`], or at most one in 100,000. Those split in the next steps.
    /// Calls `watch` after every round and returns their number.
    pub fn refine(&mut self, mut watch: impl FnMut(usize, &Self)) -> Result<usize, SystemError> {
        for round in 0..400 {
            let before = self.ledger.split;
            self.adapt(false)?;
            self.attract()?;
            watch(round, self);
            if self.ledger.split - before <= self.gas.len() as u64 / 100_000 {
                self.pace = self.gas.prepare().courant;
                return Ok(round);
            }
        }
        Err(SystemError::Refinement)
    }

    /// Splits heavy cells and removes light ones.
    ///
    /// A removed cell gives its contents to its neighbours in proportion to the
    /// volume they gain. The parts of a split cell share its contents by their
    /// volumes. Their sites start well apart, which moves the faces to the
    /// neighbours, and the volume that changes its owner takes its contents along.
    /// The neighbourhoods of all removed and split cells are disjoint.
    fn adapt(&mut self, merging: bool) -> Result<(), SystemError> {
        let (count, wanted) = (self.gas.len(), self.settings.cell_mass);
        let mesh = &self.gas.mesh;
        let others = |cell: usize| {
            mesh.faces_of(cell).iter().filter_map(move |&index| {
                let face = &mesh.faces[index as usize];
                let other = if face.left as usize == cell {
                    face.right
                } else {
                    face.left
                };
                (other != crate::voronoi::WALL).then_some(other as usize)
            })
        };
        let volume = |cell: usize| mesh.shapes[cell].volume;
        let middle = scale(0.5, self.gas.domain.width);
        let largest = |cell: usize| {
            let place = sub(self.gas.center(cell), middle);
            self.finest
                .map_or(f64::INFINITY, |finest| finest.largest(place))
        };
        let (light, heavy): (Vec<_>, Vec<_>) = (0..count)
            .into_par_iter()
            .map(|cell| {
                let smallest = others(cell).map(volume).fold(f64::INFINITY, f64::min);
                let (mass, size) = (self.gas.cells[cell].mass, volume(cell));
                // The neighbours of a removed cell grow, and should not split again at once.
                let room = others(cell).map(largest).fold(largest(cell), f64::min);
                let light = merging
                    && mass < 0.5 * wanted
                    && size < 0.125 * room
                    && size < self.settings.largest_volume
                    && size < 4.0 * smallest;
                let heavy = mass > 2.0 * wanted || size > 10.0 * smallest || size > largest(cell);
                (light, heavy)
            })
            .unzip();
        let mut order: Vec<usize> = (0..count).filter(|&cell| light[cell]).collect();
        order.sort_by(|&a, &b| {
            let mass = |cell: usize| self.gas.cells[cell].mass;
            mass(a).total_cmp(&mass(b)).then(a.cmp(&b))
        });
        let mut busy = vec![false; count];
        let mut sites = self.gas.sites.clone();
        let mut added: Vec<(usize, Vec3, Vec<usize>)> = Vec::new();
        let mut halve = |cell: usize, busy: &mut [bool]| {
            let mut near: Vec<usize> = others(cell).collect();
            near.sort_unstable();
            near.dedup();
            if busy[cell] || near.iter().any(|&other| busy[other]) {
                return;
            }
            let name = self.names[cell] ^ self.steps.rotate_left(32);
            let away = self.gas.halves(cell, name);
            let middle = add(self.gas.sites[cell], mesh.shapes[cell].center);
            let place = self.gas.domain.wrap(add(middle, away));
            let back = self.gas.domain.wrap(sub(middle, away));
            if self.gas.domain.contains(place) && self.gas.domain.contains(back) {
                busy[cell] = true;
                near.iter().for_each(|&other| busy[other] = true);
                sites[cell] = back;
                added.push((cell, place, near));
            }
        };
        // A large cell has many neighbours, and one of them is nearly always busy.
        // So the largest cells of the finest region come first.
        if self.finest.is_some() {
            let excess = |cell: usize| volume(cell) / largest(cell);
            let mut order: Vec<_> = (0..count)
                .map(|cell| (excess(cell), cell))
                .filter(|(excess, _)| *excess > 1.0)
                .collect();
            order.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
            order.iter().for_each(|(_, cell)| halve(*cell, &mut busy));
        }
        let mut removed: Vec<(usize, Vec<usize>)> = Vec::new();
        for cell in order {
            let mut near: Vec<usize> = others(cell).collect();
            near.sort_unstable();
            near.dedup();
            if near.is_empty() || busy[cell] || near.iter().any(|&other| busy[other]) {
                continue;
            }
            busy[cell] = true;
            near.iter().for_each(|&other| busy[other] = true);
            removed.push((cell, near));
        }
        let rest = (0..count).filter(|&cell| heavy[cell]);
        rest.for_each(|cell| halve(cell, &mut busy));
        if removed.is_empty() && added.is_empty() {
            return Ok(());
        }
        let mut gone = vec![false; count];
        removed.iter().for_each(|(cell, _)| gone[*cell] = true);
        let mut place = vec![usize::MAX; count];
        let mut kept = Vec::with_capacity(count + added.len());
        for cell in (0..count).filter(|&cell| !gone[cell]) {
            place[cell] = kept.len();
            kept.push(sites[cell]);
        }
        kept.extend(added.iter().map(|(_, site, _)| *site));
        let next = crate::voronoi::Mesh::new(&kept, self.gas.domain).map_err(GasError::Mesh)?;

        let mut cells: Vec<Conserved> = (0..count)
            .filter(|&cell| !gone[cell])
            .map(|cell| self.gas.cells[cell])
            .collect();
        let mut names: Vec<u64> = (0..count)
            .filter(|&cell| !gone[cell])
            .map(|cell| self.names[cell])
            .collect();
        // Credits are source reservoirs attached to the sites. At an edit
        // they move in the same volume fractions as the gas integrals.
        let credits = self
            .stars
            .as_ref()
            .and_then(|stars| stars.wind.as_ref())
            .map(|wind| wind.credits_j.as_slice());
        // So does the energy that the magnetic field should have.
        let heat = self.carried.as_ref().and_then(|field| field.heat.as_ref());
        let reserves = credits
            .into_iter()
            .chain(heat.map(|heat| heat.energy.as_slice()));
        let mut reserves: Vec<(&[f64], Vec<f64>)> = reserves
            .map(|old| {
                let kept = (0..count).filter(|&i| !gone[i]).map(|i| old[i]);
                (old, kept.collect())
            })
            .collect();
        for (cell, near) in &removed {
            let gains: Vec<f64> = near
                .iter()
                .map(|&other| (next.shapes[place[other]].volume - volume(other)).max(0.0))
                .collect();
            let all: f64 = gains.iter().sum();
            let mut left = self.gas.cells[*cell];
            let mut remainders: Vec<f64> = reserves.iter().map(|(old, _)| old[*cell]).collect();
            for (&other, gain) in near.iter().zip(&gains) {
                let share = if all > 0.0 {
                    gain / all
                } else {
                    1.0 / near.len() as f64
                };
                let part = part_of(&self.gas.cells[*cell], share);
                join(&mut cells[place[other]], &part, 1.0);
                join(&mut left, &part, -1.0);
                for ((old, reserve), remainder) in reserves.iter_mut().zip(&mut remainders) {
                    let piece = (old[*cell] * share).min(*remainder);
                    reserve[place[other]] += piece;
                    *remainder -= piece;
                }
            }
            // Rounding.
            join(&mut cells[place[near[0]]], &left, 1.0);
            for ((_, reserve), remainder) in reserves.iter_mut().zip(remainders) {
                reserve[place[near[0]]] += remainder;
            }
        }
        for (k, (cell, _, near)) in added.iter().enumerate() {
            let (first, second) = (place[*cell], count - removed.len() + k);
            for &other in near {
                let gain = next.shapes[place[other]].volume - volume(other);
                let (giver, taker) = if gain > 0.0 {
                    (*cell, place[other])
                } else {
                    (other, first)
                };
                let share = gain.abs() / volume(giver);
                let part = part_of(&self.gas.cells[giver], share);
                join(&mut cells[place[giver]], &part, -1.0);
                join(&mut cells[taker], &part, 1.0);
                for (old, reserve) in &mut reserves {
                    let piece = (old[giver] * share).min(reserve[place[giver]]);
                    reserve[place[giver]] -= piece;
                    reserve[taker] += piece;
                }
            }
            let (a, b) = (next.shapes[first].volume, next.shapes[second].volume);
            let whole = cells[first];
            let part = part_of(&whole, b / (a + b));
            join(&mut cells[first], &part, -1.0);
            cells.push(part);
            for (_, reserve) in &mut reserves {
                let piece = reserve[first] * (b / (a + b));
                reserve[first] -= piece;
                reserve.push(piece);
            }
            names.push(self.next_name);
            self.next_name += 1;
        }
        // The mass changed its place, and gravity did not pay for it.
        let middle = |cell: usize| self.gas.center(cell);
        let removed = removed.iter().map(|(cell, near)| (*cell, near, None));
        let halved = added.iter().enumerate();
        let halved =
            halved.map(|(k, (cell, _, near))| (*cell, near, Some(names.len() - added.len() + k)));
        for (cell, near, second) in removed.chain(halved) {
            // Depth of a place below the middle of the cell that split or left.
            let (origin, pull) = (middle(cell), self.pull[cell]);
            let depth = |other: usize| {
                let mean = scale(0.5, add(pull, self.pull[other]));
                dot(mean, sub(middle(other), origin))
            };
            let mut work = 0.0;
            let mut members = Vec::with_capacity(near.len() + 2);
            for &other in near {
                let new = place[other];
                let old = depth(other);
                let center = add(kept[new], next.shapes[new].center);
                let deeper = dot(self.pull[other], sub(center, middle(other)));
                work += cells[new].mass * (old + deeper) - self.gas.cells[other].mass * old;
                members.push(new);
            }
            for new in second.into_iter().flat_map(|second| [place[cell], second]) {
                let center = add(kept[new], next.shapes[new].center);
                work += cells[new].mass * dot(pull, sub(center, origin));
                members.push(new);
            }
            let mass: f64 = members.iter().map(|&new| cells[new].mass).sum();
            for new in members {
                cells[new].tracers[OWED] += work * cells[new].mass / mass;
            }
        }
        self.ledger.split += added.len() as u64;
        self.ledger.merged += gone.iter().filter(|gone| **gone).count() as u64;
        let mut reserves: Vec<_> = reserves.into_iter().map(|(_, new)| new).collect();
        if let Some(heat) = self.carried.as_mut().and_then(|field| field.heat.as_mut())
            && let Some(energy) = reserves.pop()
        {
            heat.energy = energy;
        }
        if let (Some(wind), Some(credits)) = (self.wind_mut(), reserves.pop()) {
            wind.credits_j = credits;
        }
        if let Some(field) = &mut self.carried {
            // The old cell from which each new one takes the potential.
            let source = (0..count).filter(|&cell| !gone[cell]);
            let source = source.chain(added.iter().map(|(cell, ..)| *cell));
            let centers = kept.iter().zip(&next.shapes);
            let centers = centers.map(|(site, shape)| add(*site, shape.center));
            let places: Vec<_> = source.zip(centers).collect();
            field
                .remap(&self.gas, &places)
                .map_err(SystemError::Field)?;
        }
        self.names = names;
        self.gas.sites = kept;
        self.gas.cells = cells;
        self.gas.mesh = next;
        Ok(())
    }

    /// Sums over all matter. The bodies must be united.
    pub fn totals(&self) -> Totals {
        let mut t = Totals {
            potential: self.potential,
            ..Totals::default()
        };
        for q in &self.gas.cells {
            t.kinetic += 0.5 * dot(q.momentum, q.momentum) / q.mass;
            t.thermal += q.thermal();
            t.gas += q.mass;
            t.metals += q.tracers[0];
            t.owed += q.tracers[OWED];
            t.momentum = add(t.momentum, q.momentum);
            t.momenta += norm(q.momentum);
        }
        for body in self.bodies() {
            t.kinetic += 0.5 * body.mass * dot(body.velocity, body.velocity);
            t.bodies += body.mass;
            t.metals += body.metals;
            t.momentum = shift(t.momentum, body.mass, body.velocity);
            t.momenta += body.mass * norm(body.velocity);
        }
        t
    }
}

/// Gives a cell the work of gravity that it is still owed.
///
/// In cold, fast gas the work of a single step is mostly noise, and can be
/// larger than the thermal energy. A cell therefore gains or loses at most
/// half of its thermal energy above the floor. The rest stays with the gas:
/// later noise cancels it, or heat pays for it.
pub(crate) fn settle(floor: [f64; 2], cell: &mut Conserved) {
    let most = 0.5 * (cell.thermal() - least(floor, cell)).max(0.0);
    let paid = cell.tracers[OWED].clamp(-most, most);
    cell.energy += paid;
    cell.tracers[OWED] -= paid;
}

pub(crate) fn part_of(q: &Conserved, part: f64) -> Conserved {
    Conserved {
        mass: part * q.mass,
        momentum: scale(part, q.momentum),
        energy: part * q.energy,
        tracers: q.tracers.map(|tracer| part * tracer),
    }
}

pub(crate) fn join(q: &mut Conserved, other: &Conserved, sign: f64) {
    q.mass += sign * other.mass;
    q.momentum = shift(q.momentum, sign, other.momentum);
    q.energy += sign * other.energy;
    for (tracer, change) in q.tracers.iter_mut().zip(other.tracers) {
        *tracer += sign * change;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gas_pays_only_with_heat_above_the_floor() {
        // Mass 2, half of it in clouds, thermal energy 4 and kinetic energy 9.
        let cell = |owed: f64| Conserved {
            mass: 2.0,
            momentum: [6.0, 0.0, 0.0],
            energy: 13.0,
            tracers: [0.0, 1.0, owed, 0.0],
        };
        let after = |floor: [f64; 2], owed: f64| {
            let mut cell = cell(owed);
            settle(floor, &mut cell);
            (cell.thermal(), cell.tracers[OWED])
        };
        // The floor is 2, so one unit may change.
        assert_eq!(after([1.5, 0.5], -0.25), (3.75, 0.0));
        assert_eq!(after([1.5, 0.5], -5.0), (3.0, -4.0));
        assert_eq!(after([1.5, 0.5], 5.0), (5.0, 4.0));
        // Gas at the floor or below keeps its debt.
        assert_eq!(after([3.0, 1.0], -5.0), (4.0, -5.0));
        assert_eq!(after([4.0, 1.0], -5.0), (4.0, -5.0));
    }

    /// Cells in a flat region shrink to the wanted size and stay so while the gas moves.
    /// Mass, momentum and energy do not change by it.
    #[test]
    fn the_finest_region_keeps_its_small_cells() {
        use crate::{
            gas::{Motion, Primitive, TRACERS},
            voronoi::Domain,
        };
        let sites: Vec<Vec3> = (0..1000_u64)
            .map(|i| {
                let bump = |k: u64| (i * 7919 + k * 104_729) as f64 * 0.618_034 % 1.0;
                let place = [i % 10, i / 10 % 10, i / 100];
                std::array::from_fn(|k| (place[k] as f64 + 0.25 + 0.5 * bump(k as u64)) / 10.0)
            })
            .collect();
        let state = |x: Vec3| Primitive {
            density: 1.0 + x[0],
            velocity: [0.5 - x[1], x[0] - 0.5, 0.1],
            pressure: 1.0,
            tracers: [0.0; TRACERS],
        };
        let gas = Gas::new(
            Domain::cube(1.0, false),
            5.0 / 3.0,
            Motion::Flow,
            sites,
            state,
        );
        let settings = Settings {
            gravity: 1e-6,
            softening: 0.1,
            opening: 0.5,
            lanes: 16,
            courant: 0.3,
            gas_steps: 1,
            fall: 0.025,
            longest_step: 0.01,
            cell_mass: 1.5e-3,
            largest_volume: 1.0,
        };
        let mut system = System::new(settings, None, gas.unwrap(), Vec::new()).unwrap();
        let finest = Finest {
            radius: 0.35,
            height: 0.12,
            volume: 0.05_f64.powi(3),
            growth: 0.5,
        };
        assert_eq!(finest.largest([0.2, 0.2, -0.05]), finest.volume);
        for place in [[0.0, 0.0, -0.32], [0.33, 0.44, 0.0]] {
            assert!((finest.largest(place).cbrt() - 0.05 - 0.5 * 0.2).abs() < 1e-12);
        }
        system.finest = Some(finest);
        // Volume over its limit, at most, where that is not above the given one.
        let largest = |system: &System, limit: f64| {
            let mesh = &system.gas.mesh;
            (0..mesh.len())
                .map(|i| (i, finest.largest(system.gas.center(i).map(|x| x - 0.5))))
                .filter(|(_, wanted)| *wanted <= limit)
                .map(|(i, wanted)| mesh.shapes[i].volume / wanted)
                .fold(0.0, f64::max)
        };
        let before = system.totals();
        assert!(largest(&system, finest.volume) > 4.0);
        let heat = |system: &System, i: usize| system.gas.cells[i].thermal();
        let warm = heat(&system, 7);
        let place = [0.01, -0.02, 0.004];
        system.displace(place, [0.3, 0.0, -0.2]).unwrap();
        assert!((heat(&system, 7) / warm - 1.0).abs() < 1e-12);
        let moved = sub(system.totals().momentum, before.momentum);
        assert!(norm(sub(moved, scale(before.gas, [0.3, 0.0, -0.2]))) < 1e-12);
        system
            .displace(scale(-1.0, place), [-0.3, 0.0, 0.2])
            .unwrap();
        let rounds = system.refine(|_, _| ()).unwrap();
        assert!(
            rounds > 2 && largest(&system, f64::INFINITY) <= 1.0,
            "{rounds}"
        );
        let after = system.totals();
        let heat = |t: &Totals| t.thermal + t.kinetic;
        assert!((after.gas / before.gas - 1.0).abs() < 1e-12);
        assert!((heat(&after) / heat(&before) - 1.0).abs() < 1e-12);
        assert!(norm(sub(after.momentum, before.momentum)) < 1e-12 * before.momenta);
        let count = system.gas.len();
        for _ in 0..20 {
            system.step(1.0).unwrap();
        }
        let (grown, most) = (
            system.gas.len() as f64 / count as f64,
            largest(&system, finest.volume),
        );
        println!("{rounds} rounds, {count} cells, {grown:.3} later, largest {most:.3}");
        assert!(
            most < 1.25 && (0.8..1.25).contains(&grown),
            "{most} {grown}"
        );
    }
}
