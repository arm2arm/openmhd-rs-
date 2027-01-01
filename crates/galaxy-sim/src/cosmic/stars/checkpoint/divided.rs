//! Synchronized, rank-owned stellar source checkpoint. No process assembles
//! a global particle or mesh table. Only metadata and one K08 orbit are common.
use super::{
    Accuracy, BAD, Background, Conserved, CosmicError as Error, Dark, Domain, FlatLambdaCdm, GAMMA,
    Gas, Input, K08Config, Motion, Output, Star, StarConfig, StellarSources, Universe, header,
};
use crate::{
    cosmic::{GravityClock, StellarField, ThermalHistory},
    gas::bounds,
    magnetic::carried::{Carried, Heat},
};
use mhd_parallel::peers::{self, Peers, current, profile::phase, range};
use pages::Layout;
use sha2::{Digest, Sha256};
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::Path;

mod field;
mod pages;
mod rows;

const HEADER: usize = 2048;
const END: usize = HEADER - 32;
const MAGIC: &[u8; 8] = b"C3part01";
// Distinct from a dark-only clock at the same accuracy and depth.
// Preserve every byte of the original shared and dark-only layouts.
const PARTICLES: &[u8; 8] = b"C3part02";
// Adds a clock tag, wind budgets and one credit per gas row.
const WIND: &[u8; 8] = b"C3part03";
// Adds the seed, damped field ledgers and gas-ordered A and energy pages.
const MAGNETIC: &[u8; 8] = b"C3part04";
const MISMATCH: Error = Error::Setup("different distributed checkpoint settings or paths");

// A rank with a local error stays in the same vote as all other ranks.
// Never start an exchange, mesh rebuild or publication after a failed vote.
fn together<T>(local: Result<T, Error>) -> Result<T, Error> {
    if peers::agree(local.is_ok()) {
        local
    } else {
        Err(local.err().unwrap_or(Error::Setup(
            "another rank rejected the distributed checkpoint",
        )))
    }
}

fn consistent(bytes: &[u8]) -> Result<(), Error> {
    let digest: [u8; 32] = Sha256::digest(bytes).into();
    if peers::alike(&digest.map(f64::from)) {
        Ok(())
    } else {
        Err(MISMATCH)
    }
}

fn team(path: &Path, write: bool) -> Result<std::sync::Arc<dyn Peers>, Error> {
    let peers = current().ok_or(Error::Setup("distributed checkpoint requires peers"))?;
    let mut name = vec![u8::from(write)];
    name.extend(path.as_os_str().as_encoded_bytes());
    consistent(&name)?;
    Ok(peers)
}

#[derive(Clone, Copy)]
struct Settings<'a> {
    thermal: &'a ThermalHistory,
    background: FlatLambdaCdm,
    accuracy: Accuracy,
    config: StarConfig,
    k08: Option<K08Config>,
    clock: GravityClock,
    seed: Option<f64>,
}

impl Settings<'_> {
    fn key(self) -> Result<Output, Error> {
        let (mode, eta, depth) = self.clock.settings();
        let magic = match (self.config.wind, self.clock) {
            _ if self.seed.is_some() => MAGNETIC,
            (Some(_), _) => WIND,
            (_, GravityClock::Particles(..)) => PARTICLES,
            _ => MAGIC,
        };
        let mut out = Output(magic.to_vec());
        if self.config.wind.is_some() || self.seed.is_some() {
            out.number(mode as u64);
        }
        if let Some(seed) = self.seed {
            if !seed.is_finite() || seed < 0. {
                return Err(BAD);
            }
            out.put(&[seed]);
        }
        if self.clock != GravityClock::Shared && !(eta.is_finite() && eta > 0. && depth <= 16) {
            return Err(BAD);
        }
        out.put(&[eta, f64::from(depth)]);
        out.0.extend(
            header(
                self.background,
                self.accuracy,
                self.config,
                self.k08,
                self.thermal,
            )?
            .0,
        );
        Ok(out)
    }
}

