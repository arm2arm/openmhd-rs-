//! A piece of a gas disc that cools and stirs itself with its own gravity.
//!
//! `disc CELLS WIDTH BETA END HOURS FOLDER [STOKES RATIO [--dust-flux]]`
//!
//! Units: the surface density, the first speed of sound and the angular velocity Ω are
//! 1, and Q = 1 at the start. The box is `WIDTH` wide in x and y and 6 high, with closed
//! walls. There are `CELLS` cells per unit length in the middle plane. The gas loses its
//! heat in the time `BETA` / Ω, until the time `END`.
//!
//! With `STOKES`, dust of `RATIO` times the mass of the gas is mixed in. Its stopping
//! time is `STOKES` / Ω in the middle plane at the start (Epstein drag).
//! Append `--dust-flux` to record the vertical moments of the grains in
//! `dust-NNNNNNNN.tsv` at each new history row. The volume-weighted
//! velocity requires positive dust mass in every cell.
//!
//! The run goes on from `FOLDER/restart.bin` if that exists, and stops after `HOURS`.
//! `FOLDER/history.tsv` gets a row every 0.1 / Ω, and `FOLDER/snap-NNNN.bin` holds the
//! cells every 2 / Ω as 4-byte numbers.

#[path = "disc/dust_flux.rs"]
mod dust_flux;

use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics, Profile, random},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, OWED, Primitive, TRACERS},
    layer::Layer,
    vector::{Vec3, sub},
};
use mhd_parallel::peers;
use std::{
    error::Error,
    f64::consts::{PI, TAU},
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::Path,
    time::Instant,
};

const GAMMA: f64 = 5.0 / 3.0;
const HEIGHT: f64 = 6.0;
/// Largest size of a cell over that in the middle plane. With 3, the cells above the
/// disc are longer than the gas there is deep, and it falls although it should float.
const LONGEST: f64 = 1.5;
const GRAVITY: f64 = 1.0 / PI;
const ROW: f64 = 0.1;
const ROWS_PER_PICTURE: u64 = 20;
/// Largest wave number of the first motions, in waves per box.
const WAVES: usize = 6;
const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};

fn start(
    cells: f64,
    wide: f64,
    beta: f64,
    dust: Option<(f64, f64)>,
) -> Result<DiscBox, Box<dyn Error>> {
    let width = [wide, wide, HEIGHT];
    let domain = ORBIT.domain(width, true);
    let profile = Profile::new(1.0, HEIGHT);
    // Smooth motions of about a third of the speed of sound.
    let mut next = random(9);
    let mut waves = Vec::new();
    for kx in 0..=WAVES {
        for ky in 0..=WAVES {
            if kx + ky > 0 {
                let size = 0.3 / WAVES as f64;
                let k = [kx, ky].map(|k| TAU * k as f64 / wide);
                let part: [f64; 6] = std::array::from_fn(|i| {
                    if i < 3 {
                        size * (2.0 * next() - 1.0)
                    } else {
                        TAU * next()
                    }
                });
                waves.push((k, part));
            }
        }
    }
    let stir = |x: Vec3| -> Vec3 {
        let mut sum = [0.0; 3];
        for (k, part) in &waves {
            for axis in 0..3 {
                sum[axis] += part[axis] * (k[0] * x[0] + k[1] * x[1] + part[3 + axis]).cos();
            }
        }
        sum
    };
    let state = |x: Vec3| {
        let mut velocity = stir(x);
        velocity[1] += ORBIT.flow(&domain, x[0]);
        (profile.at(x[2] - 0.5 * HEIGHT), velocity)
    };
    let sites = profile.sites(&domain, cells, LONGEST, 5);
    let mut gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |x| {
        let (density, velocity) = state(x);
        Primitive {
            density,
            velocity,
            pressure: density,
            tracers: [0.0; TRACERS],
        }
    })?;
    // Heat of a gas with a tenth of the first speed of sound.
    gas.floor = [0.01 / (GAMMA - 1.0); 2];
    let physics = Physics {
        vertical: true,
        gravity: Some((
            Layer {
                grid: width.map(|w| (w * cells).round() as usize),
                softening: 0.4 / cells,
                split: 1.2,
                cutoff: 5.0,
            },
            GRAVITY,
        )),
        cooling: Cooling::Beta(beta),
    };
    let limits = Limits {
        courant: 0.3,
        longest: 0.05,
        fall: 0.05,
    };
    let grains = dust.map(|(stokes, ratio)| {
        let stopping = Stopping::Epstein(stokes * profile.at(0.0));
        Dust::new(&gas, stopping, |x| {
            let (density, velocity) = state(x);
            (ratio * density, velocity)
        })
    });
    Ok(DiscBox::from_fluids(ORBIT, limits, physics, gas, grains)?)
}

