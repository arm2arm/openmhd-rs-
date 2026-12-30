//! A plane wave of cold gas and dark matter that collapses in an expanding box.
//! See `benchmarks/cosmology/gas-box/shock/PROTOCOL.md`.
//!
//! `plane-collapse [angled|stacked] SIDE FINER RANKS FOLDER [SCATTER [LIGHTEST [HEAVIEST [SOFT]]]]`
//!
//! The box has `SIDE`³ cells and as many particles. All limits of the time step are
//! divided by `FINER`. `RANKS` threads share the box as processes of a cluster would.
//! `FOLDER/history.tsv` gets a row for each step. At each epoch `gas-A.tsv` gets the
//! gas in groups of `SIDE`² / 4 cells along x, and `dark-A.tsv` the layers of particles.
//! With `SCATTER` the sites of the cells begin at random places up to half that part of
//! the spacing away from the lattice, along each axis. The gas is the same.
//! Cells with less than the part `LIGHTEST` of the mean mass are joined to their neighbours,
//! and those with more than `HEAVIEST` times that mass are split.
//! Gravity is softened over `SOFT` times the spacing, 0.04 if it is not given.
//! The mesh moves with `Motion::Collapsing`, or after the first word with `Motion::Angled` or
//! `Motion::Stacked`. The last one needs a single rank.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, Dark, GAMMA, Universe},
    gas::{Conserved, Gas, Motion, OWED, Primitive, TRACERS, bounds},
    voronoi::Domain,
};
use mhd_parallel::peers;
use std::{
    error::Error,
    f64::consts::TAU,
    fs::{self, File},
    io::{BufWriter, Write},
    path::Path,
    sync::Mutex,
    time::Instant,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

const BOX: Domain = Domain::cube(1.0, true);
/// Part of the gas in all matter. The mean density of both is 1.
const PART: f64 = 0.16;
/// Then H = 1 / a^1.5.
const GRAVITY: f64 = 3.0 / (4.0 * TAU);
const FIRST: f64 = 0.1;
/// Speed of sound at the mean density.
const SOUND: f64 = 1e-3;
const EPOCHS: [f64; 10] = [0.5, 0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2, 1.35, 1.5];

/// Heat per mass of gas that has only been compressed, for all matter over its mean.
fn cold(density: f64) -> f64 {
    SOUND * SOUND / (GAMMA * (GAMMA - 1.0)) * density.powf(GAMMA - 1.0)
}

/// x = q - a sin(2 pi q) / (2 pi) at the start.
fn start(motion: Motion, n: usize, scatter: f64) -> Result<(Gas, Vec<Dark>)> {
    let count = n * n * n;
    let lattice = |i: usize, offset: f64| {
        [i % n, i / n % n, i / (n * n)].map(|k| (k as f64 + offset) / n as f64)
    };
    let shift = |q: f64| -FIRST / TAU * (TAU * q).sin();
    let speed = |q: f64| FIRST.sqrt() * shift(q);
    let moved = |[x, y, z]: [f64; 3]| BOX.wrap([x + shift(x), y, z]);
    let mut state = 5_u64;
    let mut away = || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        let random = (state >> 33) as f64 / (1_u64 << 31) as f64 - 0.5;
        scatter * random / n as f64
    };
    let sites = (0..count).map(|i| {
        let [x, y, z] = lattice(i, 0.25);
        // On the lattice nothing is drawn, and x + 0 is x.
        moved([x + away(), y + away(), z + away()])
    });
    let sites = sites.collect();
    let mut gas = Gas::new(BOX, GAMMA, motion, sites, |_| Primitive {
        density: 1.0,
        velocity: [0.0; 3],
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    })?;
    let density = |q: f64| 1.0 / (1.0 - FIRST * (TAU * q).cos());
    // Off the lattice a cell holds the density at its centre times its volume.
    let label = |i: usize| {
        let x = gas.center(i)[0];
        (0..60).fold(x, |q, _| x - shift(q))
    };
    let filled: Vec<(f64, f64)> = if scatter == 0.0 {
        let mass = PART / count as f64;
        (0..count).map(|i| (lattice(i, 0.25)[0], mass)).collect()
    } else {
        let row = |i: usize| (label(i), density(label(i)) * gas.mesh.shapes[i].volume);
        let rows: Vec<_> = (0..count).map(row).collect();
        let all: f64 = rows.iter().map(|row| row.1).sum();
        rows.into_iter().map(|(q, m)| (q, m * PART / all)).collect()
    };
    for (cell, &(q, mass)) in gas.cells.iter_mut().zip(&filled) {
        let heat = cold(density(q));
        *cell = Conserved {
            mass,
            momentum: [mass * speed(q), 0.0, 0.0],
            energy: mass * (heat + 0.5 * speed(q).powi(2)),
            tracers: [0.0; TRACERS],
        };
    }
    let dark = (0..count).map(|i| {
        let q = lattice(i, 0.75);
        Dark {
            mass: (1.0 - PART) / count as f64,
            position: moved(q),
            velocity: [speed(q[0]), 0.0, 0.0],
        }
    });
    Ok((gas, dark.collect()))
}