struct State {
    field: Option<Carried>,
    sources: Box<StellarSources>,
    a: f64,
    width: f64,
    motion: Motion,
    floor: [f64; 2],
    faint: f64,
    added: f64,
    cool: f64,
    released: f64,
    pace: f64,
    steps: u64,
    repeated: u64,
    writers: usize,
    counts: [usize; 3],
}

impl State {
    fn encode(run: &Universe, peers: &dyn Peers, clock: GravityClock) -> Result<Vec<u8>, Error> {
        let s = run.sources().ok_or(BAD)?;
        let gas = &run.gas;
        let part = gas.part().ok_or(BAD)?;
        let (rank, size) = (peers.rank(), peers.size());
        let stars = s.divided_stars.ok_or(BAD)?;
        let dark = run.divided.ok_or(BAD)?;
        let cells = gas.count();
        if part.bounds() != bounds(cells, size)
            || gas.own().len() != s.expected_by_cell.len()
            || gas.own().end
                > gas
                    .cells
                    .len()
                    .min(gas.sites.len())
                    .min(gas.mesh.shapes.len())
            || run.dark.len() != range(rank, size, dark).len()
            || s.stars.len() != stars.saturating_sub(rank).div_ceil(size)
            || gas.domain.shear != Default::default()
            || gas.gamma != GAMMA
            || gas.domain.width != [gas.domain.width[0]; 3]
            || gas.domain.periodic != [true; 3]
            || run.weighed != run.a
            || run.lightest != 0.0
            || run.heaviest != 0.0
            || s.config.wind != s.wind.as_ref().map(|w| w.model)
            || s.wind.as_ref().is_some_and(|w| {
                w.credits_j.len() != gas.own().len()
                    || w.credits_j.iter().any(|&v| v < 0. || !v.is_finite())
            })
            || (s.wind.is_none() && (s.last.scaled_wind != 0. || s.total.scaled_wind != 0.))
        {
            return Err(BAD);
        }
        let settings = Settings {
            thermal: &s.thermal,
            background: run.background,
            accuracy: run.accuracy,
            config: s.config,
            k08: run.k08().map(|m| m.config),
            seed: s.magnetic_seed,
            clock,
        };
        let mut out = settings.key()?;
        for n in [size, cells, dark, stars] {
            out.number(n as u64);
        }
        out.put(&[
            run.a,
            s.start_a,
            s.threshold(),
            run.released,
            run.pace,
            gas.domain.width[0],
            gas.faint,
            gas.cool,
            gas.added,
        ]);
        out.put(&gas.floor);
        // Keep the original fixed and flow bytes. Only MPI-capable motions
        // may be restored with a different owner layout.
        out.number(match gas.motion {
            Motion::Fixed => 0,
            Motion::Flow => 1,
            Motion::Collapsing => 2,
            Motion::Angled => 3,
            _ => return Err(BAD),
        });
        out.number(run.steps);
        out.number(run.repeated);
        out.budget(&s.last);
        out.budget(&s.total);
        if let Some(model) = run.k08() {
            out.k08(model);
        }
        if let Some(w) = &s.wind {
            out.number(w.launched.events);
            out.put(&[
                w.credited_j,
                s.divided_pending,
                w.launched.spent_j,
                w.launched.launched_kg,
                s.last.scaled_wind,
                s.total.scaled_wind,
            ]);
        }
        field::encode(run, settings, &mut out)?;
        if out.0.len() > END {
            return Err(BAD);
        }
        out.0.resize(END, 0);
        out.0.extend(Sha256::digest(&out.0));
        // Apply the same control and common-state checks before writing.
        Self::decode(&out.0, settings)?;
        Ok(out.0)
    }

