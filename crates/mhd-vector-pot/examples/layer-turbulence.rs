//! Turbulence of a gas disc with layers under its own gravity, as in Riols, Latter &
//! Paardekooper (2017).
//!
//! `layer-turbulence BETA NX NZ SEED END HOURS THREADS FOLDER [dust AT MIDDLE STOKES...]`
//!
//! Units: Omega = 1, and at the start the surface density and the speed of sound in the
//! midplane are 1. The box is 20 wide and reaches 3 up and down, with walls that reflect.
//! The gas starts in the balance of a polytrope with random motions and cools in the time
//! `BETA` from t = `HEATED` on. `FOLDER/history.tsv` gets a row at every `ROW`, and
//! `FOLDER/map-TTTT.bin` at every `MAP` the column density and the density in the midplane
//! as 4-byte numbers. The run goes on from `FOLDER/restart.bin` if that exists, and stops
//! after `HOURS`.
//!
//! With `dust`, grains join the turbulent gas at the time `AT`, as in Riols et al. (2020).
//! They are too light to move the gas. `STOKES` is the stopping time of each kind where the
//! density times the speed of sound is `MIDDLE`, its mean in the midplane. A run up to `AT`
//! without these words can be continued with them. `FOLDER/dust.bin` gets a record at every
//! `ROW`: as an 8-byte number the time, and then as 4-byte numbers for each plane the means
//! of the gas in `GAS` and for each kind of grains those in `GRAINS`.

#[path = "turbulence/evolve.rs"]
mod evolve;

use evolve::{Case, Counts, Guest, Result, evolve, motions};
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Air, Config, Disc, Floor, Grains, Gravity, Initial, ShearingBox, stress::Sample},
};
use moving_mesh::parallel;
use std::{
    f64::consts::{PI, TAU},
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    path::{Path, PathBuf},
    time::Instant,
};

const USAGE: &str = "expected BETA NX NZ SEED END HOURS THREADS FOLDER [dust AT MIDDLE STOKES...]";
const GAMMA: f64 = 5.0 / 3.0;
const L: f64 = 20.0;
/// Distance of the walls from the midplane.
const TOP: f64 = 3.0;
/// The Toomre number of the start is 1 with the speed of sound in the midplane.
const G: f64 = 1.0 / PI;
/// Before the cooling starts the decay time is this long.
const SLOW: f64 = 1e9;
/// Pressure over density of the thin gas above the polytrope.
const HALO: f64 = 0.1;
/// The least density is that of the paper. The least temperature is 1/60 of that in the
/// midplane at the start.
const FLOOR: Floor = Floor {
    density: 1e-4,
    temperature: 0.01,
};
/// Heights of the first balance are this far apart.
const FINE: f64 = 1.0 / 4096.0;

/// Density and pressure of the first balance by height, for half the surface density 1/2.
struct Column(Vec<[f64; 2]>);

impl Column {
    /// The gas up to `TOP` for a density in the midplane, and its mass.
    fn above(middle: f64) -> (Self, f64) {
        // P = K rho^gamma, with the speed of sound 1 in the midplane.
        let k = middle.powf(1.0 - GAMMA) / GAMMA;
        // Pressure over density in the polytrope, and the density of either gas.
        let mut rows = Vec::new();
        let (mut heat, mut mass, mut edge) = (1.0 / GAMMA, 0.0, None::<f64>);
        let mut density = middle;
        for j in 0..=(TOP / FINE) as usize {
            rows.push([density, density * edge.unwrap_or(heat)]);
            let pull = |z: f64, mass: f64| z + 4.0 * PI * G * mass;
            let z = j as f64 * FINE;
            // Midpoint steps of dP/dz = -rho pull and dm/dz = rho.
            let next = |density: f64, heat: f64, pull: f64, step: f64| match edge {
                None => {
                    let heat = heat - (GAMMA - 1.0) / GAMMA * pull * step;
                    ((heat.max(0.0) / k).powf(1.0 / (GAMMA - 1.0)), heat)
                }
                Some(t) => (density * (-pull * step / t).exp(), heat),
            };
            let half = next(density, heat, pull(z, mass), 0.5 * FINE);
            let middle = pull(z + 0.5 * FINE, mass + 0.5 * FINE * density);
            (density, heat) = next(density, heat, middle, FINE);
            mass += FINE * half.0;
            if edge.is_none() && heat < HALO {
                edge = Some(heat);
            }
        }
        (Self(rows), mass)
    }

    fn new() -> Self {
        let (mut low, mut high) = (0.1, 10.0);
        for _ in 0..60 {
            let middle = 0.5 * (low + high);
            if Self::above(middle).1 < 0.5 {
                low = middle;
            } else {
                high = middle;
            }
        }
        Self::above(low).0
    }

    /// Mean density and pressure between two heights.
    fn mean(&self, low: f64, high: f64) -> [f64; 2] {
        let at = |z: f64| ((z.abs() / FINE).round() as usize).min(self.0.len() - 1);
        let count = ((high - low) / FINE).round() as usize;
        let mut sum = [0.0; 2];
        for j in 0..count {
            let row = self.0[at(low + (j as f64 + 0.5) * FINE)];
            sum = [sum[0] + row[0], sum[1] + row[1]];
        }
        sum.map(|x| x / count as f64)
    }
}

