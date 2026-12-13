//! Experimental non-radiative planar gas + collisionless PM driver.
//! Supercomoving variables (gamma = 5/3). No magnetic field or cooling.
mod motion;
mod refine;

use cosmology::{ComovingParticle, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh, Vec3};
use mhd_core::{Conservative, IdealGas, Primitive};
use mhd_parallel::layout::Exchange;
use moving_mesh::{Mesh, Vec2};

type Ranks<'a> = Option<&'a dyn Exchange>;

fn geometry(points: Vec<Vec2>, ranks: Ranks<'_>) -> Result<Mesh> {
    match ranks {
        Some(layout) => Mesh::build_spatial_on(points, [L; 2], layout),
        None => Mesh::build_spatial(points, [L; 2]),
    }
}

fn output(path: &str, root: bool) -> Result<BufWriter<Box<dyn Write>>> {
    let sink: Box<dyn Write> = if root {
        Box::new(File::create_new(path).map_err(err)?)
    } else {
        Box::new(std::io::sink())
    };
    Ok(BufWriter::new(sink))
}
use std::fs::{File, read_to_string};
use std::io::{BufWriter, Write};

type Result<T> = std::result::Result<T, String>;
const L: f64 = 50.;
const START: f64 = 0.02;
const FG: f64 = 0.16;
const GAMMA: f64 = 5. / 3.;
const C0: f64 = 0.003;

fn eos() -> IdealGas {
    IdealGas::new(GAMMA).unwrap()
}
fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

#[derive(Clone, Copy)]
struct Gas {
    // Conserved integrals over length L times the polygon area.
    u: Conservative,
    parent: usize,
    born: usize,
}

struct State {
    mesh: Mesh,
    gas: Vec<Gas>,
    dm: Vec<ComovingParticle>,
}

fn primitives(mesh: &Mesh, gas: &[Gas]) -> Result<Vec<Primitive>> {
    if mesh.cells.len() != gas.len() {
        return Err("mesh and gas count disagree".into());
    }
    gas.iter()
        .zip(&mesh.cells)
        .map(|(g, c)| eos().recover(g.u.map(|u| u / (L * c.volume)), [0.; 3]))
        .collect()
}

fn id(family: u64, i: usize) -> ParticleId {
    ParticleId::new(EntityId::new(family, i as u64 + 1))
}

