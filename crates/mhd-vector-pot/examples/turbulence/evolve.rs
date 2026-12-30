//! The time loop and the first motions of turbulent discs.
use mhd_vector_pot::shearing::{ShearingBox, StageLimit};
use std::{
    error::Error,
    f64::consts::TAU,
    fs::{self, OpenOptions},
    io::Write,
    path::Path,
    time::Instant,
};

pub type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// The cooling starts at this time.
pub const HEATED: f64 = 10.0;
/// Longest step.
const CAP: f64 = 1.0 / 64.0;
/// Part of the largest stable step.
const SAFE: f64 = 0.9;
/// Steps without a longer one after a failure.
const HOLD: u64 = 32;
const ROW: f64 = 0.25;
const MAP: f64 = 25.0;
/// The first motions have waves of at least the width of the box divided by this.
const WAVES: i32 = 16;
/// Root mean square of each component of the first velocity.
const STIRRED: f64 = 0.5;

/// Numbers in [0, 1) that depend on the seed alone.
struct Dice(u64);

impl Dice {
    fn roll(&mut self) -> f64 {
        // SplitMix64
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) >> 11) as f64 / (1_u64 << 53) as f64
    }
}

/// Wave numbers and, for both components, the amplitudes of cosine and sine.
pub type Wave = ([i32; 2], [[f64; 2]; 2]);

/// The same random motions for every grid, in all waves up to `WAVES` along each axis.
pub fn motions(seed: u64) -> Vec<Wave> {
    let mut dice = Dice(seed);
    let mut waves = Vec::new();
    for ky in 0..=WAVES {
        for kx in -WAVES..=WAVES {
            // The other half of the waves is the same again.
            if ky == 0 && kx <= 0 {
                continue;
            }
            let part = [(); 2].map(|()| {
                let (size, angle) = (dice.roll(), TAU * dice.roll());
                [size * angle.cos(), size * angle.sin()]
            });
            waves.push(([kx, ky], part));
        }
    }
    let power = |k: usize| {
        let sum = |w: &Wave| 0.5 * (w.1[k][0].powi(2) + w.1[k][1].powi(2));
        waves.iter().map(sum).sum::<f64>().sqrt()
    };
    let scale = [STIRRED / power(0), STIRRED / power(1)];
    for (_, part) in &mut waves {
        for k in 0..2 {
            part[k] = part[k].map(|x| x * scale[k]);
        }
    }
    waves
}

/// A step of at most `longest` that does not leave a much shorter one before the
/// next row. Close to the row the difference of the times is exact.
fn next_step(time: f64, longest: f64) -> f64 {
    let left = (time / ROW).floor() * ROW + ROW - time;
    if left <= longest {
        left
    } else {
        longest.min(0.5 * left)
    }
}

/// What a run is asked to do.
pub struct Case<'a> {
    pub beta: f64,
    pub end: f64,
    pub hours: f64,
    pub split: bool,
    pub folder: &'a Path,
    pub columns: &'a str,
}

/// Steps, halved trials and steps with first-order fluxes around some cell.
pub type Counts = [u64; 3];

/// Bytes of the numbers at the end of `restart.bin`.
pub const TAIL: usize = 56;

/// What goes along with a box and does not act on it.
pub trait Guest {
    /// Before the first step. `saved` is what [`Self::save`] gave, or nothing.
    fn enter(&mut self, _: &ShearingBox, _saved: &[u8]) -> Result<()> {
        Ok(())
    }
    /// After each step.
    fn follow(&mut self, _: &ShearingBox) -> Result<()> {
        Ok(())
    }
    /// At each row of the table.
    fn row(&mut self, _: &ShearingBox) -> Result<()> {
        Ok(())
    }
    fn save(&self) -> Vec<u8> {
        Vec::new()
    }
}

impl Guest for () {}