fn start([nx, nz]: [usize; 2], seed: u64) -> Result<ShearingBox> {
    let config = Config {
        cells: [nx, nx, nz],
        lengths: [L, L, 2.0 * TOP],
        orbit: OrbitalShear3 {
            rate: 1.0,
            shear: 1.5,
        },
        gamma: GAMMA,
        mean: [0.0; 3],
        vertical_speed: 0.0,
    };
    let disc = Disc {
        gravity: Gravity::Stratified { g: G, nu: 1.0 },
        beta: Some(SLOW),
        regularize: true,
    };
    let (column, waves) = (Column::new(), motions(seed));
    let dz = 2.0 * TOP / nz as f64;
    // One layer after the other has the same waves.
    let plane: Vec<_> = (0..nx * nx)
        .map(|i| {
            let [x, y] = [i % nx, i / nx].map(|k| (k as f64 + 0.5) / nx as f64);
            let mut sum = [0.0; 2];
            for ([kx, ky], part) in &waves {
                let (sin, cos) = (TAU * (f64::from(*kx) * x + f64::from(*ky) * y)).sin_cos();
                for k in 0..2 {
                    sum[k] += part[k][0] * cos + part[k][1] * sin;
                }
            }
            sum
        })
        .collect();
    let mut cell = 0;
    let mut sim = ShearingBox::new_disc(config, disc, |[_, _, z]| {
        let z = z - TOP;
        let [density, pressure] = column.mean(z - 0.5 * dz, z + 0.5 * dz);
        let [u, v] = plane[cell % (nx * nx)].map(|w| w * (-z.abs()).exp());
        cell += 1;
        Initial {
            density,
            pressure,
            peculiar: [u, v, 0.0],
            potential: [0.0; 3],
            phi: 0.0,
        }
    })?;
    sim.set_floor(FLOOR)?;
    Ok(sim)
}

const COLUMNS: &str = "t steps halved repaired density pressure q reynolds gravity kinetic potential cooled rho_min rho_max p_min hottest top moved lifted uplift open seconds";

