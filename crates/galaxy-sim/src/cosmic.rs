//! Gas and dark matter in a periodic box of an expanding universe.
//!
//! Positions x are comoving. The velocity is u = a² dx/dt, the momentum per
//! mass that `cosmology` uses, and the clock is s with ds = dt / a². Densities
//! are masses per comoving volume and thermal energies are a² times physical
//! ones. For a gas with γ = 5/3 the expansion then drops out of the equations
//! of the gas (Martel & Shapiro 1998, MNRAS 297, 467), so [`Gas`] solves them
//! as they are. Gravity pulls with du/dt = g / a, where g is the acceleration
//! in the comoving box.
//!
//! [`Universe::carry`] adds a magnetic field. The comoving field a² B follows the gas on the
//! clock s as it does without expansion. Its pressure in these units is a (a² B)² / 2, so the
//! field that [`Carried`] holds here is √a times the comoving one, or a^2.5 B.
//!
//! [`Universe::enable_stars`] adds the opt-in single-process G3 source.
//! [`Universe::enable_divided_stars`] adds thermal-only G3 to a divided box.
//! [`Universe::enable_k08`] and [`Universe::enable_divided_k08`] add
//! one gas-funded central black hole on their respective layouts.
//! See `docs/galaxy/COSMIC_STARS.md` for units, splitting and restart.

use crate::{
    gas::{Gas, GasError, OWED},
    magnetic::carried::{Carried, Fits, Pushes},
    vector::{Vec3, dot, scale, shift},
};
use cosmology::{
    ComovingParticle, DistributedTreePm, EntityId, FlatLambdaCdm, Multipole, ParticleId,
    ParticleMesh,
};
use mhd_parallel::{
    layout::LocalLayout,
    peers::{self, PeerLayout, Peers, current, exchange_sized, noted, ordered, range, share},
    reduction::Reductions,
};
use rayon::prelude::*;
use std::num::NonZeroUsize;

mod adapt;
mod block_clock;
mod field;
pub use field::StellarField;
mod order;
mod particle_clock;
pub use particle_clock::{GravityClock, ParticleStepReport};
mod returns;
mod seed;
pub(crate) use order::hilbert;
mod stars;
mod thermal;
pub use galaxy_ism::radiation::{Background, Before};
pub use stars::k08::{BlackHole, HoleBudget, K08, K08Config, K08Sample};
pub use stars::{SourceBudget, Star, StarConfig, StellarSources};
pub use thermal::{PressureMatch, ThermalHistory};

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

impl Accuracy {
    // These controls can change the number or order of collectives in the
    // flow or gravity solves. Compare them before entering either kernel.
    fn matches(self, background: FlatLambdaCdm, gas: &Gas, clock: &[f64]) -> bool {
        if current().is_none_or(|p| p.size() == 1) {
            return true;
        }
        let mut controls = vec![
            self.mesh as f64,
            self.softening,
            self.opening,
            self.longest,
            self.fall,
            self.courant,
            f64::from(self.gas_steps),
            self.cool,
            background.hubble(1.0).unwrap_or(f64::NAN),
            background.mean_density_today(),
            background.gravitational_constant(),
            gas.count() as f64,
            gas.gamma,
            f64::from(gas.motion as u8),
            f64::from(gas.part().is_some()),
            gas.domain.shear.rate,
            gas.domain.shear.moved,
            gas.faint,
        ];
        controls.extend(gas.domain.width);
        controls.extend(gas.domain.periodic.map(f64::from));
        controls.extend(gas.floor);
        controls.extend_from_slice(clock);
        peers::alike(&controls)
    }
}

// Which opening kicks and drifts have already been supplied. In the
// all-particle case the updated orbits live inside the private G3 trial.
enum Drift {
    Shared,
    Dark(Vec<Dark>),
    Particles,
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
    /// A shared checkpoint could not be opened, read, written or published.
    Checkpoint(std::io::ErrorKind),
    Gravity(String),
    Source {
        cell: usize,
        error: galaxy_ism::IsmError,
    },
    Wind(galaxy_ism::IsmError),
    BlackHole(&'static str),
    /// The magnetic field cannot be followed.
    Field(&'static str),
    /// The box is not a periodic cube, or γ is not 5/3.
    Setup(&'static str),
}

impl std::fmt::Display for CosmicError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gas(error) => error.fmt(formatter),
            Self::Checkpoint(kind) => write!(formatter, "checkpoint I/O: {kind}"),
            Self::Gravity(error) => write!(formatter, "gravity: {error}"),
            Self::Source { cell, error } => write!(formatter, "source in cell {cell}: {error}"),
            Self::Wind(error) => write!(formatter, "stellar wind: {error}"),
            Self::BlackHole(error) => write!(formatter, "black hole: {error}"),
            Self::Field(error) => write!(formatter, "magnetic field: {error}"),
            Self::Setup(what) => write!(formatter, "setup: {what}"),
        }
    }
}

