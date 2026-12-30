//! Turbulence of a razor-thin gas disc under its own gravity, as in Riols & Latter
//! (2016). See `benchmarks/discs/sheet-turbulence/PROTOCOL.md`.
//!
//! `sheet-turbulence [split-heat] GAMMA BETA N SEED END HOURS THREADS FOLDER [KIND BY RM AT]`
//!
//! With `split-heat` the gas conducts its heat in steps of its own, which do not limit
//! the others. A run goes on with the choice it started with.
//!
//! The last four words let a magnetic field enter the turbulent gas at the time `AT`. For
//! the `KIND` `uniform` it has the strength `BY` along the orbit everywhere. For
//! `wave` it is a sine wave across the orbits with the same energy and no mean.
//! `RM` is the magnetic Reynolds number, or `ideal` for a gas without resistivity.
//! A run up to `AT` without these words can be continued with them.
//!
//! Units: Omega = 1, and at the start the surface density and the speed of sound are 1.
//! The box is 40 wide. The gas starts with random motions and cools in the time `BETA`
//! from t = `HEATED` on. `FOLDER/history.tsv` gets a row at every `ROW`,
//! and `FOLDER/map-TTTT.bin` the density and pressure at every `MAP` as 4-byte numbers,
//! with a field also both of its components.
//! The run goes on from `FOLDER/restart.bin` if that exists, and stops after `HOURS`.

