//! Periodic ideal-gas self-gravity controls for issue #15.
//!
//! Fixed-mesh cases accept `--frames new-file.csv` to save each cell at the
//! initial time and after each complete step. In simulation units, g-prefixed
//! coordinates locate generators and the other coordinates locate centroids.
//! The magnetic pair also accepts `--surface new-file.txt` for the conservative
//! subvolume checks in benchmarks/gravity/blob-surface/PROTOCOL.md.
//! The rotating magnetic cases `spin-{plus,minus}-{gravity,control}` require
//! that sidecar. Only the initial gas velocity and its kinetic energy change.
//! `--spin-grid NAME N STEPS --surface FILE` varies the common gas and PM
//! resolution and global clock at the same final time of 1/8.
//! `--spin-zero NAME N 32 --surface FILE` removes the guide and its energy
//! while retaining the rotating MHD update and paired field scale.
//! `--isolated RULE SEED SPIN N --surface FILE --work FILE` couples the same
//! periodic gas to isolated gravity, with kinetic or face-integrated work.
//! `--torque SEED SPIN N STEPS --surface FILE --work FILE --momentum FILE`
//! adds per-stage momentum rates to the isolated kinetic run at 32 or 64 steps.
//! `--projected SEED SPIN N STEPS --surface FILE --work FILE` tests a single
//! work-constrained multiplier on the closing impulse in a collapsing flow.
//! `--stencil-seam SEED SPIN N` uses the isolated potential on the periodic gas stencil.
//! `--live-seam SEED SPIN` runs the 8³ opposing-impulse control for at most 32 steps.
//! `--joint-seam SEED SPIN N FRACTION` varies the opening fraction around the half reduction.
//! `--opening-reference SEED SPIN N` writes the face history and step parents.
//! `--opening-probe SEED SPIN N` compares single steps from those parents.
#[path = "gas_blob/isolated.rs"]
mod isolated;
#[path = "gas_blob/moving.rs"]
mod moving;
#[path = "gas_blob/surface.rs"]
mod surface;
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh, Vec3};
use galaxy_types::CellId;
use mhd_core::{Conservative, IdealGas, Primitive, dot};
use mhd_vector_pot::moving3::{CellState3, Model3, PeriodicMhd3, Result};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3};
use std::fs::OpenOptions;
use std::io::{BufWriter, Write};

const GUIDE: Vec3 = [0., 0., 0.125];
const SIDE: usize = 8;
const BOX_LENGTH: f64 = 1.;
const GAMMA: f64 = 5. / 3.;
const PRESSURE: f64 = 0.1;
const BACKGROUND_DENSITY: f64 = 1.;
const AMPLITUDE: f64 = 2.;
const BLOB_RADIUS: f64 = 3. / 8.;
const CORE_RADIUS: f64 = 3. / 16.;
const G: f64 = 1.;
const SCALE_FACTOR: f64 = 1.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Grid {
    side: usize,
    steps: usize,
}

const LEGACY: Grid = Grid {
    side: SIDE,
    steps: 16,
};

#[cfg(test)]
const DT: f64 = 1. / 128.;

impl Grid {
    fn dt(self) -> f64 {
        1. / (8 * self.steps) as f64
    }

    fn dx(self) -> f64 {
        BOX_LENGTH / self.side as f64
    }
}

fn print_parameters(grid: Grid) {
    println!("side {}", grid.side);
    println!("box_length {BOX_LENGTH}");
    println!("gamma {GAMMA}");
    println!("pressure {PRESSURE}");
    println!("background_density {BACKGROUND_DENSITY}");
    println!("density_amplitude {AMPLITUDE}");
    println!("blob_radius {BLOB_RADIUS}");
    println!("core_radius {CORE_RADIUS}");
    println!("gravitational_constant {G}");
    println!("scale_factor {SCALE_FACTOR}");
    println!("dt {}", grid.dt());
    println!("steps {}", grid.steps);
}

fn radial_offset(position: Vec3) -> Vec3 {
    position.map(|x| x - BOX_LENGTH / 2.)
}

fn norm(vector: Vec3) -> f64 {
    dot(vector, vector).sqrt()
}

fn gas(guide: Vec3, velocity: Vec3) -> Result<PeriodicMhd3> {
    gas_at_centroids(LEGACY, guide, |_| velocity)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Spin {
    Plus,
    Minus,
}

/// The zero-guide spin control uses the same MHD kicks as its guide partner.
/// Only the original nonrotating gas cases take the gas-only entry point.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Seed {
    Gas,
    Guide,
    ZeroMhd,
}

impl Seed {
    fn field(self) -> Vec3 {
        match self {
            Self::Guide => GUIDE,
            Self::Gas | Self::ZeroMhd => [0.; 3],
        }
    }
}