impl std::error::Error for CosmicError {}

impl From<std::io::Error> for CosmicError {
    fn from(error: std::io::Error) -> Self {
        Self::Checkpoint(error.kind())
    }
}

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
    /// Gas, dark matter, stars and any central black hole.
    pub kinetic: f64,
    /// Of the comoving box, without the factor a.
    pub potential: f64,
}

/// All matter of the box.
#[derive(Clone)]
pub struct Universe {
    pub background: FlatLambdaCdm,
    pub accuracy: Accuracy,
    pub gas: Gas,
    pub dark: Vec<Dark>,
    sources: Option<Box<StellarSources>>,
    /// A magnetic field in the units of this module, see [`Universe::carry`].
    carried: Option<Carried>,
    /// Persistent labels of the owned magnetic gas rows, in the current curve order.
    field_ids: Option<Vec<u32>>,
    /// The only permitted gravity schedule for an attached divided field.
    field_clock: GravityClock,
    /// Scale factor.
    pub a: f64,
    pub steps: u64,
    /// Steps of the gas that were refused and repeated with half the length.
    pub repeated: u64,
    /// Cells with less mass than this are joined to their neighbours after a step.
    /// Zero keeps all cells. Only for an undivided box without stars. Restart files
    /// do not hold it.
    pub lightest: f64,
    /// Cells with more mass than this are split in two after a step, with the same
    /// restrictions. It must be more than twice [`Universe::lightest`].
    pub heaviest: f64,
    /// Cells joined to their neighbours so far.
    pub merged: u64,
    /// Cells split so far.
    pub split: u64,
    /// Integral of a dW, where W is the potential energy of the comoving box.
    /// With stars, also account for the scaled source and binding changes
    /// in [`SourceBudget`] and [`HoleBudget`].
    pub released: f64,
    /// Smallest cell size over signal speed at the last step of the gas.
    pace: f64,
    /// g of the own cells, then dark matter, stars in birth order and the hole.
    pull: Vec<Vec3>,
    potential: f64,
    /// Scale factor for which `potential` was found.
    weighed: f64,
    /// For each owned gravity row, the rank that found it and the work it took.
    /// The replicated hole contributes one work entry on rank zero only.
    loads: Vec<(usize, f64)>,
    /// The number of all particles of dark matter, if the processes divide the box.
    /// Each then holds those of [`range`].
    divided: Option<usize>,
}

/// What gravity finds for all matter, in the order of [`Universe::pull`].
struct Found {
    pull: Vec<Vec3>,
    loads: Vec<(usize, f64)>,
    /// Potential energy of the comoving box without the factor a.
    potential: Option<f64>,
    /// Minimum of the specific TreePM potential in the requested seed region.
    seed_site: Option<Vec3>,
}

fn failed(error: cosmology::Error) -> String {
    error.to_string()
}

/// The matter whose names are in the [`range`] of this process, in their order.
/// The rounding of the sums on the mesh depends on this order.
fn by_name(
    peers: &dyn Peers,
    own: &[ComovingParticle],
    count: usize,
) -> Result<Vec<ComovingParticle>, String> {
    let (rank, size) = (peers.rank(), peers.size());
    let name = |p: &ComovingParticle| p.id().entity().counter() as usize;
    let mine = range(rank, size, count);
    let mut out = vec![Vec::new(); size];
    let mut rows: Vec<_> = own
        .iter()
        .filter(|p| mine.contains(&name(p)))
        .copied()
        .collect();
    for p in own.iter().filter(|p| !mine.contains(&name(p))) {
        let row = &mut out[((name(p) + 1) * size - 1) / count];
        row.extend([name(p) as f64, p.mass()]);
        row.extend(p.position());
    }
    for words in exchange_sized(peers, out)? {
        for row in words.as_chunks::<5>().0 {
            let id = ParticleId::new(EntityId::new(0, row[0] as u64));
            let position = [row[2], row[3], row[4]];
            let p = ComovingParticle::from_canonical_momentum(id, row[1], position, [0.0; 3]);
            rows.push(p.map_err(failed)?);
        }
    }
    rows.par_sort_unstable_by_key(name);
    Ok(rows)
}

impl Universe {
    pub fn new(
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        a: f64,
        gas: Gas,
        dark: Vec<Dark>,
    ) -> Result<Self, CosmicError> {
        Self::with(background, accuracy, a, gas, dark, None, None)
    }

    fn with(
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        a: f64,
        mut gas: Gas,
        dark: Vec<Dark>,
        divided: Option<usize>,
        sources: Option<Box<StellarSources>>,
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
        if let Some(model) = &sources {
            model.check_enriched(&gas, a)?;
        }
        let pace = gas.prepare().courant;
        let mut universe = Self {
            background,
            accuracy,
            gas,
            dark,
            sources,
            carried: None,
            field_ids: None,
            field_clock: GravityClock::Shared,
            a,
            steps: 0,
            repeated: 0,
            lightest: 0.0,
            heaviest: 0.0,
            merged: 0,
            split: 0,
            released: 0.0,
            pace,
            pull: Vec::new(),
            potential: 0.0,
            weighed: a,
            loads: Vec::new(),
            divided,
        };
        universe.attract(true)?;
        universe.released = 0.0;
        Ok(universe)
    }

