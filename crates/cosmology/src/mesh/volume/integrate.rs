//! Integrate a tensor product of three linear hats by taking a primitive
//! in x. Each oriented surface patch is split at the grid planes. Inside
//! one brick the integrand is quadratic in x and linear in y and z.
use super::{Error, ParticleMesh, ValidatedGeometry3, Vec3};
use crate::mesh::allocate;
use moving_mesh::three_d::OrientedFace3;
use std::array::from_fn;

const TOL: f64 = 1.0e-11;
type Index = [usize; 3];

pub(super) struct Bounds {
    generator: Vec3,
    first: [i64; 3],
    dims: Index,
    pub count: usize,
}

pub(super) fn faces(
    geometry: &ValidatedGeometry3,
    i: usize,
) -> Result<impl Iterator<Item = OrientedFace3<'_>>, Error> {
    let bad = |_| Error::Invalid("invalid geometry owner");
    geometry
        .oriented_faces(geometry.cell_ref(i).map_err(bad)?)
        .map_err(bad)
}

impl Bounds {
    pub fn new(
        geometry: &ValidatedGeometry3,
        i: usize,
        h: f64,
        offset: Vec3,
    ) -> Result<Self, Error> {
        let x: Vec3 = from_fn(|k| geometry.cells()[i].generator.position[k] - offset[k]);
        let mut first = [i64::MAX; 3];
        let mut last = [i64::MIN; 3];
        for face in faces(geometry, i)? {
            for p in face.vertices() {
                for k in 0..3 {
                    let u = (x[k] + p[k]) / h;
                    if !u.is_finite() || u.abs() > (1_u64 << 50) as f64 {
                        return Err(Error::Nonrepresentable("volume CIC coordinate"));
                    }
                    let node = u.floor() as i64;
                    first[k] = first[k].min(node);
                    last[k] = last[k].max(node + 1);
                }
            }
        }
        let dims = from_fn(|k| (last[k] - first[k] + 1) as usize);
        let count = dims
            .iter()
            .try_fold(1_usize, |n, &d| n.checked_mul(d))
            .ok_or(Error::Allocation)?;
        Ok(Self {
            generator: x,
            first,
            dims,
            count,
        })
    }

    pub fn integrate(
        &self,
        geometry: &ValidatedGeometry3,
        i: usize,
        mesh: &ParticleMesh,
    ) -> Result<Vec<(usize, f64)>, Error> {
        let cell = &geometry.cells()[i];
        let h = mesh.cell_width;
        let x = self.generator;
        let mut nodes = allocate(self.count, 0.)?;
        for face in faces(geometry, i)? {
            let polygon = face
                .vertices()
                .map(|p| from_fn(|k| (p[k] + x[k]) / h))
                .collect();
            for_bricks(polygon, 0, self.first, &mut |poly, base| {
                let [a, b, c] = from_fn(|k| (base[k] - self.first[k]) as usize);
                let [nx, ny, _] = self.dims;
                let integrals = integrate_patch(poly, base);
                for (corner, [full, lower, upper]) in integrals.into_iter().enumerate() {
                    let offset = nx * (b + corner % 2 + ny * (c + corner / 2));
                    let line = &mut nodes[offset..offset + nx];
                    for w in &mut line[..a] {
                        *w += full;
                    }
                    line[a] += lower;
                    line[a + 1] += upper;
                }
            });
        }
        let [nx, ny, _] = self.dims;
        let volume = cell.volume / h.powi(3);
        let mut entries = Vec::new();
        entries
            .try_reserve_exact(self.count)
            .map_err(|_| Error::Allocation)?;
        let mut sum = 0.;
        let mut moment = [0.; 3];
        let mut negative = 0.;
        for (j, integral) in nodes.into_iter().enumerate() {
            let w = integral / volume;
            if !w.is_finite() {
                return Err(Error::Nonrepresentable("volume CIC weight"));
            }
            if w <= 0. {
                negative -= w;
                continue;
            }
            let local = [j % nx, j / nx % ny, j / (nx * ny)];
            let n = mesh.side;
            let [a, b, c] = from_fn(|k| {
                let node = self.first[k] + local[k] as i64;
                moment[k] += w * ((node as f64 * h - x[k]) - cell.centroid_offset[k]) / h;
                node.rem_euclid(n as i64) as usize
            });
            sum += w;
            entries.push((a + n * (b + n * c), w));
        }
        // Check before normalizing or wrapping together different images.
        if negative > TOL
            || (sum - 1.).abs() > TOL
            || moment.iter().any(|u| !u.is_finite() || u.abs() > TOL)
        {
            return Err(Error::Nonrepresentable("volume CIC partition or centroid"));
        }
        entries.sort_unstable_by_key(|e| e.0);
        entries.dedup_by(|a, b| {
            if a.0 == b.0 {
                b.1 += a.1;
                true
            } else {
                false
            }
        });
        for (_, w) in &mut entries {
            *w /= sum;
        }
        entries.shrink_to_fit();
        Ok(entries)
    }
}

