//! One disk galaxy alone, or two that merge, with star formation and feedback.
//!
//! `galaxy {alone|merger|barred} LEVEL END_GYR HOURS FOLDER [HOLE [START]] [--sfr] [--wind-fraction F --wind-loading ETA]`
//!
//! `LEVEL` 1 has 20,000 gas cells per galaxy. Each level has four times more of
//! everything. The run goes on from `FOLDER/restart.bin` if that exists, and
//! stops after `HOURS`. `FOLDER/history.tsv` gets a row every 5 million years,
//! and `FOLDER/snap-NNNN.bin` holds the state every 10 million years as 4-byte
//! numbers for pictures.
//!
//! `START` numbers the random positions and speeds, 1 if it is missing.
//!
//! `barred` is one galaxy with a heavy disk, which forms a bar. It also gets
//! `FOLDER/speed-NNNN.bin`, the velocities of all bodies in the order of the picture.
//!
//! With `HOLE`, each galaxy starts with a black hole of that many solar masses at
//! its centre, and `FOLDER/holes.tsv` gets a row for every hole and step.
//!
//! `--sfr` adds `feedback.tsv` with the instantaneous net star formation rate,
//! cumulative expected and drawn stellar masses and the wind budget. The
//! historical `history.tsv` rates are averages over the preceding 5 Myr.
//! Supplying both wind flags also writes this table and enables experimental
//! hydrodynamically coupled stellar feedback. Repeat both flags on restart.
//! F reserves a fraction of supernova energy. ETA is the target mass launched
//! per mass locked into stars. Gas stays on the mesh. Events can count the
//! same gas again, and the closed box supplies no measurement of escape.
//!
//! Example with illustrative parameters, also usable with `merger`:
//! `cargo run -p galaxy-sim --release --example galaxy -- alone 1 0.05 1 run --wind-fraction 0.1 --wind-loading 2`

#[path = "galaxy/options.rs"]
mod options;

use galaxy_sim::{
    models::{Counts, Galaxy, Matter, assemble, parabola},
    system::{Body, ENERGY, GIGAYEARS, Kind, MASS, Settings, Stars, System, wind::Wind},
    vector::{norm, scale, shift, sub},
};
use mhd_parallel::peers;
use std::{
    error::Error,
    f64::consts::PI,
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};

const WIDTH: f64 = 500.0;
const ROW: f64 = 0.005 / GIGAYEARS;
const SEED: [u8; 32] = *b"openmhd-rs galaxy 24 December 26";

pub(crate) fn start(
    galaxy: Galaxy,
    merger: bool,
    level: u32,
    hole: f64,
    first: u64,
    wind: Option<Wind>,
) -> Result<System, Box<dyn Error>> {
    start_sampled(galaxy, merger, 4_u32.pow(level - 1), hole, first, wind)
}

/// The wind experiment also needs a sample between the 4x and 16x levels.
pub(crate) fn counts(multiplier: u32) -> Counts {
    let more = multiplier as usize;
    Counts {
        halo: 150_000 * more,
        bulge: 25_000 * more,
        disk: 80_000 * more,
        gas: 20_000 * more,
    }
}

pub(crate) fn start_sampled(
    galaxy: Galaxy,
    merger: bool,
    multiplier: u32,
    hole: f64,
    first: u64,
    wind: Option<Wind>,
) -> Result<System, Box<dyn Error>> {
    let counts = counts(multiplier);
    let cell_mass = galaxy.gas_mass / counts.gas as f64;
    let sample = |seed: u64| {
        let mut matter = galaxy.sample(counts, seed);
        if hole > 0.0 {
            matter.bodies.push(Body {
                id: 0,
                kind: Kind::Hole,
                mass: hole / 1e10,
                position: [0.0; 3],
                velocity: [0.0; 3],
                metals: 0.0,
                born: 0.0,
            });
        }
        matter
    };
    let galaxies: Vec<Matter> = if merger {
        let mass = 100.0 * (200.0_f64 / 230.0).powi(2) + 5.0;
        let [a, b] = parabola([mass; 2], 120.0, 8.0);
        vec![
            sample(first).placed(0.0, 0.0, a.0, a.1),
            sample(first + 1).placed(PI / 3.0, PI / 6.0, b.0, b.1),
        ]
    } else {
        vec![sample(first)]
    };
    // Hot gas of a million kelvin and 3e-7 hydrogen nuclei per cm^3.
    let (mut gas, bodies) = assemble(galaxies, WIDTH, 1e-9, 2.1e4)?;
    let stars = Stars::with_wind(SEED, cell_mass, wind)?;
    gas.floor = stars.floor();
    let settings = Settings {
        gravity: galaxy_sim::system::GRAVITY,
        softening: 0.15 / f64::from(multiplier).cbrt(),
        opening: 0.5,
        lanes: 96,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 0.002,
        cell_mass,
        largest_volume: 2e4,
    };
    Ok(System::new(settings, Some(stars), gas, bodies)?)
}

