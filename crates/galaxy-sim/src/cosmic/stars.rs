//! First-order endpoint coupling to the finite two-phase source of G3.
//! The fixed cell order is also the persistent order of the stochastic streams.

use super::{Background, CosmicError, PressureMatch, ThermalHistory, Universe};
use crate::{
    gas::{ENTROPY, Gas, entropy},
    system::{LENGTH, MASS, wind},
    vector::{Vec3, dot, scale, shift},
};
use galaxy_ism::{
    IsmError,
    closure::{
        Closure, Parameters, ThresholdGas,
        onset::{Target, pressure_roots},
    },
    cooling::{CoolingModel, Primordial},
    photo::PhotoRates,
    source::{Cell, Interstellar, Transfers},
    stars::{RandomStars, StarParticle},
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mhd_parallel::peers::{agree, current, profile::phase};
use rayon::prelude::*;

mod checkpoint;
pub(super) mod k08;
mod stellar_mpi;
mod sum;
mod wind_mpi;

/// Stellar settings in Mpc/h, 10^10 solar masses/h and km/s. The default
/// threshold uses the ionized G3 calibration at z = 0 with zero UV.
/// [ThermalHistory] selects radiation and any evolving pressure match.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StarConfig {
    pub h: f64,
    /// Wanted particle mass, in box units.
    pub target_mass: f64,
    pub seed: [u8; 32],
    /// Optional kinetic fraction and mass loading, disabled for thermal-only G3.
    pub wind: Option<wind::Wind>,
}

impl StarConfig {
    pub fn length_m(self) -> f64 {
        1000.0 * LENGTH / self.h
    }

    pub fn mass_kg(self) -> f64 {
        MASS / self.h
    }

    fn seconds(self) -> f64 {
        self.length_m() / 1000.0
    }

    fn joules(self) -> f64 {
        self.mass_kg() * 1.0e6
    }
}

/// A collisionless particle. Mass and metals use box mass units. Position is
/// comoving, velocity is a times physical peculiar velocity in km/s. The one
/// Bernoulli draw activates at the end of the accepted source step.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Star {
    pub id: ParticleId,
    pub parent: CellId,
    pub step: u64,
    pub birth_a: f64,
    /// Physical time since sources were enabled.
    pub birth_seconds: f64,
    pub mass: f64,
    pub metals: f64,
    /// Thermal energy removed with this draw, in physical box energy units.
    pub thermal: f64,
    pub position: Vec3,
    pub velocity: Vec3,
}

/// Integrated physical transfers. Masses are in box mass units, momentum in
/// those units times km/s, energies in those units times (km/s)^2. The
/// scaled changes instead enter the supercomoving energy balance directly.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct SourceBudget {
    pub seconds: f64,
    pub formed: f64,
    pub returned: f64,
    pub expected: f64,
    pub drawn: f64,
    pub new_metals: f64,
    pub stellar_metals: f64,
    pub stellar_momentum: Vec3,
    pub cooled: f64,
    pub heated: f64,
    pub supernovae: f64,
    pub stellar_thermal: f64,
    pub stellar_kinetic: f64,
    /// Sum of a² (Q_SN + Q_heat - Q_cool - U_drawn).
    pub scaled_thermal: f64,
    /// Sum of a (W_after - W_before) from births and sink mass transfers.
    pub scaled_binding: f64,
    /// Sum of a² times the kinetic energy actually spent on paired kicks.
    pub scaled_wind: f64,
}

impl SourceBudget {
    /// Mean expected locked mass per physical year, in solar masses per year.
    pub fn expected_sfr(&self, config: StarConfig) -> f64 {
        if self.seconds == 0.0 {
            return 0.0;
        }
        self.expected * (1.0e10 / config.h) * (365.25 * 86400.0) / self.seconds
    }