    fn decode(bytes: &[u8], settings: Settings<'_>) -> Result<Self, Error> {
        if bytes.len() != HEADER || Sha256::digest(&bytes[..END]).as_slice() != &bytes[END..] {
            return Err(BAD);
        }
        let key = settings.key()?;
        let mut input = Input(
            bytes[..END]
                .strip_prefix(key.0.as_slice())
                .ok_or(MISMATCH)?,
        );
        let mut dims = [0; 4];
        for dim in &mut dims {
            *dim = usize::try_from(input.number()?).map_err(|_| BAD)?;
        }
        let [writers, cells, dark, stars] = dims;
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
            2 => Motion::Collapsing,
            3 => Motion::Angled,
            _ => return Err(BAD),
        };
        let steps = input.number()?;
        let repeated = input.number()?;
        // Never allocate the global gas count on a reader.
        let mut sources = Box::new(StellarSources::local(
            settings.config,
            start,
            0,
            settings.thermal.clone(),
        )?);
        sources.divided_stars = Some(stars);
        sources.last = input.budget()?;
        sources.total = input.budget()?;
        sources.set_epoch(a)?;
        if !(start <= a
            && a <= 1.0
            && sources.threshold() == threshold
            && width > 0.
            && pace > 0.
            && faint > 0.
            && sources.last.seconds >= 0.
            && sources.total.seconds >= sources.last.seconds
            && (steps == 0) == (a == start)
            && (steps == 0) == (sources.total.seconds == 0.)
            && (steps != 0 || stars == 0)
            && (settings.clock == GravityClock::Shared || dark != 0))
        {
            return Err(BAD);
        }
        if let Some(bh) = settings.k08 {
            bh.validate(start, width, dark, cells)?;
            sources.k08 = Some(input.k08(bh, a, width)?);
        }
        if let Some(w) = &mut sources.wind {
            let events = input.number()?;
            let [earned, pending, spent, mass, last, total] = input.get()?;
            let close = |x: f64, y: f64| {
                x.is_finite() && y.is_finite() && (x - y).abs() <= 1e-10 * x.abs().max(y.abs())
            };
            let model_credit = w
                .model
                .credit(
                    StellarSources::original(),
                    sources.total.expected * settings.config.mass_kg(),
                )
                .map_err(|_| BAD)?;
            // Each debit enters the work at its own epoch. The last
            // debit has the known weight a². Earlier debits lie between
            // start² and a², so their sum has the same bounds.
            let maximum = a * a * spent / settings.config.joules();
            let minimum = last + (start / a).powi(2) * (maximum - last);
            if !(earned >= 0.
                && pending >= 0.
                && spent >= 0.
                && mass >= 0.
                && last >= 0.
                && total >= last
                // If the final work vanishes, only the previous
                // intervals can account for any recorded launches.
                && events <= steps.saturating_sub(u64::from(last == 0.))
                    .saturating_mul((cells / 2) as u64)
                && (events == 0) == (mass == 0.)
                && (events == 0) == (spent == 0.)
                && (events == 0) == (total == 0.)
                && (steps > 0 || earned == 0.)
                && close(earned, spent + pending)
                && close(earned, model_credit)
                && maximum.is_finite()
                && (total >= minimum || close(total, minimum))
                && (total <= maximum || close(total, maximum))
                && (steps != 1 || (last == total && close(total, maximum)))
                && (events != 1 || last == 0. || last == total))
            {
                return Err(BAD);
            }
            if mass > 0. {
                let expected = w
                    .model
                    .event_energy(StellarSources::original(), mass)
                    .map_err(|_| BAD)?;
                if !close(expected, spent) {
                    return Err(BAD);
                }
            }
            w.launched.events = events;
            w.credited_j = earned;
            sources.divided_pending = pending;
            w.launched.spent_j = spent;
            w.launched.launched_kg = mass;
            sources.last.scaled_wind = last;
            sources.total.scaled_wind = total;
        }
        let field = field::decode(&mut input, settings, a)?;
        if input.0.iter().any(|&v| v != 0) {
            return Err(BAD);
        }
        Ok(Self {
            field,
            sources,
            a,
            width,
            motion,
            floor,
            faint,
            added,
            cool,
            released,
            pace,
            steps,
            repeated,
            writers,
            counts: [cells, dark, stars],
        })
    }
}

