//! Homogeneous C2 null and warm longitudinal mode on fixed or moving comoving cells
//! with live dark matter and an optional transverse comoving guide.
//! The kinetic gravity impulse and magnetic expansion have separate work
//! ledgers. Neither the measured face work nor the potential defect is applied.
use cosmology::{
    ComovingParticle as Point, EntityId, FlatLambdaCdm, Multipole, ParticleId, ParticleMesh, Vec3,
};
use galaxy_types::CellId;
use mhd_core::{IdealGas, Primitive, dot};
use mhd_vector_pot::moving3::{
    CellMaterial3, CoupledMethods3, FaceReconstruction3, InductionCorrection3, Model3,
    PeriodicMhd3, Result,
};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3};
use std::array::from_fn;
use std::f64::consts::{PI, TAU};
use std::io::{BufWriter, Write, stdout};

#[path = "expanding_guide/clock.rs"]
mod clock;
#[path = "expanding_guide/grid.rs"]
mod grid;
#[path = "expanding_guide/observe.rs"]
mod observe;
use grid::Grid;
#[path = "expanding_guide/restart.rs"]
mod restart;
#[cfg(test)]
#[path = "expanding_guide/tests.rs"]
mod tests;
#[path = "expanding_guide/volume.rs"]
mod volume;

const AMPLITUDE: f64 = 1e-3;
const EPS: f64 = 1. / 16.;
const FB: f64 = 0.16;
const RHO: f64 = 3. / (8. * PI);
const GAS: f64 = FB * RHO;
const GAMMA: f64 = 5. / 3.;
const PRESSURE: f64 = GAS * 0.12 * 0.12 / GAMMA;
const START: f64 = 0.25;
const END: f64 = 0.3125;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Case {
    Zero,
    Guide,
    Warm {
        magnetic: bool,
        side: usize,
        steps: usize,
    },
}

impl Case {
    fn parse(args: &[String]) -> Result<Self> {
        match args {
            [name, n] if n == "32" && name == "zero" => Ok(Self::Zero),
            [name, n] if n == "32" && name == "guide" => Ok(Self::Guide),
            [name, side, steps]
                if matches!(name.as_str(), "warm-zero" | "warm-guide")
                    && matches!(side.as_str(), "8" | "16")
                    && matches!(steps.as_str(), "32" | "64") =>
            {
                Ok(Self::Warm {
                    magnetic: name == "warm-guide",
                    side: side.parse()?,
                    steps: steps.parse()?,
                })
            }
            _ => Err("expected zero|guide 32 or warm-zero|warm-guide 8|16 32|64".into()),
        }
    }

    fn name(self) -> &'static str {
        match self {
            Self::Zero => "zero",
            Self::Guide => "guide",
            Self::Warm {
                magnetic: false, ..
            } => "warm-zero",
            Self::Warm { magnetic: true, .. } => "warm-guide",
        }
    }

    fn guide(self) -> f64 {
        match self {
            Self::Zero
            | Self::Warm {
                magnetic: false, ..
            } => 0.,
            Self::Guide | Self::Warm { magnetic: true, .. } => GAS.sqrt() / 4.,
        }
    }

    fn warm(self) -> bool {
        matches!(self, Self::Warm { .. })
    }

    fn side(self) -> usize {
        match self {
            Self::Warm { side, .. } => side,
            Self::Zero | Self::Guide => 8,
        }
    }

    fn cells(self) -> usize {
        self.side().pow(3)
    }

    fn pm(self) -> usize {
        4 * self.side()
    }

    fn point_mass(self) -> f64 {
        (1. - FB) * RHO / self.cells() as f64
    }

    fn steps(self) -> usize {
        match self {
            Self::Warm { steps, .. } => steps,
            Self::Zero | Self::Guide => 32,
        }
    }

    fn epoch(self, j: usize) -> f64 {
        if j == self.steps() {
            END
        } else {
            START * ((END / START).ln() * j as f64 / self.steps() as f64).exp()
        }
    }

    fn clock(self, j: usize) -> Result<(f64, f64, f64)> {
        Ok(FlatLambdaCdm::new(1., 1., 1.)?.step_factors(self.epoch(j), self.epoch(j + 1))?)
    }

    // Same x-cell averages of the primitive perturbations as coupled::Case::Warm.
    // The material initializer adds the harmonic magnetic energy separately.
    fn material(self, x: f64) -> Primitive {
        let mut u = Primitive {
            density: GAS,
            velocity: [0.; 3],
            pressure: PRESSURE,
            magnetic: [0.; 3],
        };
        if self.warm() {
            let half = PI / self.side() as f64;
            let sinc = half.sin() / half;
            let factor = 1. + AMPLITUDE * sinc * (TAU * x).cos();
            u.density = GAS * factor;
            u.velocity[0] = -START.sqrt() * AMPLITUDE * sinc * (TAU * x).sin() / TAU;
            u.pressure = GAS * 0.12 * 0.12 * factor.powf(GAMMA) / GAMMA;
        }
        u
    }
}

