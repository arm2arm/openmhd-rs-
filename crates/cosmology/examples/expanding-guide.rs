//! Homogeneous C2 null on fixed comoving cells with live dark matter.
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
use std::f64::consts::PI;
use std::io::{BufWriter, Write, stdout};

#[path = "expanding_guide/observe.rs"]
mod observe;
#[path = "expanding_guide/restart.rs"]
mod restart;
#[cfg(test)]
#[path = "expanding_guide/tests.rs"]
mod tests;

const N: usize = 8;
const CELLS: usize = N * N * N;
const PM: usize = 32;
const STEPS: usize = 32;
const EPS: f64 = 1. / 16.;
const FB: f64 = 0.16;
const RHO: f64 = 3. / (8. * PI);
const GAS: f64 = FB * RHO;
const POINT_MASS: f64 = (1. - FB) * RHO / CELLS as f64;
const GAMMA: f64 = 5. / 3.;
const PRESSURE: f64 = GAS * 0.12 * 0.12 / GAMMA;
const START: f64 = 0.25;
const END: f64 = 0.3125;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Case {
    Zero,
    Guide,
}

impl Case {
    fn parse(args: &[String]) -> Result<Self> {
        match args {
            [name, n] if n == "32" && name == "zero" => Ok(Self::Zero),
            [name, n] if n == "32" && name == "guide" => Ok(Self::Guide),
            _ => Err("expected zero|guide 32".into()),
        }
    }

    fn name(self) -> &'static str {
        match self {
            Self::Zero => "zero",
            Self::Guide => "guide",
        }
    }

    fn guide(self) -> f64 {
        match self {
            Self::Zero => 0.,
            Self::Guide => GAS.sqrt() / 4.,
        }
    }
}

fn epoch(j: usize) -> f64 {
    if j == STEPS {
        END
    } else {
        START * ((END / START).ln() * j as f64 / STEPS as f64).exp()
    }
}

fn clock(j: usize) -> Result<(f64, f64, f64)> {
    Ok(FlatLambdaCdm::new(1., 1., 1.)?.step_factors(epoch(j), epoch(j + 1))?)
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
    gas: PeriodicMhd3,
    dm: Vec<Point>,
    j: usize,
    magnetic: f64,
    gravity: f64,
}

