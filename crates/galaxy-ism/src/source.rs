//! Conservative time integration of the two gas phases in one cell.
//!
//! Each step is a backward-Euler solution of Eqs. (5)-(10) of Springel &
//! Hernquist (2003) at a fixed cell volume. All changes of a step are built from
//! the same five integrated transfers, so mass and energy are conserved to
//! rounding whatever the accuracy of the solution is. A step that changes a
//! reservoir too much is divided. No value is clipped.

use crate::{
    IsmError,
    closure::{Closure, Equilibrium},
    cooling::CoolingModel,
    metals::enrich,
    root::bracketed,
};

/// Hot gas must be at least this hot, K, to condense into clouds.
const CONDENSATION_TEMPERATURE: f64 = 1.0e5;
/// Most accepted steps inside one call.
const MOST_STEPS: usize = 4096;
/// Most halvings of one step.
const MOST_HALVINGS: usize = 60;
/// Reservoirs below this part of the gas mass do not limit the step.
const SMALL_RESERVOIR: f64 = 1.0 / (1_u64 << 40) as f64;

/// Gas in one cell. The clouds have a fixed specific energy.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Cell {
    /// Gas mass, kg.
    pub gas: f64,
    /// Mass of the cold clouds, kg. Zero in ordinary gas.
    pub cold: f64,
    /// Thermal energy of all gas, J.
    pub thermal: f64,
    /// Mass of metals, kg.
    pub metals: f64,
    /// Volume, m^3.
    pub volume: f64,
}

impl Cell {
    pub fn density(&self) -> f64 {
        self.gas / self.volume
    }

    pub fn hot(&self) -> f64 {
        self.gas - self.cold
    }

    /// Specific energy of the hot gas, J/kg.
    pub fn hot_energy(&self, cloud_energy: f64) -> f64 {
        (self.thermal - self.cold * cloud_energy) / self.hot()
    }

    fn validate(&self, cloud_energy: f64) -> Result<(), IsmError> {
        let values = [self.gas, self.cold, self.thermal, self.metals, self.volume];
        if values.iter().any(|value| !value.is_finite())
            || self.gas <= 0.0
            || self.volume <= 0.0
            || self.thermal <= 0.0
            || self.cold < 0.0
            || self.metals < 0.0
            || self.hot() <= 0.0
        {
            return Err(IsmError::InvalidInput("gas cell"));
        }
        if self.cold > 0.0 && self.hot_energy(cloud_energy) <= cloud_energy {
            return Err(IsmError::InvalidInput("hot gas energy"));
        }
        Ok(())
    }
}

/// Integrated transfers of one or more steps.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Transfers {
    /// Mass formed into stars, including the part that returns at once, kg.
    pub formed: f64,
    /// Cloud mass evaporated by supernovae, kg.
    pub evaporated: f64,
    /// Hot gas condensed into clouds, kg.
    pub condensed: f64,
    /// Energy radiated, J.
    pub cooled: f64,
    /// Energy gained from radiation, J.
    pub heated: f64,
}

impl Transfers {
    fn add(&mut self, other: &Self) {
        self.formed += other.formed;
        self.evaporated += other.evaporated;
        self.condensed += other.condensed;
        self.cooled += other.cooled;
        self.heated += other.heated;
    }
}

/// Long-lived stars formed during one step.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StarPacket {
    /// Beginning and end of the formation, s.
    pub interval: [f64; 2],
    /// Mass locked into long-lived stars, kg.
    pub mass: f64,
    /// Mass that formed, of which a part returned at once, kg.
    pub formed: f64,
    /// Mass of metals in the stars, kg.
    pub metals: f64,
}

/// Behaviour of the gas during a step.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Regime {
    /// One phase that cools or heats.
    Ordinary,
    /// Hot gas condenses into clouds.
    Condensing,
    /// Clouds remain, but the hot gas cools or heats without condensing.
    Clouds,
    /// One phase that must be divided into clouds and hot gas.
    Entry,
    /// Clouds below the density threshold, which must dissolve.
    Exit,
}

/// Result of advancing one cell.
#[derive(Clone, Debug, PartialEq)]
pub struct Advance {
    pub cell: Cell,
    pub stars: Vec<StarPacket>,
    pub transfers: Transfers,
    /// Accepted steps.
    pub steps: usize,
    /// Refused trial steps.
    pub refused: usize,
    /// Times, s, at which the regime changed, and the new regime.
    pub events: Vec<(f64, Regime)>,
}

/// The two-phase model with a cooling law.
pub struct Interstellar<'a, C: CoolingModel> {
    pub closure: Closure,
    pub cooling: &'a C,
}