fn plus(a: Vec3, b: Vec3) -> Vec3 {
    from_fn(|k| a[k] + b[k])
}

fn wrap(x: f64) -> f64 {
    let v = x.rem_euclid(1.);
    if v == 1. { 0. } else { v }
}

struct State {
    case: Case,
    grid: Grid,
    clock: Option<cosmology::ShortClock>,
    gas: PeriodicMhd3,
    dm: Vec<Point>,
    j: usize,
    magnetic: f64,
    gravity: f64,
}

struct Field {
    // The parent carries the full gas force and only the dark PM and gas force.
    slow: Option<Vec<Vec3>>,
    acceleration: Vec<Vec3>,
    potential: Vec<f64>,
    mesh_pair: f64,
    mesh_self: f64,
    tree: f64,
    volume: Option<volume::Diagnostics>,
}

#[derive(Default)]
struct Kick {
    gas: f64,
    dm: f64,
    error: f64,
}

struct Source {
    integral: f64,
    work: f64,
    pressure_error: f64,
    flux_error: f64,
}

impl State {
    fn initial(case: Case, grid: Grid) -> Result<Self> {
        let n = case.side();
        let mut sites = Vec::with_capacity(case.cells());
        let mut dm = Vec::with_capacity(case.cells());
        for i in 0..case.cells() {
            let at = [i % n, i / n % n, i / n / n];
            sites.push(Generator3 {
                id: CellId::new(EntityId::new(1, i as u64)),
                position: at.map(|j| (j as f64 + 0.5) / n as f64),
                winding: Image3::ZERO,
            });
            let mut x = at.map(|j| j as f64 / n as f64);
            let mut q = [0.; 3];
            if case.warm() {
                let shift = -AMPLITUDE * (TAU * x[0]).sin() / TAU;
                x[0] += shift;
                q[0] = START.sqrt() * shift;
                x = x.map(wrap);
            }
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(2, i as u64)),
                case.point_mass(),
                x,
                q,
            )?);
        }
        let eos = IdealGas::new(GAMMA)?;
        let gas = PeriodicMhd3::from_material_integrals_with_methods(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            (sites.iter().map(|g| (g.id, [0.; 3])).collect(), None),
            Model3 {
                eos,
                mean_field: [0., START.sqrt() * case.guide(), 0.],
                reference_velocity: [0.; 3],
                field_scale: Case::Guide.guide(),
            },
            CoupledMethods3 {
                face: grid.face(),
                correction: InductionCorrection3::MeshScaledResidual,
                ..CoupledMethods3::default()
            },
            |geometry, owner| {
                let cell = geometry.cell(owner)?;
                let material = eos.conservative(case.material(cell.generator.position[0]))?;
                Ok(CellMaterial3 {
                    gas_conserved: material.map(|x| cell.volume * x),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )?;
        Ok(Self {
            case,
            grid,
            clock: None,
            gas,
            dm,
            j: 0,
            magnetic: 0.,
            gravity: 0.,
        })
    }

    fn catalogue(&self) -> Result<Vec<Point>> {
        let mut points = Vec::with_capacity(2 * self.case.cells());
        for (i, (cell, row)) in self
            .gas
            .geometry()
            .cells()
            .iter()
            .zip(self.gas.cells())
            .enumerate()
        {
            if cell.generator.id.entity() != EntityId::new(1, i as u64) {
                return Err("unregistered gas ordering".into());
            }
            let [m, x, y, z, _] = row.conserved;
            points.push(Point::from_canonical_momentum(
                ParticleId::new(cell.generator.id.entity()),
                m,
                plus(cell.generator.position, cell.centroid_offset),
                [x / m, y / m, z / m],
            )?);
        }
        if points.len() != self.case.cells() || self.dm.len() != self.case.cells() {
            return Err("wrong species inventory".into());
        }
        points.extend_from_slice(&self.dm);
        Ok(points)
    }

    fn field(&self, mesh: &ParticleMesh) -> Result<Field> {
        if self.grid.volume() {
            return volume::field(self, mesh);
        }
        let points = self.catalogue()?;
        Self::point_field(&points, mesh)
    }

    fn point_field(points: &[Point], mesh: &ParticleMesh) -> Result<Field> {
        Self::point_field_split(points, mesh, false)
    }

    fn point_field_split(points: &[Point], mesh: &ParticleMesh, retain: bool) -> Result<Field> {
        let mut acceleration = mesh.tree_long(points, 1.)?;
        let slow = retain.then(|| acceleration.clone());
        let short = mesh.tree_short(points, 1.)?;
        let energy = mesh.mesh_energy(points, 1.)?;
        if short.accepted_groups != 0
            || [
                acceleration.len(),
                short.acceleration.len(),
                energy.potential.len(),
                short.potential.len(),
            ] != [points.len(); 4]
        {
            return Err("expected a fully opened common TreePM catalogue".into());
        }
        for (g, s) in acceleration.iter_mut().zip(short.acceleration) {
            *g = plus(*g, s);
        }
        let potential = energy
            .potential
            .iter()
            .zip(short.potential)
            .map(|(x, y)| x + y)
            .collect();
        Ok(Field {
            slow,
            acceleration,
            potential,
            mesh_pair: energy.pairs(),
            mesh_self: energy.diagonal,
            tree: short.energy,
            volume: None,
        })
    }

    fn kick(&mut self, acceleration: &[Vec3], dt: f64) -> Result<Kick> {
        let cells = self.case.cells();
        if acceleration.len() != 2 * cells {
            return Err("wrong kick count".into());
        }
        let mut work = Kick::default();
        let old = self.gas.cells().to_vec();
        if self.grid.moving() {
            self.gas.kick_synchronized_mhd(&acceleration[..cells], dt)?;
        } else {
            self.gas.kick_fixed_mhd(&acceleration[..cells], dt)?;
        }
        // Compare measured total energy increments to force times midpoint velocity.
        for ((u, v), &g) in old.iter().zip(self.gas.cells()).zip(acceleration) {
            if u.conserved[0] != v.conserved[0] || u.potential != v.potential || u.phi != v.phi {
                return Err("gravity changed mass or potential".into());
            }
            let mean = from_fn(|k| 0.5 * (u.conserved[k + 1] + v.conserved[k + 1]));
            let change = v.conserved[4] - u.conserved[4];
            work.gas += change;
            work.error += (change - dt * dot(g, mean)).abs();
        }
        for (p, &g) in self.dm.iter_mut().zip(&acceleration[cells..]) {
            let old = p.canonical_momentum();
            let q = plus(old, g.map(|x| dt * x));
            let change = 0.5 * p.mass() * (dot(q, q) - dot(old, old));
            work.dm += change;
            work.error += (change - 0.5 * p.mass() * dt * dot(g, plus(old, q))).abs();
            *p = Point::from_canonical_momentum(p.id(), p.mass(), p.position(), q)?;
        }
        self.gravity += work.gas + work.dm;
        Ok(work)
    }

    fn expand(&mut self, a: f64, b: f64) -> Result<Source> {
        let old = self.gas.primitives().to_vec();
        let time = self.gas.time();
        let integral = self
            .gas
            .geometry()
            .cells()
            .iter()
            .zip(&old)
            .map(|(c, u)| 0.5 * c.volume * dot(u.magnetic, u.magnetic) / a)
            .sum();
        let work = if self.grid.moving() {
            self.gas.expand_synchronized_mhd(a, b)?
        } else {
            self.gas.expand_fixed_mhd(a, b)?
        };
        if time != self.gas.time() {
            return Err("source advanced drift time".into());
        }
        self.magnetic += work;
        let mut pressure_error = 0_f64;
        let mut flux_error = 0_f64;
        for (u, v) in old.iter().zip(self.gas.primitives()) {
            pressure_error = pressure_error.max((v.pressure / u.pressure - 1.).abs());
            for (x, y) in u.magnetic.into_iter().zip(v.magnetic) {
                flux_error = flux_error.max((y / b.sqrt() - x / a.sqrt()).abs());
            }
        }
        Ok(Source {
            integral,
            work,
            pressure_error,
            flux_error,
        })
    }

    fn advance(&mut self, mesh: &ParticleMesh, old: &Field) -> Result<(Field, [f64; 21])> {
        if self.clock.is_some() {
            return Err("use the split dark interval".into());
        }
        let (f, report, _) = self.advance_inner(mesh, old)?;
        Ok((f, report))
    }

    fn advance_inner(&mut self, mesh: &ParticleMesh, old: &Field) -> Result<clock::Advance> {
        if self.j >= self.case.steps() {
            return Err("end of expanding guide interval".into());
        }
        let a = self.case.epoch(self.j);
        let b = self.case.epoch(self.j + 1);
        let mid = (2. / (a.sqrt().recip() + b.sqrt().recip())).powi(2);
        let (before, dt, after) = self.case.clock(self.j)?;
        let start = self.kick(old.parent(self.clock)?, before)?;
        let first = self.expand(a, mid)?;
        let mass: Vec<_> = self.gas.cells().iter().map(|c| c.conserved[0]).collect();
        let (report, cfl) = self.grid.drift(&mut self.gas, dt)?;
        let mut split = self.drift_dark(mesh, old, dt)?;
        let second = self.expand(mid, b)?;
        let new = self.field(mesh)?;
        let end = self.kick(new.parent(self.clock)?, after)?;
        let mut dm_work = start.dm + end.dm;
        let mut error = start.error + end.error;
        if let Some(record) = &mut split {
            record.outer = dm_work;
            dm_work += record.kinetic;
            error += record.error;
        }
        let [transported, face_error, faces] =
            observe::transport(&self.gas, &mass, &report, old, &new, a, b)?;
        let [gcl, residual, volume, speed] = grid::motion(&self.gas, &report)?;
        self.j += 1;
        Ok((
            new,
            [
                before,
                dt,
                after,
                mid,
                cfl,
                first.integral,
                second.integral,
                first.work,
                second.work,
                start.gas + end.gas,
                dm_work,
                error,
                transported,
                face_error,
                faces,
                first.pressure_error.max(second.pressure_error),
                first.flux_error.max(second.flux_error),
                gcl,
                residual,
                volume,
                speed,
            ],
            split,
        ))
    }
}

fn run(clock: Option<cosmology::ShortClock>, grid: Grid, case: Case) -> Result<()> {
    let (n, pm, steps) = (case.side(), case.pm(), case.steps());
    let tag = grid.header(case);
    let mesh = ParticleMesh::gaussian_split_tsc(pm, 1., grid.softening())?
        .with_octree(0., Multipole::Quadrupole)?;
    let mut state = State::initial(case, grid)?;
    state.clock = clock;
    let mut field = state.field(&mesh)?;
    let mut out = BufWriter::new(stdout().lock());
    writeln!(
        out,
        "{tag} {} {n} {pm} {steps} {:.17e}",
        case.name(),
        case.guide()
    )?;
    if let Some(policy) = clock {
        writeln!(out, "SHORT_CLOCK {}", clock::header(policy))?;
    }
    observe::boundary(&mut out, &state, &field)?;
    let mut restored: Option<(State, Field)> = None;
    for j in 1..=steps {
        let (next, data, split) = state.interval(&mesh, &field)?;
        let short = split.map(|s| s.record(j)).transpose()?.unwrap_or_default();
        out.write_all(&short)?;
        field = next;
        observe::line(&mut out, "STEP", j, &data[..17])?;
        if grid != Grid::Original {
            observe::line(&mut out, "MOTION", j, &data[17..])?;
        }
        observe::boundary(&mut out, &state, &field)?;
        if let Some((copy, prior)) = &mut restored {
            let (new, repeat, other) = copy.interval(&mesh, prior)?;
            if short != other.map(|s| s.record(j)).transpose()?.unwrap_or_default() {
                return Err("restart dark clock changed".into());
            }
            if data.map(f64::to_bits) != repeat.map(f64::to_bits) {
                return Err("restart step diagnostics changed".into());
            }
            *prior = new;
        }
        if j >= steps / 2 {
            let bytes = state.checkpoint()?;
            if j == steps / 2 {
                let copy = if clock.is_some() {
                    State::restore_clock(case, grid, clock, &bytes)?
                } else {
                    State::restore(case, grid, &bytes)?
                };
                let recomputed = copy.field(&mesh)?;
                restored = Some((copy, recomputed));
            }
            let copy = restored
                .as_ref()
                .ok_or("missing continuation")?
                .0
                .checkpoint()?;
            if bytes != copy {
                return Err("guide checkpoint differs after restart".into());
            }
            writeln!(
                out,
                "RESTART {j} {} {}",
                restart::digest(&bytes),
                restart::digest(&copy)
            )?;
        }
    }
    writeln!(out, "END {steps}")?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let (clock, grid, case) = clock::parse(&std::env::args().skip(1).collect::<Vec<_>>())?;
    rayon::ThreadPoolBuilder::new()
        .num_threads(1)
        .build()?
        .install(|| run(clock, grid, case))
}