    fn add(&mut self, step: &Self) {
        self.seconds += step.seconds;
        self.formed += step.formed;
        self.returned += step.returned;
        self.expected += step.expected;
        self.drawn += step.drawn;
        self.new_metals += step.new_metals;
        self.stellar_metals += step.stellar_metals;
        self.stellar_momentum = shift(self.stellar_momentum, 1.0, step.stellar_momentum);
        self.cooled += step.cooled;
        self.heated += step.heated;
        self.supernovae += step.supernovae;
        self.stellar_thermal += step.stellar_thermal;
        self.stellar_kinetic += step.stellar_kinetic;
        self.scaled_thermal += step.scaled_thermal;
        self.scaled_binding += step.scaled_binding;
        self.scaled_wind += step.scaled_wind;
    }
}

#[derive(Clone)]
pub struct StellarSources {
    thermal: ThermalHistory,
    pub config: StarConfig,
    pub start_a: f64,
    /// Here in increasing ID order. For a divided box these are only the
    /// local stars, with ownership described by [`Universe::enable_divided_stars`].
    pub stars: Vec<Star>,
    /// Global count on a divided box. A serial box has its full catalogue here.
    divided_stars: Option<usize>,
    pub last: SourceBudget,
    pub total: SourceBudget,
    /// Smooth locked mass before random sampling, in [`Gas::own`] order.
    /// No entries for copies. The last and total budgets are global.
    pub expected_by_cell: Vec<f64>,
    pub(super) k08: Option<k08::K08>,
    wind: Option<wind::State>,
    // Global pending joules for divided winds. Reading a budget, e.g.
    // for the root's history, must never start a collective.
    divided_pending: f64,
    pub(super) magnetic_seed: Option<f64>,
    closure: Closure,
    draws: RandomStars,
}

fn single_process() -> Result<(), CosmicError> {
    if current().is_some_and(|peers| peers.size() > 1) {
        return Err(CosmicError::Setup(
            "star formation requires a single process",
        ));
    }
    Ok(())
}

impl StellarSources {
    fn original() -> Parameters {
        Parameters {
            threshold_gas: ThresholdGas::Ionized,
            ..Parameters::default()
        }
    }

    /// Physical joules and kilograms. Launched mass includes repeated kicks.
    pub fn wind_budget(&self) -> Option<wind::Budget> {
        let state = self.wind.as_ref()?;
        Some(if self.divided_stars.is_some() {
            wind::Budget {
                credited_j: state.credited_j,
                pending_j: self.divided_pending,
                launched: state.launched,
            }
        } else {
            state.budget()
        })
    }

    /// Per-cell unspent energy in joules, in local [Gas::own] order.
    pub fn wind_credits_j(&self) -> Option<&[f64]> {
        Some(&self.wind.as_ref()?.credits_j)
    }

    /// Number of stars in the entire box, including those held by other ranks.
    pub fn star_count(&self) -> usize {
        self.divided_stars.unwrap_or(self.stars.len())
    }

    /// Immutable radiation selection for the entire history.
    pub fn radiation(&self) -> &Background {
        &self.thermal.uv
    }

    /// Thermal lookup and radiation policies bound to this run.
    pub fn thermal_history(&self) -> &ThermalHistory {
        &self.thermal
    }

    fn new(
        config: StarConfig,
        a: f64,
        cells: usize,
        thermal: ThermalHistory,
    ) -> Result<Self, CosmicError> {
        single_process()?;
        if cells == 0 {
            return Err(CosmicError::Setup(
                "star formation needs gas and 0 < a <= 1",
            ));
        }
        Self::local(config, a, cells, thermal)
    }

    // Some ranks can own no cells, even when the box contains gas.
    fn local(
        config: StarConfig,
        a: f64,
        cells: usize,
        thermal: ThermalHistory,
    ) -> Result<Self, CosmicError> {
        if !(a > 0.0 && a <= 1.0) {
            return Err(CosmicError::Setup(
                "star formation needs gas and 0 < a <= 1",
            ));
        }
        if !(config.h > 0.0
            && config.h.is_finite()
            && config.length_m().powi(3).is_finite()
            && config.joules().is_finite())
        {
            return Err(CosmicError::Setup("invalid dimensionless Hubble parameter"));
        }
        let draws = RandomStars::new(config.seed, config.target_mass * config.mass_kg())
            .map_err(|_| CosmicError::Setup("invalid target star mass"))?;
        let parameters = match config.wind {
            Some(w) => w.thermal(Self::original()).map_err(CosmicError::Wind)?,
            None => Self::original(),
        };
        thermal.check(a)?;
        let closure = Self::calibrate(&thermal, parameters, a)?;
        Ok(Self {
            config,
            thermal,
            start_a: a,
            stars: Vec::new(),
            divided_stars: None,
            divided_pending: 0.,
            magnetic_seed: None,
            last: SourceBudget::default(),
            total: SourceBudget::default(),
            expected_by_cell: vec![0.0; cells],
            k08: None,
            wind: config.wind.map(|model| wind::State {
                model,
                seed: config.seed,
                target: config.target_mass,
                credits_j: vec![0.0; cells],
                credited_j: 0.0,
                launched: wind::Launch::default(),
            }),
            closure,
            draws,
        })
    }

