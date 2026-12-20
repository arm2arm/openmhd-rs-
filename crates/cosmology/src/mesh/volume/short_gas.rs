//! Reciprocal short binding of two constant-density periodic polyhedra.
//! Each cell translates rigidly for the force derivative.
mod edge;
mod primitive;

use super::{Error, ValidatedGeometry3, Vec3, VolumeCic, allocate, integrate, positive};
use crate::split::tree::ShortPotential;
use edge::Edge;
use mhd_core::dot;
use primitive::Primitive;
use std::array::from_fn;

/// Only gas–gas interactions. The energy includes half the same-cell
/// term, and the potential is the full mass derivative at fixed geometry.
#[derive(Debug, PartialEq)]
pub struct ShortGas {
    pub acceleration: Vec<Vec3>,
    pub potential: Vec<f64>,
    pub energy: f64,
    /// Work budget used, including the geometric search and quadrature.
    pub evaluations: usize,
}

fn sub(a: Vec3, b: Vec3) -> Vec3 {
    from_fn(|k| a[k] - b[k])
}
fn norm(x: Vec3) -> f64 {
    dot(x, x).sqrt()
}
fn add(a: &mut [f64; 4], b: [f64; 4]) {
    for (x, y) in a.iter_mut().zip(b) {
        *x += y;
    }
}

struct Work<'a> {
    kernel: Option<&'a Primitive>,
    floor: f64,
    panels: usize,
    left: usize,
}

impl Work<'_> {
    fn charge(&mut self, n: usize) -> Result<(), Error> {
        self.left = self.left.checked_sub(n).ok_or(Error::Allocation)?;
        Ok(())
    }
}

struct Shape {
    edges: Vec<Edge>,
    lo: Vec3,
    hi: Vec3,
}

impl Shape {
    fn new(g: &ValidatedGeometry3, i: usize, w: &mut Work<'_>) -> Result<Self, Error> {
        let count = integrate::faces(g, i)?
            .try_fold(0usize, |n, f| n.checked_add(f.vertices().len()))
            .ok_or(Error::Allocation)?;
        w.charge(count)?;
        let mut edges = Vec::new();
        edges
            .try_reserve_exact(count)
            .map_err(|_| Error::Allocation)?;
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        for f in integrate::faces(g, i)? {
            let mut a = f
                .vertices()
                .last()
                .ok_or(Error::Invalid("empty gas face"))?;
            for b in f.vertices() {
                for k in 0..3 {
                    lo[k] = lo[k].min(b[k]);
                    hi[k] = hi[k].max(b[k]);
                }
                edges.push(Edge::new(f.outward_normal(), a, b)?);
                a = b;
            }
        }
        Ok(Self { edges, lo, hi })
    }

    fn image(&self, b: &Self, offset: Vec3, w: &mut Work<'_>) -> Result<[f64; 4], Error> {
        w.charge(
            self.edges
                .len()
                .checked_mul(b.edges.len())
                .ok_or(Error::Allocation)?,
        )?;
        let mut total = [0.; 4];
        for x in &self.edges {
            for y in &b.edges {
                add(&mut total, edge::integrate(w, x, y, offset)?);
            }
        }
        if !total.iter().all(|v| v.is_finite()) {
            return Err(Error::Nonrepresentable("gas face integral"));
        }
        Ok(total)
    }

    fn periodic(
        &self,
        b: &Self,
        center: Vec3,
        length: f64,
        c: f64,
        w: &mut Work<'_>,
    ) -> Result<[f64; 4], Error> {
        let mut total = [0.; 4];
        // Each cell is inside the bisectors to its own images, so the
        // difference of its local coordinates and the other's spans
        // at most ±L. With c < L/2 only these 27 images can intersect.
        let nearest = center.map(|x| x - length * (x / length).round());
        for code in 0..27 {
            let offset = from_fn(|k| nearest[k] + length * ((code / [1, 3, 9][k] % 3) as f64 - 1.));
            let distance = norm(from_fn(|k| {
                (offset[k] + b.lo[k] - self.hi[k])
                    .max(self.lo[k] - offset[k] - b.hi[k])
                    .max(0.)
            }));
            if distance < c {
                add(&mut total, self.image(b, offset, w)?);
            }
        }
        Ok(total)
    }
}