fn initialize(csv: &str, n: usize, bg: FlatLambdaCdm, ranks: Ranks<'_>) -> Result<State> {
    let mass = bg.mean_density_today() * L.powi(3) / (n * n) as f64;
    let mut dm = Vec::new();
    let mut points = Vec::new();
    let mut lines = csv.lines();
    if lines.next() != Some("id,mass,x,y,z,vx,vy,vz") {
        return Err("IC header".into());
    }
    for (i, row) in lines.enumerate() {
        let fields = row
            .split(',')
            .map(|x| x.parse::<f64>().map_err(err))
            .collect::<Result<Vec<_>>>()?;
        let &[idx, m, x, y, z, vx, vy, vz] = fields.as_slice() else {
            return Err("IC row".into());
        };
        if idx != (i + 1) as f64
            || !m.is_finite()
            || (m / mass - 1.).abs() > 1e-12
            || z != 0.
            || vz != 0.
        {
            return Err("invalid planar seed".into());
        }
        let p = [x.rem_euclid(L), y.rem_euclid(L), 0.];
        dm.push(
            ComovingParticle::from_peculiar_velocity(
                id(1, i),
                m * (1. - FG),
                p,
                [vx, vy, 0.],
                START,
            )
            .map_err(err)?,
        );
        points.push([p[0], p[1]]);
    }
    if dm.len() != n * n {
        return Err("unexpected particle count".into());
    }
    let mesh = geometry(points, ranks)?;
    let mean = FG * bg.mean_density_today();
    let gas = mesh
        .cells
        .iter()
        .enumerate()
        .map(|(i, c)| {
            let volume = c.volume * L;
            let density = mass * FG / volume;
            let p = Primitive {
                density,
                velocity: dm[i].canonical_momentum(),
                magnetic: [0.; 3],
                pressure: mean * C0 * C0 / GAMMA * (density / mean).powf(GAMMA),
            };
            Ok(Gas {
                u: eos().conservative(p)?.map(|x| x * volume),
                parent: i,
                born: 0,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    Ok(State { mesh, gas, dm })
}

fn forces(pm: &ParticleMesh, state: &State) -> Result<Vec<Vec3>> {
    let mut all = state.dm.clone();
    for (i, (q, c)) in state.gas.iter().zip(&state.mesh.cells).enumerate() {
        let [x, y] = c.centroid;
        all.push(
            ComovingParticle::from_canonical_momentum(id(2, i), q.u[0], [x, y, 0.], [0.; 3])
                .map_err(err)?,
        );
    }
    pm.forces(&all, 1.).map_err(err)
}

// Gravity changes kinetic energy only. Keep the internal part intact.
fn kick(gas: &mut [Gas], force: &[Vec3], factor: f64) -> Result<f64> {
    if gas.len() != force.len() {
        return Err("gas kick length".into());
    }
    let mut work = 0.;
    for (q, g) in gas.iter_mut().zip(force) {
        let mut de = 0.;
        for (axis, &value) in g.iter().enumerate() {
            let dv = factor * value;
            let dp = q.u[0] * dv;
            de += dv * (q.u[axis + 1] + 0.5 * dp);
            q.u[axis + 1] += dp;
        }
        q.u[4] += de;
        work += de;
    }
    Ok(work)
}

fn drift_particles(
    dm: &[ComovingParticle],
    force: &[Vec3],
    factor: f64,
    dt: f64,
) -> Result<Vec<ComovingParticle>> {
    if force.len() != dm.len() {
        return Err("particle kick length".into());
    }
    dm.iter()
        .zip(force)
        .map(|(p, g)| {
            let q: Vec3 = std::array::from_fn(|k| p.canonical_momentum()[k] + factor * g[k]);
            let x = std::array::from_fn(|k| (p.position()[k] + dt * q[k]).rem_euclid(L));
            ComovingParticle::from_canonical_momentum(p.id(), p.mass(), x, q).map_err(err)
        })
        .collect()
}

fn sums(state: &State) -> [f64; 5] {
    let mut totals = [0.; 5]; // gas mass, DM mass, total qx, total qy, gas energy
    for g in &state.gas {
        totals[0] += g.u[0];
        totals[2] += g.u[1];
        totals[3] += g.u[2];
        totals[4] += g.u[4];
    }
    for p in &state.dm {
        totals[1] += p.mass();
        totals[2] += p.mass() * p.canonical_momentum()[0];
        totals[3] += p.mass() * p.canonical_momentum()[1];
    }
    totals
}

fn write_values(out: &mut impl Write, values: &[f64]) -> Result<()> {
    for x in values {
        if !x.is_finite() {
            return Err("nonfinite frame".into());
        }
        out.write_all(&x.to_le_bytes()).map_err(err)?;
    }
    Ok(())
}

fn frame(out: &mut impl Write, state: &State, a: f64, step: usize) -> Result<()> {
    write_values(
        out,
        &[
            a,
            step as f64,
            state.dm.len() as f64,
            state.gas.len() as f64,
        ],
    )?;
    for p in &state.dm {
        let [x, y, _] = p.position();
        let [qx, qy, _] = p.canonical_momentum();
        write_values(out, &[x, y, qx, qy])?;
    }
    for (i, (q, c)) in state.gas.iter().zip(&state.mesh.cells).enumerate() {
        let polygon = state.mesh.polygon(i)?;
        write_values(
            out,
            &[
                q.parent as f64,
                q.born as f64,
                c.volume,
                polygon.len() as f64,
            ],
        )?;
        write_values(out, &state.mesh.generators[i])?;
        write_values(out, &c.centroid)?;
        write_values(out, &q.u)?;
        for p in polygon {
            write_values(out, &p)?;
        }
    }
    out.flush().map_err(err)
}

fn agreed_frame(
    out: &mut impl Write,
    state: &State,
    a: f64,
    step: usize,
    ranks: Ranks<'_>,
) -> Result<()> {
    let mut buffer = Vec::new();
    frame(&mut buffer, state, a, step)?;
    if let Some(layout) = ranks {
        layout.agree_bytes(&buffer)?;
    }
    out.write_all(&buffer)
        .and_then(|_| out.flush())
        .map_err(err)
}

pub fn run(args: &[String], ranks: Ranks<'_>, root: bool) -> Result<()> {
    let [profile, side, cap, ic, epochs] = args else {
        return Err(
            "planar-gas [--threads N] adaptive|lloyd|flow SIDE MAX_LOG_STEP IC EPOCHS".into(),
        );
    };
    let n = side.parse::<usize>().map_err(err)?;
    let cap = cap.parse::<f64>().map_err(err)?;
    if !(matches!(profile.as_str(), "adaptive" | "lloyd" | "flow")
        && (8..=128).contains(&n)
        && 0. < cap
        && cap <= 0.05)
    {
        return Err("invalid gas profile, resolution or timestep".into());
    }
    let bg = FlatLambdaCdm::new(1., 0.3, 1.).map_err(err)?;
    let pm = ParticleMesh::planar(n, L).map_err(err)?;
    let csv = read_to_string(ic).map_err(err)?;
    let schedule = read_to_string(epochs).map_err(err)?;
    if let Some(layout) = ranks {
        layout.agree_bytes(csv.as_bytes())?;
        layout.agree_bytes(schedule.as_bytes())?;
    }
    let mut state = initialize(&csv, n, bg, ranks)?;
    let mut force = forces(&pm, &state)?;
    let initial = sums(&state);
    let mut h = cap;
    let mut a = START;
    let mut step = 0;
    let mut retries = 0;
    let mut work = 0.;
    let mut out = output("frames.bin", root)?;
    let mut ledger = output("steps.csv", root)?;
    writeln!(ledger,"step,a,cells,cfl,gcl,remap,free_rms,lloyd_rms,mass_error,momentum_error,energy_error,min_pressure,peak,retries").map_err(err)?;
    agreed_frame(&mut out, &state, a, step, ranks)?;
    for (k, item) in schedule.split_whitespace().enumerate() {
        let epoch = k + 1;
        let target = item.parse::<f64>().map_err(err)?;
        if !(target > a && target <= 1.) {
            return Err("invalid output times".into());
        }
        while a < target {
            if step >= 30000 || h < 1e-8 {
                return Err("gas step budget".into());
            }
            let b = if target.ln() - a.ln() <= h * (1. + 1e-10) {
                target
            } else {
                (a.ln() + h).exp()
            };
            let actual = b.ln() - a.ln();
            let (before, dt, after) = bg.step_factors(a, b).map_err(err)?;
            let mut cells = state.gas.clone();
            let first_work = kick(&mut cells, &force[n * n..], before)?;
            let drift = match motion::advance(&state.mesh, &cells, dt, profile != "flow", ranks) {
                Ok(value) => value,
                Err(reason) => {
                    retries += 1;
                    if retries > 12 {
                        return Err(format!("step {step} at {a}, {reason}"));
                    }
                    h *= 0.5;
                    continue;
                }
            };
            let mut next = State {
                mesh: drift.mesh,
                gas: drift.cells,
                dm: drift_particles(&state.dm, &force[..n * n], before, dt)?,
            };
            // Recompute the force on the actual post-insertion mass distribution.
            let remap = if profile == "adaptive"
                && b == target
                && matches!(
                    epoch,
                    16 | 20 | 24 | 28 | 32 | 36 | 40 | 44 | 48 | 52 | 56 | 60 | 64 | 68
                ) {
                refine::adapt(&mut next, epoch, n * n, FG * bg.mean_density_today(), ranks)?
            } else {
                0.
            };
            let next_force = forces(&pm, &next)?;
            next.dm = drift_particles(&next.dm, &next_force[..n * n], after, 0.)?;
            work += first_work + kick(&mut next.gas, &next_force[n * n..], after)?;
            let q = primitives(&next.mesh, &next.gas)?;
            let pressure = q.iter().map(|p| p.pressure).fold(f64::INFINITY, f64::min);
            let peak =
                q.iter().map(|p| p.density).fold(0., f64::max) / (FG * bg.mean_density_today());
            let total = sums(&next);
            let mass = (total[0] / initial[0] - 1.)
                .abs()
                .max((total[1] / initial[1] - 1.).abs());
            let momentum = (total[2] - initial[2]).hypot(total[3] - initial[3])
                / ((initial[0] + initial[1]) * L);
            let energy = (total[4] - initial[4] - work).abs() / total[4].max(initial[4]);
            if ![mass, momentum, energy]
                .iter()
                .all(|v| v.is_finite() && *v <= 1e-9)
            {
                return Err(format!(
                    "budget at {b} mass {mass} momentum {momentum} energy {energy}"
                ));
            }
            step += 1;
            a = b;
            state = next;
            force = next_force;
            writeln!(ledger,"{step},{a},{},{},{},{},{},{},{mass},{momentum},{energy},{pressure},{peak},{retries}",
                state.gas.len(),drift.cfl,drift.gcl,remap,drift.free_rms,drift.relaxed_rms).map_err(err)?;
            if step % 25 == 0 {
                ledger.flush().map_err(err)?;
            }
            retries = 0;
            h = (h * 1.25).min(cap).min(actual * 0.68 / drift.cfl.max(1e-8));
        }
        agreed_frame(&mut out, &state, a, step, ranks)?;
        ledger.flush().map_err(err)?;
        if root {
            println!("epoch {epoch} step {step} a {a} cells {}", state.gas.len());
        }
    }
    if step == 0 {
        return Err("no epochs".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn uniform(mesh: &Mesh) -> Vec<Gas> {
        let q = Primitive {
            density: 1.0,
            velocity: [0.3, -0.6, 0.],
            pressure: 1.2,
            magnetic: [0.; 3],
        };
        mesh.cells
            .iter()
            .enumerate()
            .map(|(i, c)| Gas {
                parent: i,
                born: 0,
                u: eos().conservative(q).unwrap().map(|x| x * L * c.volume),
            })
            .collect()
    }

    #[test]
    fn lloyd_drifts_preserve_uniform_states_and_improve_centering() {
        let mesh = Mesh::lattice(12, 12, [L; 2], 0.2).unwrap();
        let gas = uniform(&mesh);
        let drift = motion::advance(&mesh, &gas, 0.18, true, None).unwrap();
        assert!(drift.relaxed_rms < drift.free_rms);
        assert!(drift.gcl < 1e-8);
        for p in primitives(&drift.mesh, &drift.cells).unwrap() {
            assert!((p.density - 1.).abs() < 1e-8);
            assert!((p.pressure - 1.2).abs() < 2e-8);
            assert!((p.velocity[1] + 0.6).abs() < 1e-10);
        }
        let plain = motion::advance(&mesh, &gas, 0.18, false, None).unwrap();
        assert_eq!(plain.free_rms, plain.relaxed_rms);
        assert!(motion::advance(&mesh, &gas, 8., true, None).is_err());
    }

    #[test]
    fn packet_and_direct_drift_agree_through_lloyd_correction() {
        let mesh = Mesh::lattice(12, 12, [L; 2], 0.2).unwrap();
        let mut gas = uniform(&mesh);
        for (i, c) in gas.iter_mut().enumerate() {
            c.u[1] += c.u[0] * 0.1 * (i as f64).sin();
        }
        let layout = mhd_parallel::layout::LocalLayout(std::num::NonZeroUsize::MIN);
        let reference = motion::advance(&mesh, &gas, 0.12, true, None).unwrap();
        let assembled = motion::advance(&mesh, &gas, 0.12, true, Some(&layout)).unwrap();
        assert_eq!(reference.mesh.generators, assembled.mesh.generators);
        assert_eq!(reference.gcl, assembled.gcl);
        assert_eq!(reference.cfl, assembled.cfl);
        for (a, b) in reference.cells.iter().zip(&assembled.cells) {
            assert_eq!(a.u, b.u);
        }
    }

    #[test]
    fn reciprocal_gas_and_dark_matter_kick_preserves_heat_and_total_momentum() {
        let mesh = Mesh::lattice(9, 9, [L; 2], 0.2).unwrap();
        let gas = uniform(&mesh);
        let p =
            ComovingParticle::from_canonical_momentum(id(1, 0), 1000., [0.07, 8.2, 0.], [0.; 3])
                .unwrap();
        let mut s = State {
            mesh,
            gas,
            dm: vec![p],
        };
        let force = forces(&ParticleMesh::planar(16, L).unwrap(), &s).unwrap();
        let initial = sums(&s);
        let work = kick(&mut s.gas, &force[1..], 0.01).unwrap();
        s.dm = drift_particles(&s.dm, &force[..1], 0.01, 0.).unwrap();
        assert!(s.dm[0].canonical_momentum()[0].abs() > 1e-9);
        let end = sums(&s);
        for k in 2..4 {
            assert!((initial[k] - end[k]).abs() < 1e-8);
        }
        assert!((end[4] - initial[4] - work).abs() < 1e-8);
        for p in primitives(&s.mesh, &s.gas).unwrap() {
            assert!((p.pressure - 1.2).abs() < 1e-12);
        }
    }
}