use mhd_core::Primitive;
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{
        Config, Disc, Gravity, Initial, ShearingBox, StageLimit, Transport, stress::Sample,
    },
};
use moving_mesh::parallel;
use std::{
    error::Error,
    f64::consts::TAU,
    fs::{self, File, OpenOptions},
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

const USAGE: &str =
    "expected [split-heat] GAMMA BETA N SEED END HOURS THREADS FOLDER [KIND BY RM AT]";
const L: f64 = 40.0;
const HEATED: f64 = 10.0;
/// Longest step.
const CAP: f64 = 1.0 / 64.0;
/// Part of the largest stable step.
const SAFE: f64 = 0.9;
/// Steps without a longer one after a failure.
const HOLD: u64 = 32;
const ROW: f64 = 0.25;
const MAP: f64 = 25.0;
/// The first motions have waves of at least `L / WAVES`.
const WAVES: i32 = 16;
/// Root mean square of each component of the first velocity.
const STIRRED: f64 = 0.5;
/// Before the cooling starts the decay time is this long.
const SLOW: f64 = 1e9;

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
type Wave = ([i32; 2], [[f64; 2]; 2]);

/// The same random motions for every grid, in all waves up to `WAVES` along each axis.
fn motions(seed: u64) -> Vec<Wave> {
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

fn start(gamma: f64, n: usize, seed: u64) -> Result<ShearingBox> {
    let config = Config {
        cells: [n, n, 1],
        lengths: [L, L, 1.0],
        orbit: OrbitalShear3 {
            rate: 1.0,
            shear: 1.5,
        },
        gamma,
        mean: [0.0; 3],
        vertical_speed: 0.0,
    };
    let disc = Disc {
        gravity: Gravity::Sheet(0.2),
        beta: Some(SLOW),
        regularize: true,
    };
    // The Reynolds number is 1000. Both values are those of the paper.
    let law = Transport {
        viscosity: 0.001,
        conductivity: 0.06,
        resistivity: 0.0,
    };
    let waves = motions(seed);
    Ok(ShearingBox::new_with_transport(
        config,
        disc,
        law,
        |[x, y, _]| {
            let mut peculiar = [0.0; 3];
            for ([kx, ky], part) in &waves {
                let phase = TAU * (f64::from(*kx) * x + f64::from(*ky) * y) / L;
                let (sin, cos) = phase.sin_cos();
                for k in 0..2 {
                    peculiar[k] += part[k][0] * cos + part[k][1] * sin;
                }
            }
            Initial {
                density: 1.0,
                pressure: 1.0 / gamma,
                peculiar,
                potential: [0.0; 3],
                phi: 0.0,
            }
        },
    )?)
}

/// A magnetic field that enters at a time.
struct Magnet {
    wave: bool,
    strength: f64,
    resistivity: f64,
    at: f64,
}

impl Magnet {
    fn read(words: &[String]) -> Result<Option<Self>> {
        let [kind, strength, reynolds, at] = words else {
            return if words.is_empty() {
                Ok(None)
            } else {
                Err(USAGE.into())
            };
        };
        let wave = match kind.as_str() {
            "uniform" => false,
            "wave" => true,
            _ => return Err(USAGE.into()),
        };
        let resistivity = match reynolds.as_str() {
            "ideal" => 0.0,
            number => 1.0 / number.parse::<f64>()?,
        };
        Ok(Some(Self {
            wave,
            strength: strength.parse()?,
            resistivity,
            at: at.parse()?,
        }))
    }

    fn enter(&self, sim: &mut ShearingBox) -> Result<()> {
        sim.set_resistivity(self.resistivity)?;
        let (wave, k) = (self.wave, TAU / L);
        let mean = if wave { 0.0 } else { self.strength };
        // By = -dA/dx
        let height = 2f64.sqrt() * self.strength / k;
        Ok(sim.add_field([0.0, mean, 0.0], |[x, ..]| {
            [0.0, 0.0, if wave { height * (k * x).cos() } else { 0.0 }]
        })?)
    }
}

const COLUMNS: &str = "t steps halved pressure q reynolds gravity viscous maxwell kinetic magnetic potential cooled ohmic rho_min rho_max p_min open divergence seconds";

fn row(sim: &ShearingBox, counts: [u64; 2], clock: &Instant) -> Result<String> {
    let a = Sample::measure(sim)?;
    let b = sim.diagnostics()?;
    let densest = sim
        .primitives()?
        .iter()
        .map(|q| q.density)
        .fold(0.0, f64::max);
    let open = b.budget.map(|x| x.abs() / (L * L));
    let values = [
        a.pressure,
        a.toomre,
        a.stress.reynolds,
        a.stress.gravity,
        a.stress.viscous,
        a.stress.maxwell,
        a.kinetic,
        a.magnetic,
        a.potential,
        a.cooled,
        sim.snapshot().exchange.ohmic_heat / (L * L),
        b.minimum_density,
        densest,
        b.minimum_pressure,
        open.into_iter().fold(0.0, f64::max),
        b.face_rms,
    ];
    let mut out = format!("{}\t{}\t{}", a.time, counts[0], counts[1]);
    for x in values {
        out += &format!("\t{x:.9e}");
    }
    Ok(out + &format!("\t{:.1}", clock.elapsed().as_secs_f64()))
}

fn map(sim: &ShearingBox, path: &Path) -> Result<()> {
    let mut out = BufWriter::new(File::create(path)?);
    let gas = sim.primitives()?;
    let parts: [fn(&Primitive) -> f64; 4] = [
        |q| q.density,
        |q| q.pressure,
        |q| q.magnetic[0],
        |q| q.magnetic[1],
    ];
    let field = gas.iter().any(|q| q.magnetic != [0.0; 3]);
    for part in &parts[..if field { 4 } else { 2 }] {
        for q in &gas {
            out.write_all(&(part(q) as f32).to_le_bytes())?;
        }
    }
    Ok(out.flush()?)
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

fn main() -> Result<()> {
    let mut args: Vec<_> = std::env::args().skip(1).collect();
    let split = args.first().is_some_and(|word| word == "split-heat");
    if split {
        args.remove(0);
    }
    let Some((words, field)) = args.split_at_checked(8) else {
        return Err(USAGE.into());
    };
    let magnet = Magnet::read(field)?;
    let [case @ .., threads, folder] = words else {
        unreachable!()
    };
    let work = || run(case, split, Path::new(folder), magnet.as_ref()).map_err(|e| e.to_string());
    Ok(parallel::with_threads(threads.parse()?, work)??)
}

fn run(case: &[String], split: bool, folder: &Path, magnet: Option<&Magnet>) -> Result<()> {
    let [gamma, beta, n, seed, end, hours] = case else {
        return Err(USAGE.into());
    };
    let gamma = if gamma == "5/3" {
        5.0 / 3.0
    } else {
        gamma.parse()?
    };
    let (beta, n, seed): (f64, usize, u64) = (beta.parse()?, n.parse()?, seed.parse()?);
    let (end, hours): (f64, f64) = (end.parse()?, hours.parse()?);
    fs::create_dir_all(folder)?;
    let clock = Instant::now();
    let (restart, table) = (folder.join("restart.bin"), folder.join("history.tsv"));
    let resumed = restart.exists();
    let mut sim = start(gamma, n, seed)?;
    // Steps, halved trials, the longest next step and how long it may not grow.
    let (mut counts, mut dt, mut held) = ([0, 0], CAP, 0);
    if resumed {
        let bytes = fs::read(&restart)?;
        let (state, rest) = bytes.split_at(bytes.len() - 40);
        let word = |k: usize| rest[8 * k..8 * (k + 1)].try_into().unwrap();
        counts = [u64::from_le_bytes(word(0)), u64::from_le_bytes(word(1))];
        dt = f64::from_le_bytes(word(2));
        held = u64::from_le_bytes(word(3));
        if u64::from_le_bytes(word(4)) != u64::from(split) {
            return Err("this run started with the other conduction of heat".into());
        }
        sim = ShearingBox::restart(state)?;
    }
    let mut history = OpenOptions::new().create(true).append(true).open(table)?;
    if !resumed {
        writeln!(history, "{}", COLUMNS.replace(' ', "\t"))?;
        writeln!(history, "{}", row(&sim, counts, &clock)?)?;
    }
    let mut saved = Instant::now();
    while sim.snapshot().time < end {
        let mut trial = next_step(sim.snapshot().time, dt);
        if sim.snapshot().time == HEATED {
            sim.set_cooling(Some(beta))?;
        }
        if let Some(magnet) = magnet
            && sim.snapshot().time == magnet.at
        {
            magnet.enter(&mut sim)?;
        }
        // The faces have no radial pressure support: it assumes a gas close to
        // rest, and in these motions it soon empties a cold cell of its heat.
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
        counts[0] += 1;
        let speed = |s: &StageLimit| s.signal + s.transport;
        let limit = SAFE * 0.9 / limits.iter().flatten().map(speed).fold(0.0, f64::max);
        let time = sim.snapshot().time;
        held = held.saturating_sub(1);
        let most = if held > 0 { dt } else { 1.25 * dt };
        dt = most.min(CAP).min(limit);
        if time % ROW == 0.0 {
            writeln!(history, "{}", row(&sim, counts, &clock)?)?;
        }
        if time % MAP == 0.0 {
            map(&sim, &folder.join(format!("map-{time:04}.bin")))?;
        }
        let stop = clock.elapsed().as_secs_f64() > 3600.0 * hours;
        if stop || saved.elapsed().as_secs() > 900 || time >= end {
            let mut bytes = sim.checkpoint()?;
            bytes.extend(counts.iter().flat_map(|x| x.to_le_bytes()));
            bytes.extend(dt.to_le_bytes());
            bytes.extend(held.to_le_bytes());
            bytes.extend(u64::from(split).to_le_bytes());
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
        "COMPLETE t = {end} in {} steps, {} trials halved, {:.0} s",
        counts[0],
        counts[1],
        clock.elapsed().as_secs_f64()
    );
    Ok(())
}
