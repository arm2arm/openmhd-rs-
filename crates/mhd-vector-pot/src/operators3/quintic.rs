//! Static cardinal quintic interpolation of the point potential, integrated on
//! the actual shared polygons. Only for one point per periodic lattice bin.
use super::{cross, dot, shared_face::accumulate_face_potential, sub};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, Vec3,
        fit::FitError3,
        operator_mesh::{OperatorFace3, OperatorMesh3},
    },
};

type Result<T> = std::result::Result<T, FitError3>;

/// The fluctuating magnetic field and the potential used for each paired
/// Stokes exchange. Face means omit the common gauge sample.
pub struct QuinticCurl3 {
    pub field: Vec<Vec3>,
    pub face_means: Vec<Vec3>,
    pub corrections: usize,
    pub relative_residual: f64,
}

fn plus(a: Vec3, t: f64, b: Vec3) -> Vec3 {
    std::array::from_fn(|k| a[k] + t * b[k])
}

fn max_norm(rows: &[Vec3]) -> Result<f64> {
    let mut norm = 0_f64;
    for &v in rows.iter().flatten() {
        if !v.is_finite() {
            return Err(FitError3::NonFinite);
        }
        norm = norm.max(v.abs());
    }
    Ok(norm)
}

// Uniform B-splines on [0,1), in order of centres -2,-1,...,3.
// The recurrence avoids subtracting nearly equal fifth powers at a knot.
fn weights(t: f64) -> [f64; 6] {
    let mut w = [0.; 6];
    w[0] = 1.;
    for degree in 1..=5 {
        let mut saved = 0.;
        for (r, value) in w[..degree].iter_mut().enumerate() {
            let term = *value / degree as f64;
            *value = saved + ((r + 1) as f64 - t) * term;
            saved = ((degree - 1 - r) as f64 + t) * term;
        }
        w[degree] = saved;
    }
    w
}

struct Row {
    indices: [[usize; 6]; 3],
    values: [[f64; 6]; 3],
}

impl Row {
    // All coordinates here are in knot units, with the half-cell shift removed.
    fn new(x: Vec3, n: usize) -> Self {
        let base = x.map(f64::floor);
        let strides = [n * n, n, 1];
        let indices = std::array::from_fn(|k| {
            std::array::from_fn(|j| {
                (base[k] as i64 + j as i64 - 2).rem_euclid(n as i64) as usize * strides[k]
            })
        });
        Self {
            indices,
            values: sub(x, base).map(weights),
        }
    }

    fn apply(&self, coeff: &[Vec3]) -> Vec3 {
        let mut value = [0.; 3];
        for (&i, &wi) in self.indices[0].iter().zip(&self.values[0]) {
            for (&j, &wj) in self.indices[1].iter().zip(&self.values[1]) {
                let mut line = [0.; 3];
                for (&k, &wk) in self.indices[2].iter().zip(&self.values[2]) {
                    line = plus(line, wk, coeff[i + j + k]);
                }
                value = plus(value, wi * wj, line);
            }
        }
        value
    }
}

// One row of the inverse circulant. The smallest Fourier eigenvalue
// of the five nonzero knot samples is 16/120. No wave data enter here.
fn inverse_row(n: usize) -> Vec<f64> {
    (0..n)
        .map(|d| {
            (0..n)
                .map(|j| {
                    let angle = std::f64::consts::TAU * j as f64 / n as f64;
                    let symbol = (66. + 52. * angle.cos() + 2. * (2. * angle).cos()) / 120.;
                    (angle * d as f64).cos() / symbol
                })
                .sum::<f64>()
                / n as f64
        })
        .collect()
}

fn inverse(row: &[f64], mut rhs: Vec<Vec3>) -> Vec<Vec3> {
    let n = row.len();
    for stride in [1, n, n * n] {
        rhs = parallel::map(rhs.len(), |i| {
            let start = i - (i / stride % n) * stride;
            let mut v = [0.; 3];
            for (shift, &weight) in row.iter().enumerate() {
                let j = (i / stride + shift) % n;
                v = plus(v, weight, rhs[start + j * stride]);
            }
            v
        });
    }
    rhs
}

struct Spline {
    n: usize,
    coeff: Vec<Vec3>,
    corrections: usize,
    residual: f64,
}