fn spinning_gas(grid: Grid, spin: Spin, seed: Seed) -> Result<PeriodicMhd3> {
    let omega = match spin {
        Spin::Plus => 0.5,
        Spin::Minus => -0.5,
    };
    gas_at_centroids(grid, seed.field(), |r| {
        let rate = omega * (1. - dot(r, r) / BLOB_RADIUS.powi(2)).max(0.).powi(2);
        [-rate * r[1], rate * r[0], 0.]
    })
}

fn gas_at_centroids(
    grid: Grid,
    guide: Vec3,
    velocity: impl Fn(Vec3) -> Vec3,
) -> Result<PeriodicMhd3> {
    let side = grid.side;
    let dx = grid.dx();
    let sites: Vec<_> = (0..side.pow(3))
        .map(|i| Generator3 {
            id: CellId::new(EntityId::new(1, i as u64)),
            position: [i % side, i / side % side, i / side.pow(2)].map(|j| dx * (j as f64 + 0.5)),
            winding: Image3::ZERO,
        })
        .collect();
    let motion = sites.iter().map(|site| (site.id, [0.; 3])).collect();
    let eos = IdealGas::new(GAMMA)?;
    PeriodicMhd3::new(
        Domain3 {
            anchor: [0.; 3],
            width: [BOX_LENGTH; 3],
            boundary: Boundary3::Periodic,
        },
        &sites,
        motion,
        Model3 {
            eos,
            mean_field: guide,
            reference_velocity: [0.; 3],
            field_scale: 1.,
        },
        |cell| {
            let displacement = radial_offset(centroid(cell));
            let quadrature_offset = dx / (2. * 3.0_f64.sqrt());
            let mut average_excess = 0.;
            for corner in 0..8 {
                let sample = std::array::from_fn(|axis| {
                    let sign = if corner & (1 << axis) == 0 { -1. } else { 1. };
                    displacement[axis] + sign * quadrature_offset
                });
                average_excess += (1. - dot(sample, sample) / BLOB_RADIUS.powi(2))
                    .max(0.)
                    .powi(3)
                    / 8.;
            }
            let gas = Primitive {
                density: BACKGROUND_DENSITY + AMPLITUDE * average_excess,
                velocity: velocity(displacement),
                pressure: PRESSURE,
                magnetic: guide,
            };
            Ok(CellState3 {
                conserved: eos.conservative(gas)?.map(|q| cell.volume * q),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )
}

fn centroid(cell: &moving_mesh::three_d::CellGeometry3) -> Vec3 {
    std::array::from_fn(|k| cell.generator.position[k] + cell.centroid_offset[k])
}

fn particles(gas: &PeriodicMhd3, uniform: bool) -> Result<Vec<ComovingParticle>> {
    Ok(gas
        .geometry()
        .cells()
        .iter()
        .zip(gas.cells())
        .map(|(cell, state)| {
            let mass = if uniform {
                BACKGROUND_DENSITY * cell.volume
            } else {
                state.conserved[0]
            };
            ComovingParticle::from_peculiar_velocity(
                ParticleId::new(cell.generator.id.entity()),
                mass,
                centroid(cell),
                [0.; 3],
                SCALE_FACTOR,
            )
        })
        .collect::<std::result::Result<Vec<_>, _>>()?)
}

fn forces(mesh: &ParticleMesh, gas: &PeriodicMhd3, uniform: bool) -> Result<Vec<Vec3>> {
    Ok(mesh.forces(&particles(gas, uniform)?, G)?)
}

fn core_average(gas: &PeriodicMhd3, vectors: impl IntoIterator<Item = Vec3>) -> (f64, f64) {
    let mut mass = 0.;
    let mut inward = 0.;
    for ((cell, state), vector) in gas.geometry().cells().iter().zip(gas.cells()).zip(vectors) {
        let offset = radial_offset(centroid(cell));
        let r = norm(offset);
        if r < CORE_RADIUS {
            let m = state.conserved[0];
            mass += m;
            inward -= m * dot(vector, offset) / r;
        }
    }
    (mass, inward / mass)
}

fn totals(cells: &[CellState3]) -> Conservative {
    cells.iter().fold([0.; 5], |sum, cell| {
        std::array::from_fn(|k| sum[k] + cell.conserved[k])
    })
}

struct Budget {
    grid: Grid,
    seed: Seed,
    mean_drift: f64,
    initial: Conservative,
    work: f64,
    mass_error: f64,
    momentum_error: f64,
    energy_error: f64,
    kick_error: f64,
    min_density: f64,
    min_pressure: f64,
}

impl Budget {
    fn new(gas: &PeriodicMhd3, seed: Seed, grid: Grid) -> Self {
        Self {
            grid,
            seed,
            mean_drift: 0.,
            initial: totals(gas.cells()),
            work: 0.,
            mass_error: 0.,
            momentum_error: 0.,
            energy_error: 0.,
            kick_error: 0.,
            min_density: f64::INFINITY,
            min_pressure: f64::INFINITY,
        }
    }

    fn observe(
        &mut self,
        cells: &[CellState3],
        field: &[Vec3],
        min_density: f64,
        min_pressure: f64,
    ) -> Result<()> {
        if !(min_density.is_finite()
            && min_density > 0.
            && min_pressure.is_finite()
            && min_pressure > 0.)
            || cells.len() != self.grid.side.pow(3)
            || field.len() != cells.len()
            || cells.iter().any(|c| {
                !c.conserved
                    .iter()
                    .chain(&c.potential)
                    .all(|x| x.is_finite())
                    || !c.phi.is_finite()
            })
            || field.iter().flatten().any(|x| !x.is_finite())
        {
            return Err("invalid gas or magnetic state".into());
        }
        let guide = self.seed.field();
        if guide == [0.; 3]
            && (cells.iter().any(|c| c.potential != [0.; 3] || c.phi != 0.)
                || field.iter().any(|b| *b != [0.; 3]))
        {
            return Err("magnetized state in a zero-field gas-blob case".into());
        }
        if self.seed != Seed::Gas {
            // Fixed equal-volume cells, including at the predictor. Both
            // partners use the original nonzero guide for normalization.
            let drift = std::array::from_fn(|k| {
                field.iter().map(|b| b[k]).sum::<f64>() / field.len() as f64 - guide[k]
            });
            self.mean_drift = self.mean_drift.max(norm(drift) / norm(GUIDE));
        }
        let q = totals(cells);
        let mass = self.initial[0];
        let sound_speed = (GAMMA * PRESSURE / BACKGROUND_DENSITY).sqrt();
        let momentum = std::array::from_fn(|k| q[k + 1] - self.initial[k + 1]);
        self.mass_error = self.mass_error.max((q[0] - mass).abs() / mass);
        self.momentum_error = self
            .momentum_error
            .max(norm(momentum) / (mass * sound_speed));
        self.energy_error = self
            .energy_error
            .max((q[4] - self.initial[4] - self.work).abs() / self.initial[4]);
        self.min_density = self.min_density.min(min_density);
        self.min_pressure = self.min_pressure.min(min_pressure);
        Ok(())
    }

    fn observe_endpoint(&mut self, gas: &PeriodicMhd3) -> Result<()> {
        let (density, pressure) = gas
            .primitives()
            .iter()
            .fold((f64::INFINITY, f64::INFINITY), |(density, pressure), q| {
                (density.min(q.density), pressure.min(q.pressure))
            });
        self.observe(gas.cells(), gas.field(), density, pressure)
    }

    fn kick(&mut self, gas: &mut PeriodicMhd3, acceleration: &[Vec3]) -> Result<()> {
        self.source(gas, acceleration, None, None)
    }

    fn source(
        &mut self,
        gas: &mut PeriodicMhd3,
        acceleration: &[Vec3],
        supplied: Option<&[f64]>,
        mut receipt: Option<&mut [f64]>,
    ) -> Result<()> {
        if receipt
            .as_ref()
            .is_some_and(|r| r.len() != gas.cells().len())
            || (self.seed == Seed::Gas && supplied.is_some())
        {
            return Err("invalid gas-blob work request".into());
        }
        let before = gas.cells().to_vec();
        let h = self.grid.dt() / 2.;
        if self.seed == Seed::Gas {
            gas.kick_fixed_unmagnetized_gas(acceleration, h)?;
        } else {
            let time = gas.time();
            let field = gas.field().to_vec();
            if let Some(work) = supplied {
                gas.kick_fixed_mhd_with_work(acceleration, h, work)?;
            } else {
                gas.kick_fixed_mhd(acceleration, h)?;
            }
            if gas.time() != time
                || gas.field() != field
                || before
                    .iter()
                    .zip(gas.cells())
                    .any(|(a, b)| a.potential != b.potential || a.phi != b.phi)
            {
                return Err("body force changed the magnetic state or clock".into());
            }
        }
        let mut l1_error = 0.;
        for (i, ((old, new), &g)) in before.iter().zip(gas.cells()).zip(acceleration).enumerate() {
            let (old, new) = (old.conserved, new.conserved);
            if old[0] != new[0] {
                return Err("gas kick changed a cell mass".into());
            }
            let mean_velocity = std::array::from_fn(|k| (old[k + 1] + new[k + 1]) / (2. * old[0]));
            let work = supplied.map_or_else(|| old[0] * h * dot(g, mean_velocity), |w| w[i]);
            if let Some(out) = receipt.as_deref_mut() {
                // Record the increment added by the kick before rounding it
                // into total energy. The kinetic budget above uses mean v.
                let twice_kinetic = |q: Conservative| {
                    let p = [q[1], q[2], q[3]];
                    dot(p, p.map(|x| x / q[0]))
                };
                out[i] = supplied
                    .map_or_else(|| 0.5 * (twice_kinetic(new) - twice_kinetic(old)), |w| w[i]);
            }
            self.work += work;
            l1_error += (new[4] - old[4] - work).abs();
        }
        self.kick_error = self.kick_error.max(l1_error / self.initial[4]);
        self.observe_endpoint(gas)
    }

    fn print(&self) {
        println!("min_density {}", self.min_density);
        println!("min_pressure {}", self.min_pressure);
        println!("relative_mass_error {}", self.mass_error);
        println!("relative_momentum_error {}", self.momentum_error);
        println!("relative_energy_work_error {}", self.energy_error);
        println!("relative_kick_work_error {}", self.kick_error);
        println!("energy_work {}", self.work);
    }
}

fn magnetic_endpoint(gas: &PeriodicMhd3, budget: &Budget) -> Result<()> {
    use mhd_vector_pot::operators3::independent_divergence;
    use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
    let mesh = OperatorMesh3::from_validated(gas.geometry())?;
    let fits = (0..mesh.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, gas.field(), &fits)?;
    let rms =
        |values: &[f64]| (values.iter().map(|x| x * x).sum::<f64>() / values.len() as f64).sqrt();
    let guide = budget.seed.field();
    let perturbation: Vec<_> = gas
        .field()
        .iter()
        .map(|b| norm(std::array::from_fn(|k| b[k] - guide[k])))
        .collect();
    println!("guide_bz {}", guide[2]);
    println!("relative_mean_drift {}", budget.mean_drift);
    // Both spin partners use the nonzero guide scale. The zero seed has
    // already been checked exactly on every endpoint and predictor.
    println!("relative_field_rms {}", rms(&perturbation) / norm(GUIDE));
    println!("div_cell_ls_rms {}", rms(&div.cell_ls));
    println!("div_face_mean_rms {}", rms(&div.face_mean));
    println!("div_face_limited_rms {}", rms(&div.face_limited));
    Ok(())
}

fn write_frame(out: &mut impl Write, step: usize, gas: &PeriodicMhd3) -> Result<()> {
    let time = gas.time();
    for (cell, state) in gas.geometry().cells().iter().zip(gas.cells()) {
        let id = cell.generator.id.entity();
        let [gx, gy, gz] = cell.generator.position;
        let [x, y, z] = centroid(cell);
        let volume = cell.volume;
        let mass = state.conserved[0];
        let density = mass / volume;
        let face_distance = cell.minimum_generator_face_distance;
        writeln!(
            out,
            "{step},{time},{id},{gx},{gy},{gz},{x},{y},{z},{volume},{mass},{density},{face_distance}"
        )?;
    }
    Ok(())
}

fn run_case(
    grid: Grid,
    gravity: bool,
    seed: Seed,
    spin: Option<Spin>,
    frames_path: Option<&str>,
    surface_path: Option<&str>,
) -> Result<()> {
    let mut gas = match spin {
        Some(direction) => spinning_gas(grid, direction, seed)?,
        None => gas_at_centroids(grid, seed.field(), |_| [0.; 3])?,
    };
    let mut budget = Budget::new(&gas, seed, grid);
    budget.observe_endpoint(&gas)?;
    let mut frames = frames_path
        .map(|path| OpenOptions::new().write(true).create_new(true).open(path))
        .transpose()?
        .map(BufWriter::new);
    if let Some(out) = &mut frames {
        writeln!(
            out,
            "step,time,id,gx,gy,gz,x,y,z,volume,mass,density,face_distance"
        )?;
        write_frame(out, 0, &gas)?;
    }
    let (initial_core_mass, _) = core_average(&gas, std::iter::repeat_n([0.; 3], grid.side.pow(3)));
    let mesh = gravity
        .then(|| ParticleMesh::new(grid.side, BOX_LENGTH))
        .transpose()?;
    let mut field = if let Some(mesh) = &mesh {
        let uniform_max = forces(mesh, &gas, true)?
            .into_iter()
            .map(norm)
            .fold(0., f64::max);
        let field = forces(mesh, &gas, false)?;
        let (_, inward) = core_average(&gas, field.iter().copied());
        println!("uniform_acceleration {uniform_max}");
        println!("initial_core_inward_acceleration {inward}");
        field
    } else {
        Vec::new()
    };
    let mut surface = surface_path
        .map(|path| surface::Record::create(path, grid, gravity, spin, seed, &gas, &field))
        .transpose()?;
    let dt = grid.dt();
    for step in 1..=grid.steps {
        let update = (|| -> Result<()> {
            if gravity {
                budget.kick(&mut gas, &field)?;
            }
            let (report, predictor) = if let Some(record) = &mut surface {
                let (report, predictor, ledger) = gas.step_with_face_ledger_and_predictor(dt)?;
                record.faces(step, &report, &ledger)?;
                (report, predictor)
            } else {
                gas.step_with_predictor(dt)?
            };
            budget.observe(
                &predictor.cells,
                &predictor.field,
                report.predictor.min_density,
                report.predictor.min_pressure,
            )?;
            budget.observe_endpoint(&gas)?;
            if let Some(mesh) = &mesh {
                field = forces(mesh, &gas, false)?;
                budget.kick(&mut gas, &field)?;
            }
            Ok(())
        })();
        update.map_err(|e| format!("step {step}: {e}"))?;
        if let Some(record) = &mut surface {
            record.frame(step, &gas, &field)?;
        }
        if let Some(out) = &mut frames {
            write_frame(out, step, &gas)?;
        }
    }
    if let Some(record) = surface {
        record.finish()?;
    }
    if let Some(out) = &mut frames {
        out.flush()?;
    }
    finish(&gas, &budget, initial_core_mass)
}

fn finish(gas: &PeriodicMhd3, budget: &Budget, initial_core_mass: f64) -> Result<()> {
    let (core_mass, core_inward_speed) =
        core_average(gas, gas.primitives().iter().map(|q| q.velocity));
    println!("time {}", gas.time());
    println!("initial_core_mass {initial_core_mass}");
    println!("core_mass {core_mass}");
    println!("core_inward_speed {core_inward_speed}");
    budget.print();
    if budget.seed != Seed::Gas {
        magnetic_endpoint(gas, budget)?;
    }
    Ok(())
}

const USAGE: &str = "usage: gas-blob {gravity|control|magnetic-gravity|magnetic-control} [--frames CSV | --surface FILE (magnetic cases only)] | spin-{plus,minus}-{gravity,control} --surface FILE | --spin-grid {plus,minus}-{gravity,control} {8 16|8 32|16 32} --surface FILE | --spin-zero {plus,minus}-{gravity,control} {8|16} 32 --surface FILE | moving-{equal,mixed,restart,control} | --registration";

#[derive(Debug, PartialEq, Eq)]
struct SpinRun<'a> {
    name: &'a str,
    spin: Spin,
    seed: Seed,
    gravity: bool,
    grid: Grid,
    path: &'a str,
}

impl<'a> SpinRun<'a> {
    fn parse(args: &'a [String]) -> Result<Self> {
        let (name, grid, seed, path) = match args {
            [arg, flag, path] if flag == "--surface" => (
                arg.strip_prefix("spin-").ok_or(USAGE)?,
                LEGACY,
                Seed::Guide,
                path,
            ),
            [arg, name, n, steps, flag, path]
                if matches!(arg.as_str(), "--spin-grid" | "--spin-zero") && flag == "--surface" =>
            {
                let seed = if arg == "--spin-zero" {
                    Seed::ZeroMhd
                } else {
                    Seed::Guide
                };
                // At N=16 even the exterior sound speed alone gives
                // 0.3 dx/(6 c_s) < 1/128. Keep the existing CFL bound.
                let grid = match (n.as_str(), steps.as_str()) {
                    ("8", "16") if seed == Seed::Guide => LEGACY,
                    ("8", "32") => Grid { side: 8, steps: 32 },
                    ("16", "32") => Grid {
                        side: 16,
                        steps: 32,
                    },
                    _ => return Err(USAGE.into()),
                };
                (name.as_str(), grid, seed, path)
            }
            _ => return Err(USAGE.into()),
        };
        let (spin, gravity) = match name {
            "plus-gravity" => (Spin::Plus, true),
            "plus-control" => (Spin::Plus, false),
            "minus-gravity" => (Spin::Minus, true),
            "minus-control" => (Spin::Minus, false),
            _ => return Err(USAGE.into()),
        };
        Ok(Self {
            name,
            spin,
            seed,
            gravity,
            grid,
            path,
        })
    }
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [arg, options @ ..]
            if matches!(arg.as_str(), "--opening-reference" | "--opening-probe") =>
        {
            isolated::opening::run(options, arg == "--opening-reference")?
        }
        [arg, options @ ..] if arg == "--stencil-seam" => isolated::stencil::run(options)?,
        [arg, options @ ..] if arg == "--joint-seam" => isolated::joint::run(options)?,
        [arg, options @ ..] if arg == "--live-seam" => isolated::live::run(options)?,
        [arg, options @ ..] if arg == "--isolated" => isolated::run(options)?,
        [arg, options @ ..] if arg == "--torque" => isolated::run_torque(options)?,
        [arg, options @ ..] if arg == "--projected" => isolated::run_projected(options)?,
        [arg] if arg.starts_with("moving-") => moving::run(arg)?,
        [arg] if arg == "--registration" => print_parameters(LEGACY),
        [arg, ..]
            if arg.starts_with("spin-")
                || matches!(arg.as_str(), "--spin-grid" | "--spin-zero") =>
        {
            let run = SpinRun::parse(&args)?;
            let prefix = if run.seed == Seed::ZeroMhd {
                "spin-zero"
            } else {
                "spin"
            };
            println!("case {prefix}-{}", run.name);
            print_parameters(run.grid);
            run_case(
                run.grid,
                run.gravity,
                run.seed,
                Some(run.spin),
                None,
                Some(run.path),
            )?;
        }
        [arg, options @ ..]
            if matches!(
                arg.as_str(),
                "gravity" | "control" | "magnetic-gravity" | "magnetic-control"
            ) =>
        {
            let (frames, surface) = match options {
                [] => (None, None),
                [flag, path] if flag == "--frames" => (Some(path.as_str()), None),
                [flag, path] if flag == "--surface" && arg.starts_with("magnetic-") => {
                    (None, Some(path.as_str()))
                }
                _ => return Err(USAGE.into()),
            };
            println!("case {arg}");
            print_parameters(LEGACY);
            let seed = if arg.starts_with("magnetic-") {
                Seed::Guide
            } else {
                Seed::Gas
            };
            run_case(
                LEGACY,
                arg.ends_with("gravity"),
                seed,
                None,
                frames,
                surface,
            )?;
        }
        _ => return Err(USAGE.into()),
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(line: &str) -> Vec<String> {
        line.split_whitespace().map(str::to_string).collect()
    }

    #[test]
    fn spin_grid_preserves_legacy_and_fixed_endpoint() -> Result<()> {
        for name in [
            "plus-gravity",
            "minus-gravity",
            "plus-control",
            "minus-control",
        ] {
            let old = args(&format!("spin-{name} --surface data"));
            let legacy = SpinRun::parse(&old)?;
            assert_eq!(legacy.grid.dt(), DT);
            assert_eq!(legacy.grid.side, 8);
            assert_eq!(legacy.grid.steps, 16);
            for (n, steps) in [(8, 16), (8, 32), (16, 32)] {
                let new = args(&format!("--spin-grid {name} {n} {steps} --surface data"));
                let run = SpinRun::parse(&new)?;
                assert_eq!(
                    run,
                    SpinRun {
                        grid: Grid { side: n, steps },
                        ..legacy
                    }
                );
                assert_eq!(run.grid.dx() * n as f64, 1.);
                assert_eq!(run.grid.dt() * steps as f64, 0.125);
            }
        }
        Ok(())
    }

    #[test]
    fn spin_grid_rejects_invalid_requests() {
        for line in [
            "--spin-grid plus-gravity 16 16 --surface data",
            "--spin-grid minus-control 32 32 --surface data",
            "--spin-grid plus-control 8 64 --surface data",
            "--spin-grid spin-plus-gravity 8 16 --surface data",
            "--spin-grid plus-gravity 8 16 --frames data",
            "--spin-grid minus-gravity 16 32",
            "spin-plus-gravity 8 16 --surface data",
            "spin-minus-control --surface data extra",
        ] {
            assert!(SpinRun::parse(&args(line)).is_err(), "{line}");
        }
    }

    #[test]
    fn spin_zero_restricts_grid_and_clock() -> Result<()> {
        for name in [
            "plus-gravity",
            "minus-gravity",
            "plus-control",
            "minus-control",
        ] {
            for n in [8, 16] {
                let zero = args(&format!("--spin-zero {name} {n} 32 --surface ledger"));
                let guide = args(&format!("--spin-grid {name} {n} 32 --surface ledger"));
                let run = SpinRun::parse(&guide)?;
                assert_eq!(run.seed, Seed::Guide);
                assert_eq!(
                    SpinRun::parse(&zero)?,
                    SpinRun {
                        seed: Seed::ZeroMhd,
                        ..run
                    }
                );
            }
        }
        for line in [
            "--spin-zero plus-gravity 8 16 --surface data",
            "--spin-zero minus-gravity 16 16 --surface data",
            "--spin-zero plus-control 8 64 --surface data",
            "--spin-zero minus-control 32 32 --surface data",
            "--spin-zero spin-plus-control 8 32 --surface data",
            "--spin-zero plus-control 8 32 --frames data",
            "--spin-zero minus-gravity 8 32",
            "spin-zero-plus-gravity --surface data",
        ] {
            assert!(SpinRun::parse(&args(line)).is_err(), "{line}");
        }
        Ok(())
    }

    #[test]
    fn spin_zero_matches_rotating_material() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        for spin in [Spin::Plus, Spin::Minus] {
            let guide = spinning_gas(grid, spin, Seed::Guide)?;
            let zero = spinning_gas(grid, spin, Seed::ZeroMhd)?;
            let mut budget = Budget::new(&zero, Seed::ZeroMhd, grid);
            budget.observe_endpoint(&zero)?;
            assert_eq!(budget.mean_drift, 0.);
            assert_eq!(zero.cells().len(), grid.side.pow(3));
            for (i, cell) in zero.geometry().cells().iter().enumerate() {
                let (u, v) = (&guide.cells()[i], &zero.cells()[i]);
                assert_eq!(u.conserved[..4], v.conserved[..4]);
                assert_eq!(v.potential, [0.; 3]);
                assert_eq!(v.phi, 0.);
                assert_eq!(zero.field()[i], [0.; 3]);
                assert_eq!(guide.field()[i], GUIDE);
                assert!((zero.primitives()[i].pressure - PRESSURE).abs() < 1e-14);
                let magnetic = 0.5 * cell.volume * dot(GUIDE, GUIDE);
                assert!(
                    (u.conserved[4] - v.conserved[4] - magnetic).abs() < 1e-14 * u.conserved[4]
                );
            }
            // The null is exact. A nonzero field cannot be hidden behind
            // the nonzero normalization shared with the reference run.
            let mut field = zero.field().to_vec();
            field[0][2] = 1e-20;
            assert!(budget.observe(zero.cells(), &field, 1., PRESSURE).is_err());
        }
        Ok(())
    }

    #[test]
    fn spin_pair_preserves_blob_density_pressure_and_guide() -> Result<()> {
        let rest = gas(GUIDE, [0.; 3])?;
        // The archived nonrotating control in benchmarks/gravity/blob-surface/rows.
        let (mass, _) = core_average(&rest, [[0.; 3]; SIDE.pow(3)]);
        assert!((mass - 0.03783007544581619).abs() < 1e-14);
        for (spin, sign) in [(Spin::Plus, 1.), (Spin::Minus, -1.)] {
            let cloud = spinning_gas(LEGACY, spin, Seed::Guide)?;
            for (i, cell) in cloud.geometry().cells().iter().enumerate() {
                let initial = rest.primitives()[i];
                let q = cloud.primitives()[i];
                assert_eq!(initial.velocity, [0.; 3]);
                assert_eq!(initial.magnetic, GUIDE);
                assert!((initial.pressure - PRESSURE).abs() < 1e-14);
                assert_eq!(q.density, initial.density);
                assert_eq!(q.magnetic, initial.magnetic);
                assert!((q.pressure - initial.pressure).abs() < 1e-14);

                let [x, y, z] = radial_offset(centroid(cell));
                let taper = (1. - (x * x + y * y + z * z) / (3.0_f64 / 8.).powi(2)).max(0.);
                let omega = sign * 0.5 * taper * taper;
                let expected = [-y * omega, x * omega, 0.];
                for (observed, target) in q.velocity.into_iter().zip(expected) {
                    assert!((observed - target).abs() < 1e-14);
                }
                let old = rest.cells()[i].conserved;
                let new = cloud.cells()[i].conserved;
                let kinetic = 0.5 * old[0] * dot(expected, expected);
                assert_eq!(old[0], new[0]);
                assert!((new[4] - old[4] - kinetic).abs() < 1e-14 * old[4]);
            }
        }
        Ok(())
    }

    #[test]
    fn spin_pair_reverses_angular_momentum_without_bulk_motion() -> Result<()> {
        let moment = |cloud: &PeriodicMhd3| {
            let [_, px, py, pz, _] = totals(cloud.cells());
            assert!(norm([px, py, pz]) < 1e-14);
            let mut angular = [0.; 3];
            for (cell, state) in cloud.geometry().cells().iter().zip(cloud.cells()) {
                let [_, px, py, pz, _] = state.conserved;
                let lever = radial_offset(centroid(cell));
                let contribution = mhd_core::cross(lever, [px, py, pz]);
                angular = std::array::from_fn(|k| angular[k] + contribution[k]);
            }
            angular
        };
        let plus = moment(&spinning_gas(LEGACY, Spin::Plus, Seed::Guide)?);
        let minus = moment(&spinning_gas(LEGACY, Spin::Minus, Seed::Guide)?);
        assert!(plus[0].abs() < 1e-14 && plus[1].abs() < 1e-14 && plus[2] > 0.);
        assert_eq!(minus, plus.map(|x| -x));
        assert_eq!(moment(&gas(GUIDE, [0.; 3])?), [0.; 3]);
        Ok(())
    }

    #[test]
    fn initial_frame_records_every_cell_and_its_density() -> Result<()> {
        let gas = gas([0.; 3], [0.; 3])?;
        let mut frame = Vec::new();
        write_frame(&mut frame, 0, &gas)?;
        let csv = std::str::from_utf8(&frame)?;
        assert_eq!(csv.lines().count(), SIDE.pow(3));
        for ((row, cell), state) in csv.lines().zip(gas.geometry().cells()).zip(gas.cells()) {
            let fields: Vec<_> = row.split(',').collect();
            assert_eq!(fields.len(), 13);
            assert_eq!(fields[0], "0");
            assert_eq!(fields[1].parse::<f64>()?, gas.time());
            assert_eq!(fields[2], cell.generator.id.entity().to_string());
            assert_eq!(fields[9].parse::<f64>()?, cell.volume);
            assert_eq!(fields[10].parse::<f64>()?, state.conserved[0]);
            assert_eq!(fields[11].parse::<f64>()?, state.conserved[0] / cell.volume);
        }
        Ok(())
    }

    #[test]
    #[ignore = "execute the new gas-kick regression on REANA"]
    fn gas_kick_is_atomic_and_preserves_thermal_state() -> Result<()> {
        let mut gas = gas([0.; 3], [0.; 3])?;
        let before: Vec<_> = gas.cells().iter().map(|c| c.conserved).collect();
        let old_dt = gas.timestep_limit();
        let mut acceleration = vec![[1., -0.5, 0.]; before.len()];
        let valid = acceleration[0];
        acceleration.last_mut().unwrap()[0] = f64::NAN;
        assert!(gas.kick_fixed_unmagnetized_gas(&acceleration, DT).is_err());
        assert!(
            gas.cells()
                .iter()
                .map(|c| c.conserved)
                .eq(before.iter().copied())
        );
        assert_eq!(gas.timestep_limit(), old_dt);
        assert_eq!(gas.time(), 0.);

        acceleration.last_mut().unwrap()[0] = valid[0];
        let mut budget = Budget::new(&gas, Seed::Gas, LEGACY);
        budget.kick(&mut gas, &acceleration)?;
        assert_eq!(gas.time(), 0.);
        assert!(budget.kick_error < 1e-14);
        for q in gas.primitives() {
            assert!((q.pressure - PRESSURE).abs() < 1e-14);
            assert_eq!(q.magnetic, [0.; 3]);
            assert!((q.velocity[0] - DT / 2.).abs() < 1e-14);
            assert!((q.velocity[1] + DT / 4.).abs() < 1e-14);
            assert_eq!(q.velocity[2], 0.);
        }
        gas.step(DT)?;
        assert_eq!(gas.time(), DT);
        Ok(())
    }

    #[test]
    fn fixed_mhd_impulse_preserves_field_pressure_and_restart() -> Result<()> {
        let acceleration = vec![[1., -0.5, 0.25]; SIDE.pow(3)];
        for frame in [[0.; 3], [0.25, -0.125, 0.5]] {
            let mut sim = gas(GUIDE, frame)?;
            let initial = sim.checkpoint_bytes(b"before")?;
            assert!(sim.kick_fixed_unmagnetized_gas(&acceleration, DT).is_err());
            let mut invalid = acceleration.clone();
            invalid.last_mut().unwrap()[2] = f64::NAN;
            assert!(sim.kick_fixed_mhd(&invalid, DT).is_err());
            assert_eq!(sim.checkpoint_bytes(b"before")?, initial);
            sim.kick_fixed_mhd(&acceleration, DT)?;
            assert_eq!(sim.time(), 0.);
            for q in sim.primitives() {
                assert_eq!(q.magnetic, GUIDE);
                assert!((q.pressure - PRESSURE).abs() < 1e-14);
                for (i, v) in frame.into_iter().enumerate() {
                    assert!((q.velocity[i] - v - DT * acceleration[0][i]).abs() < 1e-14);
                }
            }
            let saved = sim.checkpoint_bytes(b"kick")?;
            let (mut resumed, metadata) = PeriodicMhd3::from_checkpoint(&saved)?;
            assert_eq!(metadata, b"kick");
            sim.step(DT)?;
            resumed.step(DT)?;
            assert_eq!(
                sim.checkpoint_bytes(b"end")?,
                resumed.checkpoint_bytes(b"end")?
            );
        }
        Ok(())
    }
}
