//! A periodic box of gas and dark matter, or of dark matter alone, from a high
//! redshift to today. See `benchmarks/cosmology/gas-box/PROTOCOL.md`.
//!
//! `cosmic-box {gas|gas-collapsing|gas-refined|gas-flow|dark} START.csv GROUP END HOURS FOLDER`
//!
//! `gas` moves the mesh with [`Motion::Angled`], which steers only cells with a wide
//! face. `gas-angled` is the same. Two older motions remain: `gas-collapsing` is
//! [`Motion::Collapsing`], which was `gas` on 29 December 2026, and `gas-flow` is
//! [`Motion::Flow`], which all boxes before used. `FOLDER/motion.txt` keeps the word,
//! and a run does not go on with another one. Without that file it was `gas-flow`.
//! `gas-refined` is `gas-collapsing` with the cells held between half and twice the mean mass:
//! lighter ones are joined to their neighbours, heavier ones split. It needs a single
//! process, and `history.tsv` then ends with the number of cells.
//!
//! Append `--dark-blocks ETA MAX_BIN` to `gas`, `gas-angled`, `gas-collapsing`,
//! `gas-flow` or the seed of `gas-magnetic` to subcycle short-range dark gravity.
//! The magnetic field follows the gas substeps. The outer step still
//! satisfies the gas and total-gravity limits. The clock joins the motion in
//! `motion.txt` and must match on restart. See [`Universe::step_dark_blocks`].
//!
//! With MPI, opt in via `gas-magnetic-mpi START.csv GROUP END HOURS FOLDER SEED`.
//! This uses the common clock. For dark substeps instead, use
//! `gas-magnetic-mpi-blocks START.csv GROUP END HOURS FOLDER SEED ETA MAX_BIN`.
//! Keep each .field companion with its native snapshot. It binds the clock,
//! ordered row labels and heat ledger, including across rank changes.
//!
//! `cosmic-box gas-magnetic START.csv GROUP END HOURS FOLDER SEED` is `gas` with a magnetic
//! field, see `benchmarks/cosmology/gas-box/magnetic/PROTOCOL.md`. At the start it is the same
//! everywhere, along z, and `SEED` is the comoving field a² B in units of h gauss. It needs a
//! single process. `history.tsv` then has more columns, see [`Seen`], and next to every
//! `a-N.NNNN.bin` the file `b-N.NNNN.bin` has the comoving field of the cells in h gauss.
//! Keep the matching `.field` file with each snapshot or restart. The gas bytes alone
//! cannot distinguish a magnetic box from a hydrodynamic one.
//!
//! `cosmic-box stars-zero-uv START.csv GROUP END HOURS FOLDER H TARGET SEED [--magnetic-seed H_GAUSS] [--k08-bh SEED_A DARK_INDEX RADIUS_KPC_H] [--wind-fraction F --wind-loading ETA]`
//!
//! For the same source with an evolving uniform UV background, replace the
//! mode with `stars-test-uv` (public synthetic), `stars-fg20` (table only)
//! or `stars-fg20-dark` (explicit dark prehistory). Select the logarithmic
//! step bound with `--uv-dex D`, default 0.05. Each FG20 reader requires
//! the registered private member via `OPENMHD_FG20_FILE` on every start.
//! `--cooling-grid z4` or `--cooling-grid z4-fine` swaps direct rates for
//! an H/He interpolation control limited to 3.875 ≤ z ≤ 4. Metals stay passive.
//!
//! For the experimental direct pressure match use `--pressure-match ionized`
//! or `--pressure-match atomic`. The default keeps the fixed z = 0 calibration.
//!
//! With MPI, add `--magnetic-seed VALUE` to a stellar run to evolve
//! a damped field with comoving a²B initially along +z in h gauss.
//! The seed and gravity clock must match on every restart.
//!
//! For a small manufactured source fixture, replace `START.csv GROUP` with
//! `--dense SIDE`. For an MPI source start on an evolved gas box use
//! `--c2-collapsing SNAPSHOT`, `--c2-angled SNAPSHOT` or `--c2-flow SNAPSHOT`
//! matching its original motion. Cite the same file when resuming.
//! See `docs/galaxy/COSMIC_STARS.md`. The MPI driver
//! divides thermal sources and paired winds and resumes across rank counts. Select either
//! `--dark-blocks ETA MAX_BIN` for dark pairs or `--particle-blocks ETA MAX_BIN`
//! for all short dark, stellar and K08 pairs. Winds on an undivided
//! mesh still require a shared clock. A divided source restart checks
//! the original tables, including all earlier birth shards, before append.
//! See `benchmarks/cosmology/resume-audit` for the restart contract.
//! For matched histories, `--source-stops A1,A2,...` adds increasing scale
//! factors at which to end a step and record the box. All stability limits
//! still apply. Give the same full list when resuming at a later listed end.
//!
//! `START.csv` holds the 128³ dark matter particles at z = 63. `GROUP` joins that
//! many neighbours along each axis. `END` is the last scale factor. The run
//! goes on from `FOLDER/restart.bin` if that exists, and stops after `HOURS`.
//! `FOLDER/history.tsv` gets a row and `FOLDER/a-N.NNNN.bin` the state at each
//! of the epochs. Units: Mpc/h, 10^10 solar masses/h and km/s.
//!
//! Add `--dark-ids` after FOLDER for shared-step `gas`, `gas-angled`
//! or `gas-collapsing`. Block clocks alone never request a label file.
//! Keep the initial snapshot and the .bin.ids companions when moving a run.

#[path = "cosmic_box/dark_ids.rs"]
pub(crate) mod dark_ids;
use dark_ids::DarkIds;

#[path = "cosmic_box/parent.rs"]
mod parent;
#[path = "cosmic_box/resume.rs"]
mod resume;

#[path = "galaxy/catalogue.rs"]
pub(crate) mod catalogue;
#[path = "galaxy/options.rs"]
mod options;

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{
        Accuracy, Background, Before, Dark, FAINT, GAMMA, GravityClock, K08Config, StarConfig,
        StellarField, ThermalHistory, Universe, WEIGHED,
    },
    gas::{Conserved, Gas, Motion, Primitive, TRACERS, bounds, conserved},
    magnetic::carried::Carried,
    vector::{Vec3, add, scale, shift, sub},
    voronoi::Domain,
};
use mhd_parallel::peers;
use std::{
    error::Error,
    fs::{self, File, OpenOptions},
    io::{BufRead, BufReader, BufWriter, Read, Seek, SeekFrom, Write},
    ops::Range,
    path::{Path, PathBuf},
    time::Instant,
};