    fn calibrate(
        thermal: &ThermalHistory,
        parameters: Parameters,
        a: f64,
    ) -> Result<Closure, CosmicError> {
        if let Some(target) = thermal.pressure {
            let rates = thermal
                .uv
                .rates_at(a)
                .map_err(|_| CosmicError::Setup("invalid pressure epoch"))?;
            let gas = Primordial::new(rates, a.recip() - 1.)
                .map_err(|_| CosmicError::Setup("invalid pressure background"))?
                .with_cold_gas();
            let failed = || CosmicError::Setup("unresolved G3 pressure match");
            let density = match target {
                PressureMatch::Ionized => parameters.threshold(&gas).map_err(|_| failed())?,
                PressureMatch::Atomic => {
                    pressure_roots(&parameters, &gas, Target::Atomic)
                        .map_err(|_| failed())?
                        .single()
                        .ok_or_else(failed)?
                        .value
                }
            };
            let closure = Closure::new(parameters, density).map_err(|_| failed())?;
            let expected = match target {
                PressureMatch::Ionized => parameters.threshold_energy(),
                PressureMatch::Atomic => gas.energy(density, 1e4).map_err(|_| failed())?,
            };
            let actual = closure
                .equilibrium(density, &gas)
                .map_err(|_| failed())?
                .energy;
            let jump = actual / expected - 1.;
            if !jump.is_finite() || jump.abs() > 1e-9 {
                return Err(failed());
            }
            return Ok(closure);
        }
        // Keep the original ionized G3 threshold fixed between matched runs.
        let calibration = Primordial::new(PhotoRates::ZERO, 0.0)
            .map_err(|_| CosmicError::Setup("invalid calibration background"))?;
        parameters
            .threshold(&calibration)
            .and_then(|rho| Closure::new(parameters, rho))
            .map_err(|_| CosmicError::Setup("failed G3 threshold calibration"))
    }

    fn set_epoch(&mut self, a: f64) -> Result<(), CosmicError> {
        if self.thermal.pressure.is_some() {
            self.closure = Self::calibrate(&self.thermal, *self.closure.parameters(), a)?;
        }
        Ok(())
    }

    /// Physical density threshold, kg/m³.
    pub fn threshold(&self) -> f64 {
        self.closure.threshold()
    }

    // A valid opening composition can leave the table during stellar return.
    // Check the final gas after all transfers, including any sink exchange.
    fn check_returned_metals(&self, gas: &Gas) -> Result<(), CosmicError> {
        let Some(limit) = self.thermal.opening_metal_limit() else {
            return Ok(());
        };
        let unit = self.config.mass_kg();
        let local = gas.own().try_for_each(|i| {
            let q = gas.cells[i];
            // Use the physical masses as in the next source lookup.
            let fraction = (q.tracers[0] * unit) / (q.mass * unit);
            if !(0.0..=limit).contains(&fraction) {
                return Err(CosmicError::Source {
                    cell: gas.name(i),
                    error: IsmError::InvalidInput("post-source metallicity outside cooling table"),
                });
            }
            Ok(())
        });
        if !agree(local.is_ok()) {
            return local.and(Err(CosmicError::Setup(
                "another owner rejected the post-source metallicity",
            )));
        }
        local
    }

