//! Turbulence of a razor-thin gas disc under its own gravity, as in Riols & Latter
//! (2016). See `benchmarks/discs/sheet-turbulence/PROTOCOL.md`.
//!
//! `sheet-turbulence [split-heat] GAMMA BETA N SEED END HOURS THREADS FOLDER [KIND BY RM AT]`
//!
//! `SEED` may also be the folder of a run with half the cells along each axis. Then the gas
//! starts at t = 0 as that run ended, with its field, and goes on cooling. The end has to be
//! a time at which the box is a whole number of widths past its image, or a multiple of 2/3.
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

#[path = "turbulence/evolve.rs"]
mod evolve;

use evolve::{Case, Counts, Result, evolve, motions};
use mhd_core::Primitive;
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport, stress::Sample},
};
use moving_mesh::parallel;
use std::{
    f64::consts::TAU,
    fs::File,
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};

const USAGE: &str =
    "expected [split-heat] GAMMA BETA N SEED END HOURS THREADS FOLDER [KIND BY RM AT]";
const L: f64 = 40.0;
/// Before the cooling starts the decay time is this long.
const SLOW: f64 = 1e9;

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

/// The end of a run with half the cells along each axis.
fn finer(folder: &Path, gamma: f64, n: usize) -> Result<ShearingBox> {
    let bytes = std::fs::read(folder.join("restart.bin"))?;
    let sim = ShearingBox::restart(&bytes[..bytes.len() - evolve::TAIL])?.finer()?;
    let config = sim.snapshot().config;
    if config.cells[0] != n || config.gamma != gamma {
        return Err("the coarser run has other cells or another gas".into());
    }
    Ok(sim)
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

const COLUMNS: &str = "t steps halved repaired pressure q reynolds gravity viscous maxwell kinetic magnetic potential cooled ohmic rho_min rho_max p_min open divergence seconds";

fn row(sim: &ShearingBox, counts: Counts, clock: &Instant) -> Result<String> {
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
    let mut out = format!("{}\t{}\t{}\t{}", a.time, counts[0], counts[1], counts[2]);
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
    let n: usize = n.parse()?;
    let case = Case {
        beta: beta.parse()?,
        end: end.parse()?,
        hours: hours.parse()?,
        split,
        folder,
        columns: COLUMNS,
    };
    // The faces have no radial pressure support: it assumes a gas close to
    // rest, and in these motions it soon empties a cold cell of its heat.
    evolve(
        &case,
        &mut (),
        || match seed.parse() {
            Ok(seed) => start(gamma, n, seed),
            Err(_) => finer(Path::new(seed), gamma, n),
        },
        |sim| match magnet {
            Some(magnet) if sim.snapshot().time == magnet.at => magnet.enter(sim),
            _ => Ok(()),
        },
        row,
        map,
    )
}