/// Number and mass of the black holes, and the distance of the heaviest one from
/// the centre of the bulge stars.
fn holes(system: &System) -> (usize, f64, f64) {
    let holes = system.bodies().iter().filter(|b| b.kind == Kind::Hole);
    let (mut count, mut mass, mut heaviest) = (0, 0.0, (0.0, [0.0; 3]));
    for hole in holes {
        count += 1;
        mass += hole.mass;
        if hole.mass > heaviest.0 {
            heaviest = (hole.mass, hole.position);
        }
    }
    let stars = system.bodies().iter().filter(|b| b.kind == Kind::Bulge);
    let (sum, center) = stars.fold((0.0, [0.0; 3]), |(m, x), b| {
        (m + b.mass, shift(x, b.mass, b.position))
    });
    let apart = norm(sub(heaviest.1, scale(1.0 / sum, center)));
    (count, mass, if count > 0 { apart } else { 0.0 })
}

/// Half-mass radius in the plane and half-mass height of the old disk stars
/// around the centre of the bulge.
fn sizes(system: &System) -> (f64, f64) {
    let (mut center, mut count) = ([0.0; 3], 0.0);
    for body in system.bodies().iter().filter(|b| b.kind == Kind::Bulge) {
        (0..3).for_each(|k| center[k] += body.position[k]);
        count += 1.0;
    }
    let (mut flat, mut high): (Vec<f64>, Vec<f64>) = system
        .bodies()
        .iter()
        .filter(|b| b.kind == Kind::Disk)
        .map(|body| {
            let x = sub(body.position, center.map(|c| c / count));
            (x[0].hypot(x[1]), x[2].abs())
        })
        .unzip();
    let middle = |x: &mut Vec<f64>| {
        x.sort_by(f64::total_cmp);
        x[x.len() / 2]
    };
    (middle(&mut flat), middle(&mut high))
}

fn picture(system: &System, path: &Path) -> std::io::Result<()> {
    let mut out = BufWriter::new(File::create(path)?);
    let gas = &system.gas;
    for count in [gas.len(), system.bodies().len()] {
        out.write_all(&(count as u64).to_le_bytes())?;
    }
    out.write_all(&(system.time * GIGAYEARS).to_le_bytes())?;
    let mut put = |values: &[f64]| {
        values
            .iter()
            .try_for_each(|value| out.write_all(&(*value as f32).to_le_bytes()))
    };
    for i in 0..gas.len() {
        let (q, x) = (gas.primitive(i), gas.center(i));
        let u = 1.5 * q.pressure / q.density;
        put(&[
            x[0],
            x[1],
            x[2],
            gas.cells[i].mass,
            q.density,
            u,
            q.tracers[0],
        ])?;
    }
    for body in system.bodies() {
        let x = body.position;
        let born = body.born * GIGAYEARS;
        put(&[x[0], x[1], x[2], body.mass, body.kind as u8 as f64, born])?;
    }
    out.flush()
}

/// Velocities of all bodies in km/s, after their number.
fn speeds(system: &System, path: &Path) -> std::io::Result<()> {
    let mut out = BufWriter::new(File::create(path)?);
    out.write_all(&(system.bodies().len() as u64).to_le_bytes())?;
    for value in system.bodies().iter().flat_map(|body| body.velocity) {
        out.write_all(&(value as f32).to_le_bytes())?;
    }
    out.flush()
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    run(&args)
}