const WIDTH: f64 = 50.0;
const BOX: Domain = Domain::cube(WIDTH, true);
const SIDE: usize = 128;
const FIRST: f64 = 1.0 / 64.0;
const DENSE_FIRST: f64 = 0.01;
const MATTER: f64 = 0.308;
const BARYONS: f64 = 0.0482;
/// The gas follows the radiation until z = 137 and then cools as (1 + z)².
const KELVIN: f64 = 2.73 * 64.0 * 64.0 / 138.0;
/// Boltzmann's constant over the proton mass in (km/s)² per kelvin.
const BOLTZMANN: f64 = 8.254_4e-3;
/// Mean mass of a particle of neutral gas in proton masses.
const NEUTRAL: f64 = 1.22;
/// Steps after which all matter is sorted along a curve.
const SORTED: u64 = 64;
/// Redshifts of the stored states.
const EPOCHS: [f64; 12] = [20.0, 10.0, 7.0, 5.0, 4.0, 3.0, 2.0, 1.5, 1.0, 0.5, 0.2, 0.0];

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// Mass, position and velocity a v of the joined particles.
pub(crate) fn read(path: &Path, group: usize, input_side: usize) -> Result<Vec<Dark>> {
    let mut all = vec![None; input_side.pow(3)];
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
    let side = input_side / group;
    if side * group != input_side {
        return Err("GROUP must divide 128".into());
    }
    // The last axis runs fastest.
    let index = |k: Vec3Index| (k[0] * input_side + k[1]) * input_side + k[2];
    let near = |x: Vec3| x.map(|d| d - WIDTH * (d / WIDTH).round());
    let mut joined = Vec::with_capacity(side.pow(3));
    for i in 0..side.pow(3) {
        let corner = [i / (side * side), i / side % side, i % side].map(|k| k * group);
        let lattice = corner.map(|k| k as f64 * WIDTH / input_side as f64);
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

fn motion(kind: &str) -> Motion {
    match kind {
        "gas-collapsing" | "gas-refined" => Motion::Collapsing,
        "gas-angled" | "gas-magnetic" | "gas-magnetic-mpi" | "gas-magnetic-mpi-blocks" => {
            Motion::Angled
        }
        _ => Motion::Flow,
    }
}

/// Writes the word for the motion into the folder of a new run, and refuses to go on
/// with another word.
pub(crate) fn keep_motion(folder: &Path, kind: &str, resumed: bool) -> Result<()> {
    let path = folder.join("motion.txt");
    if resumed {
        let before = fs::read_to_string(path).unwrap_or("gas-flow".into());
        // The word of `Collapsing` while it was the usual motion.
        let before = match before.trim() {
            "gas" => "gas-collapsing",
            word => word,
        };
        if before != kind {
            return Err(format!("this run began with {before}, not with {kind}").into());
        }
        return Ok(());
    }
    in_step(if writes() {
        fs::write(path, format!("{kind}\n"))
    } else {
        Ok(())
    })
}

// Restarts need neither the CSV nor a full catalogue. The uniform
// volume is just the initial search guess for the distributed mesh.
fn gas_range(count: usize, divided: bool) -> Range<usize> {
    if divided {
        let p = peers::current().expect("divided start needs peers");
        let b = bounds(count, p.size());
        b[p.rank()]..b[p.rank() + 1]
    } else {
        0..count
    }
}

fn initial_mesh(count: usize, sites: Vec<Vec3>) -> Result<Gas> {
    let n = sites.len();
    Ok(Gas::divided(
        BOX,
        GAMMA,
        Motion::Flow,
        count,
        (sites, vec![Conserved::default(); n]),
        &vec![BOX.volume() / count as f64; n],
    )?)
}

fn start(kind: &str, path: &Path, group: usize, divided: bool) -> Result<(Gas, Vec<Dark>)> {
    let (gas_rows, mut dark) =
        if let Some(team) = peers::current().filter(|p| divided && p.size() > 1) {
            let parts = catalogue::read(path, SIDE, group, &*team)?;
            (Some(parts.gas), parts.dark)
        } else {
            (None, collectively(read(path, group, SIDE))?)
        };
    let nothing = |_| Primitive {
        density: 1.0,
        velocity: [0.0; 3],
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    };
    if kind == "dark" {
        return Ok((
            Gas::new(BOX, GAMMA, Motion::Flow, Vec::new(), nothing)?,
            dark,
        ));
    }
    let part = BARYONS / MATTER;
    let spacing = WIDTH * group as f64 / SIDE as f64;
    let parents = gas_rows.as_deref().unwrap_or(&dark);
    let sites = parents
        .iter()
        .map(|p| BOX.wrap(add(p.position, [-0.5 * (1.0 - part) * spacing; 3])))
        .collect();
    let mut gas = if divided {
        initial_mesh((SIDE / group).pow(3), sites)?
    } else {
        Gas::new(BOX, GAMMA, motion(kind), sites, nothing)?
    };
    let mean = MATTER_DENSITY * part;
    let heat = 1.5 * BOLTZMANN * KELVIN / NEUTRAL * FIRST * FIRST;
    for (i, p) in gas.own().zip(parents) {
        let cell = &mut gas.cells[i];
        let shape = &gas.mesh.shapes[i];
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
    }
    if divided {
        gas.refresh();
    }
    for p in &mut dark {
        p.mass -= part * p.mass;
        p.position = BOX.wrap(add(p.position, [0.5 * part * spacing; 3]));
    }
    Ok((gas, dark))
}

const GRAVITY: f64 = 43.018_708_368_144_7;
const MATTER_DENSITY: f64 = 3.0 * MATTER * 100.0 * 100.0 / (8.0 * std::f64::consts::PI * GRAVITY);

/// Short source control, with the box mean mass and deliberately prepared
/// clouds at high redshift. This is not a sample of cosmological fluctuations.
pub(crate) fn dense_box(side: usize) -> Result<(Gas, Vec<Dark>)> {
    dense_start(side, false)
}

fn dense_start(side: usize, divided: bool) -> Result<(Gas, Vec<Dark>)> {
    let count = side.pow(3);
    let lattice = |i: usize, offset: f64| {
        [i % side, i / side % side, i / (side * side)]
            .map(|k| WIDTH * (k as f64 + offset) / side as f64)
    };
    let density = MATTER_DENSITY * BARYONS / MATTER;
    let velocity = scale(DENSE_FIRST, [7.0, -3.0, 2.0]);
    let heat = 1.5 * BOLTZMANN * (0.6 * 1000.0 + 0.4 * 40000.0) / NEUTRAL * DENSE_FIRST.powi(2);
    let sites = gas_range(count, divided)
        .map(|i| lattice(i, 0.25))
        .collect();
    let primitive = Primitive {
        density,
        velocity,
        pressure: (GAMMA - 1.0) * density * heat,
        tracers: [0.001, 0.6, 0.0, 0.0],
    };
    let gas = if divided {
        let mut gas = initial_mesh(count, sites)?;
        for i in gas.own() {
            gas.cells[i] = conserved(&primitive, gas.mesh.shapes[i].volume, GAMMA);
        }
        gas.refresh();
        gas
    } else {
        Gas::new(BOX, GAMMA, Motion::Flow, sites, |_| primitive)?
    };
    let mass = (MATTER_DENSITY - density) * BOX.volume() / count as f64;
    let ids = if divided {
        own_particles(count)
    } else {
        0..count
    };
    let dark = ids
        .map(|i| Dark {
            mass,
            position: lattice(i, 0.75),
            velocity,
        })
        .collect();
    Ok((gas, dark))
}

/// Numbers before the first cell, for each cell and for each particle.
const HEAD: usize = 6;
const CELL: usize = 16;
const PARTICLE: usize = 7;

/// a, steps, repeated, released, cells and particles; then for each cell its
/// site, contents, centre and volume; then mass, place and velocity of the dark matter.
///
/// Processes that divide the box write their own parts.
pub(crate) fn save(
    universe: &Universe,
    path: &Path,
    clock: GravityClock,
    ids: &mut Option<DarkIds>,
) -> Result<()> {
    save_native(universe, path, clock)?;
    if let Some(labels) = ids {
        labels.write(universe, path)?;
    }
    Ok(())
}

fn save_native(universe: &Universe, path: &Path, clock: GravityClock) -> Result<()> {
    if universe.sources().is_some() && universe.gas.part().is_some() {
        return Ok(peers::profile::phase("save checkpoint", || {
            universe.write_divided_checkpoint_with_clock(path, clock)
        })?);
    }
    let part = path.with_extension("part");
    if universe.sources().is_some() {
        let bytes = universe.stellar_checkpoint()?;
        let mut file = File::create(&part)?;
        file.write_all(&bytes)?;
        file.sync_all()?;
        fs::rename(part, path)?;
        return Ok(());
    }
    // The clock decides when to save, so this must not change the run.
    let released = universe.released_now()?;
    let (gas, dark) = (&universe.gas, &universe.dark);
    let (cells, particles) = (gas.count(), universe.particles());
    in_step(if writes() {
        (|| {
            let file = File::create(&part)?;
            file.set_len(8 * (HEAD + CELL * cells + PARTICLE * particles) as u64)?;
            let head = [
                universe.a,
                universe.steps as f64,
                universe.repeated as f64,
                released,
                cells as f64,
                particles as f64,
            ];
            write_at(&file, 0, head.into_iter())
        })()
    } else {
        Ok(())
    })?;
    // No process opens the file before it exists, or moves it before all have written.
    let written = (|| {
        let file = OpenOptions::new().write(true).open(&part)?;
        let own = gas.own();
        let first = own.clone().next().map_or(0, |cell| gas.name(cell));
        let rows = own.flat_map(|i| {
            let q = &gas.cells[i];
            let (site, center) = (gas.sites[i], gas.home(i));
            let mut row = [0.0; CELL];
            row[..3].copy_from_slice(&site);
            row[3] = q.mass;
            row[4..7].copy_from_slice(&q.momentum);
            row[7] = q.energy;
            row[8..12].copy_from_slice(&q.tracers);
            row[12..15].copy_from_slice(&center);
            row[15] = gas.mesh.shapes[i].volume;
            row
        });
        write_at(&file, HEAD + CELL * first, rows)?;
        let rows = dark.iter().flat_map(|p| {
            let ([x, y, z], [u, v, w]) = (p.position, p.velocity);
            [p.mass, x, y, z, u, v, w]
        });
        let first = own_particles(particles).start;
        write_at(&file, HEAD + CELL * cells + PARTICLE * first, rows)?;
        file.sync_all()
    })();
    in_step(written)?;
    in_step(if writes() {
        fs::rename(part, path)
    } else {
        Ok(())
    })?;
    if let Some(field) = universe
        .carried()
        .filter(|_| universe.field_ids().is_none())
    {
        fs::write(magnetic(path), field.to_bytes(&fs::read(path)?))?;
    }
    in_step(Ok(()))
}

/// The file with the potential of a state.
fn magnetic(path: &Path) -> PathBuf {
    path.with_extension("field")
}

/// Gauss in the units of the box, 10¹⁰ solar masses/h, Mpc/h and km/s, for B²/2 as the
/// pressure. Numbers in h gauss do not depend on h, because this pressure goes with h².
fn gauss() -> f64 {
    StellarField::gauss()
}

/// What `history.tsv` has of the magnetic field.
pub(crate) struct Seen;

impl Seen {
    pub(crate) fn check_sample(universe: &Universe, failed: usize) -> Result<()> {
        // A missing quadratic diagnostic is represented by a zero vector.
        // Never publish that placeholder as an observed stellar field.
        if failed != 0 && universe.sources().is_some() {
            return Err(format!("unresolved stellar magnetic field in {failed} cells").into());
        }
        Ok(())
    }

    /// Σ V b² / 2 / Σ V, Σ V |b| / Σ V, Σ m |b| / Σ m and the largest |b| for the comoving field
    /// b in h gauss, h |∇·b| over |b| with a linear fit and with the fluxes through the faces, the
    /// largest ratio of magnetic to thermal pressure, then in the units of the energies: the
    /// magnetic energy, what the expansion gave to it, the work on the gas, and the heat that
    /// went to and from the gas. At the end the number of linear fits.
    fn row(universe: &Universe) -> Result<Option<Vec<f64>>> {
        let Some(field) = universe.carried() else {
            return Ok(None);
        };
        let gas = &universe.gas;
        let unit = 1.0 / (gauss() * universe.a.sqrt());
        let (sum, b) = field.summary_with_field(gas, [0.0; 3]);
        Self::check_sample(universe, sum.failed)?;
        let size = |b: &Vec3| b.iter().map(|x| x * x).sum::<f64>().sqrt();
        let accumulate = |mut sums: [f64; 2]| {
            for i in gas.own() {
                sums[0] += gas.cells[i].mass * size(&b[i]);
                sums[1] += gas.cells[i].mass;
            }
            sums
        };
        let [weighted, mass] = if gas.part().is_some() {
            peers::ordered(
                &*peers::current().expect("divided box"),
                [0.; 2],
                accumulate,
            )
            .expect("lost field sums")
        } else {
            accumulate([0.; 2])
        };
        let heat = field.heat.as_ref();
        let volume = BOX.volume();
        Ok(Some(vec![
            sum.energy / volume * unit * unit,
            sum.magnitude / volume * unit,
            weighted / mass * unit,
            sum.peak * unit,
            sum.divergence[0],
            sum.divergence[1],
            sum.ratio,
            sum.energy,
            field.grown,
            field.work,
            heat.map_or(0.0, |heat| heat.given),
            heat.map_or(0.0, |heat| heat.taken),
            field.linear as f64,
        ]))
    }

    /// The comoving field of every cell in h gauss, in the order of the state.
    fn cells(universe: &Universe, folder: &Path) -> Result<()> {
        let Some(field) = universe.carried() else {
            return Ok(());
        };
        let unit = 1.0 / (gauss() * universe.a.sqrt());
        let (b, failed) = field.field(&universe.gas);
        Self::check_sample(universe, failed)?;
        let path = if universe.sources().is_some() {
            folder.join(format!("b-{}.bin", universe.a))
        } else {
            folder.join(format!("b-{:.4}.bin", universe.a))
        };
        let gas = &universe.gas;
        in_step(if writes() {
            File::create(&path).and_then(|file| file.set_len(24 * gas.count() as u64))
        } else {
            Ok(())
        })?;
        let own = gas.own();
        let first = own.clone().next().map_or(0, |i| gas.name(i));
        in_step((|| {
            let file = OpenOptions::new().write(true).open(&path)?;
            let numbers = b[own].iter().flat_map(|b| scale(unit, *b));
            write_at(&file, 3 * first, numbers)?;
            file.sync_all()
        })())
    }
}

/// Waits for all processes, and fails if one has failed.
fn in_step(own: std::io::Result<()>) -> Result<()> {
    collectively(own.map_err(Into::into))
}

fn select_uv(kind: &str, flags: &mut Vec<String>) -> Result<Background> {
    let dex = if let Some(i) = flags.iter().position(|f| f == "--uv-dex") {
        if kind == "stars-zero-uv" {
            return Err("zero UV has no radiation clock".into());
        }
        let dex = flags.get(i + 1).ok_or("missing UV step bound")?.parse()?;
        flags.drain(i..i + 2);
        dex
    } else {
        0.05
    };
    let history = match kind {
        "stars-zero-uv" => return Ok(Background::zero()),
        "stars-test-uv" => Background::synthetic(dex),
        "stars-fg20" | "stars-fg20-dark" => {
            let policy = if kind == "stars-fg20-dark" {
                Before::Dark
            } else {
                Before::Reject
            };
            // Never propagate an OS error, path, input token or rate sample.
            let mut member = Vec::new();
            std::env::var_os("OPENMHD_FG20_FILE")
                .and_then(|path| File::open(path).ok())
                .and_then(|f| f.take(15_211).read_to_end(&mut member).ok())
                .ok_or("PrivateUvInputUnavailable")?;
            Background::fg20(&member, policy, dex)
        }
        _ => return Err("unknown UV model".into()),
    };
    history.map_err(|_| "invalid UV input or step bound".into())
}

fn select_thermal(uv: Background, flags: &mut Vec<String>) -> Result<ThermalHistory> {
    if let Some(i) = flags.iter().position(|f| f == "--pressure-match") {
        use galaxy_sim::cosmic::PressureMatch;
        let target = match flags.get(i + 1).map(String::as_str) {
            Some("ionized") => PressureMatch::Ionized,
            Some("atomic") => PressureMatch::Atomic,
            _ => return Err("unsupported pressure match".into()),
        };
        flags.drain(i..i + 2);
        if flags
            .iter()
            .any(|f| matches!(f.as_str(), "--pressure-match" | "--cooling-grid"))
        {
            return Err("select one pressure match with direct cooling".into());
        }
        return Ok(ThermalHistory::pressure_matched(uv, target));
    }
    let Some(i) = flags.iter().position(|f| f == "--cooling-grid") else {
        return Ok(uv.into());
    };
    let fine = match flags.get(i + 1).map(String::as_str) {
        Some("z4") => false,
        Some("z4-fine") => true,
        _ => return Err("unsupported cooling grid".into()),
    };
    flags.drain(i..i + 2);
    Ok(ThermalHistory::z4_control(uv, fine)?)
}

/// Extra step boundaries only. Never enlarge a stability-limited step.
fn source_stops(flags: &mut Vec<String>) -> Result<Vec<f64>> {
    let Some(i) = flags.iter().position(|f| f == "--source-stops") else {
        return Ok(Vec::new());
    };
    let mut stops = Vec::new();
    for word in flags.get(i + 1).ok_or("missing source stops")?.split(',') {
        let a = word.parse::<f64>().map_err(|_| "invalid source stop")?;
        if !(a > stops.last().copied().unwrap_or(0.0) && a <= 1.0) {
            return Err("source stops must increase in (0, 1]".into());
        }
        stops.push(a);
    }
    flags.drain(i..i + 2);
    if flags.iter().any(|f| f == "--source-stops") {
        return Err("duplicate source stops".into());
    }
    Ok(stops)
}

fn bind_receipt(folder: &Path, file: &str, receipt: Option<&str>, resumed: bool) -> Result<()> {
    let path = folder.join(file);
    if resumed {
        match receipt {
            Some(expected) if fs::read_to_string(&path)? == format!("{expected}\n") => Ok(()),
            None if !path.try_exists()? => Ok(()),
            _ => Err(format!("{} receipt mismatch", file.trim_end_matches(".txt")).into()),
        }
    } else if writes() {
        if let Some(line) = receipt {
            writeln!(File::create_new(path)?, "{line}")?;
        } else if path.try_exists()? {
            return Err(format!("unexpected {file}").into());
        }
        Ok(())
    } else {
        Ok(())
    }
}

/// A local history or checkpoint error must stop all ranks before the next solve.
fn collectively<T>(own: Result<T>) -> Result<T> {
    let good = peers::agree(own.is_ok());
    let value = own?;
    if good {
        Ok(value)
    } else {
        Err("another process failed".into())
    }
}

/// Writes numbers from the place of number `first` on.
fn write_at(file: &File, first: usize, values: impl Iterator<Item = f64>) -> std::io::Result<()> {
    let mut place = file;
    place.seek(SeekFrom::Start(8 * first as u64))?;
    let mut file = BufWriter::with_capacity(1 << 22, place);
    for value in values {
        file.write_all(&value.to_le_bytes())?;
    }
    file.flush()
}

fn read_at(file: &File, first: usize, count: usize) -> std::io::Result<Vec<f64>> {
    let mut place = file;
    place.seek(SeekFrom::Start(8 * first as u64))?;
    let mut bytes = vec![0; 8 * count];
    place.read_exact(&mut bytes)?;
    let words = bytes.as_chunks::<8>().0.iter();
    Ok(words.map(|word| f64::from_le_bytes(*word)).collect())
}

/// The particles of this process.
fn own_particles(count: usize) -> Range<usize> {
    peers::own_range(count)
}

/// The numbers at the start of a file, the gas and the own dark matter.
pub(crate) fn load(path: &Path, motion: Motion) -> Result<([f64; HEAD], Gas, Vec<Dark>)> {
    let file = File::open(path)?;
    let head: [f64; HEAD] = read_at(&file, 0, HEAD)?
        .try_into()
        .map_err(|_| "short restart file")?;
    if matches!(
        head[0].to_le_bytes(),
        Universe::STELLAR_MAGIC
            | Universe::RADIATION_MAGIC
            | Universe::COOLING_MAGIC
            | Universe::WIND_MAGIC
            | Universe::K08_MAGIC
            | Universe::DIVIDED_STELLAR_MAGIC
            | Universe::PARTICLE_BLOCK_MAGIC
            | Universe::DIVIDED_WIND_MAGIC
            | Universe::DIVIDED_MAGNETIC_MAGIC
    ) {
        return Err(
            "stellar checkpoint requires its original radiation and source settings".into(),
        );
    }
    let (cells, particles) = (head[4] as usize, head[5] as usize);
    let shared = peers::current().filter(|peers| peers.size() > 1);
    let own = shared.as_ref().map_or(0..cells, |peers| {
        let bounds = bounds(cells, peers.size());
        bounds[peers.rank()]..bounds[peers.rank() + 1]
    });
    let rows = read_at(&file, HEAD + CELL * own.start, CELL * own.len())?;
    let rows = rows.as_chunks::<CELL>().0;
    let sites = rows.iter().map(|r| [r[0], r[1], r[2]]).collect();
    let contents = rows.iter().map(|r| Conserved {
        mass: r[3],
        momentum: [r[4], r[5], r[6]],
        energy: r[7],
        tracers: [r[8], r[9], r[10], r[11]],
    });
    let contents = contents.collect();
    let own = own_particles(particles);
    let first = HEAD + CELL * cells + PARTICLE * own.start;
    let dark = read_at(&file, first, PARTICLE * own.len())?;
    let dark = dark.as_chunks::<PARTICLE>().0.iter().map(|r| Dark {
        mass: r[0],
        position: [r[1], r[2], r[3]],
        velocity: [r[4], r[5], r[6]],
    });
    let mut gas = if shared.is_some() {
        let volumes: Vec<_> = rows.iter().map(|r| r[15]).collect();
        Gas::divided(BOX, GAMMA, motion, cells, (sites, contents), &volumes)?
    } else {
        Gas::restore(BOX, GAMMA, motion, sites, contents)?
    };
    gas.faint = FAINT;
    Ok((head, gas, dark.collect()))
}

/// Leaves each process its own part of a box that all have found.
pub(crate) fn divide(gas: Gas, dark: Vec<Dark>) -> Result<(Gas, Vec<Dark>)> {
    let Some(peers) = peers::current().filter(|peers| peers.size() > 1) else {
        return Ok((gas, dark));
    };
    let bounds = bounds(gas.len(), peers.size());
    let own = bounds[peers.rank()]..bounds[peers.rank() + 1];
    let volumes: Vec<_> = gas.mesh.shapes[own.clone()]
        .iter()
        .map(|s| s.volume)
        .collect();
    let cells = (gas.sites[own.clone()].to_vec(), gas.cells[own].to_vec());
    let part = Gas::divided(BOX, GAMMA, gas.motion, gas.len(), cells, &volumes)?;
    Ok((part, dark[own_particles(dark.len())].to_vec()))
}

/// Maximum net component relative to the sum of momentum norms. When all
/// material is at rest the numerator and denominator both vanish.
pub(crate) fn momentum_drift(sum: Vec3, size: f64) -> Result<f64> {
    if size == 0.0 && sum == [0.0; 3] {
        return Ok(0.0);
    }
    if !(size > 0.0 && size.is_finite() && sum.iter().all(|v| v.is_finite())) {
        return Err("invalid box momentum or norm".into());
    }
    let drift = sum.iter().map(|p| p.abs()).fold(0.0, f64::max) / size;
    if !drift.is_finite() {
        return Err("nonfinite box momentum drift".into());
    }
    Ok(drift)
}

/// The first process writes what is not divided.
fn writes() -> bool {
    peers::current().is_none_or(|peers| peers.rank() == 0)
}

const SOURCES: &str = "step a z dt_s expected_sfr_msun_yr expected_step drawn_step stars elapsed_s gas gas_metals formed returned expected drawn new_metals stellar_metals px py pz cooled heated supernovae stellar_thermal stellar_kinetic scaled_thermal scaled_binding";
const BIRTHS: &str = "step a elapsed_s id parent mass metals thermal x y z u v w";
const WINDS: &str =
    "step a fraction loading earned_J pending_J spent_J events launched_kg scaled_wind";
const HOLES: &str = "step a host_stars mass metals x y z u v w active_since radius_kpc_h density_kg_m3 sound_m_s bondi_kg_s eddington_kg_s actual_kg_s seeded_step accreted_step heat_step swallowed_step seeded accreted heat swallowed scaled_exchange";

struct SourceHistory {
    steps: Box<dyn Write>,
    births: BufWriter<File>,
    winds: Option<BufWriter<File>>,
    holes: Option<BufWriter<File>>,
}

impl SourceHistory {
    fn open(folder: &Path, with_winds: bool, with_hole: bool, divided: bool) -> Result<Self> {
        let table = |name: &str, columns: &str| -> Result<_> {
            let file = OpenOptions::new()
                .create(true)
                .append(true)
                .open(folder.join(name))?;
            let empty = file.metadata()?.len() == 0;
            let mut out = BufWriter::new(file);
            if empty {
                writeln!(out, "{}", columns.replace(' ', "\t"))?;
            }
            Ok(out)
        };
        let birth_path = if divided {
            format!("births-rank-{:06}.tsv", peers::current().unwrap().rank())
        } else {
            "births.tsv".to_string()
        };
        Ok(Self {
            steps: if writes() {
                Box::new(table("sources.tsv", SOURCES)?)
            } else {
                Box::new(std::io::sink())
            },
            births: table(&birth_path, BIRTHS)?,
            winds: (with_winds && writes())
                .then(|| table("winds.tsv", WINDS))
                .transpose()?,
            holes: (with_hole && writes())
                .then(|| table("holes.tsv", HOLES))
                .transpose()?,
        })
    }

    fn record(&mut self, run: &Universe) -> Result<()> {
        Self::summary(
            run,
            &mut self.steps,
            self.holes.as_mut().map(|w| w as &mut dyn Write),
            self.winds.as_mut().map(|w| w as &mut dyn Write),
        )?;
        let s = run.sources().ok_or("missing source history")?;
        if writes() && s.thermal_history().pressure_identity().is_some() {
            println!("PRESSURE {} {} {}", run.steps, run.a, s.threshold());
        }
        let first = s.stars.partition_point(|p| p.step < run.steps);
        for p in &s.stars[first..] {
            let ([x, y, z], [u, v, w]) = (p.position, p.velocity);
            writeln!(
                self.births,
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{x}\t{y}\t{z}\t{u}\t{v}\t{w}",
                p.step,
                p.birth_a,
                p.birth_seconds,
                p.id.entity(),
                p.parent.entity(),
                p.mass,
                p.metals,
                p.thermal
            )?;
        }
        self.births.flush()?;
        Ok(())
    }

    // Use the writer itself to reconstruct the endpoint rows on resume.
    fn summary(
        run: &Universe,
        steps: &mut dyn Write,
        holes: Option<&mut dyn Write>,
        winds: Option<&mut dyn Write>,
    ) -> Result<()> {
        let s = run.sources().ok_or("missing source history")?;
        let (last, b) = (s.last, s.total);
        // A rank's gas vector includes ghost cells. Count only owners in
        // catalogue order so that the mass history has the serial rounding.
        let sum = |start: [f64; 2]| {
            run.gas.own().fold(start, |[m, z], i| {
                let q = run.gas.cells[i];
                [m + q.mass, z + q.tracers[0]]
            })
        };
        let [gas, metals] =
            if let Some(team) = peers::current().filter(|_| run.gas.part().is_some()) {
                peers::ordered(&*team, [0., 0.], sum)?
            } else {
                sum([0., 0.])
            };
        write!(
            steps,
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}",
            run.steps,
            run.a,
            run.a.recip() - 1.0,
            last.seconds,
            last.expected_sfr(s.config),
            last.expected,
            last.drawn,
            s.star_count()
        )?;
        let [px, py, pz] = b.stellar_momentum;
        for value in [
            b.seconds,
            gas,
            metals,
            b.formed,
            b.returned,
            b.expected,
            b.drawn,
            b.new_metals,
            b.stellar_metals,
            px,
            py,
            pz,
            b.cooled,
            b.heated,
            b.supernovae,
            b.stellar_thermal,
            b.stellar_kinetic,
            b.scaled_thermal,
            b.scaled_binding,
        ] {
            write!(steps, "\t{value}")?;
        }
        writeln!(steps)?;
        steps.flush()?;
        if let Some(out) = holes {
            let model = run.k08().ok_or("missing K08 history")?;
            let (q, b, t) = (model.sample, model.last, model.total);
            let hole = model.hole;
            let [x, y, z] = hole.map_or([0.0; 3], |p| p.position);
            let [u, v, w] = hole.map_or([0.0; 3], |p| p.velocity);
            write!(out, "{}\t{}", run.steps, run.a)?;
            for value in [
                q.host_stars,
                hole.map_or(0.0, |p| p.mass),
                hole.map_or(0.0, |p| p.metals),
                x,
                y,
                z,
                u,
                v,
                w,
                hole.and_then(|p| p.active_since).unwrap_or(0.0),
                q.radius_kpc_h,
                q.density_kg_m3,
                q.sound_m_s,
                q.bondi_kg_s,
                q.eddington_kg_s,
                b.accreted * s.config.mass_kg() / last.seconds,
                b.seeded,
                b.accreted,
                b.heat,
                b.swallowed,
                t.seeded,
                t.accreted,
                t.heat,
                t.swallowed,
                t.scaled_exchange,
            ] {
                write!(out, "\t{value}")?;
            }
            writeln!(out)?;
            out.flush()?;
        }
        if let Some(winds) = winds {
            let model = s.config.wind.ok_or("missing wind model")?;
            let budget = s.wind_budget().ok_or("missing wind budget")?;
            writeln!(
                winds,
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}",
                run.steps,
                run.a,
                model.fraction(),
                model.loading(),
                budget.credited_j,
                budget.pending_j,
                budget.launched.spent_j,
                budget.launched.events,
                budget.launched.launched_kg,
                b.scaled_wind,
            )?;
            winds.flush()?;
        }
        Ok(())
    }
}