    // Validate owner cells on activation, restore and after a complete
    // source step. A pristine cell can acquire metals through star formation
    // and an ordinary cell can be heated by feedback after its rate solve.
    pub(super) fn check_enriched(&self, gas: &Gas, a: f64) -> Result<(), CosmicError> {
        if !self.thermal.requires_atomic_gas() {
            return Ok(());
        }
        let epoch = self.thermal.epoch(a, self.k08.is_some())?;
        let local = gas.own().try_for_each(|i| {
            let q = gas.cells[i];
            if q.tracers[0] == 0. {
                return Ok(());
            }
            let cell = physical_cell(gas, i, self.config, a);
            let error = |error| CosmicError::Source {
                cell: gas.name(i),
                error,
            };
            let fraction = cell.metals / cell.gas;
            if !(fraction > 0. && q.tracers[1] == 0. && cell.density() < self.threshold()) {
                return Err(error(IsmError::InvalidInput(
                    "carbon requires ordinary gas below the G3 threshold",
                )));
            }
            epoch
                .bind(fraction)
                .and_then(|model| model.exchange(cell.density(), cell.thermal / cell.gas))
                .map_err(error)?;
            Ok(())
        });
        if !agree(local.is_ok()) {
            return local.and(Err(CosmicError::Setup(
                "unsupported carbon state on a gas owner",
            )));
        }
        local
    }
}

fn physical_cell(gas: &Gas, i: usize, config: StarConfig, a: f64) -> Cell {
    let q = gas.cells[i];
    let mass = config.mass_kg();
    Cell {
        gas: q.mass * mass,
        cold: q.tracers[1] * mass,
        thermal: q.thermal() * config.joules() / (a * a),
        metals: q.tracers[0] * mass,
        volume: gas.mesh.shapes[i].volume * (a * config.length_m()).powi(3),
    }
}

struct CellTransfers {
    budget: SourceBudget,
    columns: Option<sum::Columns<14>>,
    active: Vec<(usize, f64)>,
}

impl Universe {
    /// Enables the G3 source on an initial undivided box. Stable cell and dark
    /// matter indices precede the append-only stellar catalogue in namespace 0.
    pub fn enable_stars(&mut self, config: StarConfig) -> Result<(), CosmicError> {
        self.enable_stars_with_radiation(config, Background::zero())
    }

    /// As [Self::enable_stars] with an explicit UV history and clock.
    pub fn enable_stars_with_radiation(
        &mut self,
        config: StarConfig,
        thermal: impl Into<ThermalHistory>,
    ) -> Result<(), CosmicError> {
        if self.divided.is_some()
            || self.gas.part().is_some()
            || self.gas.domain.shear != Default::default()
            || self.steps != 0
            || self.sources.is_some()
            || self.carried.is_some()
        {
            return Err(CosmicError::Setup(
                "star formation needs an initial undivided, unsheared box",
            ));
        }
        let sources = StellarSources::new(config, self.a, self.gas.len(), thermal.into())?;
        sources.check_enriched(&self.gas, self.a)?;
        self.sources = Some(Box::new(sources));
        Ok(())
    }

    pub fn sources(&self) -> Option<&StellarSources> {
        self.sources.as_deref()
    }

    pub fn stars(&self) -> &[Star] {
        self.sources().map_or(&[], |s| s.stars.as_slice())
    }

    // Work on a private copy through the last gravity solve. Gas::restore
    // rebuilds the same periodic tessellation without changing the live mesh.
    pub(super) fn step_with_sources(&mut self, end: f64) -> Result<(), CosmicError> {
        self.source_transaction(end, |trial, end| trial.advance(end).map(|site| (site, ())))
    }

