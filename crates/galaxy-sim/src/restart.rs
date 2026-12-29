//! Restart files: the complete state in little-endian numbers with a SHA-256.

use crate::{
    disc::DiscBox,
    dust::Grains,
    gas::{Conserved, Gas, Motion, TRACERS},
    holes::Holes,
    system::{Body, Finest, Kind, Ledger, MASS, Settings, Stars, System, wind::Launch},
    voronoi::Domain,
};
use sha2::{Digest, Sha256};
use std::{
    io::{Error, ErrorKind, Read, Write},
    path::Path,
};

const MAGIC: u64 = u64::from_le_bytes(*b"galaxy06");
// Only the wind extension uses a new version. The original bytes, including
// their checksum, remain unchanged with the historical thermal model.
const WIND: u64 = u64::from_le_bytes(*b"galaxy07");
// The same two with a region of small cells, which follows as the last four numbers.
const FINEST: u64 = u64::from_le_bytes(*b"galaxy08");
const FINEST_WIND: u64 = u64::from_le_bytes(*b"galaxy09");
const DISC: u64 = u64::from_le_bytes(*b"discbx01");

fn invalid(message: &str) -> Error {
    Error::new(ErrorKind::InvalidData, message)
}

struct Writer(Vec<u8>);

impl Writer {
    fn count(&mut self, value: u64) {
        self.0.extend(value.to_le_bytes());
    }

    fn put(&mut self, values: &[f64]) {
        values.iter().for_each(|value| self.count(value.to_bits()));
    }

    fn sealed(mut self) -> Vec<u8> {
        let digest = Sha256::digest(&self.0);
        self.0.extend(digest);
        self.0
    }
}

struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn open(bytes: &'a [u8]) -> Result<Self, Error> {
        let Some(split) = bytes.len().checked_sub(32) else {
            return Err(invalid("restart file is too short"));
        };
        let (body, digest) = bytes.split_at(split);
        if Sha256::digest(body).as_slice() != digest {
            return Err(invalid("restart file is damaged"));
        }
        Ok(Self(body))
    }

    fn count(&mut self) -> Result<u64, Error> {
        let mut bytes = [0; 8];
        self.0.read_exact(&mut bytes)?;
        Ok(u64::from_le_bytes(bytes))
    }

    /// A length, checked against the bytes left.
    fn length(&mut self, numbers: u64) -> Result<usize, Error> {
        let count = self.count()?;
        if count > self.0.len() as u64 / (8 * numbers) {
            return Err(invalid("restart file is too short"));
        }
        Ok(count as usize)
    }

    fn get<const N: usize>(&mut self) -> Result<[f64; N], Error> {
        let mut values = [0.0; N];
        for value in &mut values {
            *value = f64::from_bits(self.count()?);
        }
        Ok(values)
    }
}