    /// A box that the current peers divide. Each gives [`Gas::divided`] and its
    /// [`range`] of the `count` particles of dark matter. All methods are then
    /// called by all processes together, and give what one process alone would find.
    pub fn divided(
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        a: f64,
        gas: Gas,
        dark: Vec<Dark>,
        count: usize,
    ) -> Result<Self, CosmicError> {
        let peers = current().ok_or(CosmicError::Setup("no peers divide the box"))?;
        let own = range(peers.rank(), peers.size(), count).len() == dark.len();
        if !peers::agree(own && gas.part().is_some()) {
            return Err(CosmicError::Setup("wrong parts of a divided box"));
        }
        if !accuracy.matches(background, &gas, &[a, count as f64]) {
            return Err(CosmicError::Setup(
                "different divided box controls across ranks",
            ));
        }
        Self::with(background, accuracy, a, gas, dark, Some(count), None)
    }

    /// Finds g at the present positions, and with `weigh` the potential energy.
    fn gravity(&self, weigh: bool) -> Result<Found, CosmicError> {
        let seed = self
            .k08()
            .filter(|model| weigh && model.hole.is_none() && self.a >= model.config.seed_a);
        self.gravity_for(weigh, seed)
    }

    fn gravity_for(&self, weigh: bool, seed: Option<&K08>) -> Result<Found, CosmicError> {
        let found = if let Some(dark) = self.divided {
            self.solve_own(dark, weigh, seed)
        } else if let Some(peers) = current().filter(|peers| peers.size() > 1) {
            self.solve(&PeerLayout::new(peers.clone()), weigh, seed, |own| {
                share(&*peers, own.into_flattened())
            })
        } else {
            let threads = NonZeroUsize::new(rayon::current_num_threads());
            let layout = LocalLayout(threads.unwrap_or(NonZeroUsize::MIN));
            self.solve(&layout, weigh, seed, |own| Ok(vec![own.into_flattened()]))
        };
        found.map_err(CosmicError::Gravity)
    }

    fn mesh(&self) -> Result<ParticleMesh, String> {
        let s = &self.accuracy;
        let width = self.gas.domain.width[0];
        ParticleMesh::gaussian_split_tsc(s.mesh, width, s.softening).map_err(failed)
    }

    fn split(&self) -> Result<ParticleMesh, String> {
        let mesh = self.mesh()?.with_short_cutoff(6.0);
        mesh.and_then(|mesh| mesh.with_octree(self.accuracy.opening, Multipole::Quadrupole))
            .map_err(failed)
    }