    /// The motion and source update share a trial state. A failed transfer
    /// discards both the advance and any associated clock report.
    pub(super) fn source_transaction<T>(
        &mut self,
        end: f64,
        advance: impl FnOnce(&mut Self, f64) -> Result<(Option<Vec3>, T), CosmicError>,
    ) -> Result<T, CosmicError> {
        if self.divided.is_some() {
            self.check_divided_step(end)?;
        } else {
            single_process()?;
        }
        if !(end > self.a && end <= 1.0) || self.steps == u64::MAX {
            return Err(CosmicError::Setup(
                "star formation needs an advancing step through a <= 1",
            ));
        }
        let end = self
            .sources()
            .expect("enabled stellar sources")
            .radiation()
            .limit(self.a, end)
            .map_err(|_| CosmicError::Setup("invalid UV interval"))?;
        let old = &self.gas;
        let mut gas = if self.divided.is_some() {
            phase("trial mesh", || self.divided_trial())?
        } else {
            Gas::restore(
                old.domain,
                old.gamma,
                old.motion,
                old.sites.clone(),
                old.cells.clone(),
            )?
        };
        (gas.floor, gas.added, gas.faint, gas.cool) = (old.floor, old.added, old.faint, old.cool);
        let mut trial = Self {
            background: self.background,
            accuracy: self.accuracy,
            carried: self.trial_field(&gas),
            gas,
            dark: self.dark.clone(),
            field_ids: self.field_ids.clone(),
            field_clock: self.field_clock,
            sources: self.sources.clone(),
            a: self.a,
            steps: self.steps,
            repeated: self.repeated,
            lightest: self.lightest,
            heaviest: self.heaviest,
            merged: self.merged,
            split: self.split,
            released: self.released,
            pace: self.pace,
            pull: self.pull.clone(),
            potential: self.potential,
            weighed: self.weighed,
            loads: self.loads.clone(),
            divided: self.divided,
        };
        let end = match self.k08() {
            Some(model) => model.limit(self, end)?,
            None => end,
        };
        let (site, report) = phase("orbit and gas", || advance(&mut trial, end))?;
        trial
            .sources()
            .expect("enabled stellar sources")
            .check_enriched(&trial.gas, trial.a)?;
        // Endpoint sources exchange mass and gas energy at fixed volume.
        // Leave A, the mean field and magnetic energy on the gas mesh.
        phase("source step", || trial.form_stars(self.a, site))?;
        if trial.carried.is_some() {
            trial.gas.refresh();
        }
        let sources = trial.sources().expect("enabled stellar sources");
        sources.check_enriched(&trial.gas, trial.a)?;
        sources.check_returned_metals(&trial.gas)?;
        *self = trial;
        Ok(report)
    }