impl VolumeCic<'_> {
    /// Fixed-volume short gas interaction for the matched Gaussian split.
    /// Replace the gas–gas term of the direct reference, keeping the other
    /// species separate. Each refinement bisects both edge quadratures.
    /// Count radial samples, edges, image tests, edge pairs and Gauss
    /// nodes before entering the integration pass. See SHORT_GAS.md.
    pub fn short_gas(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        gravity: f64,
        refinement: u32,
        max_evaluations: usize,
    ) -> Result<ShortGas, Error> {
        self.validate(geometry, masses)?;
        positive(gravity, "short gravity")?;
        let profile = self
            .mesh
            .split
            .as_ref()
            .ok_or(Error::Invalid("expected a Gaussian long map"))?
            .short_potential();
        let n = masses.len();
        let mut work = Work {
            kernel: None,
            floor: 2. * profile.knots[0],
            panels: 1usize.checked_shl(refinement).ok_or(Error::Allocation)?,
            left: max_evaluations,
        };
        let images = n
            .checked_add(1)
            .and_then(|m| n.checked_mul(m))
            .and_then(|x| (x / 2).checked_mul(27))
            .ok_or(Error::Allocation)?;
        work.charge(images)?;
        work.charge(primitive::SAMPLES)?;
        let mut shapes = Vec::new();
        shapes.try_reserve_exact(n).map_err(|_| Error::Allocation)?;
        for i in 0..n {
            shapes.push(Shape::new(geometry, i, &mut work)?);
        }
        let start = work.left;
        let cells = geometry.cells();
        let pair = |i: usize, j: usize, w: &mut Work<'_>| {
            let offset = sub(cells[j].generator.position, cells[i].generator.position);
            shapes[i].periodic(&shapes[j], offset, self.mesh.box_length, profile.cutoff, w)
        };
        // Plan without storing the quadratic set of edge pairs.
        for i in 0..n {
            for j in i..n {
                pair(i, j, &mut work)?;
            }
        }
        let evaluations = max_evaluations - work.left;
        let kernel = Primitive::new(&profile, 3. * self.mesh.cell_width)?;
        work.left = start - work.left;
        work.kernel = Some(&kernel);
        let mut potential = allocate(n, 0.)?;
        let mut acceleration = allocate(n, [0.; 3])?;
        let mut energy = 0.;
        for (i, &mi) in masses.iter().enumerate() {
            for (j, &mj) in masses.iter().enumerate().skip(i) {
                let [value, x, y, z] = pair(i, j, &mut work)?;
                let scale = gravity / cells[i].volume / cells[j].volume;
                let u = value * scale;
                potential[i] += mj * u;
                if i == j {
                    energy += 0.5 * mi * (mi * u);
                    continue;
                }
                potential[j] += mi * u;
                energy += mi * (mj * u);
                for (k, v) in [x, y, z].into_iter().enumerate() {
                    let force = mi * (mj * (v * scale));
                    acceleration[i][k] += force;
                    acceleration[j][k] -= force;
                }
            }
        }
        if !energy.is_finite() || !potential.iter().all(|v| v.is_finite()) {
            return Err(Error::Nonrepresentable("short gas binding"));
        }
        for (f, m) in acceleration.iter_mut().zip(masses) {
            for v in f {
                *v /= m;
                if !v.is_finite() {
                    return Err(Error::Nonrepresentable("short gas acceleration"));
                }
            }
        }
        debug_assert_eq!(work.left, 0);
        Ok(ShortGas {
            acceleration,
            potential,
            energy,
            evaluations,
        })
    }
}

#[cfg(test)]
pub(super) fn one_image(
    pm: &super::ParticleMesh,
    g: &ValidatedGeometry3,
    offset: Vec3,
    depth: usize,
) -> Result<([f64; 4], usize), Error> {
    let profile = pm.split.as_ref().unwrap().short_potential();
    let kernel = Primitive::new(&profile, 3. * pm.cell_width)?;
    let limit = 5_000_000;
    let mut w = Work {
        kernel: Some(&kernel),
        floor: 2. * profile.knots[0],
        panels: 1 << depth,
        left: limit,
    };
    let shape = Shape::new(g, 0, &mut w)?;
    let pair = shape.image(&shape, offset, &mut w)?;
    Ok((pair, limit - w.left))
}
