//! Direct periodic short sum for constant-density cells and point masses.
//! The sample cloud of each cell translates as a rigid body for this
//! derivative. Deformation and remap work are separate questions.
use super::{
    ComovingParticle, Error, ValidatedGeometry3, Vec3, VolumeCic, VolumeForces, VolumeInteractions,
    allocate, integrate, positive,
};
use crate::wrap;
use mhd_core::{cross, dot};
use std::array::from_fn;

/// The complete short correction for one fixed volume assignment.
/// The potential arrays are mass derivatives at fixed geometry.
#[derive(Debug, PartialEq)]
pub struct VolumeShort {
    pub interactions: VolumeInteractions,
    pub gas_potential: Vec<f64>,
    pub particle_potential: Vec<f64>,
    /// Gas quadrature sites plus the actual particles.
    pub sites: usize,
}

impl VolumeShort {
    pub fn energy(&self) -> f64 {
        let v = &self.interactions;
        v.gas_self + v.gas_particle + v.particle_pairs
    }
}

#[derive(Clone, Copy)]
struct Site {
    x: Vec3,
    weight: f64,
}

// Bisect the six edges. Split the middle octahedron along ab--cd.
// Each of the four corner and four middle tetrahedra has 1/8 the volume.
fn refine(out: &mut Vec<Site>, [a, b, c, d]: [Vec3; 4], weight: f64, depth: u32) {
    if depth == 0 {
        out.push(Site {
            x: from_fn(|k| 0.25 * (a[k] + b[k] + c[k] + d[k])),
            weight,
        });
        return;
    }
    let mid = |x: Vec3, y: Vec3| from_fn(|k| 0.5 * (x[k] + y[k]));
    let (ab, ac, ad) = (mid(a, b), mid(a, c), mid(a, d));
    let (bc, bd, cd) = (mid(b, c), mid(b, d), mid(c, d));
    for child in [
        [a, ab, ac, ad],
        [ab, b, bc, bd],
        [ac, bc, c, cd],
        [ad, bd, cd, d],
        [ab, cd, ac, ad],
        [ab, cd, ad, bd],
        [ab, cd, bd, bc],
        [ab, cd, bc, ac],
    ] {
        refine(out, child, weight / 8., depth - 1);
    }
}

fn cell_sites(
    g: &ValidatedGeometry3,
    i: usize,
    depth: u32,
    budget: usize,
) -> Result<Vec<Site>, Error> {
    let count = integrate::faces(g, i)?
        .try_fold(0usize, |n, f| n.checked_add(f.vertices().len()))
        .and_then(|n| n.checked_mul(8usize.checked_pow(depth)?))
        .filter(|&n| n <= budget)
        .ok_or(Error::Allocation)?;
    let mut row = Vec::new();
    row.try_reserve_exact(count)
        .map_err(|_| Error::Allocation)?;
    let cell = &g.cells()[i];
    for face in integrate::faces(g, i)? {
        let b = face.centroid_offset();
        let mut c = face
            .vertices()
            .last()
            .ok_or(Error::Invalid("empty gas face"))?;
        for d in face.vertices() {
            let weight = positive(dot(b, cross(c, d)) / (6. * cell.volume), "gas tetrahedron")?;
            refine(&mut row, [[0.; 3], b, c, d], weight, depth);
            c = d;
        }
    }
    let sum = row.iter().map(|s| s.weight).sum::<f64>();
    let length = g.domain().width[0];
    for (k, center) in cell.centroid_offset.into_iter().enumerate() {
        let moment = row
            .iter()
            .map(|s| s.weight * (s.x[k] - center))
            .sum::<f64>();
        if !sum.is_finite()
            || (sum - 1.).abs() > 1e-11
            || !moment.is_finite()
            || moment.abs() > 1e-11 * length
        {
            return Err(Error::Nonrepresentable("gas quadrature volume or centroid"));
        }
    }
    for s in &mut row {
        s.x = from_fn(|k| wrap(cell.generator.position[k] + s.x[k], length));
        s.weight /= sum;
    }
    Ok(row)
}

