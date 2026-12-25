//! A periodic box of gas and dark matter, or of dark matter alone, from a high
//! redshift to today. See `benchmarks/cosmology/gas-box/PROTOCOL.md`.
//!
//! `cosmic-box {gas|dark} START.csv GROUP END HOURS FOLDER`
//!
//! `START.csv` holds the 128³ dark matter particles at z = 63. `GROUP` joins that
//! many neighbours along each axis. `END` is the last scale factor. The run
//! goes on from `FOLDER/restart.bin` if that exists, and stops after `HOURS`.
//! `FOLDER/history.tsv` gets a row and `FOLDER/a-N.NNNN.bin` the state at each
//! of the epochs. Units: Mpc/h, 10^10 solar masses/h and km/s.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, Dark, FAINT, GAMMA, Universe, WEIGHED},
    gas::{Conserved, Gas, Motion, Primitive, TRACERS},
    vector::{Vec3, add, scale, shift, sub},
    voronoi::Domain,
};
use mhd_parallel::peers;
use std::{
    error::Error,
    fs::{self, File, OpenOptions},
    io::{BufRead, BufReader, BufWriter, Read, Write},
    path::Path,
    time::Instant,
};

const WIDTH: f64 = 50.0;
const BOX: Domain = Domain::cube(WIDTH, true);
const SIDE: usize = 128;
const FIRST: f64 = 1.0 / 64.0;
const MATTER: f64 = 0.308;
const BARYONS: f64 = 0.0482;
/// The gas follows the radiation until z = 137 and then cools as (1 + z)².
const KELVIN: f64 = 2.73 * 64.0 * 64.0 / 138.0;
/// Boltzmann's constant over the proton mass in (km/s)² per kelvin.
const BOLTZMANN: f64 = 8.254_4e-3;
/// Mean mass of a particle of neutral gas in proton masses.
const NEUTRAL: f64 = 1.22;
/// Redshifts of the stored states.
const EPOCHS: [f64; 12] = [20.0, 10.0, 7.0, 5.0, 4.0, 3.0, 2.0, 1.5, 1.0, 0.5, 0.2, 0.0];

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// Mass, position and velocity a v of the joined particles.
fn read(path: &Path, group: usize) -> Result<Vec<Dark>> {
    let mut all = vec![None; SIDE.pow(3)];
    for line in BufReader::with_capacity(1 << 20, File::open(path)?)
        .lines()
        .skip(1)
    {
        let line = line?;
        let (id, rest) = line.split_once(',').ok_or("row without columns")?;
        let row = rest
            .split(',')
            .map(str::parse)
            .collect::<std::result::Result<Vec<f64>, _>>()?;
        let &[mass, x, y, z, u, v, w] = &row[..] else {
            return Err("row with a wrong number of columns".into());
        };
        let place = id.parse::<usize>()?.wrapping_sub(1);
        *all.get_mut(place).ok_or("unknown particle")? = Some(Dark {
            mass,
            position: [x, y, z],
            velocity: scale(FIRST, [u, v, w]),
        });
    }
    let side = SIDE / group;
    if side * group != SIDE {
        return Err("GROUP must divide 128".into());
    }
    // The last axis runs fastest.
    let index = |k: Vec3Index| (k[0] * SIDE + k[1]) * SIDE + k[2];
    let near = |x: Vec3| x.map(|d| d - WIDTH * (d / WIDTH).round());
    let mut joined = Vec::with_capacity(side.pow(3));
    for i in 0..side.pow(3) {
        let corner = [i / (side * side), i / side % side, i % side].map(|k| k * group);
        let lattice = corner.map(|k| k as f64 * WIDTH / SIDE as f64);
        let (mut mass, mut place, mut velocity) = (0.0, [0.0; 3], [0.0; 3]);
        for j in 0..group.pow(3) {
            let step = [j / (group * group), j / group % group, j % group];
            let p = all[index(std::array::from_fn(|k| corner[k] + step[k]))]
                .ok_or("missing particle")?;
            let offset = near(sub(p.position, lattice));
            if offset.iter().any(|d| d.abs() > 0.1 * WIDTH) {
                return Err("particle far from its place in the lattice".into());
            }
            mass += p.mass;
            place = shift(place, p.mass, offset);
            velocity = shift(velocity, p.mass, p.velocity);
        }
        joined.push(Dark {
            mass,
            position: BOX.wrap(shift(lattice, 1.0 / mass, place)),
            velocity: scale(1.0 / mass, velocity),
        });
    }
    // Neighbours in space are then close in memory, which saves time.
    joined.sort_by_cached_key(|p| curve(p.position));
    Ok(joined)
}

