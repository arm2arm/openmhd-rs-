//! Source-enabled boxes have their own versioned, checksummed format. The
//! ordering of the fixed gas and dark catalogues, and of births, is persistent.
use super::{
    CosmicError, SourceBudget, Star, StarConfig, StellarSources, Universe, single_process,
};
use crate::{
    cosmic::{Accuracy, Dark, GAMMA},
    gas::{Conserved, Gas, Motion},
    voronoi::Domain,
};
use cosmology::FlatLambdaCdm;
use galaxy_types::{CellId, EntityId, ParticleId};
use sha2::{Digest, Sha256};

const BAD: CosmicError = CosmicError::Setup("invalid stellar checkpoint");

struct Output(Vec<u8>);

impl Output {
    fn number(&mut self, n: u64) {
        self.0.extend(n.to_le_bytes());
    }

    fn put(&mut self, values: &[f64]) {
        for &v in values {
            self.number(v.to_bits());
        }
    }

    fn budget(&mut self, b: &SourceBudget) {
        self.put(&[
            b.seconds,
            b.formed,
            b.returned,
            b.expected,
            b.drawn,
            b.new_metals,
            b.stellar_metals,
            b.cooled,
            b.heated,
            b.supernovae,
            b.stellar_thermal,
            b.stellar_kinetic,
            b.scaled_thermal,
            b.scaled_binding,
        ]);
        self.put(&b.stellar_momentum);
    }
}

struct Input<'a>(&'a [u8]);

impl Input<'_> {
    fn number(&mut self) -> Result<u64, CosmicError> {
        let (bytes, rest) = self.0.split_first_chunk().ok_or(BAD)?;
        self.0 = rest;
        Ok(u64::from_le_bytes(*bytes))
    }

    fn size(&mut self, words: usize) -> Result<usize, CosmicError> {
        let n = usize::try_from(self.number()?).map_err(|_| BAD)?;
        if n > self.0.len() / (8 * words) {
            return Err(BAD);
        }
        Ok(n)
    }

    fn get<const N: usize>(&mut self) -> Result<[f64; N], CosmicError> {
        let mut row = [0.0; N];
        for value in &mut row {
            *value = f64::from_bits(self.number()?);
            if !value.is_finite() {
                return Err(BAD);
            }
        }
        Ok(row)
    }

    fn budget(&mut self) -> Result<SourceBudget, CosmicError> {
        let [
            seconds,
            formed,
            returned,
            expected,
            drawn,
            new_metals,
            stellar_metals,
            cooled,
            heated,
            supernovae,
            stellar_thermal,
            stellar_kinetic,
            scaled_thermal,
            scaled_binding,
        ] = self.get()?;
        Ok(SourceBudget {
            seconds,
            formed,
            returned,
            expected,
            drawn,
            new_metals,
            stellar_metals,
            cooled,
            heated,
            supernovae,
            stellar_thermal,
            stellar_kinetic,
            scaled_thermal,
            scaled_binding,
            stellar_momentum: self.get()?,
            scaled_wind: 0.0,
        })
    }
}

// Bind the cosmology, time and force controls, units and draw stream. H(1),
// the mean density today and G determine the flat background.
fn header(
    background: FlatLambdaCdm,
    accuracy: Accuracy,
    config: StarConfig,
) -> Result<Output, CosmicError> {
    let mut out = Output(match config.wind {
        Some(wind) => {
            let mut prefix = Universe::WIND_MAGIC.to_vec();
            prefix.extend(wind.fraction().to_le_bytes());
            prefix.extend(wind.loading().to_le_bytes());
            prefix
        }
        None => Universe::STELLAR_MAGIC.to_vec(),
    });
    out.put(&[
        background.hubble(1.0).map_err(|_| BAD)?,
        background.mean_density_today(),
        background.gravitational_constant(),
        accuracy.softening,
        accuracy.opening,
        accuracy.longest,
        accuracy.fall,
        accuracy.courant,
        accuracy.cool,
        config.h,
        config.target_mass,
        config.mass_kg(),
        config.length_m(),
    ]);
    out.number(accuracy.mesh as u64);
    out.number(u64::from(accuracy.gas_steps));
    out.0.extend(config.seed);
    Ok(out)
}

impl Universe {
    /// Identifies the G3 zero-UV source model and its restart schema.
    pub const STELLAR_MAGIC: [u8; 8] = *b"C3star01";
    /// Also records the kinetic model, event totals and per-cell reserves.
    pub const WIND_MAGIC: [u8; 8] = *b"C3wind01";

