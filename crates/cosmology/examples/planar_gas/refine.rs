//! Conservative, piecewise-constant insertion. No old generator is removed.
use super::*;
use motion::relative;
use moving_mesh::dot;

fn sub(a: Vec2, b: Vec2) -> Vec2 {
    [a[0] - b[0], a[1] - b[1]]
}

fn clip(points: &[Vec2], origin: Vec2, normal: Vec2) -> Vec<Vec2> {
    let mut result = Vec::with_capacity(points.len() + 1);
    for (i, &p) in points.iter().enumerate() {
        let q = points[(i + 1) % points.len()];
        let a = dot(sub(p, origin), normal);
        let b = dot(sub(q, origin), normal);
        if a <= 0. {
            result.push(p);
        }
        if (a < 0. && b > 0.) || (a > 0. && b < 0.) {
            let t = a / (a - b);
            result.push(std::array::from_fn(|k| p[k] + t * (q[k] - p[k])));
        }
    }
    result
}

fn area(points: &[Vec2]) -> f64 {
    if points.len() < 3 {
        return 0.;
    }
    let mut twice = 0.;
    for i in 1..points.len() - 1 {
        let a = sub(points[i], points[0]);
        let b = sub(points[i + 1], points[0]);
        twice += a[0] * b[1] - a[1] * b[0];
    }
    0.5 * twice
}

fn transfers(old: &Mesh, next: &Mesh, child: usize, parent: usize) -> Result<Vec<(usize, f64)>> {
    let site = next.generators[child];
    let polygon: Vec<_> = next
        .polygon(child)?
        .into_iter()
        .map(|p| sub(p, site))
        .collect();
    let radius = polygon.iter().map(|&p| dot(p, p)).fold(0., f64::max).sqrt();
    let shift = relative(old.generators[parent], site);
    // Any old owner of a point x in this child lies no farther from x
    // than the old parent. The triangle inequality gives this search bound.
    let bound = 2. * radius + dot(shift, shift).sqrt() + 1e-12 * L;
    if bound >= 0.5 * L {
        return Err("ambiguous remap image".into());
    }
    let mut pieces = Vec::new();
    for (i, &p) in old.generators.iter().enumerate() {
        let image = relative(p, site);
        if dot(image, image) > bound * bound {
            continue;
        }
        let c = &old.cells[i];
        let mut points = polygon.clone();
        let center: Vec2 = std::array::from_fn(|k| image[k] + (c.centroid[k] - p[k]));
        for &(f, sign) in &c.faces {
            let face = &old.faces[f];
            let d = old.displacement(face, i);
            points = clip(
                &points,
                std::array::from_fn(|k| center[k] + d[k]),
                face.normal.map(|x| sign * x),
            );
            if points.is_empty() {
                break;
            }
        }
        let overlap = area(&points);
        if !overlap.is_finite() || overlap < -1e-12 * c.volume {
            return Err("invalid intersection".into());
        }
        if overlap > 0. {
            pieces.push((i, overlap));
        }
    }
    Ok(pieces)
}

fn insert(
    mesh: &Mesh,
    gas: &[Gas],
    parents: &[usize],
    epoch: usize,
    ranks: Ranks<'_>,
) -> Result<(Mesh, Vec<Gas>, f64)> {
    let n = gas.len();
    let mut sites = mesh.generators.clone();
    let mut updated = gas.to_vec();
    for &i in parents {
        let origin = sites[i];
        let far = mesh
            .polygon(i)?
            .into_iter()
            .map(|p| sub(p, origin))
            .max_by(|&a, &b| dot(a, a).total_cmp(&dot(b, b)))
            .ok_or("no parent polygon")?;
        sites.push(std::array::from_fn(|k| origin[k] + 0.7 * far[k]));
        updated.push(Gas {
            u: [0.; 5],
            parent: i,
            born: epoch,
        });
    }
    let next = geometry(sites, ranks)?;
    let transfers =
        mhd_parallel::try_map(parents.len(), |i| transfers(mesh, &next, n + i, parents[i]))?;
    let mut areas: Vec<_> = mesh.cells.iter().map(|c| c.volume).collect();
    areas.resize(updated.len(), 0.);
    for (j, pieces) in transfers.iter().enumerate() {
        for &(i, overlap) in pieces {
            let fraction = overlap / mesh.cells[i].volume;
            areas[i] -= overlap;
            areas[n + j] += overlap;
            for k in 0..5 {
                let transfer = fraction * gas[i].u[k];
                updated[i].u[k] -= transfer;
                updated[n + j].u[k] += transfer;
            }
        }
    }
    let mut worst = 0_f64;
    for (a, c) in areas.iter().zip(&next.cells) {
        let error = (a / c.volume - 1.).abs();
        if !error.is_finite() || error > 1e-8 {
            return Err(format!("incomplete remap {error}"));
        }
        worst = worst.max(error);
    }
    primitives(&next, &updated)?;
    Ok((next, updated, worst))
}

pub(super) fn adapt(
    state: &mut State,
    epoch: usize,
    initial: usize,
    reference: f64,
    ranks: Ranks<'_>,
) -> Result<f64> {
    let gas = primitives(&state.mesh, &state.gas)?;
    let score = |i: usize| gas[i].density * state.gas[i].u[0];
    let mut eligible: Vec<_> = (0..gas.len())
        .filter(|&i| {
            gas[i].density > 4. * reference
                && state.gas[i].u[0] > 0.75 * reference * L.powi(3) / initial as f64
        })
        .collect();
    eligible.sort_by(|&i, &j| score(j).total_cmp(&score(i)).then(i.cmp(&j)));
    let mut blocked = vec![false; gas.len()];
    let mut parents = Vec::new();
    for i in eligible {
        if blocked[i] {
            continue;
        }
        parents.push(i);
        for &(f, _) in &state.mesh.cells[i].faces {
            let face = &state.mesh.faces[f];
            blocked[face.left] = true;
            blocked[face.right] = true;
        }
        if parents.len() >= (initial / 64).max(1) {
            break;
        }
    }
    if parents.is_empty() {
        return Ok(0.);
    }
    let (mesh, gas, error) = insert(&state.mesh, &state.gas, &parents, epoch, ranks)?;
    state.mesh = mesh;
    state.gas = gas;
    Ok(error)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn seam_and_interior_insertions_retain_every_integral() {
        let mesh = Mesh::lattice(12, 12, [L; 2], 0.19).unwrap();
        let gas: Vec<_> = mesh
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| Gas {
                u: [1., 0.3, -0.2, 0., 4.].map(|x| x * c.volume * L * (1. + i as f64 / 100.)),
                parent: i,
                born: 0,
            })
            .collect();
        let (next, cells, error) = insert(&mesh, &gas, &[0, 6, 78, 143], 4, None).unwrap();
        assert_eq!(next.cells.len(), 148);
        assert!(error < 1e-10);
        assert_eq!(cells[147].parent, 143);
        assert_eq!(cells[147].born, 4);
        for k in 0..5 {
            let sum = |cells: &[Gas]| cells.iter().map(|c| c.u[k]).sum::<f64>();
            assert!((sum(&gas) - sum(&cells)).abs() < 2e-14 * sum(&gas).abs().max(1.));
        }
    }
}