/// Begins or continues a run. `enter` may change the box before each step.
pub fn evolve(
    case: &Case,
    guest: &mut impl Guest,
    start: impl FnOnce() -> Result<ShearingBox>,
    enter: impl Fn(&mut ShearingBox) -> Result<()>,
    row: impl Fn(&ShearingBox, Counts, &Instant) -> Result<String>,
    map: impl Fn(&ShearingBox, &Path) -> Result<()>,
) -> Result<()> {
    let &Case {
        beta,
        end,
        hours,
        split,
        folder,
        columns,
    } = case;
    fs::create_dir_all(folder)?;
    let clock = Instant::now();
    let (restart, table) = (folder.join("restart.bin"), folder.join("history.tsv"));
    let resumed = restart.exists();
    // The counts, the longest next step and how long it may not grow.
    let (mut counts, mut dt, mut held) = ([0; 3], CAP, 0);
    let mut kept = Vec::new();
    let mut sim = if resumed {
        let bytes = fs::read(&restart)?;
        let (state, rest) = bytes.split_at(bytes.len() - TAIL);
        let word = |k: usize| rest[8 * k..8 * (k + 1)].try_into().unwrap();
        counts = [0, 1, 2].map(|k| u64::from_le_bytes(word(k)));
        dt = f64::from_le_bytes(word(3));
        held = u64::from_le_bytes(word(4));
        if u64::from_le_bytes(word(5)) != u64::from(split) {
            return Err("this run started with the other conduction of heat".into());
        }
        let (state, guest) = state.split_at(state.len() - u64::from_le_bytes(word(6)) as usize);
        kept.extend_from_slice(guest);
        ShearingBox::restart(state)?
    } else {
        start()?
    };
    guest.enter(&sim, &kept)?;
    drop(kept);
    let mut history = OpenOptions::new().create(true).append(true).open(table)?;
    if !resumed {
        writeln!(history, "{}", columns.replace(' ', "\t"))?;
        writeln!(history, "{}", row(&sim, counts, &clock)?)?;
    }
    let mut saved = Instant::now();
    while sim.snapshot().time < end {
        let mut trial = next_step(sim.snapshot().time, dt);
        if sim.snapshot().time == HEATED {
            sim.set_cooling(Some(beta))?;
        }
        enter(&mut sim)?;
        // A failed step leaves the box as it was and is tried again with half the time.
        let mut limits = [None; 3];
        let step = if split {
            ShearingBox::step_split_heat
        } else {
            ShearingBox::step_trace_contact_with_limits
        };
        while let Err(error) = step(&mut sim, trial, &mut limits) {
            let short = [
                "positive density",
                "nearly all gas",
                "cleaning bound",
                "face CFL",
                "transport bound",
            ];
            if trial < CAP / 4096.0 || !short.iter().any(|x| error.contains(x)) {
                return Err(format!("t = {}: {error}", sim.snapshot().time).into());
            }
            trial *= 0.5;
            dt = trial;
            held = HOLD;
            counts[1] += 1;
        }
        guest.follow(&sim)?;
        counts[0] += 1;
        counts[2] += u64::from(limits.iter().flatten().any(|s| s.repaired > 0));
        let speed = |s: &StageLimit| s.signal + s.transport;
        let limit = SAFE * 0.9 / limits.iter().flatten().map(speed).fold(0.0, f64::max);
        let time = sim.snapshot().time;
        held = held.saturating_sub(1);
        let most = if held > 0 { dt } else { 1.25 * dt };
        dt = most.min(CAP).min(limit);
        if time % ROW == 0.0 {
            writeln!(history, "{}", row(&sim, counts, &clock)?)?;
            guest.row(&sim)?;
        }
        if time % MAP == 0.0 {
            map(&sim, &folder.join(format!("map-{time:04}.bin")))?;
        }
        let stop = clock.elapsed().as_secs_f64() > 3600.0 * hours;
        if stop || saved.elapsed().as_secs() > 900 || time >= end {
            let mut bytes = sim.checkpoint()?;
            let kept = guest.save();
            bytes.extend(&kept);
            bytes.extend(counts.iter().flat_map(|x| x.to_le_bytes()));
            bytes.extend(dt.to_le_bytes());
            bytes.extend(held.to_le_bytes());
            bytes.extend(u64::from(split).to_le_bytes());
            bytes.extend((kept.len() as u64).to_le_bytes());
            fs::write(restart.with_extension("part"), bytes)?;
            fs::rename(restart.with_extension("part"), &restart)?;
            saved = Instant::now();
        }
        if stop {
            println!("STOPPED at t = {time} after {} steps", counts[0]);
            return Ok(());
        }
    }
    println!(
        "COMPLETE t = {end} in {} steps, {} trials halved, {} steps repaired, {:.0} s",
        counts[0],
        counts[1],
        counts[2],
        clock.elapsed().as_secs_f64()
    );
    Ok(())
}