// Average a unit-mass interaction over both bodies. Inside one gas cell
// the two site orientations cancel in force but both enter the potential.
// The finite coincident-site value is part of the product quadrature.
fn average(
    pair: &impl Fn(Vec3, Vec3) -> Option<(Vec3, f64)>,
    left: &[Site],
    right: &[Site],
    same: bool,
) -> (Vec3, f64) {
    let mut force = [0.; 3];
    let mut potential = 0.;
    for (i, a) in left.iter().enumerate() {
        for (j, b) in right.iter().enumerate().skip(if same { i } else { 0 }) {
            if let Some((f, phi)) = pair(a.x, b.x) {
                let w = a.weight * b.weight;
                let multiplicity = if same && i != j { 2. } else { 1. };
                potential += multiplicity * w * phi;
                if !same {
                    for (v, x) in force.iter_mut().zip(f) {
                        *v += w * x;
                    }
                }
            }
        }
    }
    (force, potential)
}

impl VolumeCic<'_> {
    /// Direct periodic complement to `ParticleMesh::treepm_volume_long`.
    /// Includes point pairs once. Do not add a particle short tree as well.
    /// Each extra depth multiplies the gas sites by eight. The site limit
    /// includes particles. Storage is linear and work quadratic in sites.
    pub fn direct_short(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        depth: u32,
        max_sites: usize,
    ) -> Result<VolumeShort, Error> {
        self.validate(geometry, masses)?;
        positive(gravity, "short gravity")?;
        let split = self
            .mesh
            .split
            .as_ref()
            .ok_or(Error::Invalid("expected a Gaussian long map"))?;
        let pair = split.direct_pair(self.mesh.box_length);
        let gas = masses.len();
        let n = gas
            .checked_add(particles.len())
            .filter(|&n| n <= max_sites)
            .ok_or(Error::Allocation)?;
        let mut ids = std::collections::BTreeSet::new();
        for p in particles {
            if !ids.insert(p.id()) {
                return Err(Error::DuplicateParticle(p.id()));
            }
        }
        let mut rows = Vec::new();
        rows.try_reserve_exact(n).map_err(|_| Error::Allocation)?;
        let mut sites = particles.len();
        for i in 0..gas {
            let row = cell_sites(geometry, i, depth, max_sites - sites)?;
            sites += row.len();
            rows.push(row);
        }
        for p in particles {
            rows.push(vec![Site {
                x: p.position().map(|x| wrap(x, self.mesh.box_length)),
                weight: 1.,
            }]);
        }
        let mass = |i: usize| {
            if i < gas {
                masses[i]
            } else {
                particles[i - gas].mass()
            }
        };
        let mut potential = allocate(n, 0.)?;
        let mut forces = [allocate(n, [0.; 3])?, allocate(n, [0.; 3])?];
        let mut energy = [0.; 3];
        for i in 0..n {
            let a = usize::from(i >= gas);
            // Gas has an internal binding term. A single particle does not.
            for j in i + a..n {
                let b = usize::from(j >= gas);
                let (f, u) = average(&pair, &rows[i], &rows[j], i == j);
                let k = gravity * u;
                potential[i] += mass(j) * k;
                if i == j {
                    energy[0] += 0.5 * mass(i) * (mass(i) * k);
                    continue;
                }
                potential[j] += mass(i) * k;
                energy[a + b] += mass(i) * (mass(j) * k);
                for (d, v) in f.into_iter().enumerate() {
                    let force = mass(i) * (mass(j) * (gravity * v));
                    forces[b][i][d] += force;
                    forces[a][j][d] -= force;
                }
            }
        }
        for source in &mut forces {
            for (i, row) in source.iter_mut().enumerate() {
                for x in row {
                    *x /= mass(i);
                    if !x.is_finite() {
                        return Err(Error::Nonrepresentable("short acceleration"));
                    }
                }
            }
        }
        if !energy.iter().sum::<f64>().is_finite() || !potential.iter().all(|v| v.is_finite()) {
            return Err(Error::Nonrepresentable("short binding"));
        }
        let [from_gas, from_particles] = forces.map(|mut field| VolumeForces {
            particles: field.split_off(gas),
            gas: field,
        });
        Ok(VolumeShort {
            interactions: VolumeInteractions {
                from_gas,
                from_particles,
                gas_self: energy[0],
                gas_particle: energy[1],
                particle_pairs: energy[2],
            },
            particle_potential: potential.split_off(gas),
            gas_potential: potential,
            sites,
        })
    }
}