// Split a convex, oriented polygon without changing the order of its vertices.
// A polygon exactly on a plane belongs to a single slab.
fn for_bricks(
    mut p: Vec<Vec3>,
    axis: usize,
    mut base: [i64; 3],
    emit: &mut impl FnMut(&[Vec3], [i64; 3]),
) {
    if p.len() < 3 {
        return;
    }
    if axis == 3 {
        emit(&p, base);
        return;
    }
    let first = p.iter().map(|q| q[axis].floor() as i64).min().unwrap();
    let last = p.iter().map(|q| q[axis].floor() as i64).max().unwrap();
    for slab in first..last {
        let plane = (slab + 1) as f64;
        let mut below = Vec::with_capacity(p.len() + 1);
        let mut above = Vec::with_capacity(p.len() + 1);
        let mut a = *p.last().unwrap();
        for b in p {
            if (a[axis] < plane) != (b[axis] < plane) {
                let t = (plane - a[axis]) / (b[axis] - a[axis]);
                let mut cut =
                    from_fn(|k| ((1. - t) * a[k] + t * b[k]).clamp(a[k].min(b[k]), a[k].max(b[k])));
                cut[axis] = plane;
                below.push(cut);
                above.push(cut);
            }
            if b[axis] < plane {
                below.push(b);
            } else {
                above.push(b);
            }
            a = b;
        }
        base[axis] = slab;
        for_bricks(below, axis + 1, base, emit);
        p = above;
    }
    base[axis] = last;
    for_bricks(p, axis + 1, base, emit);
}

// For x in slab i+t, the hat primitive from -infinity is one for
// nodes below i, 1-(1-t)²/2 at i, t²/2 at i+1, and zero above.
// Integrate on a triangle via u=r, v=(1-r)s. The signed projected
// Jacobian supplies (1-r), so degree five per variable suffices.
fn integrate_patch(poly: &[Vec3], base: [i64; 3]) -> [[f64; 3]; 4] {
    let offset = (3_f64 / 5.).sqrt() / 2.;
    let rule = [
        (0.5 - offset, 5. / 18.),
        (0.5, 4. / 9.),
        (0.5 + offset, 5. / 18.),
    ];
    let mut result = [[0.; 3]; 4];
    let a = poly[0];
    for pair in poly[1..].windows(2) {
        let d: Vec3 = from_fn(|k| pair[0][k] - a[k]);
        let e: Vec3 = from_fn(|k| pair[1][k] - a[k]);
        let area = d[1] * e[2] - d[2] * e[1];
        if area == 0. {
            continue;
        }
        for (r, wr) in rule {
            for (s, ws) in rule {
                let [x, y, z] =
                    from_fn(|k| (a[k] - base[k] as f64) + r * d[k] + (1. - r) * s * e[k]);
                let scale = area * (1. - r) * wr * ws;
                let hats = [(1. - y) * (1. - z), y * (1. - z), (1. - y) * z, y * z];
                for (row, w) in result.iter_mut().zip(hats) {
                    let f = w * scale;
                    row[0] += f;
                    row[1] += f * (1. - 0.5 * (1. - x).powi(2));
                    row[2] += f * 0.5 * x * x;
                }
            }
        }
    }
    result
}
