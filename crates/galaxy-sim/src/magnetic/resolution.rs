//! Independent, non-evolving interior diagnostic for the isolated seed.
//! No projection, time integrator or conducting-wall fit is selected here.
use super::{Potential, Toroidal};
use crate::{
    gas::{Gas, checked_gradients},
    system::System,
    vector::{Vec3, add, dot, norm, scale, sub},
    voronoi::WALL,
};
use rayon::prelude::*;

#[cfg(test)]
pub(crate) mod locations;
pub mod patch;
pub mod support;

/// Quadratic least squares in the centroid chart. The final three columns
/// carry the RHSs through each Householder reflection. This diagnostic
/// does not certify the interval QR or construct an adjoint for M2d.
pub fn interior_curl(points: &[(Vec3, Vec3)], h: f64) -> Result<Vec3, &'static str> {
    let solution = quadratic(points, h)?;
    let [dx, dy, dz] = [solution[1], solution[2], solution[3]];
    let curl = scale(1. / h, [dy[2] - dz[1], dz[0] - dx[2], dx[1] - dy[0]]);
    curl.iter()
        .all(|x| x.is_finite())
        .then_some(curl)
        .ok_or("nonfinite curl")
}

/// The fit itself, in units of `h`: the value, the three slopes, the second
/// derivatives xx, yy and zz, and the mixed ones xy, xz and yz.
pub(super) fn quadratic(points: &[(Vec3, Vec3)], h: f64) -> Result<[[f64; 3]; 10], &'static str> {
    weighted_quadratic(points, h, false)
}

/// The local variant downweights the outer part of the same stencil.
pub(super) fn weighted_quadratic(
    points: &[(Vec3, Vec3)],
    h: f64,
    local: bool,
) -> Result<[[f64; 3]; 10], &'static str> {
    if points.len() < 12 || !h.is_finite() || h <= 0.0 {
        return Err("insufficient quadratic support");
    }
    let mut m: Vec<_> = points
        .iter()
        .map(|&(offset, [a, b, c])| {
            let d = scale(1. / h, offset);
            let [x, y, z] = d;
            let radius = 1. + dot(d, d);
            let w = if local {
                1. / radius.powi(3)
            } else {
                1. / radius.sqrt().sqrt()
            };
            [
                1.,
                x,
                y,
                z,
                x * x / 2.,
                y * y / 2.,
                z * z / 2.,
                x * y,
                x * z,
                y * z,
                a,
                b,
                c,
            ]
            .map(|v| w * v)
        })
        .collect();
    for k in 0..10 {
        let length = m[k..].iter().map(|r| r[k] * r[k]).sum::<f64>().sqrt();
        if !(length.is_finite() && length > 1e-12) {
            return Err("rank-deficient quadratic stencil");
        }
        let diagonal = -length.copysign(m[k][k]);
        m[k][k] -= diagonal;
        let factor = -1. / (diagonal * m[k][k]);
        let mut projection = [0.; 13];
        for row in &m[k..] {
            for j in k + 1..13 {
                projection[j] += row[k] * row[j];
            }
        }
        for row in &mut m[k..] {
            let gain = factor * row[k];
            for j in k + 1..13 {
                row[j] -= gain * projection[j];
            }
        }
        m[k][k] = diagonal;
    }
    let mut solution = [[0.; 3]; 10];
    for k in (0..10).rev() {
        for j in 0..3 {
            let tail: f64 = (k + 1..10).map(|p| m[k][p] * solution[p][j]).sum();
            solution[k][j] = (m[k][10 + j] - tail) / m[k][k];
        }
    }
    Ok(solution)
}

/// Independent spatial checks of B. The first is a fresh linear fit,
/// the second is a surface flux with a single arithmetic face value.
/// Wall ghosts give an odd normal field and zero surface flux.
pub fn divergence(gas: &Gas, field: &[Vec3], i: usize) -> [f64; 2] {
    let b = field[i];
    let grads = checked_gradients(
        &gas.mesh,
        i,
        b,
        |j, _| field[j],
        |n| sub(b, scale(2. * dot(n, b), n)),
    );
    let mut flux = 0.;
    for &index in gas.mesh.faces_of(i) {
        let f = &gas.mesh.faces[index as usize];
        if f.right != WALL {
            let shared = add(field[f.left as usize], field[f.right as usize]);
            let sign = if f.left as usize == i { 1. } else { -1. };
            flux += sign * 0.5 * f.area * dot(shared, f.normal);
        }
    }
    [
        grads.map_or(f64::NAN, |g| g[0][0] + g[1][1] + g[2][2]),
        flux / gas.mesh.shapes[i].volume,
    ]
}

/// Which cells enter a fit.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Choice {
    /// Two rings of neighbours, up to four times the cube root of the volume away.
    Rings,
    /// For a flat cell also those up to 1.7 widths away along the layer and 2.5
    /// thicknesses across it. A lattice of columns has its diagonal neighbours at
    /// 1.41 widths. Without them the mixed derivative in the layer has no hold.
    Wide,
}