// Match the resolved motion name. Some driver revisions name an older
// default explicitly on restart. Unknown modes fall back to Flow in
// motion(), so their names alone must never enable a new mode.
fn supports_dark_ids(kind: &str) -> bool {
    matches!(kind, "gas" | "gas-collapsing" | "gas-angled") && motion(kind) != Motion::Flow
}

pub(crate) fn tracks_dark_ids(kind: &str, extra: &[String]) -> bool {
    supports_dark_ids(kind) && matches!(extra, [flag] if flag == "--dark-ids")
}

fn main() -> Result<()> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}

fn block_clock(eta: &str, maximum: &str) -> Result<(f64, u8)> {
    let (eta, maximum) = (eta.parse::<f64>()?, maximum.parse::<u8>()?);
    if !(eta > 0. && eta.is_finite() && maximum <= 16) {
        return Err("gravity blocks require a finite positive ETA and MAX_BIN in 0..=16".into());
    }
    Ok((eta, maximum))
}

// One-rank MPI can still read older single-process source files. A new
// MPI source run always uses the divided schema, including with one rank.
fn divided_sources(restart: &Path, resumed: bool) -> Result<bool> {
    let Some(team) = peers::current() else {
        return Ok(false);
    };
    if team.size() > 1 {
        return Ok(true);
    }
    if resumed {
        let mut magic = [0; 8];
        File::open(restart)?.read_exact(&mut magic)?;
        return Ok(matches!(
            magic,
            Universe::DIVIDED_STELLAR_MAGIC
                | Universe::PARTICLE_BLOCK_MAGIC
                | Universe::DIVIDED_WIND_MAGIC
                | Universe::DIVIDED_MAGNETIC_MAGIC
        ));
    }
    Ok(true)
}