fn universe(motion: Motion, n: usize, finer: f64, scatter: f64, soft: f64) -> Result<Universe> {
    let accuracy = Accuracy {
        mesh: (2 * n).max(32),
        softening: soft / n as f64,
        opening: 0.3,
        longest: 0.02 / finer,
        fall: 0.01 / finer,
        courant: 0.3 / finer,
        gas_steps: 4,
        cool: 2e-4,
    };
    let background = FlatLambdaCdm::new(1.0, 1.0, GRAVITY)?;
    let (gas, dark) = start(motion, n, scatter)?;
    let Some(peers) = peers::current().filter(|peers| peers.size() > 1) else {
        return Ok(Universe::new(background, accuracy, FIRST, gas, dark)?);
    };
    let count = gas.len();
    let bounds = bounds(count, peers.size());
    let own = bounds[peers.rank()]..bounds[peers.rank() + 1];
    let shapes = &gas.mesh.shapes[own.clone()];
    let volumes: Vec<_> = shapes.iter().map(|shape| shape.volume).collect();
    let cells = (gas.sites[own.clone()].to_vec(), gas.cells[own].to_vec());
    let gas = Gas::divided(BOX, GAMMA, gas.motion, count, cells, &volumes)?;
    let dark = dark[peers::own_range(count)].to_vec();
    Ok(Universe::divided(
        background, accuracy, FIRST, gas, dark, count,
    )?)
}

/// Distance from the plane x = 0, positive to the right of it.
fn from_plane(x: f64) -> f64 {
    x - x.round()
}

/// What a cell adds to its group, after its distance from the plane and its name.
const SUMS: usize = 9;
type Cell = (f64, usize, [f64; SUMS]);
/// Number, position and velocity of a particle.
type Particle = (usize, f64, f64);

fn cells(universe: &Universe) -> impl Iterator<Item = Cell> {
    let gas = &universe.gas;
    gas.own().map(|i| {
        let (cell, volume) = (&gas.cells[i], gas.mesh.shapes[i].volume);
        let (x, [_, v, w]) = (from_plane(gas.center(i)[0]), cell.velocity());
        let density = cell.mass / volume / PART;
        let warmth = (cell.thermal() / cell.mass / cold(density)).log10();
        let sums = [
            cell.mass,
            volume,
            cell.mass * x,
            cell.momentum[0],
            cell.thermal(),
            cell.tracers[OWED],
            0.5 * cell.mass * (v * v + w * w),
            cell.mass * warmth,
            warmth,
        ];
        (x, gas.name(i), sums)
    })
}

fn write_gas(path: &Path, mut cells: Vec<Cell>, n: usize) -> Result<()> {
    cells.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    let mut out = BufWriter::new(File::create(path)?);
    writeln!(
        out,
        "mass\tvolume\tmass_x\tmomentum\theat\towed\tsideways\tmass_warmth\tcoldest\twarmest"
    )?;
    for group in cells.chunks((n * n / 4).max(1)) {
        let mut sums = [0.0; SUMS - 1];
        let (mut least, mut most) = (f64::INFINITY, f64::NEG_INFINITY);
        for (_, _, cell) in group {
            sums.iter_mut().zip(cell).for_each(|(sum, x)| *sum += x);
            (least, most) = (least.min(cell[SUMS - 1]), most.max(cell[SUMS - 1]));
        }
        for sum in sums {
            write!(out, "{sum:.7e}\t")?;
        }
        writeln!(out, "{least:.4}\t{most:.4}")?;
    }
    Ok(out.flush()?)
}

/// Mean place, spread and mean velocity of the particles that began in one layer.
fn write_dark(path: &Path, mut dark: Vec<Particle>, n: usize) -> Result<()> {
    dark.sort_by_key(|p| p.0);
    let mut out = BufWriter::new(File::create(path)?);
    writeln!(out, "q\tx\tspread\tvelocity")?;
    for layer in 0..n {
        let q = (layer as f64 + 0.75) / n as f64;
        let own = || dark.iter().skip(layer).step_by(n);
        let moved = |x: f64| from_plane(x - q);
        let mean = |f: &dyn Fn(&Particle) -> f64| own().map(f).sum::<f64>() / (n * n) as f64;
        let x = mean(&|p| moved(p.1));
        let spread = mean(&|p| (moved(p.1) - x).powi(2)).sqrt();
        let velocity = mean(&|p| p.2);
        writeln!(out, "{q:.7}\t{:.7e}\t{spread:.2e}\t{velocity:.7e}", q + x)?;
    }
    Ok(out.flush()?)
}