fn reconstruct(
    gas: &Gas,
    samples: &[Potential],
    i: usize,
    choice: Choice,
) -> Result<Vec3, &'static str> {
    let h = gas.mesh.shapes[i].volume.cbrt();
    let origin = gas.center(i);
    let (mut owners, wall) = rings(gas, i);
    if choice == Choice::Wide {
        beside(gas, i, &mut owners);
    }
    if owners.iter().all(|&j| samples[j].a == [0.; 3]) {
        return Ok([0.; 3]);
    }
    if wall {
        return Err("nonzero stencil reaches wall");
    }
    if owners.len() > 256 {
        return Err("stencil exceeds capacity");
    }
    owners.sort_unstable_by_key(|&j| samples[j].id);
    let points: Vec<_> = owners
        .iter()
        .map(|&j| (sub(gas.center(j), origin), samples[j].a))
        .collect();
    interior_curl(&points, h)
}

/// The cell and two rings of neighbours, up to four times the cube root of its volume
/// away, in ascending order. Also whether the cell touches a wall.
pub(super) fn rings(gas: &Gas, i: usize) -> (Vec<usize>, bool) {
    let h = gas.mesh.shapes[i].volume.cbrt();
    let mut owners = Vec::with_capacity(256);
    let mut wall = false;
    owners.push(i);
    let mut start = 0;
    for _ in 0..2 {
        let end = owners.len();
        for p in start..end {
            let j = owners[p];
            for &index in gas.mesh.faces_of(j) {
                let f = &gas.mesh.faces[index as usize];
                let other = if f.left as usize == j {
                    f.right
                } else {
                    f.left
                };
                if other == WALL {
                    wall |= j == i;
                } else {
                    owners.push(other as usize);
                }
            }
        }
        start = end;
    }
    let origin = gas.center(i);
    owners.sort_unstable();
    owners.dedup();
    let away = |j: usize| gas.domain.nearest_image(sub(gas.center(j), origin));
    owners.retain(|&j| norm(away(j)) <= 4. * h);
    (owners, wall)
}

/// Adds the cells of [`Choice::Wide`] around a flat cell. Four steps from cell to
/// cell lead to the diagonal columns and two layers up or down.
fn beside(gas: &Gas, i: usize, owners: &mut Vec<usize>) {
    let (across, thickness, width) = gas.widths(i);
    if thickness >= 0.5 * width {
        return;
    }
    let origin = gas.center(i);
    let inside = |j: usize| {
        let offset = sub(gas.center(j), origin);
        let normal: Vec3 = std::array::from_fn(|k| dot(across[k], offset));
        norm(normal) <= 2.5 * thickness && norm(sub(offset, normal)) <= 1.7 * width
    };
    let mut found = vec![i];
    let mut start = 0;
    for _ in 0..4 {
        let end = found.len();
        for p in start..end {
            let j = found[p];
            for &index in gas.mesh.faces_of(j) {
                let f = &gas.mesh.faces[index as usize];
                if f.right != WALL {
                    let [left, right] = [f.left, f.right].map(|cell| cell as usize);
                    let other = if left == j { right } else { left };
                    if !found.contains(&other) && inside(other) {
                        found.push(other);
                    }
                }
            }
        }
        start = end;
    }
    owners.extend(found);
    owners.sort_unstable();
    owners.dedup();
}

#[derive(Default, Debug)]
pub struct Diagnostics {
    pub magnitude: f64,
    pub energy: f64,
    pub peak: f64,
    pub max_ratio: f64,
    pub ambient_ratio: f64,
    pub ambient_energy: f64,
    pub divergence_l1: [f64; 2],
    pub divergence_max: [f64; 2],
}

fn measure(gas: &Gas, b: &[Vec3], peak: f64) -> Result<Diagnostics, &'static str> {
    measure_cells(gas, b, peak, &(0..gas.len()).collect::<Vec<_>>())
}

fn measure_cells(
    gas: &Gas,
    b: &[Vec3],
    peak: f64,
    cells: &[usize],
) -> Result<Diagnostics, &'static str> {
    let mut result = Diagnostics::default();
    let div: Vec<_> = cells.par_iter().map(|&i| divergence(gas, b, i)).collect();
    for (&i, gradient) in cells.iter().zip(div) {
        let field = b[i];
        let volume = gas.mesh.shapes[i].volume;
        let pressure = 0.5 * dot(field, field);
        let ratio = pressure / gas.primitive(i).pressure;
        if !ratio.is_finite() || gradient.iter().any(|d| !d.is_finite()) {
            return Err("nonfinite diagnostic");
        }
        result.magnitude += volume * norm(field);
        result.peak = result.peak.max(norm(field));
        result.energy += volume * pressure;
        result.max_ratio = result.max_ratio.max(ratio);
        if gas.cells[i].tracers[0] == 0. {
            result.ambient_energy += volume * pressure;
            result.ambient_ratio = result.ambient_ratio.max(ratio);
        }
        for (k, g) in gradient.into_iter().enumerate() {
            let d = volume.cbrt() * g.abs();
            result.divergence_l1[k] += volume * d;
            result.divergence_max[k] = result.divergence_max[k].max(d / peak);
        }
    }
    if !result.magnitude.is_finite() || result.magnitude <= 0. {
        return Err("empty or nonfinite field");
    }
    result.divergence_l1 = result.divergence_l1.map(|d| d / result.magnitude);
    Ok(result)
}