/// Place along a Z-shaped curve through the box.
fn curve(position: Vec3) -> u64 {
    let cells = position.map(|x| (x / WIDTH * 4096.0) as u64);
    (0..12).rev().fold(0, |key, bit| {
        cells
            .iter()
            .fold(key, |key, cell| key << 1 | (cell >> bit & 1))
    })
}

type Vec3Index = [usize; 3];

fn start(with_gas: bool, path: &Path, group: usize) -> Result<(Gas, Vec<Dark>)> {
    let mut dark = read(path, group)?;
    let nothing = |_| Primitive {
        density: 1.0,
        velocity: [0.0; 3],
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    };
    if !with_gas {
        return Ok((
            Gas::new(BOX, GAMMA, Motion::Flow, Vec::new(), nothing)?,
            dark,
        ));
    }
    let part = BARYONS / MATTER;
    let spacing = WIDTH * group as f64 / SIDE as f64;
    let sites = dark
        .iter()
        .map(|p| BOX.wrap(add(p.position, [-0.5 * (1.0 - part) * spacing; 3])))
        .collect();
    let mut gas = Gas::new(BOX, GAMMA, Motion::Flow, sites, nothing)?;
    let mean = MATTER_DENSITY * part;
    let heat = 1.5 * BOLTZMANN * KELVIN / NEUTRAL * FIRST * FIRST;
    for ((cell, shape), p) in gas.cells.iter_mut().zip(&gas.mesh.shapes).zip(&mut dark) {
        let mass = part * p.mass;
        // Denser gas has been compressed without gain or loss of heat.
        let warm = heat * (mass / shape.volume / mean).powf(GAMMA - 1.0);
        let speed: f64 = p.velocity.iter().map(|v| v * v).sum();
        *cell = Conserved {
            mass,
            momentum: scale(mass, p.velocity),
            energy: mass * (warm + 0.5 * speed),
            tracers: [0.0; TRACERS],
        };
        p.mass -= mass;
        p.position = BOX.wrap(add(p.position, [0.5 * part * spacing; 3]));
    }
    Ok((gas, dark))
}

const GRAVITY: f64 = 43.018_708_368_144_7;
const MATTER_DENSITY: f64 = 3.0 * MATTER * 100.0 * 100.0 / (8.0 * std::f64::consts::PI * GRAVITY);

/// a, steps, repeated, released, cells and particles; then for each cell its
/// site, contents, centre and volume; then mass, place and velocity of the dark matter.
///
/// Processes that share the run hold the same state, and the first one writes it.
fn save(universe: &mut Universe, path: &Path) -> Result<()> {
    universe.weigh()?;
    if !writes() {
        return Ok(());
    }
    let part = path.with_extension("part");
    let mut file = BufWriter::with_capacity(1 << 22, File::create(&part)?);
    let mut put = |values: &[f64]| -> std::io::Result<()> {
        values
            .iter()
            .try_for_each(|x| file.write_all(&x.to_le_bytes()))
    };
    let (gas, dark) = (&universe.gas, &universe.dark);
    put(&[
        universe.a,
        universe.steps as f64,
        universe.repeated as f64,
        universe.released,
        gas.len() as f64,
        dark.len() as f64,
    ])?;
    for i in 0..gas.len() {
        let q = &gas.cells[i];
        put(&gas.sites[i])?;
        put(&[q.mass])?;
        put(&q.momentum)?;
        put(&[q.energy])?;
        put(&q.tracers)?;
        put(&BOX.wrap(gas.center(i)))?;
        put(&[gas.mesh.shapes[i].volume])?;
    }
    for p in dark {
        put(&[p.mass])?;
        put(&p.position)?;
        put(&p.velocity)?;
    }
    file.into_inner()?.sync_all()?;
    fs::rename(part, path)?;
    Ok(())
}

fn load(path: &Path) -> Result<([f64; 4], Gas, Vec<Dark>)> {
    let mut bytes = Vec::new();
    File::open(path)?.read_to_end(&mut bytes)?;
    let mut values = bytes
        .as_chunks::<8>()
        .0
        .iter()
        .map(|b| f64::from_le_bytes(std::array::from_fn(|k| b[k])));
    let mut next = || values.next().ok_or("short restart file");
    let head = [next()?, next()?, next()?, next()?];
    let (cells, particles) = (next()? as usize, next()? as usize);
    let (mut sites, mut contents) = (Vec::with_capacity(cells), Vec::with_capacity(cells));
    for _ in 0..cells {
        sites.push([next()?, next()?, next()?]);
        contents.push(Conserved {
            mass: next()?,
            momentum: [next()?, next()?, next()?],
            energy: next()?,
            tracers: [next()?, next()?, next()?, next()?],
        });
        for _ in 0..4 {
            next()?;
        }
    }
    let mut dark = Vec::with_capacity(particles);
    for _ in 0..particles {
        dark.push(Dark {
            mass: next()?,
            position: [next()?, next()?, next()?],
            velocity: [next()?, next()?, next()?],
        });
    }
    let mut gas = Gas::restore(BOX, GAMMA, Motion::Flow, sites, contents)?;
    gas.faint = FAINT;
    Ok((head, gas, dark))
}