impl System {
    /// The state as bytes.
    ///
    /// # Panics
    ///
    /// If the region of small cells is not a valid one, or for the motions that only
    /// tests use.
    pub fn to_bytes(&self) -> Vec<u8> {
        assert!(
            self.finest.is_none_or(|finest| finest.valid()),
            "the region of small cells is not valid"
        );
        let mut out = Writer(Vec::new());
        let (s, l, gas) = (&self.settings, &self.ledger, &self.gas);
        let wind = self
            .stars
            .as_ref()
            .and_then(|stars| stars.wind.as_ref().map(|state| (state, stars.threshold())));
        out.count(match (self.finest.is_some(), wind.is_some()) {
            (false, false) => MAGIC,
            (false, true) => WIND,
            (true, false) => FINEST,
            (true, true) => FINEST_WIND,
        });
        out.put(&[
            s.gravity,
            s.softening,
            s.opening,
            s.courant,
            s.fall,
            s.longest_step,
            s.cell_mass,
            s.largest_volume,
        ]);
        out.count(s.lanes as u64);
        out.count(u64::from(s.gas_steps));
        out.put(&[self.time, self.pace, gas.gamma, gas.added]);
        out.put(&gas.floor);
        out.put(&gas.domain.width);
        out.count(u64::from(gas.domain.periodic == [true; 3]));
        assert!(
            matches!(gas.motion, Motion::Fixed | Motion::Flow),
            "the test motion has no restart"
        );
        out.count(u64::from(gas.motion == Motion::Flow));
        out.count(self.steps);
        out.count(self.next_name);
        out.put(&[l.exchanged, l.metals, l.expected, l.drawn]);
        for value in [l.mixed, l.refused, l.split, l.merged, l.repeated, l.united] {
            out.count(value);
        }
        out.put(&[l.accreted, l.fed, l.swallowed]);
        let holes = &self.holes;
        out.put(&[holes.boost, holes.efficiency, holes.coupling]);
        out.count(holes.neighbours as u64);
        out.count(gas.len() as u64);
        for ((site, q), name) in gas.sites.iter().zip(&gas.cells).zip(&self.names) {
            out.count(*name);
            out.put(site);
            out.put(&[q.mass, q.energy]);
            out.put(&q.momentum);
            out.put(&q.tracers);
        }
        out.count(self.bodies().len() as u64);
        for body in self.bodies() {
            out.count(body.id);
            out.count(body.kind as u64);
            out.put(&[body.mass, body.metals, body.born]);
            out.put(&body.position);
            out.put(&body.velocity);
        }
        if let Some((state, threshold)) = wind {
            out.put(&[
                state.model.fraction(),
                state.model.loading(),
                state.target,
                threshold,
            ]);
            out.0.extend(state.seed);
            out.count(state.launched.events);
            out.put(&[
                state.credited_j,
                state.launched.spent_j,
                state.launched.launched_kg,
            ]);
            out.count(state.credits_j.len() as u64);
            out.put(&state.credits_j);
        }
        if let Some(finest) = self.finest {
            out.put(&[finest.radius, finest.height, finest.volume, finest.growth]);
        }
        out.sealed()
    }

