//! Periodic, unmagnetized, adaptive 100-cell pre-stellar contraction benchmark.
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh, Vec3};
use galaxy_types::CellId;
use mhd_core::{
    Conservative, FaceCompletion, FluxMethod, IdealGas, Primitive, RiemannSolver, dot,
    riemann_with_solver,
};
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, FaceReconstruction3, Model3, PeriodicMhd3, Result,
    UnmagnetizedHlldFaces3,
};
use moving_mesh::three_d::{Boundary3, CellGeometry3, Domain3, Generator3, Image3};
use std::{collections::BTreeMap, sync::OnceLock};

const X: [f64; 5] = [-1.125, -0.375, 0., 0.375, 1.125];
const Y: [f64; 5] = X;
const Z: [f64; 4] = [-1.125, -0.34375, 0.34375, 1.125];
const COUNT: usize = X.len() * Y.len() * Z.len();
const BOX_LENGTH: f64 = 6.;
const RADIUS_PC: f64 = 0.1;
const MASS_SOLAR: f64 = 1000.;
const INITIAL_K: f64 = 1000.;
const MU: f64 = 2.33;
const GAMMA: f64 = 7. / 5.;
const AMBIENT: f64 = 0.0001;
const QUAD: usize = 24;
const PM_SIDE: usize = 24;
const CORE_RADIUS: f64 = 0.75;
const FREE_FALL_FRACTION: f64 = 0.5;
const CFL_FRACTION: f64 = 0.5;
const CROSSING_FRACTION: f64 = 0.25;
const GRAVITY_FRACTION: f64 = 0.2;
const SNAPSHOTS: usize = 13;
const MAXIMUM_STEPS: usize = 256;

const G_SI: f64 = 6.67430e-11;
const M_SUN: f64 = 1.98847e30;
const PARSEC: f64 = 3.085677581491367e16;
const K_B: f64 = 1.380649e-23;
const M_H: f64 = 1.6735575e-27;
const V_UNIT_SQUARED: f64 = G_SI * MASS_SOLAR * M_SUN / (RADIUS_PC * PARSEC);
const C_ISO_SQUARED: f64 = K_B * INITIAL_K / (MU * M_H) / V_UNIT_SQUARED;
const CENTER: f64 = BOX_LENGTH / 2.;

fn registration() {
    println!("parameter planes_x {X:?}");
    println!("parameter planes_y {Y:?}");
    println!("parameter planes_z {Z:?}");
    for (name, value) in [
        ("box_length", BOX_LENGTH),
        ("cloud_radius_pc", RADIUS_PC),
        ("cloud_mass_solar", MASS_SOLAR),
        ("temperature_k", INITIAL_K),
        ("mean_molecular_weight", MU),
        ("gamma", GAMMA),
        ("ambient_density", AMBIENT),
        ("quadrature_points_per_axis", QUAD as f64),
        ("pm_side", PM_SIDE as f64),
        ("core_radius", CORE_RADIUS),
        ("free_fall_fraction", FREE_FALL_FRACTION),
        ("cfl_fraction", CFL_FRACTION),
        ("crossing_fraction", CROSSING_FRACTION),
        ("gravity_fraction", GRAVITY_FRACTION),
        ("snapshots", SNAPSHOTS as f64),
        ("maximum_steps", MAXIMUM_STEPS as f64),
    ] {
        println!("parameter {name} {value}");
    }
}

fn id(i: usize) -> CellId {
    CellId::new(EntityId::new(1, i as u64))
}

fn address(i: usize) -> [usize; 3] {
    [i % X.len(), i / X.len() % Y.len(), i / (X.len() * Y.len())]
}

fn centroid(cell: &CellGeometry3) -> Vec3 {
    std::array::from_fn(|k| cell.generator.position[k] + cell.centroid_offset[k])
}

fn widths(cell: &CellGeometry3) -> Vec3 {
    std::array::from_fn(|k| (12. * cell.central_second_moment[k][k] / cell.volume).sqrt())
}

fn radial(position: Vec3) -> Vec3 {
    position.map(|x| x.rem_euclid(BOX_LENGTH) - CENTER)
}

fn norm(v: Vec3) -> f64 {
    dot(v, v).sqrt()
}

fn temperature(q: Primitive) -> f64 {
    INITIAL_K * (q.pressure / q.density) / C_ISO_SQUARED
}