    /// Gravity of a divided box with `dark` particles of dark matter in all. Every
    /// process gives its own matter and receives only its own rows.
    fn solve_own(&self, dark: usize, weigh: bool, seed: Option<&K08>) -> Result<Found, String> {
        let peers = current().ok_or("a divided box needs its peers")?;
        let (rank, size) = (peers.rank(), peers.size());
        let layout = PeerLayout::new(peers.clone());
        let gas = &self.gas;
        let part = gas.part().ok_or("the gas is not divided")?;
        let (cells, own) = (gas.count(), gas.own());
        let mine = range(rank, size, dark);
        let stars = self.stars();
        // The hole is integrated identically on every rank. Rank zero
        // alone supplies its mass to gravity, after the last live star.
        let hole = self.black_hole();
        let hole_name = cells + dark + self.sources().map_or(0, StellarSources::star_count);
        let all = hole_name + usize::from(hole.is_some());
        let matter = |k: usize| -> Result<ComovingParticle, String> {
            let (name, mass, position) = match k.checked_sub(own.len()) {
                None => {
                    let cell = own.start + k;
                    (gas.name(cell), gas.cells[cell].mass, gas.home(cell))
                }
                Some(k) if k < self.dark.len() => {
                    let p = &self.dark[k];
                    (cells + mine.start + k, p.mass, p.position)
                }
                Some(k) if k == self.dark.len() + stars.len() => {
                    let p = hole.ok_or("missing sink for the final gravity row")?;
                    (hole_name, p.mass, p.position)
                }
                Some(k) => {
                    let p = &stars[k - self.dark.len()];
                    (p.id.entity().counter() as usize, p.mass, p.position)
                }
            };
            let id = ParticleId::new(EntityId::new(0, name as u64));
            ComovingParticle::from_canonical_momentum(id, mass, position, [0.0; 3]).map_err(failed)
        };
        let count =
            own.len() + self.dark.len() + stars.len() + usize::from(rank == 0 && hole.is_some());
        let matter: Result<Vec<_>, _> = (0..count).into_par_iter().map(matter).collect();
        let split = self.split();
        if !peers::agree(matter.is_ok() && split.is_ok()) {
            return Err(matter
                .err()
                .or_else(|| split.err())
                .unwrap_or_else(|| "another process failed".into()));
        }
        let matter = matter?;
        let split = split?;
        // TreePM requires the same work mode everywhere. If a rank can
        // own no matter, an empty load vector is valid work on that rank.
        let reuse = if dark < size {
            peers::agree(self.loads.len() == count)
        } else {
            !self.loads.is_empty()
        };
        let field = noted("gravity", || {
            let (matter, a) = (matter.clone(), self.a);
            let work: Vec<_> = self.loads.iter().map(|load| load.1).collect();
            let work = reuse.then_some(&work[..]);
            let background = self.background;
            if weigh {
                DistributedTreePm::weighed(&layout, background, split, a, matter, work)
            } else if let Some(work) = work {
                DistributedTreePm::with_work(&layout, background, split, a, matter, work)
            } else {
                DistributedTreePm::new(&layout, background, split, a, matter)
            }
        })?;
        let spent = field.seconds();
        // Without known loads the first partition follows particle counts.
        // The default policy then repartitions and walks again.
        let kernels = if !reuse {
            ["first walks", "first waits"]
        } else {
            ["tree walk", "tree wait"]
        };
        for (kernel, seconds) in [
            ("tree order", spent.decompose),
            ("tree build", spent.build),
            (kernels[0], spent.walk),
            (kernels[1], spent.wait),
            ("gravity mesh", spent.mesh),
        ] {
            peers.record(kernel, seconds);
        }
        // A failed local field still participates in the exchange and the
        // common acceptance vote. Its missing rows cannot be committed.
        let forces = field.forces();
        let local = forces.as_deref().unwrap_or_default();
        let mut out = vec![Vec::new(); size];
        for ((particle, force), works) in field.particles().zip(local).zip(field.works()) {
            let name = particle.id().entity().counter() as usize;
            let owner = match name.checked_sub(cells) {
                None => part.bounds().partition_point(|&first| first <= name) - 1,
                // The inverse of `range`.
                Some(k) if k < dark => ((k + 1) * size - 1) / dark,
                Some(_) if name == hole_name => 0,
                // Round-robin by global birth order. Old stars never migrate.
                Some(k) => (k - dark) % size,
            };
            out[owner].push(name as f64);
            out[owner].extend(force);
            out[owner].push(works[0]);
        }
        let home = std::mem::take(&mut out[rank]);
        let mut rows = noted("gravity messages", || exchange_sized(&*peers, out))?;
        rows[rank] = home;
        let returns::Forces { mut pull, loads } = returns::Catalogue {
            bounds: part.bounds(),
            dark,
            stars: hole_name - cells - dark,
            hole: hole.is_some(),
        }
        .receive(rank, &rows, count, forces.is_ok())?;
        if hole.is_some() {
            if rank != 0 {
                pull.push([0.0; 3]);
            }
            layout.broadcast_row(0, pull.last_mut().expect("the sink follows the stars"));
        }
        let mut seed_site = None;
        let potential = if weigh {
            Some(noted("gravity energy", || {
                let near = field.short_potential()?;
                let [short] = ordered(&*peers, [0.0], |[sum]| {
                    let rows = field.particles().zip(&near);
                    [rows.fold(sum, |sum, (p, near)| sum + p.mass() * near)]
                })?;
                let matter = by_name(&*peers, &matter, all)?;
                let constant = self.background.gravitational_constant();
                let mesh = self.mesh()?;
                let long = if let Some(model) = seed {
                    let (long, mut specific) =
                        mesh.distributed_mesh_potentials(&layout, &matter, constant)?;
                    seed::add_short(&*peers, all, &mut specific, field.particles().zip(near))?;
                    seed_site = Some(
                        seed::Aperture {
                            domain: gas.domain,
                            anchor: cells + model.config.anchor,
                            radius: model.config.radius(self.a),
                            count: all,
                        }
                        .minimum(&layout, &matter, &specific)?,
                    );
                    long
                } else {
                    mesh.distributed_mesh_energy(&layout, &matter, constant)?
                };
                Ok::<_, String>(long.binding() + 0.5 * short)
            })?)
        } else {
            None
        };
        Ok(Found {
            pull,
            loads,
            potential,
            seed_site,
        })
    }