    /// Little-endian state at a common endpoint. The payload ends in SHA-256.
    pub fn stellar_checkpoint(&self) -> Result<Vec<u8>, CosmicError> {
        let s = self
            .sources()
            .ok_or(CosmicError::Setup("stellar sources are disabled"))?;
        let mut out = header(self.background, self.accuracy, s.config)?;
        let gas = &self.gas;
        out.put(&[
            self.a,
            s.start_a,
            s.threshold(),
            self.released,
            self.pace,
            gas.domain.width[0],
            gas.faint,
            gas.cool,
            gas.added,
        ]);
        out.put(&gas.floor);
        out.number(u64::from(gas.motion == Motion::Flow));
        out.number(self.steps);
        out.number(self.repeated);
        out.budget(&s.last);
        out.budget(&s.total);
        out.number(gas.len() as u64);
        if let Some(wind) = &s.wind {
            out.number(wind.launched.events);
            out.put(&[
                wind.credited_j,
                wind.launched.spent_j,
                wind.launched.launched_kg,
                s.last.scaled_wind,
                s.total.scaled_wind,
            ]);
            out.put(&wind.credits_j);
        }
        for ((site, q), expected) in gas.sites.iter().zip(&gas.cells).zip(&s.expected_by_cell) {
            out.put(site);
            out.put(&[q.mass, q.energy, *expected]);
            out.put(&q.momentum);
            out.put(&q.tracers);
        }
        out.number(self.dark.len() as u64);
        for p in &self.dark {
            out.put(&[p.mass]);
            out.put(&p.position);
            out.put(&p.velocity);
        }
        out.number(s.stars.len() as u64);
        for p in &s.stars {
            out.number(p.id.entity().counter());
            out.number(p.parent.entity().counter());
            out.number(p.step);
            out.put(&[p.birth_a, p.birth_seconds, p.mass, p.metals, p.thermal]);
            out.put(&p.position);
            out.put(&p.velocity);
        }
        let digest = Sha256::digest(&out.0);
        out.0.extend(digest);
        Ok(out.0)
    }

    /// Requires the same source parameters, background and accuracy. The mesh
    /// and TreePM field are rebuilt with *all* matter at this endpoint.
    pub fn from_stellar_checkpoint(
        bytes: &[u8],
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        config: StarConfig,
    ) -> Result<Self, CosmicError> {
        single_process()?;
        let (data, digest) = bytes
            .split_at_checked(bytes.len().checked_sub(32).ok_or(BAD)?)
            .ok_or(BAD)?;
        if Sha256::digest(data).as_slice() != digest {
            return Err(BAD);
        }
        let key = header(background, accuracy, config)?;
        let mut input = Input(
            data.strip_prefix(key.0.as_slice())
                .ok_or(CosmicError::Setup(
                    "stellar checkpoint version or configuration mismatch",
                ))?,
        );
        let [
            a,
            start,
            threshold,
            released,
            pace,
            width,
            faint,
            cool,
            added,
        ] = input.get()?;
        let floor = input.get()?;
        let motion = match input.number()? {
            0 => Motion::Fixed,
            1 => Motion::Flow,
            _ => return Err(BAD),
        };
        let steps = input.number()?;
        let repeated = input.number()?;
        let last = input.budget()?;
        let total = input.budget()?;
        let count = input.size(13)?;
        let mut sources = StellarSources::new(config, start, count)?;
        if !(start <= a
            && a <= 1.0
            && sources.threshold() == threshold
            && width > 0.0
            && pace > 0.0)
        {
            return Err(BAD);
        }
        (sources.last, sources.total) = (last, total);
        if let Some(wind) = &mut sources.wind {
            wind.launched.events = input.number()?;
            let [earned, spent, launched, last_work, total_work] = input.get()?;
            if [earned, spent, launched, last_work, total_work]
                .iter()
                .any(|&v| v < 0.0)
                || total_work < last_work
            {
                return Err(BAD);
            }
            wind.credited_j = earned;
            wind.launched.spent_j = spent;
            wind.launched.launched_kg = launched;
            sources.last.scaled_wind = last_work;
            sources.total.scaled_wind = total_work;
            for credit in &mut wind.credits_j {
                *credit = input.get::<1>()?[0];
                if *credit < 0.0 {
                    return Err(BAD);
                }
            }
        }
        let mut sites = Vec::with_capacity(count);
        let mut cells = Vec::with_capacity(count);
        for expected in &mut sources.expected_by_cell {
            sites.push(input.get()?);
            let [mass, energy, locked] = input.get()?;
            *expected = locked;
            let q = Conserved {
                mass,
                energy,
                momentum: input.get()?,
                tracers: input.get()?,
            };
            if !(mass > 0.0 && q.thermal() > 0.0 && locked >= 0.0) {
                return Err(BAD);
            }
            cells.push(q);
        }
        let mut dark = Vec::new();
        for _ in 0..input.size(7)? {
            dark.push(Dark {
                mass: input.get::<1>()?[0],
                position: input.get()?,
                velocity: input.get()?,
            });
        }
        for i in 0..input.size(14)? {
            let id = input.number()?;
            let parent = input.number()?;
            let step = input.number()?;
            let [birth_a, birth_seconds, mass, metals, thermal] = input.get()?;
            if !(id == (count + dark.len() + i) as u64
                && parent < count as u64
                && step > 0
                && step <= steps
                && start < birth_a
                && birth_a <= a
                && birth_seconds > 0.0
                && birth_seconds <= total.seconds
                && mass > 0.0
                && metals >= 0.0
                && thermal >= 0.0)
            {
                return Err(BAD);
            }
            sources.stars.push(Star {
                id: ParticleId::new(EntityId::new(0, id)),
                parent: CellId::new(EntityId::new(0, parent)),
                step,
                birth_a,
                birth_seconds,
                mass,
                metals,
                thermal,
                position: input.get()?,
                velocity: input.get()?,
            });
        }
        if !input.0.is_empty() {
            return Err(BAD);
        }
        let mut gas = Gas::restore(Domain::cube(width, true), GAMMA, motion, sites, cells)?;
        (gas.floor, gas.added, gas.faint, gas.cool) = (floor, added, faint, cool);
        let mut run = Self::with(
            background,
            accuracy,
            a,
            gas,
            dark,
            None,
            Some(Box::new(sources)),
        )?;
        (run.steps, run.repeated, run.released, run.pace) = (steps, repeated, released, pace);
        Ok(run)
    }
}