/// Means over the box.
struct Means {
    mass: f64,
    /// Mass-weighted mean of the isothermal speed of sound.
    sound: f64,
    /// Volume integrals per area. The stresses include the dust.
    pressure: f64,
    stirred: f64,
    pulled: f64,
    /// Kinetic energy relative to the orbit.
    moving: f64,
    /// Heat, motion relative to the orbit and gravity, with the dust. It changes by
    /// the cooling and by the work 3/2 Ω (`stirred` + `pulled`) of the sides.
    energy: f64,
    /// Work of gravity that the gas has not received yet.
    owed: f64,
    height: f64,
    densest: f64,
    lightest: f64,
    heaviest: f64,
    dust: f64,
    dust_height: f64,
    /// Largest ratio of dust to gas, and largest density of the dust.
    dustiest: f64,
    dust_densest: f64,
}

fn means(disc: &DiscBox) -> Means {
    let (gas, width) = (&disc.gas, disc.gas.domain.width);
    let mut m = Means {
        mass: 0.0,
        sound: 0.0,
        pressure: 0.0,
        stirred: 0.0,
        pulled: 0.0,
        moving: 0.0,
        energy: 0.0,
        owed: 0.0,
        height: 0.0,
        densest: 0.0,
        lightest: f64::INFINITY,
        heaviest: 0.0,
        dust: 0.0,
        dust_height: 0.0,
        dustiest: 0.0,
        dust_densest: 0.0,
    };
    let area = width[0] * width[1];
    for cell in 0..gas.len() {
        let (q, volume) = (gas.primitive(cell), gas.mesh.shapes[cell].volume);
        let (mass, [u, v, w]) = (gas.cells[cell].mass, disc.wind(cell));
        let square = (gas.center(cell)[2] - 0.5 * width[2]).powi(2);
        m.mass += mass;
        m.sound += mass * (q.pressure / q.density).sqrt();
        m.pressure += volume * q.pressure;
        m.stirred += mass * u * v;
        m.pulled += volume * disc.pull[cell][0] * disc.pull[cell][1] / (4.0 * PI * GRAVITY);
        m.moving += 0.5 * mass * (u * u + v * v + w * w);
        m.owed += gas.cells[cell].tracers[OWED];
        let mut all = mass;
        m.height += mass * square;
        m.densest = m.densest.max(q.density);
        m.lightest = m.lightest.min(mass);
        m.heaviest = m.heaviest.max(mass);
        if let Some(dust) = &disc.dust {
            let grains = dust.cells[cell].mass;
            m.dust += grains;
            all += grains;
            let [x, y, z] = sub(dust.cells[cell].velocity(), gas.cells[cell].velocity());
            let (u, v, w) = (u + x, v + y, w + z);
            m.energy += 0.5 * grains * (u * u + v * v + w * w);
            m.stirred += grains * u * v;
            m.dust_height += grains * square;
            m.dustiest = m.dustiest.max(grains / mass);
            m.dust_densest = m.dust_densest.max(grains / volume);
        }
        m.energy += gas.cells[cell].thermal() + 0.5 * all * (square + disc.potential[cell]);
    }
    m.energy += m.moving;
    m.sound /= m.mass;
    m.height = (m.height / m.mass).sqrt();
    if m.dust > 0.0 {
        m.dust_height = (m.dust_height / m.dust).sqrt();
    }
    for value in [
        &mut m.mass,
        &mut m.pressure,
        &mut m.stirred,
        &mut m.pulled,
        &mut m.moving,
        &mut m.energy,
        &mut m.owed,
        &mut m.dust,
    ] {
        *value /= area;
    }
    m
}