pub fn run(args: &[String]) -> Result<()> {
    if peers::current().is_some_and(|p| p.size() > 1) {
        let words = args.join("\0").bytes().map(f64::from).collect::<Vec<_>>();
        if !peers::alike(&words) {
            return Err("different cosmic-box arguments across ranks".into());
        }
    }
    const USAGE: &str = "expected {gas|gas-collapsing|gas-refined|gas-flow|dark} START.csv GROUP END HOURS FOLDER [--dark-blocks ETA MAX_BIN | --dark-ids], gas-magnetic START.csv GROUP END HOURS FOLDER SEED [--dark-blocks ETA MAX_BIN], gas-magnetic-mpi START.csv GROUP END HOURS FOLDER SEED, gas-magnetic-mpi-blocks START.csv GROUP END HOURS FOLDER SEED ETA MAX_BIN or {stars-zero-uv|stars-test-uv|stars-fg20|stars-fg20-dark} {START.csv GROUP|--dense SIDE|--c2-{flow,collapsing,angled} SNAPSHOT} END HOURS FOLDER H TARGET SEED [--uv-dex D] [--source-stops A1,A2,...] [--cooling-grid z4|z4-fine | --pressure-match ionized|atomic] [--magnetic-seed H_GAUSS] [--k08-bh SEED_A DARK_INDEX RADIUS_KPC_H] [--wind-fraction F --wind-loading ETA] [--dark-blocks ETA MAX_BIN | --particle-blocks ETA MAX_BIN]";
    let [kind, input, group, end, hours, folder, extra @ ..] = args else {
        return Err(USAGE.into());
    };
    let kind = match kind.as_str() {
        "gas" => "gas-angled",
        kind => kind,
    };
    let mut thermal = ThermalHistory::default();
    let mut stops = Vec::new();
    let mut k08 = None;
    let mut gravity = GravityClock::Shared;
    let mut stellar_seed = None;
    let mut seed = None;
    let mpi_blocks = kind == "gas-magnetic-mpi-blocks";
    let mpi_field = mpi_blocks || kind == "gas-magnetic-mpi";
    let stars = match (kind, extra) {
        ("gas-magnetic" | "gas-magnetic-mpi" | "gas-magnetic-mpi-blocks", [value, flags @ ..]) => {
            if mpi_blocks {
                if peers::current().is_none() {
                    return Err("gas-magnetic-mpi-blocks requires MPI".into());
                }
            } else if mpi_field && (peers::current().is_none() || !flags.is_empty()) {
                return Err("gas-magnetic-mpi requires MPI and the shared clock".into());
            }
            if !mpi_field && peers::current().is_some_and(|p| p.size() > 1) {
                return Err("gas-magnetic requires a single process".into());
            }
            let field = value.parse::<f64>()?;
            if !(FIRST.sqrt() * field * gauss()).is_finite() {
                return Err("invalid magnetic seed".into());
            }
            seed = Some(field);
            match flags {
                [eta, maximum] if mpi_blocks => {
                    gravity = Some(block_clock(eta, maximum)?).into();
                }
                [] if !mpi_blocks => {}
                [flag, eta, maximum] if !mpi_blocks && flag == "--dark-blocks" => {
                    gravity = Some(block_clock(eta, maximum)?).into();
                }
                _ => return Err(USAGE.into()),
            }
            None
        }
        ("gas-angled" | "gas-collapsing" | "gas-refined" | "gas-flow" | "dark", []) => None,
        ("gas-angled" | "gas-collapsing" | "gas-flow", [flag, eta, maximum])
            if flag == "--dark-blocks" =>
        {
            gravity = Some(block_clock(eta, maximum)?).into();
            None
        }
        (
            "stars-zero-uv" | "stars-test-uv" | "stars-fg20" | "stars-fg20-dark",
            [h, target, seed, flags @ ..],
        ) => {
            let mut flags = flags.to_vec();
            if let Some(i) = flags.iter().position(|f| f == "--magnetic-seed") {
                let value = flags.get(i + 1).ok_or(USAGE)?.parse::<f64>()?;
                flags.drain(i..i + 2);
                if peers::current().is_none()
                    || !value.is_finite()
                    || value < 0.
                    || flags.iter().any(|f| f == "--magnetic-seed")
                {
                    return Err("select one finite nonnegative stellar seed with MPI".into());
                }
                stellar_seed = Some(value);
            }
            stops = source_stops(&mut flags)?;
            let radiation = collectively(select_uv(kind, &mut flags))?;
            if !peers::alike(&radiation.identity().map(f64::from)) {
                return Err("different UV histories across ranks".into());
            }
            thermal = collectively(select_thermal(radiation, &mut flags))?;
            if !peers::alike(
                &thermal
                    .pressure_identity()
                    .unwrap_or_default()
                    .map(f64::from),
            ) {
                return Err("different pressure matches across ranks".into());
            }
            if !peers::alike(&thermal.table_identity().unwrap_or_default().map(f64::from)) {
                return Err("different cooling grids across ranks".into());
            }
            if let Some(i) = flags.iter().position(|f| f == "--k08-bh") {
                let values = flags.get(i + 1..i + 4).ok_or(USAGE)?;
                k08 = Some(K08Config {
                    seed_a: values[0].parse()?,
                    anchor: values[1].parse()?,
                    radius_kpc_h: values[2].parse()?,
                });
                flags.drain(i..i + 4);
            }
            if let Some(i) = flags
                .iter()
                .position(|f| matches!(f.as_str(), "--dark-blocks" | "--particle-blocks"))
            {
                let values = flags.get(i + 1..i + 3).ok_or(USAGE)?;
                let (eta, depth) = block_clock(&values[0], &values[1])?;
                gravity = if flags[i] == "--particle-blocks" {
                    GravityClock::Particles(eta, depth)
                } else {
                    GravityClock::Dark(eta, depth)
                };
                flags.drain(i..i + 3);
                if flags
                    .iter()
                    .any(|f| matches!(f.as_str(), "--dark-blocks" | "--particle-blocks"))
                {
                    return Err("select only one block gravity clock".into());
                }
            }
            let options = options::parse(&flags)?;
            if !options.positional.is_empty() || options.sfr {
                return Err(USAGE.into());
            }
            if options.wind.is_some()
                && gravity != GravityClock::Shared
                && peers::current().is_none()
            {
                return Err("wind subcycling requires the divided MPI driver".into());
            }
            let mut key = [0; 32];
            key[..8].copy_from_slice(&seed.parse::<u64>()?.to_le_bytes());
            Some(StarConfig {
                h: h.parse()?,
                target_mass: target.parse()?,
                seed: key,
                wind: options.wind,
            })
        }
        (mode, flags) if tracks_dark_ids(mode, flags) => None,
        _ => return Err(USAGE.into()),
    };
    let parent = if stars.is_some() {
        parent::Parent::open(input, group)?
    } else {
        None
    };
    let (end, hours): (f64, f64) = (end.parse()?, hours.parse()?);
    let group: usize = if parent.is_some() { 0 } else { group.parse()? };
    if mpi_field && (!(FIRST..=1.0).contains(&end) || !(hours.is_finite() && hours >= 0.)) {
        return Err("invalid divided magnetic time limit".into());
    }
    let tracked = tracks_dark_ids(kind, extra);
    if tracked && end > FIRST && format!("{end:.4}") == "0.0156" {
        return Err("end would overwrite the dark ID origin snapshot".into());
    }
    let dense = stars.is_some() && input == "--dense";
    let first = parent
        .as_ref()
        .map_or(if dense { DENSE_FIRST } else { FIRST }, parent::Parent::a);
    if stars.is_some() && !(end >= first && end <= 1.0) {
        return Err("source run must end between its starting epoch and a = 1".into());
    }
    if !stops.is_empty() && (stops[0] <= first || (end != first && !stops.contains(&end))) {
        return Err("source stops must follow the start and include the requested end".into());
    }
    let side = if let Some(p) = &parent {
        p.side
    } else if dense {
        if !(4..=128).contains(&group) {
            return Err("dense SIDE must be in 4..=128".into());
        }
        group
    } else {
        if group == 0 || !SIDE.is_multiple_of(group) {
            return Err("GROUP must divide 128".into());
        }
        SIDE / group
    };
    let folder = Path::new(folder);
    in_step(fs::create_dir_all(folder))?;
    let clock = Instant::now();
    let restart = folder.join("restart.bin");
    let accuracy = Accuracy {
        mesh: if dense { (2 * side).max(32) } else { 2 * side },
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
    let resumed = collectively(restart.try_exists().map_err(Into::into))?;
    if !peers::alike(&[f64::from(resumed)]) {
        return Err("inconsistent restart file visibility".into());
    }
    if seed.is_none() {
        let field = collectively(magnetic(&restart).try_exists().map_err(Into::into))?;
        if !peers::agree(!field) {
            return Err("a magnetic restart requires gas-magnetic".into());
        }
    }
    let divided = match stars {
        Some(_) => divided_sources(&restart, resumed)?,
        None => false,
    };
    let stellar_field = stellar_seed.map(|seed| StellarField {
        seed,
        clock: gravity,
    });
    if stellar_field.is_some() && (!divided || !hours.is_finite() || hours < 0.) {
        return Err("stellar fields require a divided source run and a finite time budget".into());
    }
    if parent.is_some() && !divided {
        return Err("C2 starts need a divided source checkpoint".into());
    }
    if !divided && gravity != GravityClock::Shared && stars.is_some_and(|s| s.wind.is_some()) {
        return Err("wind subcycling requires a divided source checkpoint".into());
    }
    if kind.starts_with("gas")
        || (!divided
            && stars.is_some()
            && (gravity != GravityClock::Shared || folder.join("motion.txt").exists()))
    {
        let word = match gravity {
            GravityClock::Shared => None,
            GravityClock::Dark(eta, maximum) => {
                Some(format!("{kind} dark-blocks-v1 {eta} {maximum}"))
            }
            GravityClock::Particles(eta, maximum) => {
                Some(format!("{kind} particle-blocks-v1 {eta} {maximum}"))
            }
        };
        keep_motion(folder, word.as_deref().unwrap_or(kind), resumed)?;
    }
    let mut ids = if supports_dark_ids(kind) {
        DarkIds::begin(&restart, side.pow(3), resumed, tracked)?
    } else {
        None
    };
    let mut universe = if let Some(config) = stars {
        if resumed {
            let run = if divided {
                peers::profile::phase("load checkpoint", || {
                    if let Some(model) = stellar_field {
                        Universe::from_divided_magnetic_checkpoint(
                            &restart, background, accuracy, config, k08, model, thermal,
                        )
                    } else {
                        Universe::from_divided_checkpoint_with_radiation(
                            &restart, background, accuracy, config, k08, gravity, thermal,
                        )
                    }
                })?
            } else {
                Universe::from_source_checkpoint_with_radiation(
                    &fs::read(&restart)?,
                    background,
                    accuracy,
                    config,
                    k08,
                    thermal,
                )?
            };
            if run.gas.domain != BOX
                || run.gas.motion != parent.as_ref().map_or(Motion::Flow, |p| p.motion)
                || run.gas.count() != side.pow(3)
                || run.particles() != side.pow(3)
                || run.sources().is_none_or(|s| s.start_a != first)
                || run.a > end
            {
                return Err("stellar checkpoint does not match the box or requested epoch".into());
            }
            run
        } else {
            let (gas, dark) = if let Some(p) = &parent {
                p.start()?
            } else if dense {
                if divided {
                    dense_start(side, true)?
                } else {
                    dense_box(side)?
                }
            } else {
                start(kind, Path::new(input), group, divided)?
            };
            if divided {
                let mut run =
                    Universe::divided(background, accuracy, first, gas, dark, side.pow(3))?;
                run.enable_divided_stars_with_radiation(config, thermal)?;
                if let Some(model) = k08 {
                    run.enable_divided_k08(model)?;
                }
                if let Some(model) = stellar_field {
                    run.enable_divided_stellar_field(model)?;
                }
                run
            } else {
                let mut run = Universe::new(background, accuracy, first, gas, dark)?;
                run.enable_stars_with_radiation(config, thermal)?;
                if let Some(model) = k08 {
                    run.enable_k08(model)?;
                }
                run
            }
        }
    } else {
        let (head, gas, dark) = if resumed {
            let (head, mut gas, dark) = load(&restart, motion(kind))?;
            if mpi_field && gas.part().is_none() {
                gas = gas.divide()?;
            }
            if mpi_field && (gas.count() != side.pow(3) || head[5] != side.pow(3) as f64) {
                return Err("different magnetic catalogue size".into());
            }
            (head, gas, dark)
        } else if mpi_field {
            let (mut gas, dark) = start(kind, Path::new(input), group, true)?;
            gas.motion = motion(kind);
            let count = gas.count() as f64;
            ([FIRST, 0., 0., 0., count, count], gas, dark)
        } else {
            let (gas, dark) = start(kind, Path::new(input), group, false)?;
            let head = [FIRST, 0.0, 0.0, 0.0, gas.len() as f64, dark.len() as f64];
            let (gas, dark) = divide(gas, dark)?;
            (head, gas, dark)
        };
        let mut run = if gas.part().is_some() {
            Universe::divided(background, accuracy, head[0], gas, dark, head[5] as usize)?
        } else {
            Universe::new(background, accuracy, head[0], gas, dark)?
        };
        run.steps = head[1] as u64;
        run.repeated = head[2] as u64;
        run.released = head[3];
        if kind == "gas-refined" {
            if run.gas.part().is_some() {
                return Err("gas-refined requires a single process".into());
            }
            let mean = run.gas.total().mass / side.pow(3) as f64;
            (run.lightest, run.heaviest) = (0.5 * mean, 2.0 * mean);
        }
        if let Some(seed) = seed {
            if mpi_field && resumed {
                run.read_divided_field_with_clock(&restart, seed, gravity)?;
            } else {
                let field = if resumed {
                    Carried::from_bytes(&fs::read(magnetic(&restart))?, &fs::read(&restart)?)?
                } else {
                    let mean = [0.0, 0.0, FIRST.sqrt() * seed * gauss()];
                    Carried::uniform(&run.gas, mean)?.damped(&run.gas)?
                };
                if mpi_field {
                    run.carry_divided_with_clock(field, gravity)?;
                } else {
                    run.carry(field)?;
                }
            }
        }
        run
    };
    if divided {
        resume::check(folder, &universe, resumed)?;
        parent::bind(folder, parent.as_ref(), resumed)?;
    }
    if let Some(s) = universe.sources() {
        let receipt = s.thermal_history().radiation_receipt();
        collectively(bind_receipt(
            folder,
            "radiation.txt",
            receipt.as_deref(),
            resumed,
        ))?;
        let cooling = s.thermal_history().table_receipt();
        collectively(bind_receipt(
            folder,
            "cooling.txt",
            cooling.as_deref(),
            resumed,
        ))?;
        let schedule = (!stops.is_empty()).then(|| {
            let values = stops.iter().map(f64::to_string).collect::<Vec<_>>();
            format!("C3STOPS1 {}", values.join(" "))
        });
        collectively(bind_receipt(
            folder,
            "source-stops.txt",
            schedule.as_deref(),
            resumed,
        ))?;
    }
    let mut sources = collectively(
        stars
            .map(|s| SourceHistory::open(folder, s.wind.is_some(), k08.is_some(), divided))
            .transpose(),
    )?;
    let history = folder.join("history.tsv");
    let mut history = collectively(if writes() {
        OpenOptions::new()
            .create(true)
            .append(true)
            .open(history)
            .map(|file| Box::new(file) as Box<dyn Write>)
            .map_err(Into::into)
    } else {
        Ok(Box::new(std::io::sink()) as Box<dyn Write>)
    })?;
    let mut write = |u: &mut Universe| -> Result<()> {
        u.weigh()?;
        let (e, (sum, size)) = (u.energy(), u.momentum());
        let [least, most, mass] = u.cell_masses();
        let drift = momentum_drift(sum, size)?;
        // Finish the field reductions before a rank-local write can fail.
        // All ranks must reach the same error vote in collectively().
        let field = Seen::row(u)?.unwrap_or_default();
        write!(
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
            mass,
            clock.elapsed().as_secs_f64()
        )?;
        if u.lightest > 0.0 {
            write!(history, "\t{}", u.gas.len())?;
        }
        for value in field {
            write!(history, "\t{value:.8e}")?;
        }
        writeln!(history)?;
        history.flush()?;
        Ok(())
    };
    let snapshot = |a: f64| {
        if stars.is_some() {
            folder.join(format!("a-{a}.bin"))
        } else {
            folder.join(format!("a-{a:.4}.bin"))
        }
    };
    let checkpoint = |run: &Universe, path: &Path, labels: &mut Option<DarkIds>| -> Result<()> {
        save(run, path, gravity, labels)?;
        if mpi_field {
            run.write_divided_field(path, seed.expect("magnetic seed"))?;
        }
        Ok(())
    };
    if !resumed {
        collectively(write(&mut universe))?;
        checkpoint(&universe, &snapshot(first), &mut ids)?;
        Seen::cells(&universe, folder)?;
    }
    let mut row = universe.a * WEIGHED;
    let mut saved = Instant::now();
    let (mut spent, before) = (0.0, universe.steps);
    for epoch in EPOCHS.map(|z| 1.0 / (1.0 + z)) {
        let epoch = epoch.min(end);
        while universe.a < epoch {
            let begun = Instant::now();
            let next = stops.partition_point(|&a| a <= universe.a);
            let boundary = stops.get(next).copied().unwrap_or(epoch).min(epoch);
            match gravity {
                GravityClock::Shared if mpi_field => {
                    peers::profile::phase("magnetic step", || universe.step(boundary))?
                }
                GravityClock::Shared => universe.step(boundary)?,
                GravityClock::Particles(eta, maximum) => {
                    let p = universe.step_particle_blocks(boundary, eta, maximum)?;
                    if writes() {
                        println!(
                            "particle-blocks step={} a={} dark={:?} stars={:?} hole={:?} kicks={:?} drifts={}",
                            universe.steps,
                            universe.a,
                            p.dark_per_bin,
                            p.stars_per_bin,
                            p.hole_bin,
                            p.gravity.pair_kicks_per_bin,
                            p.gravity.finest_intervals
                        );
                    }
                }
                GravityClock::Dark(eta, maximum) => {
                    let report = if mpi_field {
                        peers::profile::phase("magnetic step", || {
                            universe.step_dark_blocks(boundary, eta, maximum)
                        })?
                    } else {
                        universe.step_dark_blocks(boundary, eta, maximum)?
                    };
                    if writes() {
                        println!(
                            "dark-blocks step={} a={} bins={:?} kicks={:?} drifts={}",
                            universe.steps,
                            universe.a,
                            report.particles_per_bin,
                            report.pair_kicks_per_bin,
                            report.finest_intervals
                        );
                    }
                }
            }
            // Matter moves away from its neighbours in memory. The rule depends on the
            // state alone, so that restarts and the number of processes do not matter.
            if let Some(history) = &mut sources {
                collectively(history.record(&universe))?;
            } else if universe.steps % SORTED == 0 {
                if let Some(labels) = &mut ids {
                    labels.sort(&mut universe)?;
                } else {
                    universe.sort()?;
                }
            }
            spent += begun.elapsed().as_secs_f64();
            if universe.a >= row || universe.a >= boundary {
                collectively(write(&mut universe))?;
                row = universe.a * WEIGHED;
            }
            // The clocks of the processes differ.
            let stop = !peers::agree(clock.elapsed().as_secs_f64() <= 3600.0 * hours);
            // A restart at this epoch skips the step loop. Publish both
            // samples now even when this step used up the time budget.
            if universe.a == epoch {
                checkpoint(&universe, &snapshot(epoch), &mut ids)?;
                Seen::cells(&universe, folder)?;
            }
            if universe.a == epoch || stop || !peers::agree(saved.elapsed().as_secs() <= 900) {
                checkpoint(&universe, &restart, &mut ids)?;
                saved = Instant::now();
                if stop && universe.a < end {
                    println!(
                        "STOPPED at a = {:.4} after {} steps",
                        universe.a, universe.steps
                    );
                    return Ok(());
                }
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