    /// Reads a state. The historical format leaves the thermal model to the
    /// caller. Wind files require matching feedback, star mass and draw seed.
    pub fn from_bytes(bytes: &[u8], stars: Option<Stars>) -> Result<Self, Error> {
        let mut input = Reader::open(bytes)?;
        let version = input.count()?;
        let (windy, refined) = match version {
            MAGIC => (false, false),
            WIND => (true, false),
            FINEST => (false, true),
            FINEST_WIND => (true, true),
            _ => return Err(invalid("not a restart file of this version")),
        };
        let wind = stars
            .as_ref()
            .and_then(|stars| stars.wind.as_ref().map(|state| (state, stars.threshold())));
        if windy != wind.is_some() {
            return Err(invalid("wind settings do not match the restart file"));
        }
        let [
            gravity,
            softening,
            opening,
            courant,
            fall,
            longest_step,
            cell_mass,
            largest_volume,
        ] = input.get()?;
        let settings = Settings {
            gravity,
            softening,
            opening,
            lanes: input.count()? as usize,
            gas_steps: u32::try_from(input.count()?)
                .map_err(|_| invalid("too many gas steps"))?
                .max(1),
            courant,
            fall,
            longest_step,
            cell_mass,
            largest_volume,
        };
        let [time, pace, gamma, added] = input.get()?;
        let floor = input.get()?;
        let domain = Domain {
            width: input.get()?,
            ..Domain::cube(0.0, input.count()? != 0)
        };
        let motion = if input.count()? != 0 {
            Motion::Flow
        } else {
            Motion::Fixed
        };
        let (steps, next_name) = (input.count()?, input.count()?);
        let [exchanged, metals, expected, drawn] = input.get()?;
        let mut ledger = Ledger {
            exchanged,
            metals,
            expected,
            drawn,
            mixed: input.count()?,
            refused: input.count()?,
            split: input.count()?,
            merged: input.count()?,
            repeated: input.count()?,
            united: input.count()?,
            ..Ledger::default()
        };
        [ledger.accreted, ledger.fed, ledger.swallowed] = input.get()?;
        let [boost, efficiency, coupling] = input.get()?;
        let holes = Holes {
            boost,
            efficiency,
            coupling,
            neighbours: input.count()? as usize,
        };
        let count = input.length(9 + TRACERS as u64)?;
        let (mut names, mut sites, mut cells) = (Vec::new(), Vec::new(), Vec::new());
        for _ in 0..count {
            names.push(input.count()?);
            sites.push(input.get()?);
            let [mass, energy] = input.get()?;
            cells.push(Conserved {
                mass,
                energy,
                momentum: input.get()?,
                tracers: input.get()?,
            });
        }
        let count = input.length(11)?;
        let mut bodies = Vec::with_capacity(count);
        for _ in 0..count {
            let id = input.count()?;
            let kind = *Kind::ALL
                .get(input.count()? as usize)
                .ok_or_else(|| invalid("unknown kind of particle"))?;
            let [mass, metals, born] = input.get()?;
            bodies.push(Body {
                id,
                kind,
                mass,
                metals,
                born,
                position: input.get()?,
                velocity: input.get()?,
            });
        }
        let saved_wind = if let Some((state, threshold)) = wind {
            let setup = [
                state.model.fraction(),
                state.model.loading(),
                state.target,
                threshold,
            ];
            let stored: [f64; 4] = input.get()?;
            let mut seed = [0; 32];
            input.0.read_exact(&mut seed)?;
            if stored != setup || seed != state.seed {
                return Err(invalid("wind or stellar model changed on restart"));
            }
            let events = input.count()?;
            let [credited_j, spent_j, launched_kg] = input.get()?;
            if input.length(1)? != names.len() {
                return Err(invalid("wrong number of wind reservoirs"));
            }
            let mut credits_j = Vec::with_capacity(names.len());
            for _ in &names {
                let [credit] = input.get()?;
                credits_j.push(credit);
            }
            let total = credits_j.iter().sum::<f64>() + spent_j;
            let original = Stars::original();
            let earned = state
                .model
                .credit(original, expected * MASS)
                .map_err(|_| invalid("invalid wind source mass"))?;
            // These are independent sums over cells, events and steps.
            let close = |a: f64, b: f64| (a - b).abs() <= 1e-8 * a.max(b);
            if [total, credited_j, spent_j, launched_kg]
                .iter()
                .chain(&credits_j)
                .any(|x| !x.is_finite() || *x < 0.0)
                || !close(total, credited_j)
                || !close(earned, credited_j)
                || (events == 0) != (launched_kg == 0.0)
                || (events == 0) != (spent_j == 0.0)
                || (events > 0
                    && !state
                        .model
                        .event_energy(original, launched_kg)
                        .is_ok_and(|cost| close(cost, spent_j)))
            {
                return Err(invalid("inconsistent wind budget"));
            }
            Some((
                credits_j,
                credited_j,
                Launch {
                    events,
                    launched_kg,
                    spent_j,
                },
            ))
        } else {
            None
        };
        let finest = if refined {
            let [radius, height, volume, growth] = input.get()?;
            let finest = Finest {
                radius,
                height,
                volume,
                growth,
            };
            if !finest.valid() {
                return Err(invalid("the region of small cells is not valid"));
            }
            Some(finest)
        } else {
            None
        };
        if !input.0.is_empty() {
            return Err(invalid("restart file is too long"));
        }
        let mut gas = Gas::restore(domain, gamma, motion, sites, cells)
            .map_err(|error| Error::other(error.to_string()))?;
        gas.floor = floor;
        gas.added = added;
        let mut system = Self::resume(settings, stars, gas, names, bodies, next_name)
            .map_err(|error| Error::other(error.to_string()))?;
        system.time = time;
        system.pace = pace;
        system.steps = steps;
        system.ledger = ledger;
        system.holes = holes;
        system.finest = finest;
        if let Some((credits, earned, launched)) = saved_wind {
            let wind = system
                .wind_mut()
                .ok_or_else(|| invalid("missing wind model"))?;
            wind.credits_j = credits;
            wind.credited_j = earned;
            wind.launched = launched;
        }
        Ok(system)
    }