fn writes() -> bool {
    peers::current().is_none_or(|peers| peers.rank() == 0)
}

fn main() -> Result<()> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}

pub fn run(args: &[String]) -> Result<()> {
    let [kind, input, group, end, hours, folder] = args else {
        return Err("expected {gas|dark} START.csv GROUP END HOURS FOLDER".into());
    };
    let (group, end, hours): (usize, f64, f64) = (group.parse()?, end.parse()?, hours.parse()?);
    let folder = Path::new(folder);
    fs::create_dir_all(folder)?;
    let clock = Instant::now();
    let restart = folder.join("restart.bin");
    let side = SIDE / group;
    let accuracy = Accuracy {
        mesh: 2 * side,
        softening: 0.04 * WIDTH / side as f64,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        // 10^4 K, about what the light of the first galaxies gives to thin gas.
        cool: 1.5 * BOLTZMANN * 1e4 / NEUTRAL,
    };
    let background = FlatLambdaCdm::new(100.0, MATTER, GRAVITY)?;
    let resumed = restart.exists();
    let (head, gas, dark) = if resumed {
        load(&restart)?
    } else {
        let (gas, dark) = start(kind == "gas", Path::new(input), group)?;
        ([FIRST, 0.0, 0.0, 0.0], gas, dark)
    };
    let mut universe = Universe::new(background, accuracy, head[0], gas, dark)?;
    universe.steps = head[1] as u64;
    universe.repeated = head[2] as u64;
    universe.released = head[3];
    let history = folder.join("history.tsv");
    let mut history: Box<dyn Write> = if writes() {
        Box::new(OpenOptions::new().create(true).append(true).open(history)?)
    } else {
        Box::new(std::io::sink())
    };
    let mut write = |u: &mut Universe| -> Result<()> {
        u.weigh()?;
        let (e, (sum, size)) = (u.energy(), u.momentum());
        let masses = u.gas.cells.iter().map(|q| q.mass);
        let least = masses.clone().fold(f64::INFINITY, f64::min);
        let most = masses.clone().fold(0.0, f64::max);
        let drift = sum.iter().map(|p| p.abs()).fold(0.0, f64::max) / size;
        writeln!(
            history,
            "{:.6}\t{}\t{}\t{:.10e}\t{:.10e}\t{:.10e}\t{:.10e}\t{:.10e}\t{:.12e}\t{drift:.3e}\t{least:.4e}\t{most:.4e}\t{:.1}",
            u.a,
            u.steps,
            u.repeated,
            e.thermal,
            e.owed,
            e.kinetic,
            e.potential,
            u.released,
            masses.sum::<f64>(),
            clock.elapsed().as_secs_f64()
        )?;
        history.flush()?;
        Ok(())
    };
    if !resumed {
        write(&mut universe)?;
        save(&mut universe, &folder.join("a-0.0156.bin"))?;
    }
    let mut row = universe.a * WEIGHED;
    let mut saved = Instant::now();
    let (mut spent, before) = (0.0, universe.steps);
    for epoch in EPOCHS.map(|z| 1.0 / (1.0 + z)) {
        let epoch = epoch.min(end);
        while universe.a < epoch {
            let begun = Instant::now();
            universe.step(epoch)?;
            spent += begun.elapsed().as_secs_f64();
            if universe.a >= row || universe.a >= epoch {
                write(&mut universe)?;
                row = universe.a * WEIGHED;
            }
            // The clocks of the processes differ.
            let stop = !peers::agree(clock.elapsed().as_secs_f64() <= 3600.0 * hours);
            if stop || !peers::agree(saved.elapsed().as_secs() <= 900) {
                save(&mut universe, &restart)?;
                saved = Instant::now();
                if stop {
                    println!(
                        "STOPPED at a = {:.4} after {} steps",
                        universe.a, universe.steps
                    );
                    return Ok(());
                }
            }
            if universe.a == epoch {
                save(&mut universe, &folder.join(format!("a-{epoch:.4}.bin")))?;
                save(&mut universe, &restart)?;
            }
        }
    }
    let each = spent / (universe.steps - before).max(1) as f64;
    println!(
        "COMPLETE a = {:.4} in {} steps, {each:.2} s for each of the last {}",
        universe.a,
        universe.steps,
        universe.steps - before
    );
    Ok(())
}