/// What the ranks put together at an epoch.
type Shared = Mutex<(Vec<Cell>, Vec<Particle>)>;

fn run(
    motion: Motion,
    [n, finer, scatter, lightest, heaviest, soft]: [f64; 6],
    folder: &Path,
    shared: &Shared,
) -> Result<()> {
    let n = n as usize;
    let clock = Instant::now();
    let mut universe = universe(motion, n, finer, scatter, soft)?;
    let mean = PART / (n * n * n) as f64;
    (universe.lightest, universe.heaviest) = (lightest * mean, heaviest * mean);
    let first = peers::current().is_none_or(|peers| peers.rank() == 0);
    let mut history: Box<dyn Write> = if first {
        Box::new(File::create(folder.join("history.tsv"))?)
    } else {
        Box::new(std::io::sink())
    };
    writeln!(
        history,
        "step\ta\trepeated\theat\towed\tkinetic\tlightest\theaviest\tmerged\tsplit\tseconds"
    )?;
    let begin = universe.energy();
    for epoch in EPOCHS {
        while universe.a < epoch {
            universe.step(epoch)?;
            let (e, masses) = (universe.energy(), universe.cell_masses());
            writeln!(
                history,
                "{}\t{:.6}\t{}\t{:.9e}\t{:.2e}\t{:.9e}\t{:.3e}\t{:.3e}\t{}\t{}\t{:.1}",
                universe.steps,
                universe.a,
                universe.repeated,
                e.thermal,
                e.owed,
                e.kinetic,
                masses[0],
                masses[1],
                universe.merged,
                universe.split,
                clock.elapsed().as_secs_f64()
            )?;
            history.flush()?;
        }
        // Neither of these changes the run.
        let (now, released) = (universe.energy(), universe.released_now()?);
        let (sum, size) = universe.momentum();
        let drift = sum.iter().map(|p| p.abs()).fold(0.0, f64::max) / size;
        let open = now.thermal + now.owed + now.kinetic + released - begin.thermal - begin.kinetic;
        {
            let mut all = shared.lock().map_err(|_| "a rank has failed")?;
            all.0.extend(cells(&universe));
            let before = peers::own_range(universe.particles()).start;
            let own = universe.dark.iter().enumerate();
            all.1
                .extend(own.map(|(i, p)| (before + i, p.position[0], p.velocity[0])));
        }
        peers::agree(true);
        if first {
            let (gas, dark) = std::mem::take(&mut *shared.lock().map_err(|_| "poisoned")?);
            write_gas(&folder.join(format!("gas-{epoch:.2}.tsv")), gas, n)?;
            write_dark(&folder.join(format!("dark-{epoch:.2}.tsv")), dark, n)?;
            println!(
                "a = {epoch:.2}: heat {:.9e}, owed {:.1e}, energy open {:.2e} of kinetic, momentum {drift:.1e}, {} steps, {} repeated, {:.0} s",
                now.thermal,
                now.owed,
                open / now.kinetic,
                universe.steps,
                universe.repeated,
                clock.elapsed().as_secs_f64()
            );
        }
        peers::agree(true);
    }
    Ok(())
}

fn main() -> Result<()> {
    let mut args: Vec<_> = std::env::args().skip(1).collect();
    let mut motion = Motion::Collapsing;
    for (word, other) in [("angled", Motion::Angled), ("stacked", Motion::Stacked)] {
        if args.first().is_some_and(|first| first == word) {
            args.remove(0);
            motion = other;
        }
    }
    let [side, finer, ranks, folder, scatter @ ..] = &args[..] else {
        return Err(
            "expected [angled|stacked] SIDE FINER RANKS FOLDER [SCATTER [LIGHTEST [HEAVIEST [SOFT]]]]"
                .into(),
        );
    };
    let side = side.parse::<usize>()? as f64;
    let more = |k: usize| scatter.get(k).map_or(Ok(0.0), |x| x.parse());
    let soft = scatter.get(3).map_or(Ok(0.04), |x| x.parse())?;
    let case = [side, finer.parse()?, more(0)?, more(1)?, more(2)?, soft];
    let ranks = ranks.parse()?;
    let folder = Path::new(folder);
    fs::create_dir_all(folder)?;
    let shared = Shared::default();
    let work = |_| run(motion, case, folder, &shared).map_err(|error| error.to_string());
    let done = match ranks {
        1 => vec![work(0)],
        _ => peers::local::run(ranks, work),
    };
    Ok(done.into_iter().collect::<std::result::Result<(), _>>()?)
}