    // Each gas owner advances the same physical cell model. Newborn stars
    // initially follow local cell order and are numbered across ranks below.
    fn source_cells(&mut self, start_a: f64) -> Result<CellTransfers, CosmicError> {
        let first = self.gas.count() + self.particles();
        let sources = self.sources.as_mut().expect("enabled stellar sources");
        let config = sources.config;
        let (mass, energy) = (config.mass_kg(), config.joules());
        let a = self.a;
        let seconds = physical_interval(self.background, start_a, a)? * config.seconds();
        let start = sources.total.seconds;
        // Use the accepted endpoint, including any clock or stability cuts.
        // Changes are confined to the transaction until every owner agrees.
        sources.set_epoch(a)?;
        let epoch = sources.thermal.epoch(a, sources.k08.is_some())?;
        let closure = sources.closure;
        let parameters = closure.parameters();
        let mut budget = SourceBudget {
            seconds,
            ..SourceBudget::default()
        };
        let mut columns = self.divided.is_some().then(sum::Columns::new);
        let mut active = Vec::new();
        // Each cell reads its own opening state. Keep only the final
        // draw and transfers, releasing the adaptive cooling history on
        // the worker. A bounded batch also bounds the memory on a large rank.
        struct Update {
            parent: CellId,
            thermal_before: f64,
            cell: Cell,
            expected: f64,
            transfers: Transfers,
            star: Option<StarParticle>,
        }
        const BATCH: usize = 1024;
        let own = self.gas.own();
        let draws = sources.draws;
        let parallel = mhd_parallel::team_size() > 1;
        let mut batch = Vec::new();
        for lo in own.clone().step_by(BATCH) {
            let ids = lo..(lo + BATCH).min(own.end);
            let solve = |i: usize| {
                let name = self.gas.name(i);
                let fail = |error| CosmicError::Source { cell: name, error };
                let cell = physical_cell(&self.gas, i, config, a);
                let fraction = cell.metals / cell.gas;
                if !(0.0..=parameters.largest_metal_fraction).contains(&fraction) {
                    return Err(fail(IsmError::TracerRange(fraction)));
                }
                // The opening abundance is held fixed through the trial and
                // its adaptive substeps. Returned metals affect the next step.
                let cooling = epoch.bind(fraction).map_err(fail)?;
                let model = Interstellar {
                    closure,
                    cooling: &cooling,
                };
                let parent = CellId::new(EntityId::new(0, name as u64));
                let out = draws
                    .advance(
                        &model,
                        &cell,
                        parent,
                        u128::from(self.steps),
                        start,
                        seconds,
                    )
                    .map_err(fail)?;
                Ok(Update {
                    parent,
                    thermal_before: cell.thermal,
                    cell: out.cell,
                    expected: out.expected,
                    transfers: out.smooth.transfers,
                    star: out.star,
                })
            };
            if parallel {
                ids.clone()
                    .into_par_iter()
                    .with_min_len(8)
                    .map(solve)
                    .collect_into_vec(&mut batch);
            } else {
                batch.extend(ids.clone().map(solve));
            }
            // Resolve errors, assign IDs and accumulate transfers in owner
            // order before the shared rejection vote.
            for (i, result) in ids.zip(batch.drain(..)) {
                let out = result?;
                let local = i - own.start;
                let parent = out.parent;
                let name = parent.entity().counter() as usize;
                let mut q = self.gas.cells[i];
                let volume = self.gas.mesh.shapes[i].volume;
                let t = out.transfers;
                let expected = out.expected / mass;
                sources.expected_by_cell[local] = expected;
                if sources.wind.is_some() && out.expected > 0.0 {
                    active.push((i, out.expected));
                }
                // Keep the original serial additions. Divided runs pass
                // individual binary64 terms to the exact collective.
                let mut cell_budget = SourceBudget::default();
                let budget = if columns.is_some() {
                    &mut cell_budget
                } else {
                    &mut budget
                };
                budget.expected += expected;
                budget.formed += t.formed / mass;
                budget.returned += parameters.returned_fraction * t.formed / mass;
                budget.new_metals += parameters.metal_yield * expected;
                budget.cooled += t.cooled / energy;
                budget.heated += t.heated / energy;
                budget.supernovae +=
                    parameters.returned_fraction * parameters.supernova_energy() * t.formed
                        / energy;
                if let Some(draw) = out.star {
                    let velocity = q.velocity();
                    let peculiar = scale(a.recip(), velocity);
                    let star = Star {
                        id: ParticleId::new(EntityId::new(0, (first + sources.stars.len()) as u64)),
                        parent,
                        step: self.steps,
                        birth_a: a,
                        birth_seconds: start + seconds,
                        mass: draw.mass / mass,
                        metals: draw.metals / mass,
                        thermal: draw.thermal / energy,
                        position: self.gas.home(i),
                        velocity,
                    };
                    budget.drawn += star.mass;
                    budget.stellar_metals += star.metals;
                    budget.stellar_momentum = shift(budget.stellar_momentum, star.mass, peculiar);
                    budget.stellar_thermal += star.thermal;
                    budget.stellar_kinetic += 0.5 * star.mass * dot(peculiar, peculiar);
                    q.mass -= star.mass;
                    q.momentum = shift(q.momentum, -star.mass, velocity);
                    q.energy -= 0.5 * star.mass * dot(velocity, velocity);
                    sources.stars.push(star);
                }
                if let Some(columns) = &mut columns {
                    columns.push(cell_budget.extensive())?;
                }
                // OWED stays with the gas. Update entropy from the sourced heat so
                // the next cold-flow correction cannot undo cooling or heating.
                q.energy += (out.cell.thermal - out.thermal_before) * (a * a) / energy;
                q.tracers[0] = out.cell.metals / mass;
                q.tracers[1] = out.cell.cold / mass;
                q.tracers[ENTROPY] = entropy(q.thermal(), q.mass, volume, self.gas.gamma);
                if !(q.mass > q.tracers[1]
                    && q.tracers[1] >= 0.0
                    && q.thermal() > 0.0
                    && q.energy.is_finite()
                    && q.tracers.iter().all(|v| v.is_finite())
                    && (0.0..=parameters.largest_metal_fraction).contains(&(q.tracers[0] / q.mass)))
                {
                    return Err(CosmicError::Source {
                        cell: name,
                        error: IsmError::InvalidInput("post-source state"),
                    });
                }
                self.gas.cells[i] = q;
            }
        }
        Ok(CellTransfers {
            budget,
            active,
            columns,
        })
    }