// All ranks have agreed on the header and checked their local rows.
// A valid page digest by itself cannot establish a valid total reserve.
fn check_reserve(s: &StellarSources, p: &dyn Peers) -> Result<(), Error> {
    if let Some(w) = &s.wind {
        let pending = super::super::wind_mpi::total(p, w.credits_j.iter().copied())?;
        if pending != s.divided_pending {
            return Err(BAD);
        }
    }
    Ok(())
}

impl Universe {
    /// Identifies the block-checksummed distributed stellar restart format.
    pub const DIVIDED_STELLAR_MAGIC: [u8; 8] = *MAGIC;

    /// Same page layout, binding the next step to all collisionless pairs.
    pub const PARTICLE_BLOCK_MAGIC: [u8; 8] = *PARTICLES;

    /// Per-cell wind reserves, global budgets and an explicit clock tag.
    pub const DIVIDED_WIND_MAGIC: [u8; 8] = *WIND;

    /// A damped magnetic field and its energy ledger in the same file.
    pub const DIVIDED_MAGNETIC_MAGIC: [u8; 8] = *MAGNETIC;

    /// Collectively replace a file on a shared filesystem at a synchronized
    /// endpoint of a divided G3 run, with optional winds and one K08 sink.
    /// The caller records the *next* short-range dark clock as (eta, depth)
    /// or None for the ordinary step. The clock is checked on reopening.
    /// Only a successful collective write is renamed onto the destination.
    pub fn write_divided_checkpoint(
        &self,
        path: &Path,
        dark_clock: Option<(f64, u8)>,
    ) -> Result<(), Error> {
        self.write_divided_checkpoint_with_clock(path, dark_clock.into())
    }

    /// As [Self::write_divided_checkpoint], including the choice of
    /// short-range pair species for the next interval.
    pub fn write_divided_checkpoint_with_clock(
        &self,
        path: &Path,
        clock: GravityClock,
    ) -> Result<(), Error> {
        let peers = team(path, true)?;
        let meta = together(State::encode(self, &*peers, clock))?;
        consistent(&meta)?;
        let size = peers.size();
        let rank = peers.rank();
        let s = self.sources().ok_or(BAD)?;
        check_reserve(s, &*peers)?;
        let layout = Layout::new(
            size,
            [self.gas.count(), self.particles(), s.star_count()],
            s.wind.is_some(),
        )?
        .with_field(s.magnetic_seed.is_some());
        let mut name = path.as_os_str().to_os_string();
        name.push(".part");
        let temp = Path::new(&name);
        let root = rank == 0;
        let mut created = false;
        let mut publish = || -> Result<(), Error> {
            together(if root {
                (|| {
                    let mut file = File::create_new(temp)?;
                    created = true;
                    file.set_len(layout.length)?;
                    file.write_all(&meta)?;
                    Ok(())
                })()
            } else {
                Ok(())
            })?;
            let write = || -> Result<(), Error> {
                let mut file = OpenOptions::new().read(true).write(true).open(temp)?;
                let mut prefix = [0; HEADER];
                file.read_exact(&mut prefix)?;
                if prefix.as_slice() != meta || file.metadata()?.len() != layout.length {
                    return Err(BAD);
                }
                phase("checkpoint rows", || {
                    layout.write_rows(&mut file, &meta[END..], self, s, rank, size)
                })?;
                phase("checkpoint sync", || file.sync_all())?;
                Ok(())
            };
            together(write())?;
            together(if root {
                fs::rename(temp, path).map_err(Error::from)
            } else {
                Ok(())
            })
        };
        let result = publish();
        if result.is_err() && created {
            let _ = fs::remove_file(temp);
        }
        result
    }

    /// Restore a synchronized source checkpoint under the current peer
    /// layout. The rank count can change. All ranks must specify the same
    /// original controls, random key, optional sink and next clock. The
    /// returned box is divided even for one reader. This function rebuilds
    /// the moving mesh and recomputes forces including stars and the sink.
    pub fn from_divided_checkpoint(
        path: &Path,
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        config: StarConfig,
        k08: Option<K08Config>,
        dark_clock: Option<(f64, u8)>,
    ) -> Result<Self, Error> {
        Self::from_divided_checkpoint_with_clock(
            path,
            background,
            accuracy,
            config,
            k08,
            dark_clock.into(),
        )
    }