#[derive(Debug)]
pub struct Comparison {
    pub analytic: Diagnostics,
    pub reconstructed: Diagnostics,
    pub l1: f64,
    pub widths: f64,
    pub ring_cells: usize,
    pub failures: std::collections::BTreeMap<&'static str, usize>,
}

/// Probe frame zero without altering the input. Failed stencils are counted
/// and zeroed only to expose the remaining errors in a failed report.
pub fn compare(
    system: &System,
    seed: Toroidal,
    samples: &[Potential],
) -> Result<Comparison, &'static str> {
    compare_with(system, seed, samples, Choice::Rings)
}

/// The same with a given choice of the cells in a fit.
pub fn compare_with(
    system: &System,
    seed: Toroidal,
    samples: &[Potential],
    choice: Choice,
) -> Result<Comparison, &'static str> {
    let gas = &system.gas;
    if system.time != 0.
        || system.steps != 0
        || gas.domain.periodic != [false; 3]
        || samples.len() != gas.len()
        || system.names.len() != gas.len()
        || samples.iter().zip(&system.names).any(|(s, &name)| {
            s.id.entity().namespace() != 1
                || s.id.entity().counter() != name
                || s.a.iter().any(|x| !x.is_finite())
                || s.phi != 0.
        })
    {
        return Err("expected the matched initial potential in real cell order");
    }
    let mid = scale(0.5, gas.domain.width);
    let expected: Vec<_> = (0..gas.len())
        .map(|i| seed.at(sub(gas.center(i), mid)).1)
        .collect();
    let fit: Vec<_> = (0..gas.len())
        .into_par_iter()
        .map(|i| reconstruct(gas, samples, i, choice))
        .collect();
    let mut failures = std::collections::BTreeMap::new();
    let fitted: Vec<_> = fit
        .into_iter()
        .map(|v| {
            v.unwrap_or_else(|e| {
                *failures.entry(e).or_default() += 1;
                [0.; 3]
            })
        })
        .collect();
    let mut widths = Vec::new();
    let mut error = 0.;
    for (i, &b) in expected.iter().enumerate() {
        let [x, y, z] = sub(gas.center(i), mid);
        let r = x.hypot(y);
        let v = gas.mesh.shapes[i].volume;
        error += v * norm(sub(b, fitted[i]));
        if (6.6..=7.1).contains(&r) && gas.cells[i].tracers[0] > 0. {
            let half = seed.height * (1. - (r / seed.radius).powi(2)).max(0.).sqrt();
            if z.abs() < half {
                widths.push(2. * half / v.cbrt());
            }
        }
    }
    widths.sort_by(f64::total_cmp);
    let n = widths.len();
    if n == 0 {
        return Err("no disc sample in the peak annulus");
    }
    let peak = norm(seed.at([seed.radius / 3.0_f64.powf(0.25), 0., 0.]).1);
    let analytic = measure(gas, &expected, peak)?;
    let reconstructed = measure(gas, &fitted, peak)?;
    Ok(Comparison {
        l1: error / analytic.magnitude,
        widths: 0.5 * (widths[n / 2] + widths[(n - 1) / 2]),
        ring_cells: n,
        failures,
        analytic,
        reconstructed,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gas::{Motion, Primitive, TRACERS};
    use crate::voronoi::Domain;
    use galaxy_types::{CellId, EntityId};

    /// Columns of cells 25 times as wide as thick. Four times the cube root of the
    /// volume is 1.37 widths and ends before the diagonal neighbours.
    #[test]
    fn flat_cells_keep_their_diagonal_neighbours() {
        let sites: Vec<Vec3> = (0..6 * 6 * 150)
            .map(|i| {
                let at = |k: usize, n: f64| (k as f64 + 0.5) / n;
                [at(i % 6, 6.), at(i / 6 % 6, 6.), at(i / 36, 150.)]
            })
            .collect();
        let gas = Gas::new(
            Domain::cube(1., false),
            5. / 3.,
            Motion::Fixed,
            sites,
            |_| Primitive {
                density: 1.,
                velocity: [0.; 3],
                pressure: 1.,
                tracers: [0.; TRACERS],
            },
        )
        .unwrap();
        // a_z = x y + x² + z gives B = (x, -y - 2 x, 0).
        let samples: Vec<_> = (0..gas.len())
            .map(|i| {
                let [x, y, z] = gas.center(i);
                Potential {
                    id: CellId::new(EntityId::new(1, i as u64)),
                    a: [0., 0., x * y + x * x + z],
                    phi: 0.,
                }
            })
            .collect();
        let i = 2 + 6 * 3 + 36 * 75;
        let [x, y, _] = gas.center(i);
        assert!(reconstruct(&gas, &samples, i, Choice::Rings).is_err());
        let b = reconstruct(&gas, &samples, i, Choice::Wide).unwrap();
        assert!(norm(sub(b, [x, -y - 2. * x, 0.])) < 1e-9, "{b:?}");
    }
}