    fn form_stars(&mut self, start_a: f64, seed_site: Option<Vec3>) -> Result<(), CosmicError> {
        let old = self.stars().len();
        let transfers = phase("source cells", || self.source_cells(start_a));
        let CellTransfers {
            mut budget, active, ..
        } = if self.divided.is_some() {
            phase("route births", || self.share_births(old, transfers))?
        } else {
            transfers?
        };
        let sources = self.sources.as_mut().expect("enabled stellar sources");
        let config = sources.config;
        let (mass, length, energy) = (config.mass_kg(), config.length_m(), config.joules());
        let a = self.a;
        let seconds = budget.seconds;
        budget.scaled_thermal =
            a * a * (budget.supernovae + budget.heated - budget.cooled - budget.stellar_thermal);
        if let Some(reserve) = &mut sources.wind {
            // Birth takes the pre-kick velocity. The remaining gas alone
            // receives the impulses. In this fixed catalogue IDs are indices.
            let units = wind::Units {
                mass_kg: mass,
                velocity_m_s: 1000.0 / a,
                length_m: a * length,
            };
            let launched = if self.divided.is_some() {
                let (launch, pending) = phase("wind pairs", || {
                    wind_mpi::apply(&mut self.gas, reserve, &active, units)
                })?;
                sources.divided_pending = pending;
                launch
            } else {
                let names: Vec<_> = (0..self.gas.len() as u64).collect();
                reserve
                    .apply_at(
                        &mut self.gas,
                        &names,
                        &active,
                        StellarSources::original(),
                        units,
                    )
                    .map_err(CosmicError::Wind)?
            };
            budget.scaled_wind = a * a * launched.spent_j / energy;
        }
        let mut changed = false;
        if let Some(model) = &mut sources.k08 {
            changed = if self.divided.is_some() {
                let first = model.hole.is_none();
                let changed = phase("sink transfer", || {
                    model.advance_divided(
                        &mut self.gas,
                        &sources.stars,
                        config,
                        a,
                        seconds,
                        seed_site,
                    )
                })?;
                if first && model.hole.is_some() {
                    if !changed {
                        return Err(CosmicError::BlackHole("seed assembly received no gas"));
                    }
                    // Rank zero now has one more row even if no stars formed.
                    self.loads.clear();
                }
                changed
            } else {
                model.advance(&mut self.gas, &sources.stars, config, a, seconds, seed_site)?
            };
        }
        if budget.drawn > 0.0 || changed {
            // Births and sink transfers both change the discrete pair energy.
            // Book their joint binding change once after the closing kick.
            let before = self.potential;
            phase("mass refresh", || self.attract(true))?;
            budget.scaled_binding = a * (self.potential - before);
        }
        self.pace = self.gas.prepare().courant;
        let sources = self.sources.as_mut().expect("enabled stellar sources");
        sources.last = budget;
        sources.total.add(&budget);
        Ok(())
    }
}

/// Integrate dt = d ln(a) / H(a) with the paired eight-point rule used for
/// the drift and kicks in cosmology::FlatLambdaCdm, in box time units.
fn physical_interval(
    background: cosmology::FlatLambdaCdm,
    start: f64,
    end: f64,
) -> Result<f64, CosmicError> {
    let half = 0.5 * ((end - start) / start).ln_1p();
    let mut time = 0.0;
    for (node, weight) in [
        (0.183_434_642_495_649_8, 0.362_683_783_378_362),
        (0.525_532_409_916_329, 0.313_706_645_877_887_3),
        (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
        (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
    ] {
        for offset in [1.0 - node, 1.0 + node] {
            let a = start * (offset * half).exp();
            let hubble = background
                .hubble(a)
                .map_err(|error| CosmicError::Gravity(error.to_string()))?;
            time += half * weight / hubble;
        }
    }
    Ok(time)
}