/// Number of cells and time. Then for each cell its place, mass, density, pressure,
/// velocity relative to the orbit and dust density.
fn picture(disc: &DiscBox, path: &Path) -> std::io::Result<()> {
    let mut out = BufWriter::new(File::create(path)?);
    out.write_all(&(disc.gas.len() as u64).to_le_bytes())?;
    out.write_all(&disc.time.to_le_bytes())?;
    for cell in 0..disc.gas.len() {
        let (q, [x, y, z]) = (disc.gas.primitive(cell), disc.gas.center(cell));
        let volume = disc.gas.mesh.shapes[cell].volume;
        let dust = disc.dust.as_ref().map_or(0.0, |dust| dust.cells[cell].mass);
        let (mass, [u, v, w]) = (disc.gas.cells[cell].mass, disc.wind(cell));
        let row = [x, y, z, mass, q.density, q.pressure, u, v, w, dust / volume];
        for value in row {
            out.write_all(&(value as f32).to_le_bytes())?;
        }
    }
    out.flush()
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    run(&args)
}

/// All processes that share the run hold the same state. The first one writes.
pub fn run(args: &[String]) -> Result<(), Box<dyn Error>> {
    let writes = peers::current().is_none_or(|peers| peers.rank() == 0);
    let ([cells, wide, beta, end, hours, folder], rest) = args
        .split_first_chunk()
        .ok_or("usage: disc CELLS WIDTH BETA END HOURS FOLDER [STOKES RATIO [--dust-flux]]")?;
    let dust_flux::Options { dust, flux } = dust_flux::options(rest)?;
    let (end, hours): (f64, f64) = (end.parse()?, hours.parse()?);
    let clock = Instant::now();
    let folder = Path::new(folder);
    if writes {
        std::fs::create_dir_all(folder)?;
    }
    let (saved, history) = (folder.join("restart.bin"), folder.join("history.tsv"));
    let mut disc = start(cells.parse()?, wide.parse()?, beta.parse()?, dust)?;
    let resumed = saved.exists();
    if resumed {
        disc.load(&std::fs::read(&saved)?)?;
    }
    let mut rows: Box<dyn Write> = if writes {
        Box::new(OpenOptions::new().create(true).append(true).open(history)?)
    } else {
        Box::new(std::io::sink())
    };
    if !resumed {
        writeln!(
            rows,
            "time\tsteps\tcells\tmass\tsound\tpressure\treynolds\tgravity\tmoving\tenergy\towed\theight\tdensest\t\
             lightest\theaviest\tcooled\tadded\trepeated\tdust\tdust_height\tdustiest\tdust_densest\tseconds"
        )?;
    }
    let mut row = (disc.time / ROW).round() as u64;
    let first = row;
    let last = (end / ROW).round() as u64;
    let area = disc.gas.domain.width[0] * disc.gas.domain.width[1];
    while row <= last {
        let goal = row as f64 * ROW;
        while disc.time < goal {
            disc.step(goal)?;
        }
        disc.unite()?;
        if row > first || !resumed {
            if flux {
                dust_flux::record(&disc, folder, row)?;
            }
            let m = means(&disc);
            writeln!(
                rows,
                "{:.2}\t{}\t{}\t{:.10}\t{:.6}\t{:.6e}\t{:.6e}\t{:.6e}\t{:.6e}\t{:.8e}\t{:.6e}\t{:.5}\t{:.4e}\t{:.3e}\t{:.3e}\t\
                 {:.6e}\t{:.6e}\t{}\t{:.10e}\t{:.5}\t{:.4e}\t{:.4e}\t{:.1}",
                disc.time,
                disc.steps,
                disc.gas.len(),
                m.mass,
                m.sound,
                m.pressure,
                m.stirred,
                m.pulled,
                m.moving,
                m.energy,
                m.owed,
                m.height,
                m.densest,
                m.lightest,
                m.heaviest,
                disc.cooled / area,
                disc.gas.added / area,
                disc.repeated,
                m.dust,
                m.dust_height,
                m.dustiest,
                m.dust_densest,
                clock.elapsed().as_secs_f64(),
            )?;
            if row.is_multiple_of(ROWS_PER_PICTURE) && writes {
                let number = row / ROWS_PER_PICTURE;
                picture(&disc, &folder.join(format!("snap-{number:04}.bin")))?;
            }
        }
        // The clocks of the processes differ.
        let stop = !peers::agree(clock.elapsed().as_secs_f64() <= 3600.0 * hours);
        if (row.is_multiple_of(10) || stop || row == last) && writes {
            disc.save(&saved)?;
        }
        if stop {
            println!("STOPPED {:.2}", disc.time);
            return Ok(());
        }
        row += 1;
    }
    println!("COMPLETE {:.2} in {} steps", disc.time, disc.steps);
    Ok(())
}