impl<C: CoolingModel> Interstellar<'_, C> {
    fn cloud(&self) -> f64 {
        self.closure.parameters().cloud_energy()
    }

    /// Rates of change of Eqs. (5)-(7) per second: gas, cold and thermal energy.
    pub fn rates(&self, cell: &Cell, regime: Regime) -> Result<[f64; 3], IsmError> {
        let p = self.closure.parameters();
        let beta = p.returned_fraction;
        let hot = cell.hot_energy(self.cloud());
        let loss = self.cooling.exchange(cell.hot() / cell.volume, hot)?.net() * cell.volume;
        let formed = cell.cold / self.closure.formation_time(cell.density());
        let evaporated = self.closure.evaporation(cell.density()) * beta * formed;
        let condensed = if regime == Regime::Condensing {
            loss / (hot - self.cloud())
        } else {
            0.0
        };
        Ok([
            -(1.0 - beta) * formed,
            -formed - evaporated + condensed,
            beta * p.supernova_energy() * formed - loss - (1.0 - beta) * formed * self.cloud(),
        ])
    }

    /// The regime of a cell.
    pub fn regime(&self, cell: &Cell) -> Result<Regime, IsmError> {
        let dense = cell.density() > self.closure.threshold();
        if cell.cold == 0.0 {
            return Ok(if dense && self.entry(cell)?.is_some() {
                Regime::Entry
            } else {
                Regime::Ordinary
            });
        }
        if !dense {
            return Ok(Regime::Exit);
        }
        let hot = cell.hot_energy(self.cloud());
        let exchange = self.cooling.exchange(cell.hot() / cell.volume, hot)?;
        Ok(
            if exchange.temperature >= CONDENSATION_TEMPERATURE && exchange.net() > 0.0 {
                Regime::Condensing
            } else {
                Regime::Clouds
            },
        )
    }

    /// Whether dense gas with clouds should enter the two-phase state again.
    ///
    /// Flows between cells can leave a few clouds in gas of 10^4 K. Such gas is
    /// too cold to condense and has too few clouds for supernovae to heat it,
    /// so it would stay there. The same gas without clouds would enter the
    /// two-phase state at once. True only if it can.
    pub fn stalled(&self, cell: &Cell) -> Result<bool, IsmError> {
        if cell.cold == 0.0 || cell.density() <= self.closure.threshold() {
            return Ok(false);
        }
        let hot = cell.hot_energy(self.cloud());
        let exchange = self.cooling.exchange(cell.hot() / cell.volume, hot)?;
        Ok(exchange.temperature < CONDENSATION_TEMPERATURE && self.entry(cell)?.is_some())
    }

    /// The equilibrium that ordinary gas enters, if it is cold enough.
    fn entry(&self, cell: &Cell) -> Result<Option<Equilibrium>, IsmError> {
        let energy = cell.thermal / cell.gas;
        let density = cell.density();
        if energy <= self.cloud() || energy >= self.closure.hot_equilibrium(density) {
            return Ok(None);
        }
        let equilibrium = match self.closure.equilibrium(density, self.cooling) {
            Ok(equilibrium) => equilibrium,
            Err(IsmError::NoEquilibrium) => return Ok(None),
            Err(error) => return Err(error),
        };
        if energy > equilibrium.energy {
            return Ok(None);
        }
        let hot_density = (1.0 - equilibrium.cold_fraction) * density;
        let hot = self.cooling.exchange(hot_density, equilibrium.hot_energy)?;
        Ok((hot.temperature >= CONDENSATION_TEMPERATURE).then_some(equilibrium))
    }

    /// One backward-Euler solution, without checking its accuracy.
    fn solve(&self, cell: &Cell, regime: Regime, dt: f64) -> Result<Transfers, IsmError> {
        match regime {
            Regime::Ordinary => self.solve_thermal(cell, 0.0, 0.0, dt),
            Regime::Condensing => self.solve_condensing(cell, dt),
            Regime::Clouds => {
                let formed = self.solve_formation(cell, dt)?;
                let evaporated = self.evaporated(cell, formed);
                self.solve_thermal(cell, formed, evaporated, dt)
            }
            Regime::Entry | Regime::Exit => Err(IsmError::InvalidInput("regime")),
        }
    }

    fn final_density(&self, cell: &Cell, formed: f64) -> f64 {
        (cell.gas - (1.0 - self.closure.parameters().returned_fraction) * formed) / cell.volume
    }

    fn evaporated(&self, cell: &Cell, formed: f64) -> f64 {
        self.closure.evaporation(self.final_density(cell, formed))
            * self.closure.parameters().returned_fraction
            * formed
    }

    /// Star formation from clouds that do not grow.
    fn solve_formation(&self, cell: &Cell, dt: f64) -> Result<f64, IsmError> {
        let balance = |formed: f64| {
            let time = self
                .closure
                .formation_time(self.final_density(cell, formed));
            let left = formed * time / dt + formed + self.evaporated(cell, formed);
            Ok::<_, IsmError>(left / cell.cold - 1.0)
        };
        let most = cell.cold * dt / self.closure.formation_time(cell.density());
        self.limited(balance, most.min(cell.cold))
    }

    /// Star formation, evaporation and condensation together.
    fn solve_condensing(&self, cell: &Cell, dt: f64) -> Result<Transfers, IsmError> {
        let p = self.closure.parameters();
        let beta = p.returned_fraction;
        let (cloud, hot) = (self.cloud(), cell.hot());
        let surplus = hot * (cell.hot_energy(cloud) - cloud);
        let trial = |formed: f64| {
            let density = self.final_density(cell, formed);
            let cold = formed * self.closure.formation_time(density) / dt;
            let hot_mass = density * cell.volume - cold;
            if hot_mass <= 0.0 {
                return Err(IsmError::StepTooLarge);
            }
            let evaporated = self.closure.evaporation(density) * beta * formed;
            let above = (surplus + beta * p.supernova_energy() * formed)
                / (hot + beta * formed + evaporated);
            let exchange = self
                .cooling
                .exchange(hot_mass / cell.volume, cloud + above)?;
            Ok((cold, evaporated, above, exchange))
        };
        let balance = |formed: f64| {
            let (cold, evaporated, above, exchange) = trial(formed)?;
            let condensed = dt * cell.volume * exchange.net() / above;
            Ok(((cold - cell.cold) + formed + evaporated - condensed) / cell.gas)
        };
        let most = (cell.cold + 0.6 * hot) * dt / self.closure.formation_time(cell.density());
        let formed = self.limited(balance, most)?;
        let (_, evaporated, above, exchange) = trial(formed)?;
        Ok(Transfers {
            formed,
            evaporated,
            condensed: dt * cell.volume * exchange.net() / above,
            cooled: dt * cell.volume * exchange.cooling,
            heated: dt * cell.volume * exchange.heating,
        })
    }

    /// The formed mass between zero and `most` that solves a mass balance.
    fn limited(
        &self,
        balance: impl FnMut(f64) -> Result<f64, IsmError>,
        most: f64,
    ) -> Result<f64, IsmError> {
        bracketed(balance, 0.0, most, 0.0)?.ok_or(IsmError::StepTooLarge)
    }

    /// Radiative loss or gain of the hot gas after a known exchange of mass.
    ///
    /// The search starts at the energy without radiation and follows the sign of
    /// the rate, so it finds the solution that belongs to the initial state and
    /// does not pass an equilibrium.
    fn solve_thermal(
        &self,
        cell: &Cell,
        formed: f64,
        evaporated: f64,
        dt: f64,
    ) -> Result<Transfers, IsmError> {
        let p = self.closure.parameters();
        let beta = p.returned_fraction;
        let cloud = self.cloud();
        let hot = cell.hot() + beta * formed + evaporated;
        let start = if cell.cold == 0.0 && formed == 0.0 {
            cell.thermal / cell.gas
        } else {
            let surplus = cell.hot() * (cell.hot_energy(cloud) - cloud);
            cloud + (surplus + beta * p.supernova_energy() * formed) / hot
        };
        let time = dt * cell.volume / hot;
        let density = hot / cell.volume;
        let first = time * self.cooling.exchange(density, start)?.net();
        let mut lost = 0.0;
        if first != 0.0 {
            if first.abs() > 0.2 * start {
                return Err(IsmError::StepTooLarge);
            }
            let balance = |lost: f64| {
                let net = self.cooling.exchange(density, start - lost)?.net();
                Ok::<_, IsmError>((time * net - lost) / first.abs())
            };
            let mut found = None;
            for piece in 0..4 {
                let (left, right) = (f64::from(piece) * first, f64::from(piece + 1) * first);
                if right >= start {
                    return Err(IsmError::StepTooLarge);
                }
                found = bracketed(balance, left, right, 0.0)?;
                if found.is_some() {
                    break;
                }
            }
            lost = found.ok_or(IsmError::StepTooLarge)?;
        }
        let exchange = self.cooling.exchange(density, start - lost)?;
        Ok(Transfers {
            formed,
            evaporated,
            condensed: 0.0,
            cooled: dt * cell.volume * exchange.cooling,
            heated: dt * cell.volume * exchange.heating,
        })
    }

    /// Applies the transfers of a step.
    fn apply(&self, cell: &Cell, t: &Transfers) -> Result<Cell, IsmError> {
        let p = self.closure.parameters();
        let locked = (1.0 - p.returned_fraction) * t.formed;
        let gas = cell.gas - locked;
        let metals = if t.formed > 0.0 {
            gas * enrich(
                cell.metals / cell.gas,
                locked / cell.gas,
                p.metal_yield,
                p.largest_metal_fraction,
            )?
            .gas
        } else {
            cell.metals
        };
        Ok(Cell {
            gas,
            cold: if cell.cold == 0.0 {
                0.0
            } else {
                cell.cold - t.formed - t.evaporated + t.condensed
            },
            thermal: cell.thermal + p.returned_fraction * p.supernova_energy() * t.formed
                - (t.cooled - t.heated)
                - locked * p.cloud_energy(),
            metals,
            volume: cell.volume,
        })
    }

    /// A step that satisfies the registered limits on each reservoir.
    fn trial(&self, cell: &Cell, regime: Regime, dt: f64) -> Result<(Cell, Transfers), IsmError> {
        let transfers = self.solve(cell, regime, dt)?;
        let locked = (1.0 - self.closure.parameters().returned_fraction) * transfers.formed;
        let least = SMALL_RESERVOIR * cell.gas;
        if locked > 0.1 * cell.gas
            || transfers.formed + transfers.evaporated > 0.1 * cell.cold.max(least)
        {
            return Err(IsmError::StepTooLarge);
        }
        let next = self.apply(cell, &transfers)?;
        if (next.hot() - cell.hot()).abs() > 0.5 * cell.hot().max(least)
            || (next.thermal - cell.thermal).abs() > 0.1 * cell.thermal
            || next.validate(self.cloud()).is_err()
        {
            return Err(IsmError::StepTooLarge);
        }
        Ok((next, transfers))
    }

    /// Advances a cell from `start` by `duration` seconds.
    ///
    /// The input is unchanged if this returns an error.
    pub fn advance(&self, cell: &Cell, start: f64, duration: f64) -> Result<Advance, IsmError> {
        cell.validate(self.cloud())?;
        if !(start.is_finite() && duration.is_finite() && duration >= 0.0) {
            return Err(IsmError::InvalidInput("time step"));
        }
        let p = self.closure.parameters();
        let mut result = Advance {
            cell: *cell,
            stars: Vec::new(),
            transfers: Transfers::default(),
            steps: 0,
            refused: 0,
            events: Vec::new(),
        };
        let shortest = duration * SMALL_RESERVOIR;
        let (mut time, mut dt) = (0.0, duration);
        while time < duration {
            if result.steps == MOST_STEPS {
                return Err(IsmError::ResolutionLimit);
            }
            let mut regime = self.regime(&result.cell)?;
            match regime {
                Regime::Entry => {
                    let hot_energy = self.closure.hot_equilibrium(result.cell.density());
                    let energy = result.cell.thermal / result.cell.gas;
                    let part = (hot_energy - energy) / (hot_energy - self.cloud());
                    result.cell.cold = part * result.cell.gas;
                    regime = self.regime(&result.cell)?;
                    result.events.push((start + time, regime));
                }
                Regime::Exit => {
                    result.cell.cold = 0.0;
                    regime = Regime::Ordinary;
                    result.events.push((start + time, regime));
                }
                _ => {}
            }
            dt = dt.min(duration - time);
            let mut halvings = 0;
            let (mut next, mut transfers) = loop {
                match self.trial(&result.cell, regime, dt) {
                    Ok(step) => break step,
                    Err(IsmError::StepTooLarge | IsmError::OutsideRateDomain { .. })
                        if halvings < MOST_HALVINGS =>
                    {
                        halvings += 1;
                        result.refused += 1;
                        dt *= 0.5;
                    }
                    Err(error) => return Err(error),
                }
            };
            let attempted = dt;
            let after = self.regime(&next)?;
            if after != regime {
                // The regime changes during the step: end it just after the change.
                let mut before = 0.0;
                while dt - before > shortest.max(4.0 * f64::EPSILON * dt) {
                    let middle = before + 0.5 * (dt - before);
                    let (state, change) = self.trial(&result.cell, regime, middle)?;
                    if self.regime(&state)? == regime {
                        before = middle;
                    } else {
                        (next, transfers, dt) = (state, change, middle);
                    }
                }
                if !matches!(after, Regime::Entry | Regime::Exit) {
                    result.events.push((start + time + dt, after));
                }
            }
            let end = if dt == duration - time {
                duration
            } else {
                time + dt
            };
            if transfers.formed > 0.0 {
                let locked = (1.0 - p.returned_fraction) * transfers.formed;
                let old = result.cell.metals / result.cell.gas;
                let stars = enrich(
                    old,
                    locked / result.cell.gas,
                    p.metal_yield,
                    p.largest_metal_fraction,
                )?
                .stars;
                result.stars.push(StarPacket {
                    interval: [start + time, start + end],
                    mass: locked,
                    formed: transfers.formed,
                    metals: locked * stars,
                });
            }
            result.cell = next;
            result.transfers.add(&transfers);
            result.steps += 1;
            time = end;
            dt = 2.0 * attempted;
        }
        Ok(result)
    }
}