    /// `all` collects what every rank found, in the order of the ranks.
    fn solve<L: Reductions>(
        &self,
        layout: &L,
        weigh: bool,
        seed: Option<&K08>,
        all: impl FnOnce(Vec<[f64; 6]>) -> Result<Vec<Vec<f64>>, String>,
    ) -> Result<Found, String> {
        let gas = &self.gas;
        let stars = self.stars();
        let hole = self.black_hole();
        let count = gas.len() + self.dark.len() + stars.len() + usize::from(hole.is_some());
        let point = |k: usize| match k.checked_sub(self.dark.len()) {
            None => (self.dark[k].mass, self.dark[k].position),
            Some(j) if j == stars.len() => {
                let bh = hole.expect("last gravity row is the central black hole");
                (bh.mass, bh.position)
            }
            Some(j) => (stars[j].mass, stars[j].position),
        };
        let matter = |which: &[usize]| -> Result<Vec<ComovingParticle>, String> {
            which
                .par_iter()
                .map(|&i| {
                    let (mass, position) = match i.checked_sub(gas.len()) {
                        None => (gas.cells[i].mass, gas.home(i)),
                        Some(k) => point(k),
                    };
                    let id = ParticleId::new(EntityId::new(0, i as u64));
                    ComovingParticle::from_canonical_momentum(id, mass, position, [0.0; 3])
                })
                .collect::<Result<_, _>>()
                .map_err(failed)
        };
        let split = self.split()?;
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
                let mass = match i.checked_sub(gas.len()) {
                    None => gas.cells[i].mass,
                    Some(k) => point(k).0,
                };
                short += mass * row[4];
                loads[i] = (rank, row[5]);
            }
        }
        if found.iter().map(Vec::len).sum::<usize>() != 6 * count {
            return Err("the ranks lost particles".into());
        }
        // The short part has no energy without its mesh part.
        let mut seed_site = None;
        let potential = weigh.then(|| {
            let constant = self.background.gravitational_constant();
            let all = matter(&(0..count).collect::<Vec<_>>())?;
            let long = noted("gravity energy", || {
                let mesh = self.mesh()?;
                mesh.mesh_energy(&all, constant).map_err(failed)
            });
            let long = long?;
            let energy = long.pairs() + 0.5 * short;
            if let Some(model) = seed {
                // The short potentials are in owner order, the mesh in input
                // order. Both omit the self term and already contain G.
                let mut potentials = long.potential;
                for row in found.iter().flat_map(|words| words.as_chunks::<6>().0) {
                    potentials[row[0] as usize] += row[4];
                }
                seed_site = Some(model.minimum(self, &all, &potentials)?);
            }
            Ok::<_, String>(energy)
        });
        let potential = potential.transpose()?;
        Ok(Found {
            pull,
            loads,
            potential,
            seed_site,
        })
    }

    /// Finds g at the present positions, and with `weigh` the potential energy.
    fn attract(&mut self, weigh: bool) -> Result<Option<Vec3>, CosmicError> {
        let found = self.gravity(weigh)?;
        (self.pull, self.loads) = (found.pull, found.loads);
        if let Some(potential) = found.potential {
            self.account(potential);
        }
        Ok(found.seed_site)
    }

    /// Takes over the potential energy at the present scale factor.
    fn account(&mut self, potential: f64) {
        self.released = self.released_with(potential);
        (self.potential, self.weighed) = (potential, self.a);
    }

    fn released_with(&self, potential: f64) -> f64 {
        self.released + 0.5 * (self.weighed + self.a) * (potential - self.potential)
    }

    /// What [`Universe::released`] would be after [`Universe::weigh`]. Nothing
    /// changes, so a program may call this at times that depend on its speed.
    pub fn released_now(&self) -> Result<f64, CosmicError> {
        if self.weighed < self.a
            && let Some(potential) = self.gravity(true)?.potential
        {
            return Ok(self.released_with(potential));
        }
        Ok(self.released)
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

    fn owned_hole(&self) -> Option<&BlackHole> {
        self.black_hole()
            .filter(|_| self.divided.is_none() || current().is_some_and(|p| p.rank() == 0))
    }

    /// Thermal, owed and kinetic energy now. The potential energy is that of the
    /// last [`Universe::weigh`].
    pub fn energy(&self) -> Energy {
        let mut energy = Energy {
            potential: self.potential,
            ..Energy::default()
        };
        let cells = &self.gas.cells[self.gas.own()];
        let gas = self.sum([0.0; 3], |sums| {
            cells.iter().fold(sums, |[thermal, owed, kinetic], cell| {
                [
                    thermal + cell.thermal(),
                    owed + cell.tracers[OWED],
                    kinetic + (cell.energy - cell.thermal()),
                ]
            })
        });
        let [kinetic] = self.sum([gas[2]], |[sum]| {
            let parts = self
                .dark
                .iter()
                .map(|p| (p.mass, p.velocity))
                .chain(self.stars().iter().map(|p| (p.mass, p.velocity)))
                .chain(self.owned_hole().map(|p| (p.mass, p.velocity)));
            let parts = parts.map(|(mass, v)| 0.5 * mass * dot(v, v));
            [parts.fold(sum, |sum, part| sum + part)]
        });
        (energy.thermal, energy.owed, energy.kinetic) = (gas[0], gas[1], kinetic);
        energy
    }

    /// Adds in the order of all matter, which the processes may have divided.
    fn sum<const N: usize>(
        &self,
        start: [f64; N],
        work: impl FnOnce([f64; N]) -> [f64; N],
    ) -> [f64; N] {
        match current().filter(|_| self.divided.is_some()) {
            Some(peers) => ordered(&*peers, start, work)
                .unwrap_or_else(|error| panic!("lost contact: {error}")),
            None => work(start),
        }
    }

    /// Total canonical momentum of all matter, and the sum of its sizes.
    pub fn momentum(&self) -> (Vec3, f64) {
        let add = |[x, y, z, size]: [f64; 4], p: Vec3| {
            let [x, y, z] = shift([x, y, z], 1.0, p);
            [x, y, z, size + dot(p, p).sqrt()]
        };
        let cells = self.gas.cells[self.gas.own()].iter();
        let sums = self.sum([0.0; 4], |sums| {
            cells.map(|cell| cell.momentum).fold(sums, add)
        });
        let [x, y, z, size] = self.sum(sums, |sums| {
            let dark = self.dark.iter().map(|p| scale(p.mass, p.velocity));
            let stars = self.stars().iter().map(|p| scale(p.mass, p.velocity));
            let hole = self.owned_hole().map(|p| scale(p.mass, p.velocity));
            dark.chain(stars).chain(hole).fold(sums, add)
        });
        ([x, y, z], size)
    }

    /// The least, the largest and the sum of the masses of all cells.
    pub fn cell_masses(&self) -> [f64; 3] {
        let masses = || self.gas.cells[self.gas.own()].iter().map(|cell| cell.mass);
        let mut ends = [
            masses().map(|mass| -mass).fold(f64::NEG_INFINITY, f64::max),
            masses().fold(0.0, f64::max),
        ];
        self.most(&mut ends);
        let [sum] = self.sum([0.0], |[sum]| [masses().fold(sum, |sum, mass| sum + mass)]);
        [-ends[0], ends[1], sum]
    }

    /// The largest values of all processes that divide the box.
    fn most(&self, values: &mut [f64]) {
        if let Some(peers) = current().filter(|_| self.divided.is_some()) {
            let done = peers.most(values);
            done.unwrap_or_else(|error| panic!("lost contact: {error}"));
        }
    }

    /// The number of all particles of dark matter.
    pub fn particles(&self) -> usize {
        self.divided.unwrap_or(self.dark.len())
    }

    /// Accelerations g of the own cells, then dark matter, stars and any hole.
    /// The final hole acceleration is the same on every participating rank.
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
            .reduce(|| 0.0, f64::max);
        let mut strongest = [strongest];
        self.most(&mut strongest);
        let strongest = strongest[0].sqrt();
        // The physical acceleration is g / a² and the softening a times as long.
        let fall = expansion * (2.0 * s.fall * s.softening * self.a.powi(3) / strongest).sqrt();
        let flow = f64::from(s.gas_steps) * s.courant * self.pace * self.a * self.a * expansion;
        Ok(s.longest.min(fall).min(flow))
    }

    fn kick(&mut self, factor: f64, drift: &Drift) {
        let own = self.gas.own();
        let (cells, dark) = self.pull.split_at(own.len());
        self.gas.cells[own]
            .par_iter_mut()
            .zip(cells)
            .for_each(|(cell, g)| cell.kick(scale(factor, *g)));
        if matches!(drift, Drift::Shared) {
            self.dark
                .par_iter_mut()
                .zip(dark)
                .for_each(|(p, g)| p.velocity = shift(p.velocity, factor, *g));
        }
        if !matches!(drift, Drift::Particles)
            && let Some(sources) = &mut self.sources
        {
            for (p, g) in sources.stars.iter_mut().zip(&dark[self.dark.len()..]) {
                p.velocity = shift(p.velocity, factor, *g);
            }
            if let Some(hole) = sources.k08.as_mut().and_then(|model| model.hole.as_mut()) {
                hole.velocity = shift(
                    hole.velocity,
                    factor,
                    dark[self.dark.len() + sources.stars.len()],
                );
            }
        }
    }

    // The first collective is shared by all public step entry points.
    // A rank selecting the wrong method must not enter a different solver.
    fn matching_step(&self, end: f64, clock: GravityClock) -> bool {
        let (mode, eta, maximum) = clock.settings();
        let selected = self.field_ids.is_none() || self.field_clock == clock;
        self.accuracy.matches(
            self.background,
            &self.gas,
            &[
                self.a,
                end,
                f64::from_bits(self.steps),
                mode,
                eta,
                f64::from(maximum),
                self.particles() as f64,
                f64::from(self.divided.is_some()),
                f64::from(self.sources.is_some()),
                f64::from(self.k08().is_some()),
                f64::from(self.black_hole().is_some()),
                self.lightest,
                self.heaviest,
                f64::from(self.field_ids.is_some()),
                f64::from(selected),
            ],
        ) && selected
    }

    /// Advances by one step that ends at the scale factor `end` at the latest.
    pub fn step(&mut self, end: f64) -> Result<(), CosmicError> {
        if !self.matching_step(end, GravityClock::Shared) {
            return Err(CosmicError::Setup(
                "different box clocks or controls across ranks",
            ));
        }
        if self.sources.is_some() {
            return self.step_with_sources(end);
        }
        if self.field_ids.is_some() {
            if !(end > self.a && end <= 1.0) || self.steps == u64::MAX || self.adapts()? {
                return Err(CosmicError::Setup("unsupported divided magnetic step"));
            }
            // Only the local rows and their neighbours are private to the trial.
            // A stability rejection or failed closing gravity solve discards them all.
            let mut trial = self.clone();
            trial.advance(end)?;
            trial.gas.refresh();
            *self = trial;
            return Ok(());
        }
        self.advance(end).map(|_| ())
    }

    fn next_epoch(&self, end: f64) -> Result<f64, CosmicError> {
        let longest = self.longest()?;
        Ok(if (end / self.a).ln() <= longest * (1.0 + 1e-9) {
            end
        } else {
            self.a * longest.exp()
        })
    }

    fn advance(&mut self, end: f64) -> Result<Option<Vec3>, CosmicError> {
        self.advance_to(self.next_epoch(end)?, end, Drift::Shared)
    }

    /// Follow a common gas interval. For each subcycled species the
    /// opening impulse and corrected drift have already been computed.
    fn advance_to(
        &mut self,
        next: f64,
        end: f64,
        drifted: Drift,
    ) -> Result<Option<Vec3>, CosmicError> {
        let (first, drift, last) = self
            .background
            .step_factors(self.a, next)
            .map_err(|error| CosmicError::Gravity(error.to_string()))?;
        let adapting = self.adapts()?;
        if adapting && self.carried.is_some() {
            return Err(CosmicError::Setup(
                "a magnetic field needs the same cells at all times",
            ));
        }
        self.gas.cool = self.accuracy.cool * self.a * self.a;
        self.kick(first, &drifted);
        let strength = (first + last) / drift;
        if self.carried.is_some() {
            noted("gas", || self.flow_magnetic(drift, strength, next))?;
        } else {
            noted("gas", || self.flow(drift, strength))?;
        }
        if adapting {
            noted("adapt", || self.adapt(strength))?;
        }
        let domain = self.gas.domain;
        let move_stars = !matches!(drifted, Drift::Particles);
        match drifted {
            Drift::Dark(dark) => self.dark = dark,
            Drift::Shared => self
                .dark
                .par_iter_mut()
                .for_each(|p| p.position = domain.wrap(shift(p.position, drift, p.velocity))),
            Drift::Particles => {}
        }
        if move_stars && let Some(sources) = &mut self.sources {
            for p in &mut sources.stars {
                p.position = domain.wrap(shift(p.position, drift, p.velocity));
            }
            if let Some(hole) = sources.k08.as_mut().and_then(|model| model.hole.as_mut()) {
                hole.position = domain.wrap(shift(hole.position, drift, hole.velocity));
            }
        }
        self.a = next;
        let seed_site =
            self.attract(self.sources.is_some() || next >= WEIGHED * self.weighed || next == end)?;
        self.kick(last, &Drift::Shared);
        self.steps += 1;
        Ok(seed_site)
    }

    /// Adds a magnetic field, which holds √a times the comoving field a² B. Only for an
    /// undivided box that keeps its cells and has no stars.
    pub fn carry(&mut self, field: Carried) -> Result<(), CosmicError> {
        if self.divided.is_some() || current().is_some_and(|peers| peers.size() > 1) {
            return Err(CosmicError::Setup(
                "a magnetic field needs a single process",
            ));
        }
        if self.sources.is_some() || self.adapts()? {
            return Err(CosmicError::Setup(
                "a magnetic field needs the same cells at all times",
            ));
        }
        if field.potential.len() != self.gas.len() {
            return Err(CosmicError::Setup("the magnetic field has other cells"));
        }
        self.carried = Some(field);
        Ok(())
    }

    /// The magnetic field. √a times the comoving field a² B.
    pub fn carried(&self) -> Option<&Carried> {
        self.carried.as_ref()
    }

    /// The fits of the magnetic field and, if it acts on the gas, its force.
    fn magnetic(&self) -> Result<(Fits, Option<Pushes>), CosmicError> {
        let field = self.carried.as_ref().ok_or(CosmicError::Field("none"))?;
        let fits = noted("field fits", || field.fits(&self.gas)).map_err(CosmicError::Field)?;
        let pushes = field
            .force
            .then(|| noted("field forces", || field.pushes(&self.gas, &fits)));
        Ok((fits, pushes))
    }

    /// As [`Universe::flow`], with the magnetic field. The steps are those of `system`. While
    /// the scale factor goes to `next`, the field grows with its root.
    fn flow_magnetic(&mut self, whole: f64, strength: f64, next: f64) -> Result<(), CosmicError> {
        let (mut left, mut part) = (whole, 1.0);
        // 1/√a is linear in s while matter dominates. The rest is of second order.
        let ends = [self.a, next].map(|a| 1.0 / a.sqrt());
        let scale_at = |left: f64| (ends[1] + left / whole * (ends[0] - ends[1])).powi(-2);
        let mut known = None;
        while left > 0.0 {
            self.gas.refresh();
            let mut prepared = self.gas.prepare();
            let (fits, pushes) = match known.take() {
                Some(known) => known,
                None => self.magnetic()?,
            };
            let magnetic = pushes.as_ref().map_or(f64::INFINITY, |p| p.courant);
            self.pace = prepared.courant.min(magnetic);
            let safe = part * self.accuracy.courant * self.pace;
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let ds = left / count;
            let after = if count == 1.0 { 0.0 } else { left - ds };
            let field = self.carried.as_mut().ok_or(CosmicError::Field("none"))?;
            let gas = &mut self.gas;
            let (mut rest, mut work) = (None, Vec::new());
            let old_start = gas.own().start;
            // A failed moving trial may have already widened the halo.
            let saved = gas.part().is_some().then(|| gas.clone());
            let old_work = field.work;
            if let Some(pushes) = &pushes {
                if saved.is_none() {
                    rest = Some(gas.cells.clone());
                }
                work = field.push(gas, &pushes.forces, 0.5 * ds);
                prepared = gas.prepare();
            }
            let signs = pushes.as_ref().map(|pushes| pushes.signs);
            let mut before = field.before_with(gas, fits);
            let mut change = Vec::new();
            if let Some(mut pushes) = pushes {
                before.seep = std::mem::take(&mut pushes.seep);
                let (now, turns) = ((&before.fits, &pushes), Some(&before.turns[..]));
                let sites = &prepared.velocities;
                change = field.exchange(gas, now, turns, (sites, &[]), &work, 0.5 * ds);
            }
            let moved = match gas.transport(&prepared, ds, self.sources.is_some()) {
                Ok(moved) => moved,
                Err(error) => {
                    if let Some(saved) = saved {
                        *gas = saved;
                    } else if let Some(cells) = rest {
                        gas.cells = cells;
                    }
                    field.work = old_work;
                    self.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(error.into());
                    }
                    continue;
                }
            };
            let own = gas.own();
            if gas.part().is_some() && field.heat.is_some() {
                change = gas
                    .rows(|i| [change[old_start + (i - own.start)]])
                    .into_flattened();
            }
            gas.cells[own.clone()]
                .par_iter_mut()
                .zip(&moved.lags[own])
                .zip(&self.pull)
                .for_each(|((cell, lag), g)| {
                    cell.tracers[OWED] += strength * dot(*lag, *g);
                });
            if let Some(signs) = signs {
                field.watch(signs, ds).map_err(CosmicError::Field)?;
            }
            noted("magnetic field", || field.advance(&before, gas, ds))
                .map_err(CosmicError::Field)?;
            let ratio = scale_at(after) / scale_at(left);
            field.grow(ratio);
            if field.force {
                let (fits, pushes) = self.magnetic()?;
                let field = self.carried.as_mut().ok_or(CosmicError::Field("none"))?;
                let gas = &mut self.gas;
                if let Some(pushes) = &pushes {
                    field.gain(gas, &fits, ratio);
                    let work = field.push(gas, &pushes.forces, 0.5 * ds);
                    field.book(&change);
                    let (now, sites) = ((&fits, pushes), &moved.velocities[1]);
                    let slips = &moved.slips;
                    let change = field.exchange(gas, now, None, (sites, slips), &work, 0.5 * ds);
                    field.book(&change);
                    field.settle(gas, &fits);
                }
                known = Some((fits, pushes));
            }
            left = after;
            part = 1.0;
        }
        Ok(())
    }

    /// Moves the gas for a time `whole` of its clock s. The pull times `strength`
    /// is the acceleration on this clock.
    fn flow(&mut self, whole: f64, strength: f64) -> Result<(), CosmicError> {
        let (mut left, mut part) = (whole, 1.0);
        while left > 0.0 {
            self.gas.refresh();
            let prepared = self.gas.prepare();
            self.pace = prepared.courant;
            let safe = part * self.accuracy.courant * prepared.courant;
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let ds = left / count;
            let lags = match self.gas.transport(&prepared, ds, self.sources.is_some()) {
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
            let own = self.gas.own();
            self.gas.cells[own.clone()]
                .par_iter_mut()
                .zip(&lags[own])
                .zip(&self.pull)
                .for_each(|((cell, lag), g)| {
                    cell.tracers[OWED] += strength * dot(*lag, *g);
                });
            left = if count == 1.0 { 0.0 } else { left - ds };
            part = 1.0;
        }
        Ok(())
    }
}
