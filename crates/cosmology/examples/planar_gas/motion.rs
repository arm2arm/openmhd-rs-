//! Hydro-only ALE drift in supercomoving time. One shared flux per old face.
use super::*;
use mhd_core::{FaceCompletion, RiemannSolver, riemann_with_solver};
use moving_mesh::{
    dot,
    rank::{Entities, MeshRanks, scheduled_rows},
};

pub(super) fn relative(p: Vec2, q: Vec2) -> Vec2 {
    std::array::from_fn(|k| {
        let d = p[k] - q[k];
        d - L * (d / L).round()
    })
}

pub(super) fn rms(mesh: &Mesh) -> f64 {
    let squared: f64 = mesh
        .cells
        .iter()
        .zip(&mesh.generators)
        .map(|(c, &p)| {
            let d = relative(c.centroid, p);
            dot(d, d) / c.volume
        })
        .sum();
    (squared / mesh.cells.len() as f64).sqrt()
}

fn predict(
    mesh: &Mesh,
    gas: &[Primitive],
    dt: f64,
    lloyd: bool,
    ranks: Ranks<'_>,
) -> Result<(Mesh, f64)> {
    let advected = mesh
        .generators
        .iter()
        .zip(gas)
        .map(|(p, q)| std::array::from_fn(|k| p[k] + dt * q.velocity[k]))
        .collect();
    let trial = geometry(advected, ranks)?;
    let before = rms(&trial);
    if !lloyd {
        return Ok((trial, before));
    }
    // One simultaneous Lloyd iteration at the fluid-advected endpoints.
    // The correction speed is bounded relative to the advected site.
    let sites = trial
        .cells
        .iter()
        .zip(&trial.generators)
        .zip(gas)
        .map(|((c, &p), q)| {
            let d = relative(c.centroid, p);
            let limit = 0.5 * dt * (GAMMA * q.pressure / q.density).sqrt();
            let factor = (limit / dot(d, d).sqrt().max(f64::MIN_POSITIVE)).min(1.0);
            std::array::from_fn(|k| p[k] + factor * d[k])
        })
        .collect();
    Ok((geometry(sites, ranks)?, before))
}

struct Sweep {
    left: usize,
    right: usize,
    weight: f64,
    area: f64,
}