fn integrate_cloud(cell: &CellGeometry3) -> f64 {
    let center = radial(centroid(cell));
    let width = widths(cell);
    let lo: Vec3 = std::array::from_fn(|k| (center[k] - width[k] / 2.).max(-1.));
    let hi: Vec3 = std::array::from_fn(|k| (center[k] + width[k] / 2.).min(1.));
    if (0..3).any(|k| hi[k] <= lo[k]) {
        return 0.;
    }
    let h: Vec3 = std::array::from_fn(|k| (hi[k] - lo[k]) / QUAD as f64);
    let mut total = 0.;
    for i in 0..QUAD {
        for j in 0..QUAD {
            for k in 0..QUAD {
                let x =
                    std::array::from_fn(|axis| lo[axis] + ([i, j, k][axis] as f64 + 0.5) * h[axis]);
                total += (1. - dot(x, x)).max(0.).powi(3);
            }
        }
    }
    total * h.into_iter().product::<f64>()
}

fn initial_gas(contact: bool) -> Result<PeriodicMhd3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [BOX_LENGTH; 3],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..COUNT)
        .map(|i| {
            let [x, y, z] = address(i);
            Generator3 {
                id: id(i),
                position: [X[x], Y[y], Z[z]].map(|r| r + CENTER),
                winding: Image3::ZERO,
            }
        })
        .collect();
    let motion = sites.iter().map(|site| (site.id, [0.; 3])).collect();
    let eos = IdealGas::new(GAMMA)?;
    let excess = OnceLock::new();
    PeriodicMhd3::from_conserved_integrals_with_methods(
        domain,
        &sites,
        motion,
        Model3 {
            eos,
            mean_field: [0.; 3],
            reference_velocity: [0.; 3],
            field_scale: 1.,
        },
        CoupledMethods3 {
            face: if contact {
                FaceReconstruction3::LimitedLinearUnmagnetizedHlldDiagnostic
            } else {
                FaceReconstruction3::LimitedLinear
            },
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let cell = geometry.cell(owner)?;
            let masses = excess.get_or_init(|| {
                let mut masses: Vec<_> = geometry.cells().iter().map(integrate_cloud).collect();
                let normalization: f64 = masses.iter().sum();
                masses.iter_mut().for_each(|mass| *mass /= normalization);
                masses
            });
            let density = AMBIENT + masses[owner.index() as usize] / cell.volume;
            let q = Primitive {
                density,
                velocity: [0.; 3],
                pressure: density * C_ISO_SQUARED,
                magnetic: [0.; 3],
            };
            Ok(CellState3 {
                conserved: eos.conservative(q)?.map(|x| x * cell.volume),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )
}

fn forces(mesh: &ParticleMesh, gas: &PeriodicMhd3) -> Result<Vec<Vec3>> {
    let particles = gas
        .geometry()
        .cells()
        .iter()
        .zip(gas.cells())
        .map(|(cell, state)| {
            ComovingParticle::from_peculiar_velocity(
                ParticleId::new(cell.generator.id.entity()),
                state.conserved[0],
                centroid(cell),
                [0.; 3],
                1.,
            )
        })
        .collect::<std::result::Result<Vec<_>, _>>()?;
    Ok(mesh.forces(&particles, 1.)?)
}

fn inward_speed(gas: &PeriodicMhd3, vectors: &[Vec3]) -> f64 {
    let mut inward = 0.;
    let mut mass = 0.;
    for ((cell, state), vector) in gas.geometry().cells().iter().zip(gas.cells()).zip(vectors) {
        let r = radial(centroid(cell));
        if norm(r) < CORE_RADIUS {
            let m = state.conserved[0];
            inward -= m * dot(*vector, r) / norm(r);
            mass += m;
        }
    }
    inward / mass
}

type PlaneSpeeds = [[f64; 5]; 3];
fn plane_velocities(gas: &PeriodicMhd3) -> (PlaneSpeeds, BTreeMap<CellId, Vec3>) {
    let mut momentum = [[0.; 5]; 3];
    let mut mass = [[0.; 5]; 3];
    for (i, state) in gas.cells().iter().enumerate() {
        for (k, j) in address(i).into_iter().enumerate() {
            momentum[k][j] += state.conserved[k + 1];
            mass[k][j] += state.conserved[0];
        }
    }
    let mut speed = [[0.; 5]; 3];
    for (k, count) in [X.len(), Y.len(), Z.len()].into_iter().enumerate() {
        for j in 0..count {
            speed[k][j] = momentum[k][j] / mass[k][j];
        }
    }
    let velocities = (0..COUNT)
        .map(|i| {
            let addr = address(i);
            (id(i), std::array::from_fn(|k| speed[k][addr[k]]))
        })
        .collect();
    (speed, velocities)
}

fn crossing_limit(gas: &PeriodicMhd3, speed: PlaneSpeeds) -> f64 {
    let mut dt = f64::INFINITY;
    for (k, (count, stride)) in [
        (X.len(), 1),
        (Y.len(), X.len()),
        (Z.len(), X.len() * Y.len()),
    ]
    .into_iter()
    .enumerate()
    {
        for j in 0..count {
            let next = (j + 1) % count;
            let closing_speed = speed[k][j] - speed[k][next];
            if closing_speed > 0. {
                let cells = gas.geometry().cells();
                let a = cells[j * stride].generator.position[k];
                let b = cells[next * stride].generator.position[k];
                dt = dt.min(CROSSING_FRACTION * (b - a).rem_euclid(BOX_LENGTH) / closing_speed);
            }
        }
    }
    dt
}

fn totals(cells: &[CellState3]) -> Conservative {
    cells.iter().fold([0.; 5], |sum, c| {
        std::array::from_fn(|k| sum[k] + c.conserved[k])
    })
}

struct Budget {
    initial: Conservative,
    work: f64,
    mass_error: f64,
    momentum_error: f64,
    energy_error: f64,
    kick_error: f64,
    min_density: f64,
    min_pressure: f64,
    volume_error: f64,
    gcl_error: f64,
}

impl Budget {
    fn new(gas: &PeriodicMhd3) -> Self {
        Self {
            initial: totals(gas.cells()),
            work: 0.,
            mass_error: 0.,
            momentum_error: 0.,
            energy_error: 0.,
            kick_error: 0.,
            min_density: f64::INFINITY,
            min_pressure: f64::INFINITY,
            volume_error: 0.,
            gcl_error: 0.,
        }
    }

    fn observe(
        &mut self,
        cells: &[CellState3],
        field: &[Vec3],
        rho: f64,
        pressure: f64,
    ) -> Result<()> {
        if cells.len() != COUNT
            || field.len() != COUNT
            || !(rho.is_finite() && rho > 0. && pressure.is_finite() && pressure > 0.)
            || cells.iter().any(|c| {
                !c.conserved.iter().all(|v| v.is_finite())
                    || c.conserved[0] <= 0.
                    || c.potential != [0.; 3]
                    || c.phi != 0.
            })
            || field.iter().any(|b| *b != [0.; 3])
        {
            return Err("invalid or magnetized gas state".into());
        }
        let q = totals(cells);
        self.mass_error = self
            .mass_error
            .max((q[0] - self.initial[0]).abs() / self.initial[0]);
        let momentum = std::array::from_fn(|k| q[k + 1] - self.initial[k + 1]);
        self.momentum_error = self
            .momentum_error
            .max(norm(momentum) / (self.initial[0] * (GAMMA * C_ISO_SQUARED).sqrt()));
        self.energy_error = self
            .energy_error
            .max((q[4] - self.initial[4] - self.work).abs() / self.initial[4]);
        self.min_density = self.min_density.min(rho);
        self.min_pressure = self.min_pressure.min(pressure);
        Ok(())
    }

    fn endpoint(&mut self, gas: &PeriodicMhd3) -> Result<()> {
        let geometry = gas.geometry();
        if geometry.cells().len() != COUNT
            || geometry.faces().len() != 3 * COUNT
            || geometry.cells().iter().enumerate().any(|(i, cell)| {
                cell.generator.id != id(i)
                    || cell.generator.winding != Image3::ZERO
                    || cell.incidences.len() != 6
                    || !(cell.volume.is_finite() && cell.volume > 0.)
                    || widths(cell).into_iter().any(|w| !w.is_finite() || w <= 0.)
            })
        {
            return Err("invalid product Voronoi catalog or persistent ID".into());
        }
        self.volume_error = self
            .volume_error
            .max(geometry.quality().relative_volume_closure);
        let (rho, pressure) = gas
            .primitives()
            .iter()
            .fold((f64::INFINITY, f64::INFINITY), |(rho, pressure), q| {
                (rho.min(q.density), pressure.min(q.pressure))
            });
        self.observe(gas.cells(), gas.field(), rho, pressure)
    }

    fn kick(&mut self, gas: &mut PeriodicMhd3, acceleration: &[Vec3], duration: f64) -> Result<()> {
        let before = gas.cells().to_vec();
        gas.kick_product_unmagnetized_gas(acceleration, duration)?;
        let mut residual = 0.;
        for ((old, new), &g) in before.iter().zip(gas.cells()).zip(acceleration) {
            let (old, new) = (old.conserved, new.conserved);
            if old[0] != new[0] {
                return Err("gravity kick changed a cell mass".into());
            }
            let mean_velocity = std::array::from_fn(|k| (old[k + 1] + new[k + 1]) / (2. * old[0]));
            let work = old[0] * duration * dot(g, mean_velocity);
            self.work += work;
            residual += (new[4] - old[4] - work).abs();
        }
        self.kick_error = self.kick_error.max(residual / self.initial[4]);
        self.endpoint(gas)
    }

    fn print(&self, tag: &str) {
        for (name, value) in [
            ("min_density", self.min_density),
            ("min_pressure", self.min_pressure),
            ("relative_mass_error", self.mass_error),
            ("relative_momentum_error", self.momentum_error),
            ("relative_energy_work_error", self.energy_error),
            ("relative_kick_work_error", self.kick_error),
            ("relative_volume_closure", self.volume_error),
            ("relative_gcl_error", self.gcl_error),
            ("energy_work", self.work),
        ] {
            println!("{tag} {name} {value:.17e}");
        }
    }
}

fn snapshot(gas: &PeriodicMhd3, frame: usize, steps: usize) {
    println!("frame {frame} {:.17e} {steps}", gas.time());
    for (i, ((cell, state), &q)) in gas
        .geometry()
        .cells()
        .iter()
        .zip(gas.cells())
        .zip(gas.primitives())
        .enumerate()
    {
        print!("cell {i}");
        for v in radial(centroid(cell))
            .into_iter()
            .chain(widths(cell))
            .chain([
                cell.volume,
                state.conserved[0],
                q.density,
                q.pressure,
                temperature(q),
            ])
            .chain(q.velocity)
        {
            print!(" {v:.17e}");
        }
        println!();
    }
}

fn preflight(gas: &mut PeriodicMhd3, field: &[Vec3]) -> Result<()> {
    let before = gas.cells().to_vec();
    let dt = gas.timestep_limit();
    let (_, mut bad) = plane_velocities(gas);
    bad.get_mut(&id(0)).ok_or("missing preflight owner")?[0] = 1.;
    if gas.set_unmagnetized_product_velocity(bad).is_ok() {
        return Err("nonseparable velocity was accepted".into());
    }
    let motion = (0..COUNT)
        .map(|i| (id(i), [0.01 * X[address(i)[0]], 0., 0.]))
        .collect();
    gas.set_unmagnetized_product_velocity(motion)?;
    let moving_dt = gas.timestep_limit();
    let mut bad_force = field.to_vec();
    bad_force[COUNT - 1][2] = f64::NAN;
    if gas.kick_fixed_unmagnetized_gas(field, 0.01).is_ok()
        || gas.kick_product_unmagnetized_gas(&bad_force, 0.01).is_ok()
        || gas.timestep_limit() != moving_dt
    {
        return Err("invalid kick changed an accepted product stage".into());
    }
    gas.set_unmagnetized_product_velocity(plane_velocities(gas).1)?;
    if gas.time() != 0.
        || gas.timestep_limit() != dt
        || !gas
            .cells()
            .iter()
            .zip(before)
            .all(|(a, b)| a.conserved == b.conserved)
    {
        return Err("rejected update or velocity refresh changed hydro state or clock".into());
    }
    println!("metric hook_guards 1");
    Ok(())
}

fn contact_preflight(gas: &PeriodicMhd3) -> Result<()> {
    let velocity = [0.1, 0., 0.];
    let left = Primitive {
        density: 1.,
        velocity,
        pressure: 1.,
        magnetic: [0.; 3],
    };
    let right = Primitive {
        density: 2.,
        ..left
    };
    let flux = riemann_with_solver(
        IdealGas::new(GAMMA)?,
        left,
        right,
        [1., 0., 0.],
        velocity,
        FaceCompletion::SignalWeighted,
        RiemannSolver::Hlld,
    )?;
    let counts = gas
        .unmagnetized_hlld_faces()
        .ok_or("missing diagnostic face methods")?;
    if flux.method != FluxMethod::Hlld
        || flux.fluid[0] != 0.
        || counts.hlld == 0
        || counts.hlld + counts.hll_fallback + counts.upwind != 3 * COUNT
    {
        return Err("unmagnetized HLLD contact or stage selection failed".into());
    }
    println!("metric contact_preflight 1");
    Ok(())
}

fn print_fluxes(tag: &str, fluxes: UnmagnetizedHlldFaces3) {
    println!("{tag} faces_hlld {}", fluxes.hlld);
    println!("{tag} faces_hll_fallback {}", fluxes.hll_fallback);
    println!("{tag} faces_upwind {}", fluxes.upwind);
}

fn run(name: &str, contact: bool, one_tff: bool) -> Result<()> {
    println!("case {name}");
    registration();
    let mut gas = initial_gas(contact)?;
    if contact {
        println!("metric unmagnetized_hlld 1");
    }
    let mesh = (name != "control")
        .then(|| ParticleMesh::new(PM_SIDE, BOX_LENGTH))
        .transpose()?;
    let mut field = if let Some(mesh) = &mesh {
        forces(mesh, &gas)?
    } else {
        vec![[0.; 3]; COUNT]
    };
    let mut budget = Budget::new(&gas);
    budget.endpoint(&gas)?;
    println!(
        "metric initial_core_inward_acceleration {:.17e}",
        inward_speed(&gas, &field)
    );
    snapshot(&gas, 0, 0);
    if name == "preflight" {
        preflight(&mut gas, &field)?;
        if contact {
            contact_preflight(&gas)?;
        }
        budget.print("metric");
        return Ok(());
    }

    let half_time = FREE_FALL_FRACTION * std::f64::consts::PI / 8.0_f64.sqrt();
    let half_intervals = SNAPSHOTS - 1;
    let intervals = half_intervals * if one_tff { 2 } else { 1 };
    let mut steps = 0;
    let mut fluxes = UnmagnetizedHlldFaces3::default();
    for frame in 1..=intervals {
        let target = half_time * frame as f64 / half_intervals as f64;
        while gas.time() < target {
            let step = (|| -> Result<()> {
                if steps >= MAXIMUM_STEPS {
                    return Err("maximum adaptive step count exceeded".into());
                }
                let (speed, velocity) = plane_velocities(&gas);
                gas.set_unmagnetized_product_velocity(velocity)?;
                let gravity_dt = gas.geometry().cells().iter().zip(&field).fold(
                    f64::INFINITY,
                    |limit, (cell, &g)| {
                        let dx = widths(cell).into_iter().fold(f64::INFINITY, f64::min);
                        limit.min(GRAVITY_FRACTION * (dx / norm(g)).sqrt())
                    },
                );
                let cfl_dt = CFL_FRACTION * gas.timestep_limit();
                let crossing_dt = crossing_limit(&gas, speed);
                let dt = (target - gas.time())
                    .min(cfl_dt)
                    .min(crossing_dt)
                    .min(gravity_dt);
                if mesh.is_some() {
                    budget.kick(&mut gas, &field, dt / 2.)?;
                }
                let (report, predictor) = gas.step_with_predictor(dt)?;
                for counts in report.unmagnetized_hlld_faces.into_iter().flatten() {
                    fluxes.hlld += counts.hlld;
                    fluxes.hll_fallback += counts.hll_fallback;
                    fluxes.upwind += counts.upwind;
                }
                budget.observe(
                    &predictor.cells,
                    &predictor.field,
                    report.predictor.min_density,
                    report.predictor.min_pressure,
                )?;
                budget.gcl_error = budget
                    .gcl_error
                    .max(report.predictor.max_gcl_residual)
                    .max(report.corrector.max_gcl_residual);
                budget.endpoint(&gas)?;
                if let Some(mesh) = &mesh {
                    field = forces(mesh, &gas)?;
                    budget.kick(&mut gas, &field, dt / 2.)?;
                }
                println!(
                    "step {} {:.17e} {dt:.17e} {cfl_dt:.17e} {crossing_dt:.17e} {gravity_dt:.17e}",
                    steps + 1,
                    gas.time()
                );
                Ok(())
            })();
            step.map_err(|e| format!("step {} at t={:.17e}: {e}", steps + 1, gas.time()))?;
            steps += 1;
        }
        snapshot(&gas, frame, steps);
        if one_tff && frame == half_intervals {
            budget.print("midpoint_metric");
            print_fluxes("midpoint_metric", fluxes);
        }
    }
    budget.print("metric");
    if contact {
        print_fluxes("metric", fluxes);
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [name] if matches!(name.as_str(), "preflight" | "gravity" | "control") => run(name, false, false),
        [flag, name] if flag == "--unmagnetized-hlld"
            && matches!(name.as_str(), "preflight" | "gravity" | "control") => run(name, true, false),
        [flag, horizon, name] if flag == "--unmagnetized-hlld"
            && horizon == "--one-free-fall-time"
            && matches!(name.as_str(), "preflight" | "gravity" | "control") => run(name, true, true),
        [name] if name == "--registration" => {
            registration();
            Ok(())
        }
        _ => Err("usage: gas-blob-moving-100 [--unmagnetized-hlld [--one-free-fall-time]] {preflight|gravity|control|--registration}".into()),
    }
}