fn row(sim: &ShearingBox, counts: Counts, clock: &Instant) -> Result<String> {
    let a = Sample::measure(sim)?;
    let b = sim.diagnostics()?;
    let gas = sim.primitives()?;
    let densest = gas.iter().map(|q| q.density).fold(0.0, f64::max);
    let hottest = gas.iter().map(|q| q.pressure / q.density);
    let (c, ex) = (sim.snapshot().config, sim.snapshot().exchange);
    // Mean density next to the two walls
    let plane = c.cells[0] * c.cells[1];
    let ends = gas[..plane].iter().chain(&gas[gas.len() - plane..]);
    let top = ends.map(|q| q.density).sum::<f64>() / (2 * plane) as f64;
    let open = b.budget.map(|x| x.abs() / (L * L));
    let values = [
        a.density,
        a.pressure,
        a.toomre,
        a.stress.reynolds,
        a.stress.gravity,
        a.kinetic,
        a.potential,
        a.cooled,
        b.minimum_density,
        densest,
        b.minimum_pressure,
        hottest.fold(0.0, f64::max),
        top,
        ex.moved / (L * L),
        ex.lift_energy / (L * L),
        b.gravity_balance / (L * L),
        open.into_iter().fold(0.0, f64::max),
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
    let c = sim.snapshot().config;
    let plane = c.cells[0] * c.cells[1];
    let dz = c.lengths[2] / c.cells[2] as f64;
    let middle = gas.len() / plane / 2;
    let columns = (0..plane).map(|i| {
        let layers = gas[i..].iter().step_by(plane);
        dz * layers.map(|q| q.density).sum::<f64>()
    });
    let midplane = (0..plane)
        .map(|i| 0.5 * (gas[i + (middle - 1) * plane].density + gas[i + middle * plane].density));
    for x in columns.chain(midplane) {
        out.write_all(&(x as f32).to_le_bytes())?;
    }
    Ok(out.flush()?)
}

/// The first height of the grains, as a Gaussian.
const LAID: f64 = 0.5;
/// Density, density times speed of sound, the squares of the radial and the vertical
/// velocity, and the vertical flow of mass.
const GAS: usize = 5;
/// Density, vertical velocity, vertical flow of mass and the largest density over that of
/// the gas.
const GRAINS: usize = 4;

/// Grains of some sizes.
struct Dust {
    at: f64,
    middle: f64,
    stokes: Vec<f64>,
    grains: Vec<Grains>,
    /// The gas after the last step
    air: Option<Air>,
    out: PathBuf,
}

impl Dust {
    fn read(words: &[String], folder: &Path) -> Result<Option<Self>> {
        let [name, at, middle, stokes @ ..] = words else {
            return if words.is_empty() {
                Ok(None)
            } else {
                Err(USAGE.into())
            };
        };
        if name != "dust" || stokes.is_empty() {
            return Err(USAGE.into());
        }
        let stokes: std::result::Result<_, _> = stokes.iter().map(|x| x.parse()).collect();
        Ok(Some(Self {
            at: at.parse()?,
            middle: middle.parse()?,
            stokes: stokes?,
            grains: Vec::new(),
            air: None,
            out: folder.join("dust.bin"),
        }))
    }

    fn lay(&mut self, sim: &ShearingBox) -> Result<()> {
        let layer = |z: f64| (-0.5 * ((z - TOP) / LAID).powi(2)).exp() / (LAID * TAU.sqrt());
        for stokes in &self.stokes {
            let load = stokes * self.middle;
            let grains = Grains::new(sim.mesh(), load, |[_, _, z]| layer(z))?;
            self.grains.push(grains);
        }
        self.air = Some(sim.air()?);
        self.row(sim)
    }
}

impl Guest for Dust {
    fn enter(&mut self, sim: &ShearingBox, saved: &[u8]) -> Result<()> {
        let time = sim.snapshot().time;
        if time == self.at {
            return self.lay(sim);
        }
        if time < self.at {
            return Ok(());
        }
        let words = saved.as_chunks().0.iter();
        let values: Vec<_> = words.map(|word| f64::from_le_bytes(*word)).collect();
        let count = sim.snapshot().state.len();
        if values.len() != self.stokes.len() * (1 + 4 * count) {
            return Err("the dust has to join this run when it is due".into());
        }
        for (part, stokes) in values.chunks_exact(1 + 4 * count).zip(&self.stokes) {
            if part[0] != stokes * self.middle {
                return Err("this run started with other grains".into());
            }
            let cells = part[1..].as_chunks().0.to_vec();
            self.grains.push(Grains::from_cells(part[0], cells)?);
        }
        self.air = Some(sim.air()?);
        Ok(())
    }

    fn follow(&mut self, sim: &ShearingBox) -> Result<()> {
        if sim.snapshot().time == self.at {
            return self.lay(sim);
        }
        if let Some(before) = self.air.take() {
            let after = sim.air()?;
            for grains in &mut self.grains {
                grains.advance(&before, &after)?;
            }
            self.air = Some(after);
        }
        Ok(())
    }

    fn row(&mut self, sim: &ShearingBox) -> Result<()> {
        if self.air.is_none() || (sim.snapshot().time == self.at && self.out.exists()) {
            return Ok(());
        }
        let gas = sim.primitives()?;
        let cells = sim.snapshot().config.cells;
        let plane = cells[0] * cells[1];
        let mut out = sim.snapshot().time.to_le_bytes().to_vec();
        for k in 0..cells[2] {
            let cells = k * plane..(k + 1) * plane;
            let mut sums = vec![0.0; GAS + GRAINS * self.grains.len()];
            for i in cells {
                let q = &gas[i];
                let [vx, _, vz] = q.velocity;
                let sound = (GAMMA * q.pressure / q.density).sqrt();
                let of_gas = [
                    q.density,
                    q.density * sound,
                    vx * vx,
                    vz * vz,
                    q.density * vz,
                ];
                for (sum, x) in sums.iter_mut().zip(of_gas) {
                    *sum += x / plane as f64;
                }
                for (grains, sums) in self
                    .grains
                    .iter()
                    .zip(sums[GAS..].as_chunks_mut::<GRAINS>().0)
                {
                    let [mass, _, _, up] = grains.cells()[i];
                    let density = mass / sim.mesh().volume();
                    let speed = if mass > 0.0 { up / mass } else { 0.0 };
                    for (sum, x) in sums.iter_mut().zip([density, speed, density * speed]) {
                        *sum += x / plane as f64;
                    }
                    sums[3] = sums[3].max(density / q.density);
                }
            }
            out.extend(sums.iter().flat_map(|&x| (x as f32).to_le_bytes()));
        }
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.out)?;
        Ok(file.write_all(&out)?)
    }

    fn save(&self) -> Vec<u8> {
        let mut out = Vec::new();
        for grains in &self.grains {
            out.extend(grains.load().to_le_bytes());
            let cells = grains.cells().iter().flatten();
            out.extend(cells.flat_map(|x| x.to_le_bytes()));
        }
        out
    }
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let Some((words, dust)) = args.split_at_checked(8) else {
        return Err(USAGE.into());
    };
    let [beta, nx, nz, seed, end, hours, threads, folder] = words else {
        unreachable!()
    };
    let (cells, seed) = ([nx.parse()?, nz.parse()?], seed.parse()?);
    let case = Case {
        beta: beta.parse()?,
        end: end.parse()?,
        hours: hours.parse()?,
        split: false,
        folder: Path::new(folder),
        columns: COLUMNS,
    };
    let work = || {
        let start = || start(cells, seed);
        let still = |_: &mut ShearingBox| Ok(());
        let dust = Dust::read(dust, case.folder).map_err(|e| e.to_string())?;
        match dust {
            Some(mut dust) => evolve(&case, &mut dust, start, still, row, map),
            None => evolve(&case, &mut (), start, still, row, map),
        }
        .map_err(|e| e.to_string())
    };
    Ok(parallel::with_threads(threads.parse()?, work)??)
}