impl Spline {
    fn fit(n: usize, points: &[Vec3], samples: &[Vec3]) -> Result<Self> {
        if !(8..=32).contains(&n) || samples.len() != n.pow(3) || points.len() != samples.len() {
            return Err(FitError3::InvalidSample);
        }
        max_norm(points)?;
        let mut grid = Vec::with_capacity(points.len());
        grid.resize_with(points.len(), || None);
        let gauge = samples[0];
        for (&x, &a) in points.iter().zip(samples) {
            let scaled = x.map(|p| p.rem_euclid(1.) * n as f64);
            let [i, j, k] = scaled.map(|p| (p.floor() as usize) % n);
            let slot = (i * n + j) * n + k;
            let basis = Row::new(scaled.map(|p| p - 0.5), n);
            if grid[slot].replace((basis, sub(a, gauge))).is_some() {
                return Err(FitError3::DuplicateSample);
            }
        }
        let (rows, data): (Vec<_>, Vec<_>) = grid
            .into_iter()
            .collect::<Option<Vec<_>>>()
            .ok_or(FitError3::MissingNeighbour)?
            .into_iter()
            .unzip();
        let scale = max_norm(&data)?;
        let preconditioner = inverse_row(n);
        let mut coeff = inverse(&preconditioner, data.clone());
        for corrections in 0..=80 {
            let error = parallel::map(rows.len(), |i| sub(data[i], rows[i].apply(&coeff)));
            let norm = max_norm(&error)?;
            if norm <= 5e-13 * scale {
                return Ok(Self {
                    n,
                    coeff,
                    corrections,
                    residual: if scale == 0. { 0. } else { norm / scale },
                });
            }
            if corrections < 80 {
                for (a, change) in coeff.iter_mut().zip(inverse(&preconditioner, error)) {
                    *a = plus(*a, 1., change);
                }
            }
        }
        Err(FitError3::IllConditioned)
    }

    fn sample(&self, x: Vec3) -> Vec3 {
        Row::new(x, self.n).apply(&self.coeff)
    }
}