fn inner(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

// Correct the analytic initial face speeds for changes in shape and topology.
// Solve the periodic graph Laplacian B W B^T p = ΔV - B A. The correction
// W B^T p adds a single signed swept area per face. W is face length / separation.
fn sweeps(mesh: &Mesh, next: &Mesh) -> Result<(Vec<Sweep>, f64)> {
    let n = mesh.cells.len();
    let delta: Vec<_> = mesh
        .generators
        .iter()
        .zip(&next.generators)
        .map(|(&x, &y)| relative(y, x))
        .collect();
    let mut residual: Vec<_> = next
        .cells
        .iter()
        .zip(&mesh.cells)
        .map(|(b, a)| b.volume - a.volume)
        .collect();
    let mut diagonal = vec![0.0; n];
    let mut edges = Vec::with_capacity(mesh.faces.len());
    for face in &mesh.faces {
        let (i, j) = (face.left, face.right);
        let sep: Vec2 = std::array::from_fn(|k| {
            mesh.generators[j][k] + L * f64::from(face.image[k]) - mesh.generators[i][k]
        });
        let offset =
            std::array::from_fn(|k| face.centroid[k] - mesh.generators[i][k] - 0.5 * sep[k]);
        let diff = std::array::from_fn(|k| delta[i][k] - delta[j][k]);
        let distance = dot(sep, sep).sqrt();
        let weight = face.area / distance;
        let area = face.area
            * (0.5 * (dot(delta[i], face.normal) + dot(delta[j], face.normal))
                + dot(diff, offset) / distance);
        residual[i] -= area;
        residual[j] += area;
        diagonal[i] += weight;
        diagonal[j] += weight;
        edges.push(Sweep {
            left: i,
            right: j,
            weight,
            area,
        });
    }
    let mean = residual.iter().sum::<f64>() / n as f64;
    residual.iter_mut().for_each(|x| *x -= mean);
    let mut x = vec![0.0; n];
    let mut d: Vec<_> = residual.iter().zip(&diagonal).map(|(v, s)| v / s).collect();
    let mut rz = inner(&residual, &d);
    let mut action = vec![0.0; n];
    for _ in 0..768 {
        if residual
            .iter()
            .zip(&next.cells)
            .all(|(r, c)| r.abs() <= 2e-10 * c.volume)
        {
            break;
        }
        action.fill(0.0);
        for e in &edges {
            let flux = e.weight * (d[e.left] - d[e.right]);
            action[e.left] += flux;
            action[e.right] -= flux;
        }
        let alpha = rz / inner(&d, &action);
        if !alpha.is_finite() || alpha <= 0. {
            return Err("singular area correction".into());
        }
        let mut next_rz = 0.0;
        for i in 0..n {
            x[i] += alpha * d[i];
            residual[i] -= alpha * action[i];
            next_rz += residual[i] * residual[i] / diagonal[i];
        }
        let beta = next_rz / rz;
        for i in 0..n {
            d[i] = residual[i] / diagonal[i] + beta * d[i];
        }
        rz = next_rz;
    }
    let mut measured: Vec<_> = mesh.cells.iter().map(|c| c.volume).collect();
    for e in &mut edges {
        e.area += e.weight * (x[e.left] - x[e.right]);
        measured[e.left] += e.area;
        measured[e.right] -= e.area;
    }
    let mut worst = 0_f64;
    for (area, c) in measured.iter().zip(&next.cells) {
        let error = (area / c.volume - 1.).abs();
        if !error.is_finite() || error > 1e-8 {
            return Err(format!("swept area residual {error}"));
        }
        worst = worst.max(error);
    }
    Ok((edges, worst))
}

pub(super) struct Drift {
    pub mesh: Mesh,
    pub cells: Vec<Gas>,
    pub free_rms: f64,
    pub relaxed_rms: f64,
    pub cfl: f64,
    pub gcl: f64,
}

pub(super) fn advance(
    mesh: &Mesh,
    cells: &[Gas],
    dt: f64,
    lloyd: bool,
    ranks: Ranks<'_>,
) -> Result<Drift> {
    let gas = primitives(mesh, cells)?;
    let (next, free_rms) = predict(mesh, &gas, dt, lloyd, ranks)?;
    let relaxed_rms = rms(&next);
    let (areas, gcl) = sweeps(mesh, &next)?;
    let mut updated = cells.to_vec();
    let mut speeds = vec![0.0; cells.len()];
    let plan = ranks
        .map(|layout| MeshRanks::new(mesh, layout))
        .transpose()?;
    let fluxes = scheduled_rows(mesh.faces.len(), plan.as_ref(), Entities::Faces, |k| {
        let face = &mesh.faces[k];
        let normal = [face.normal[0], face.normal[1], 0.];
        let speed = areas[k].area / (dt * face.area);
        let flux = riemann_with_solver(
            eos(),
            gas[face.left],
            gas[face.right],
            normal,
            normal.map(|x| x * speed),
            FaceCompletion::Intermediate,
            RiemannSolver::Hll,
        )?;
        let [m, x, y, z, e] = flux.fluid;
        Ok([m, x, y, z, e, flux.max_speed])
    })?;
    for (face, flux) in mesh.faces.iter().zip(fluxes) {
        let (i, j) = (face.left, face.right);
        let flux = flux?;
        for (k, &f) in flux[..5].iter().enumerate() {
            let amount = f * (dt * face.area * L);
            updated[i].u[k] -= amount;
            updated[j].u[k] += amount;
        }
        let rate = dt * face.area * flux[5];
        speeds[i] += rate;
        speeds[j] += rate;
    }
    let cfl = speeds
        .iter()
        .zip(&mesh.cells)
        .map(|(s, c)| s / c.volume)
        .fold(0., f64::max);
    if !cfl.is_finite() || cfl > 0.85 {
        return Err(format!("face Courant sum {cfl}"));
    }
    primitives(&next, &updated)?;
    Ok(Drift {
        mesh: next,
        cells: updated,
        free_rms,
        relaxed_rms,
        cfl,
        gcl,
    })
}