    /// Writes the state next to `path` and then moves it there.
    pub fn save(&self, path: &Path) -> Result<(), Error> {
        write(path, &self.to_bytes())
    }
}

fn write(path: &Path, bytes: &[u8]) -> Result<(), Error> {
    let part = path.with_extension("part");
    let mut file = std::fs::File::create(&part)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    std::fs::rename(part, path)
}

impl DiscBox {
    /// The state as bytes.
    ///
    /// # Panics
    ///
    /// If several processes divide it, see [`DiscBox::unite`].
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Writer(Vec::new());
        let gas = &self.gas;
        assert!(gas.part().is_none(), "the cells are not united");
        out.count(DISC);
        let setup = self.setup();
        out.count(setup.len() as u64);
        out.put(&setup);
        out.put(&[self.time, self.cooled, gas.gamma, gas.added]);
        out.put(&gas.floor);
        out.put(&gas.domain.width);
        out.put(&[gas.domain.shear.rate, gas.domain.shear.moved]);
        out.count(self.steps);
        out.count(self.repeated);
        out.count(gas.len() as u64);
        for (cell, (site, q)) in gas.sites.iter().zip(&gas.cells).enumerate() {
            out.put(site);
            out.put(&[q.mass, q.energy]);
            out.put(&q.momentum);
            out.put(&q.tracers);
            let dust = self.dust.as_ref().map(|dust| dust.cells[cell]);
            let dust = dust.unwrap_or_default();
            out.put(&[dust.mass]);
            out.put(&dust.momentum);
        }
        out.sealed()
    }

    /// Puts a saved state into this box, which has the same setup.
    pub fn load(&mut self, bytes: &[u8]) -> Result<(), Error> {
        let mut input = Reader::open(bytes)?;
        if input.count()? != DISC {
            return Err(invalid("not a restart file of this version"));
        }
        let setup = self.setup();
        let other = || invalid("the file belongs to another setup");
        if input.length(1)? != setup.len() {
            return Err(other());
        }
        for number in setup {
            if input.get()? != [number] {
                return Err(other());
            }
        }
        let [time, cooled, gamma, added] = input.get()?;
        let floor = input.get()?;
        let mut domain = self.gas.domain;
        domain.width = input.get()?;
        [domain.shear.rate, domain.shear.moved] = input.get()?;
        let (steps, repeated) = (input.count()?, input.count()?);
        let count = input.length(12 + TRACERS as u64)?;
        let (mut sites, mut cells, mut grains) = (Vec::new(), Vec::new(), Vec::new());
        for _ in 0..count {
            sites.push(input.get()?);
            let [mass, energy] = input.get()?;
            cells.push(Conserved {
                mass,
                energy,
                momentum: input.get()?,
                tracers: input.get()?,
            });
            let [mass] = input.get()?;
            grains.push(Grains {
                mass,
                momentum: input.get()?,
            });
        }
        if !input.0.is_empty() {
            return Err(invalid("restart file is too long"));
        }
        let failed = |error: &dyn std::fmt::Display| Error::other(error.to_string());
        let mut gas = Gas::restore(domain, gamma, self.gas.motion, sites, cells)
            .map_err(|error| failed(&error))?;
        gas.floor = floor;
        gas.added = added;
        (self.gas, self.time, self.cooled) = (gas, time, cooled);
        (self.steps, self.repeated) = (steps, repeated);
        if let Some(dust) = &mut self.dust {
            dust.cells = grains;
        }
        self.attract().map_err(|error| failed(&error))
    }

    /// Writes the state next to `path` and then moves it there.
    pub fn save(&self, path: &Path) -> Result<(), Error> {
        write(path, &self.to_bytes())
    }
}