struct Field {
    acceleration: Vec<Vec3>,
    potential: Vec<f64>,
    mesh_pair: f64,
    mesh_self: f64,
    tree: f64,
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
    fn initial(case: Case) -> Result<Self> {
        let mut sites = Vec::with_capacity(CELLS);
        let mut dm = Vec::with_capacity(CELLS);
        for i in 0..CELLS {
            let at = [i % N, i / N % N, i / N / N];
            sites.push(Generator3 {
                id: CellId::new(EntityId::new(1, i as u64)),
                position: at.map(|j| (j as f64 + 0.5) / N as f64),
                winding: Image3::ZERO,
            });
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(2, i as u64)),
                POINT_MASS,
                at.map(|j| j as f64 / N as f64),
                [0.; 3],
            )?);
        }
        let eos = IdealGas::new(GAMMA)?;
        let material = eos.conservative(Primitive {
            density: GAS,
            velocity: [0.; 3],
            pressure: PRESSURE,
            magnetic: [0.; 3],
        })?;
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
                face: FaceReconstruction3::CartesianDriftHlld,
                correction: InductionCorrection3::MeshScaledResidual,
                ..CoupledMethods3::default()
            },
            |geometry, owner| {
                let v = geometry.cell(owner)?.volume;
                Ok(CellMaterial3 {
                    gas_conserved: material.map(|x| v * x),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )?;
        Ok(Self {
            case,
            gas,
            dm,
            j: 0,
            magnetic: 0.,
            gravity: 0.,
        })
    }

    fn catalogue(&self) -> Result<Vec<Point>> {
        let mut points = Vec::with_capacity(2 * CELLS);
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
        if points.len() != CELLS || self.dm.len() != CELLS {
            return Err("wrong species inventory".into());
        }
        points.extend_from_slice(&self.dm);
        Ok(points)
    }

    fn field(&self, mesh: &ParticleMesh) -> Result<Field> {
        let points = self.catalogue()?;
        let mut acceleration = mesh.tree_long(&points, 1.)?;
        let short = mesh.tree_short(&points, 1.)?;
        let energy = mesh.mesh_energy(&points, 1.)?;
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
            acceleration,
            potential,
            mesh_pair: energy.pairs(),
            mesh_self: energy.diagonal,
            tree: short.energy,
        })
    }

    fn kick(&mut self, acceleration: &[Vec3], dt: f64) -> Result<Kick> {
        if acceleration.len() != 2 * CELLS {
            return Err("wrong kick count".into());
        }
        let mut work = Kick::default();
        let old = self.gas.cells().to_vec();
        self.gas.kick_fixed_mhd(&acceleration[..CELLS], dt)?;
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
        for (p, &g) in self.dm.iter_mut().zip(&acceleration[CELLS..]) {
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
        let work = self.gas.expand_fixed_mhd(a, b)?;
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

    fn advance(&mut self, mesh: &ParticleMesh, old: &Field) -> Result<(Field, [f64; 17])> {
        if self.j >= STEPS {
            return Err("end of expanding guide interval".into());
        }
        let a = epoch(self.j);
        let b = epoch(self.j + 1);
        let mid = (2. / (a.sqrt().recip() + b.sqrt().recip())).powi(2);
        let (before, dt, after) = clock(self.j)?;
        let start = self.kick(&old.acceleration, before)?;
        let first = self.expand(a, mid)?;
        let cfl = dt / self.gas.timestep_limit();
        if !(cfl > 0. && cfl <= 1.) {
            return Err("guide CFL".into());
        }
        let mass: Vec<_> = self.gas.cells().iter().map(|c| c.conserved[0]).collect();
        let report = self.gas.step(dt)?;
        for p in &mut self.dm {
            let q = p.canonical_momentum();
            let x = plus(p.position(), q.map(|v| dt * v)).map(wrap);
            *p = Point::from_canonical_momentum(p.id(), p.mass(), x, q)?;
        }
        let second = self.expand(mid, b)?;
        let new = self.field(mesh)?;
        let end = self.kick(&new.acceleration, after)?;
        let [transported, face_error, faces] =
            observe::transport(&self.gas, &mass, &report, old, &new, a, b)?;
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
                start.dm + end.dm,
                start.error + end.error,
                transported,
                face_error,
                faces,
                first.pressure_error.max(second.pressure_error),
                first.flux_error.max(second.flux_error),
            ],
        ))
    }
}

fn run(case: Case) -> Result<()> {
    let mesh =
        ParticleMesh::gaussian_split_tsc(PM, 1., EPS)?.with_octree(0., Multipole::Quadrupole)?;
    let mut state = State::initial(case)?;
    let mut field = state.field(&mesh)?;
    let mut out = BufWriter::new(stdout().lock());
    writeln!(
        out,
        "EXPANDING_GUIDE_V1 {} {N} {PM} {STEPS} {:.17e}",
        case.name(),
        case.guide()
    )?;
    observe::boundary(&mut out, &state, &field)?;
    let mut restored: Option<(State, Field)> = None;
    for j in 1..=STEPS {
        let (next, data) = state.advance(&mesh, &field)?;
        field = next;
        observe::line(&mut out, "STEP", j, &data)?;
        observe::boundary(&mut out, &state, &field)?;
        if let Some((copy, prior)) = &mut restored {
            let (new, repeat) = copy.advance(&mesh, prior)?;
            if data.map(f64::to_bits) != repeat.map(f64::to_bits) {
                return Err("restart step diagnostics changed".into());
            }
            *prior = new;
        }
        if j >= STEPS / 2 {
            let bytes = state.checkpoint()?;
            if j == STEPS / 2 {
                let copy = State::restore(case, &bytes)?;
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
    writeln!(out, "END {STEPS}")?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let case = Case::parse(&std::env::args().skip(1).collect::<Vec<_>>())?;
    rayon::ThreadPoolBuilder::new()
        .num_threads(1)
        .build()?
        .install(|| run(case))
}