/// Opens a table, or nothing in a process that does not write. The flag says
/// whether the table is new.
fn table(path: &Path, writes: bool) -> std::io::Result<(Box<dyn Write>, bool)> {
    if !writes {
        return Ok((Box::new(std::io::sink()), false));
    }
    let fresh = !path.exists();
    let file = OpenOptions::new().create(true).append(true).open(path)?;
    Ok((Box::new(file), fresh))
}

/// All processes that share the run hold the same state. The first one writes.
pub fn run(args: &[String]) -> Result<(), Box<dyn Error>> {
    let writes = peers::current().is_none_or(|peers| peers.rank() == 0);
    let ([kind, level, end, hours, folder], rest) = args
        .split_first_chunk()
        .ok_or("usage: galaxy {alone|merger|barred} LEVEL END_GYR HOURS FOLDER [HOLE [START]] [--sfr] [--wind-fraction F --wind-loading ETA]")?;
    let options = options::parse(rest)?;
    let (hole, first): (f64, u64) = match options.positional {
        [] => (0.0, 1),
        [mass] => (mass.parse()?, 1),
        [mass, first] => (mass.parse()?, first.parse()?),
        _ => return Err("too many arguments".into()),
    };
    let barred = kind == "barred";
    let (galaxy, merger) = match kind.as_str() {
        "alone" => (Galaxy::default(), false),
        "merger" => (Galaxy::default(), true),
        "barred" => (Galaxy::barred(), false),
        _ => return Err("the kind is alone, merger or barred".into()),
    };
    let level: u32 = level.parse()?;
    if !(1..=4).contains(&level) {
        return Err("the level is 1 to 4".into());
    }
    let (end, hours): (f64, f64) = (end.parse()?, hours.parse()?);
    let clock = Instant::now();
    let folder = Path::new(folder);
    if writes {
        std::fs::create_dir_all(folder)?;
    }
    let (saved, history) = (folder.join("restart.bin"), folder.join("history.tsv"));
    let mut system = if saved.exists() {
        let cell_mass = galaxy.gas_mass / (20_000 * 4_usize.pow(level - 1)) as f64;
        let stars = Stars::with_wind(SEED, cell_mass, options.wind)?;
        System::from_bytes(&std::fs::read(&saved)?, Some(stars))?
    } else {
        start(galaxy, merger, level, hole, first, options.wind)?
    };
    let mut feedback = if options.sfr || options.wind.is_some() {
        let (mut file, new) = table(&folder.join("feedback.tsv"), writes)?;
        if new {
            writeln!(
                file,
                "gyr\tsteps\tsfr_instant_msun_yr\texpected_locked_msun\tdrawn_msun\tthreshold_kg_m3\t\
                 wind_fraction\twind_loading\tevents\tlaunched_msun\tcredited_j\tspent_j\tpending_j"
            )?;
        }
        Some((file, new))
    } else {
        None
    };
    let (mut rows, fresh) = table(&history, writes)?;
    if fresh {
        writeln!(
            rows,
            "gyr\tsteps\tcells\tyoung\tsfr\tsfr_drawn\tgas\tyoung_mass\tmetals\tenergy\tbudget\tdrift\t\
             radius\theight\tdensest\tmixed\trefused\tsplit\tmerged\trepeated\tadded\towed\tseconds\t\
             holes\thole_mass\thole_offset\taccreted\tfed\tswallowed\tunited"
        )?;
    }
    let mut meals = if hole > 0.0 {
        let (file, fresh) = table(&folder.join("holes.tsv"), writes)?;
        let mut file = BufWriter::new(file);
        if fresh {
            // Masses in solar masses, rates per year, kpc and km/s.
            writeln!(
                file,
                "gyr\tid\tmass\trate\tbondi\teddington\tdensity\tsound\tspeed\tradius"
            )?;
        }
        Some(file)
    } else {
        None
    };
    let mut row = (system.time / ROW).round() as u64;
    let resumed = row;
    let last = (end / GIGAYEARS / ROW).round() as u64;
    let mut before = system.ledger;
    let mut fresh = fresh;
    while row <= last {
        let goal = row as f64 * ROW;
        while system.time < goal {
            system.step(goal)?;
            if let Some(file) = &mut meals {
                let rate = 10.0 / GIGAYEARS;
                for m in &system.meals {
                    writeln!(
                        file,
                        "{:.6}\t{}\t{:.6e}\t{:.4e}\t{:.4e}\t{:.4e}\t{:.4e}\t{:.3}\t{:.3}\t{:.4}",
                        system.time * GIGAYEARS,
                        m.id,
                        m.mass * 1e10,
                        m.rate * rate,
                        m.bondi * rate,
                        m.eddington * rate,
                        m.density,
                        m.sound,
                        m.speed,
                        m.radius
                    )?;
                }
            }
        }
        system.unite()?;
        let budget = system.wind_budget().unwrap_or_default();
        if let Some((file, new)) = &mut feedback
            && (row > resumed || *new)
        {
            let wind = budget.launched;
            let stars = system
                .stars
                .as_ref()
                .ok_or("missing star formation model")?;
            writeln!(
                file,
                "{:.8}\t{}\t{:.17e}\t{:.17e}\t{:.17e}\t{:.17e}\t{:.17e}\t{:.17e}\t{}\t{:.17e}\t{:.17e}\t{:.17e}\t{:.17e}",
                system.time * GIGAYEARS,
                system.steps,
                system.sfr_msun_per_year(),
                system.ledger.expected * 1e10,
                system.ledger.drawn * 1e10,
                stars.threshold(),
                options.wind.map_or(0.0, Wind::fraction),
                options.wind.map_or(0.0, Wind::loading),
                wind.events,
                wind.launched_kg / MASS * 1e10,
                budget.credited_j,
                wind.spent_j,
                budget.pending_j,
            )?;
            *new = false;
        }
        if row > resumed || fresh {
            let (t, l) = (system.totals(), system.ledger);
            // Solar masses per year.
            let rate = 1e10 / (ROW * GIGAYEARS * 1e9);
            let (radius, height) = sizes(&system);
            let (count_holes, hole_mass, offset) = holes(&system);
            let densest = (0..system.gas.len())
                .map(|i| system.gas.cells[i].mass / system.gas.mesh.shapes[i].volume)
                .fold(0.0, f64::max);
            let young = system.bodies().iter().filter(|b| b.kind == Kind::Young);
            let (count, mass) = young.fold((0, 0.0), |(n, m), b| (n + 1, m + b.mass));
            writeln!(
                rows,
                "{:.4}\t{}\t{}\t{count}\t{:.4}\t{:.4}\t{:.8}\t{mass:.8}\t{:.8}\t{:.6e}\t{:.6e}\t{:.3e}\t\
                 {radius:.4}\t{height:.4}\t{densest:.4e}\t{}\t{}\t{}\t{}\t{}\t{:.3e}\t{:.3e}\t{:.1}\t\
                 {count_holes}\t{hole_mass:.10}\t{offset:.4}\t{:.10}\t{:.6e}\t{:.6e}\t{}",
                system.time * GIGAYEARS,
                system.steps,
                system.gas.len(),
                (l.expected - before.expected) * rate,
                (l.drawn - before.drawn) * rate,
                t.gas,
                t.metals - l.metals,
                t.energy(),
                t.energy() - l.exchanged - system.gas.added - l.fed + l.swallowed
                    - budget.launched.spent_j / ENERGY,
                norm(t.momentum) / t.momenta,
                l.mixed,
                l.refused,
                l.split,
                l.merged,
                l.repeated,
                system.gas.added,
                t.owed,
                clock.elapsed().as_secs_f64(),
                l.accreted,
                l.fed,
                l.swallowed,
                l.united,
            )?;
            before = l;
            if row % 2 == 0 && writes {
                picture(&system, &folder.join(format!("snap-{:04}.bin", row / 2)))?;
                if barred {
                    speeds(&system, &folder.join(format!("speed-{:04}.bin", row / 2)))?;
                }
            }
        }
        fresh = false;
        // The clocks of the processes differ.
        let stop = !peers::agree(clock.elapsed().as_secs_f64() <= 3600.0 * hours);
        if row % 10 == 0 || stop || row == last {
            if let Some(file) = &mut meals {
                file.flush()?;
            }
            if writes {
                system.save(&saved)?;
            }
        }
        if stop {
            println!("STOPPED {:.4} Gyr", system.time * GIGAYEARS);
            return Ok(());
        }
        row += 1;
    }
    println!(
        "COMPLETE {:.4} Gyr in {} steps",
        system.time * GIGAYEARS,
        system.steps
    );
    Ok(())
}