    /// As [Self::from_divided_checkpoint], with an explicit next clock.
    /// The reader rejects other pair choices even at equal eta and depth.
    pub fn from_divided_checkpoint_with_clock(
        path: &Path,
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        config: StarConfig,
        k08: Option<K08Config>,
        clock: GravityClock,
    ) -> Result<Self, Error> {
        Self::from_divided_checkpoint_with_radiation(
            path,
            background,
            accuracy,
            config,
            k08,
            clock,
            Background::zero(),
        )
    }

    /// Collectively require the original UV history along with the gravity clock.
    pub fn from_divided_checkpoint_with_radiation(
        path: &Path,
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        config: StarConfig,
        k08: Option<K08Config>,
        clock: GravityClock,
        thermal: impl Into<ThermalHistory>,
    ) -> Result<Self, Error> {
        Self::read_source_checkpoint(
            path,
            Settings {
                thermal: &thermal.into(),
                background,
                accuracy,
                config,
                k08,
                clock,
                seed: None,
            },
        )
    }

    /// Restore the coupled MPI box. Require the exact seed and clock as
    /// well as the original source model and radiation history.
    pub fn from_divided_magnetic_checkpoint(
        path: &Path,
        background: FlatLambdaCdm,
        accuracy: Accuracy,
        config: StarConfig,
        k08: Option<K08Config>,
        model: StellarField,
        thermal: impl Into<ThermalHistory>,
    ) -> Result<Self, Error> {
        Self::read_source_checkpoint(
            path,
            Settings {
                thermal: &thermal.into(),
                background,
                accuracy,
                config,
                k08,
                clock: model.clock,
                seed: Some(model.seed),
            },
        )
    }

    fn read_source_checkpoint(path: &Path, settings: Settings<'_>) -> Result<Self, Error> {
        let peers = team(path, false)?;
        let mut bytes = [0; HEADER];
        let mut open = || -> Result<_, Error> {
            let mut file = File::open(path)?;
            file.read_exact(&mut bytes)?;
            let state = State::decode(&bytes, settings)?;
            let layout = Layout::new(state.writers, state.counts, state.sources.wind.is_some())?
                .with_field(state.field.is_some());
            if file.metadata()?.len() != layout.length {
                return Err(BAD);
            }
            Ok((file, state, layout))
        };
        let (mut file, mut state, layout) = together(open())?;
        consistent(&bytes[END..])?;
        let mut rows = together(phase("checkpoint read", || {
            layout.read_rows(&mut file, &bytes[END..], &mut state, &*peers)
        }))?;
        check_reserve(&state.sources, &*peers)?;
        state.sources.stars = rows.distribute_stars(&state, &*peers)?;
        let [cells, dark, _] = state.counts;
        let mut gas = Gas::divided(
            Domain::cube(state.width, true),
            GAMMA,
            state.motion,
            cells,
            (rows.sites, rows.gas),
            &rows.volumes,
        )?;
        (gas.floor, gas.added, gas.faint, gas.cool) =
            (state.floor, state.added, state.faint, state.cool);
        let mut run = Self::with(
            settings.background,
            settings.accuracy,
            state.a,
            gas,
            rows.dark,
            Some(dark),
            Some(state.sources),
        )?;
        (run.steps, run.repeated, run.released, run.pace) =
            (state.steps, state.repeated, state.released, state.pace);
        if let Some(mut field) = state.field {
            let model = StellarField {
                seed: settings.seed.ok_or(BAD)?,
                clock: settings.clock,
            };
            let first = run.gas.own().start;
            let values = run.gas.rows(|i| rows.field[i - first]);
            field.potential = values.iter().map(|&[x, y, z, _]| [x, y, z]).collect();
            field.heat.as_mut().ok_or(BAD)?.energy = values.iter().map(|r| r[3]).collect();
            run.restore_stellar_field(model, field)?;
        }
        Ok(run)
    }
}