// Map the open Gauss–Legendre nodes on [-1,1] to [0,1] below.
const U: [(f64, f64); 9] = [
    (-0.968_160_239_507_626_1, 0.081_274_388_361_574_41),
    (-0.836_031_107_326_635_8, 0.180_648_160_694_857_4),
    (-0.613_371_432_700_590_4, 0.260_610_696_402_935_44),
    (-0.324_253_423_403_808_9, 0.312_347_077_040_002_86),
    (0., 0.330_239_355_001_259_8),
    (0.324_253_423_403_808_9, 0.312_347_077_040_002_86),
    (0.613_371_432_700_590_4, 0.260_610_696_402_935_44),
    (0.836_031_107_326_635_8, 0.180_648_160_694_857_4),
    (0.968_160_239_507_626_1, 0.081_274_388_361_574_41),
];
const V: [(f64, f64); 8] = [
    (-0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
    (-0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
    (-0.525_532_409_916_329, 0.313_706_645_877_887_3),
    (-0.183_434_642_495_649_8, 0.362_683_783_378_362),
    (0.183_434_642_495_649_8, 0.362_683_783_378_362),
    (0.525_532_409_916_329, 0.313_706_645_877_887_3),
    (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
    (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
];

fn triangle(a: Vec3, b: Vec3, c: Vec3, sample: impl Fn(Vec3) -> Vec3) -> Vec3 {
    let mut total = [0.; 3];
    for (node, wu) in U {
        let u = (1. + node) / 2.;
        let base = plus(a, u, sub(b, a));
        for (t, wv) in V {
            let v = (1. - u) * (1. + t) / 2.;
            let value = sample(plus(base, v, sub(c, a)));
            total = plus(total, (1. - u) * wu * wv / 2., value);
        }
    }
    total
}

fn pairs(polygon: &[Vec3]) -> impl Iterator<Item = (Vec3, Vec3)> + '_ {
    polygon
        .iter()
        .copied()
        .zip(polygon.iter().copied().cycle().skip(1))
}

// Clip in the lifted local chart. Vertices on the cutting plane are
// shared, and a polygon lying entirely on the plane is integrated once.
fn split(poly: Vec<Vec3>, axis: usize, level: f64, pieces: &mut Vec<Vec<Vec3>>) {
    if !poly.iter().any(|p| p[axis] < level) || !poly.iter().any(|p| p[axis] > level) {
        pieces.push(poly);
        return;
    }
    let mut low = Vec::new();
    let mut high = Vec::new();
    for (a, b) in pairs(&poly) {
        let x = a[axis] - level;
        let y = b[axis] - level;
        if x <= 0. {
            low.push(a);
        }
        if x >= 0. {
            high.push(a);
        }
        if (x < 0. && y > 0.) || (x > 0. && y < 0.) {
            let mut p = plus(a, x / (x - y), sub(b, a));
            p[axis] = level;
            low.push(p);
            high.push(p);
        }
    }
    pieces.extend([low, high]);
}

fn face_mean(spline: &Spline, face: OperatorFace3, ring: &[Vec3]) -> Result<Vec3> {
    let n = spline.n as f64;
    let origin = face.centroid.map(|p| p.rem_euclid(1.) * n - 0.5);
    if ring.len() < 3 || max_norm(ring)? >= 0.5 {
        return Err(FitError3::InvalidSample);
    }
    let mut area = 0.;
    let mut center = [0.; 3];
    let mut turn = 0.;
    for (a, b) in pairs(ring) {
        let wedge = dot(cross(a, b), face.normal);
        if wedge <= 0. || dot(a, face.normal).abs() > 1e-11 {
            return Err(FitError3::InvalidSample);
        }
        area += wedge / 2.;
        center = plus(center, wedge / 6., plus(a, 1., b));
        turn += wedge.atan2(dot(a, b));
    }
    if (area - face.area).abs() > 2e-9 * face.area
        || max_norm(&[center])? > area * 1e-10
        || (turn - std::f64::consts::TAU).abs() > 1e-8
    {
        return Err(FitError3::InvalidSample);
    }
    let mut pieces = vec![ring.to_vec()];
    for (axis, offset) in origin.into_iter().enumerate() {
        let coords = ring.iter().map(|x| offset + n * x[axis]);
        let lo = coords.clone().fold(f64::INFINITY, f64::min).floor() as i32;
        let hi = coords.fold(f64::NEG_INFINITY, f64::max).ceil() as i32;
        for knot in lo + 1..hi {
            for p in std::mem::take(&mut pieces) {
                split(p, axis, (f64::from(knot) - offset) / n, &mut pieces);
            }
        }
    }
    let mut integral = [0.; 3];
    let mut covered = 0.;
    for p in pieces {
        let &a = p.first().ok_or(FitError3::InvalidSample)?;
        for bc in p[1..].windows(2) {
            let (b, c) = (bc[0], bc[1]);
            let w = 0.5 * dot(cross(sub(b, a), sub(c, a)), face.normal);
            if w < -64. * f64::EPSILON * area {
                return Err(FitError3::InvalidSample);
            }
            if w <= 0. {
                continue;
            }
            let mean = triangle(a, b, c, |x| spline.sample(plus(origin, n, x)));
            integral = plus(integral, w, mean);
            covered += w;
        }
    }
    if (area - covered).abs() > 1e-11 * area {
        return Err(FitError3::InvalidSample);
    }
    Ok(integral.map(|v| v / covered))
}

/// Static periodic reference for unit boxes with N^3 centroid samples.
/// Supply a convex CCW polygon in offsets from each left face centroid.
/// Duplicate lattice bins or an unresolved collocation solve reject the map.
/// The returned cell averages omit the prescribed uniform magnetic field.
pub fn periodic_quintic_curl(
    mesh: &OperatorMesh3,
    n: usize,
    rings: &[Vec<Vec3>],
    samples: &[Vec3],
) -> Result<QuinticCurl3> {
    let domain = mesh.domain();
    if domain.boundary != Boundary3::Periodic || domain.anchor != [0.; 3] || domain.width != [1.; 3]
    {
        return Err(FitError3::UnsupportedBoundary);
    }
    if rings.len() != mesh.face_count() || mesh.cell_count() != samples.len() {
        return Err(FitError3::InvalidSample);
    }
    let points: Vec<_> = mesh.cell_metrics().map(|c| c.centroid).collect();
    let spline = Spline::fit(n, &points, samples)?;
    let face_means = parallel::map(mesh.face_count(), |i| {
        face_mean(&spline, mesh.face_at(i), &rings[i])
    })
    .into_iter()
    .collect::<Result<Vec<_>>>()?;
    max_norm(&face_means)?;
    let field = accumulate_face_potential(mesh, face_means.clone())?;
    Ok(QuinticCurl3 {
        field,
        face_means,
        corrections: spline.corrections,
        relative_residual: spline.residual,
    })
}

#[cfg(test)]
mod tests;
