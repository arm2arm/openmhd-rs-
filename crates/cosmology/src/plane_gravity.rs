//! Exact volume averages for the periodic, plane-symmetric reference.
//! The dark lattice supplies individual x coordinates. Its internal
//! three-dimensional forces and energy are handled separately.
use crate::{Error, positive};
use std::f64::consts::TAU;

/// Longitudinal acceleration and mass derivative of the comoving binding energy.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct PlaneField {
    pub acceleration: f64,
    pub potential: f64,
}

/// Gas contributions only. The two cross fields describe one interaction.
#[derive(Clone, Debug)]
pub struct PlaneGravity {
    pub gas_from_gas: Vec<PlaneField>,
    pub gas_from_particles: Vec<PlaneField>,
    pub particles_from_gas: Vec<PlaneField>,
    pub gas_self_energy: f64,
    pub cross_energy: f64,
}

// Potential, odd first primitive and even second primitive. With a
// mean-zero potential both primitives are periodic. The arbitrary additive
// constant in the second one cancels between interval endpoints.
#[derive(Clone, Copy)]
struct Kernel {
    p: f64,
    h: f64,
    j: f64,
}

fn kernel(separation: f64, radius: f64) -> Kernel {
    let s = separation - separation.round();
    let t = s.abs();
    let t2 = t * t;
    let moment = 9. / 40. * radius * radius;
    let y = t / radius;
    // dM/dq = q² [64 (1−q)₊³ − 32 (1−2q)₊³]. For b=Rq, integrate
    // (b−t)₊^k/b against this measure. On y<q<u substitution
    // q=y+(u−y)z gives the beta integrals B(k+1,4) and B(k+2,4).
    let mut tail = [0.; 3];
    for (u, coefficient) in [(1., 64.), (0.5, -256.)] {
        let w = u - y;
        if w > 0. {
            let f = coefficient * radius * w.powi(6);
            let d = radius * w;
            tail[0] += f * (y / 60. + w / 140.);
            tail[1] += f * d * (y / 140. + w / 280.);
            tail[2] += f * d * d * (y / 280. + w / 504.);
        }
    }
    let h = t2 / 2. - t2 * t / 3. - t / 6. + (moment * (1. - 2. * t) - tail[1]) / 6.;
    Kernel {
        p: TAU * (t - t2 - 1. / 6. - moment / 3. + tail[0] / 2.),
        h: if s == 0. || t == 0.5 {
            0.
        } else {
            TAU * s.signum() * h
        },
        j: TAU * (-t2 * (1. - t).powi(2) / 12. + moment * t * (1. - t) / 6. + tail[2] / 24.),
    }
}

struct Slab {
    left: f64,
    right: f64,
    mass: f64,
}

impl Slab {
    fn width(&self) -> f64 {
        self.right - self.left
    }

    fn point_average(&self, x: f64, radius: f64) -> PlaneField {
        let left = kernel(x - self.left, radius);
        let right = kernel(x - self.right, radius);
        PlaneField {
            acceleration: (left.p - right.p) / self.width(),
            potential: (left.h - right.h) / self.width(),
        }
    }

    fn slab_average(&self, source: &Self, radius: f64) -> PlaneField {
        let ll = kernel(source.left - self.left, radius);
        let lr = kernel(source.right - self.left, radius);
        let rl = kernel(source.left - self.right, radius);
        let rr = kernel(source.right - self.right, radius);
        let area = self.width() * source.width();
        PlaneField {
            acceleration: ((lr.h - ll.h) - (rr.h - rl.h)) / area,
            potential: ((lr.j - ll.j) - (rr.j - rl.j)) / area,
        }
    }
}

/// Compute periodic spline gravity involving a plane-symmetric gas in a cube.
///
/// `edges` gives one lifted period in increasing x order. Each slab
/// is uniform over its whole transverse section, with total mass
/// `masses[i]`. Each particle is (x, mass). Only the slab mean response
/// of the gas is returned. Assigning that mean to individual cells
/// requires transverse symmetry. All lengths are comoving. The spline
/// support radius is 2.8 times the supplied comoving softening.
///
/// The two energies include slab self binding but no particle-particle
/// terms. They use the zero-mean periodic Green function. Mass transfer
/// work uses the potentials on the same volumes. This direct reference
/// costs O(slabs² + slabs × particles) and endpoint differences lose
/// precision on very thin slabs.
pub fn periodic_plane_gravity(
    length: f64,
    gravity: f64,
    softening: f64,
    edges: &[f64],
    masses: &[f64],
    particles: &[(f64, f64)],
) -> Result<PlaneGravity, Error> {
    let length = positive(length, "plane box length")?;
    let phi = positive(gravity / length, "plane potential scale")?;
    let g = positive(phi / length, "plane field scale")?;
    let radius = positive(2.8 * softening / length, "plane spline radius")?;
    if radius >= 0.5
        || masses.is_empty()
        || edges.len() != masses.len() + 1
        || !edges.iter().all(|v| v.is_finite())
        || ((edges[masses.len()] - edges[0]) / length - 1.).abs() > 1e-13
    {
        return Err(Error::Invalid("periodic slab coverage or spline radius"));
    }
    let mut slabs = Vec::with_capacity(masses.len());
    for (pair, &mass) in edges.windows(2).zip(masses) {
        let slab = Slab {
            left: (pair[0] - edges[0]) / length,
            right: (pair[1] - edges[0]) / length,
            mass: positive(mass, "slab mass")?,
        };
        positive(slab.width(), "slab width")?;
        slabs.push(slab);
    }
    let mut gas = vec![PlaneField::default(); slabs.len()];
    let mut cross = vec![PlaneField::default(); slabs.len()];
    let mut dark = vec![PlaneField::default(); particles.len()];
    let mut gas_self_energy = 0.;
    let mut cross_energy = 0.;
    let offset = (edges[0] / length).rem_euclid(1.);
    for (i, a) in slabs.iter().enumerate() {
        let diagonal = phi * a.mass * a.slab_average(a, radius).potential;
        gas[i].potential += diagonal;
        gas_self_energy += 0.5 * a.mass * diagonal;
        for (j, b) in slabs[..i].iter().enumerate() {
            let f = a.slab_average(b, radius);
            let force = g * a.mass * b.mass * f.acceleration;
            gas[i].acceleration += force;
            gas[j].acceleration -= force;
            gas[i].potential += phi * b.mass * f.potential;
            gas[j].potential += phi * a.mass * f.potential;
            gas_self_energy += phi * a.mass * b.mass * f.potential;
        }
        for (j, &(x, m)) in particles.iter().enumerate() {
            if !(0. ..length).contains(&x) {
                return Err(Error::Invalid("particle coordinate for slab gravity"));
            }
            positive(m, "particle mass for slab gravity")?;
            let f = a.point_average(x / length - offset, radius);
            let force = g * a.mass * m * f.acceleration;
            cross[i].acceleration += force;
            dark[j].acceleration -= force;
            cross[i].potential += phi * m * f.potential;
            dark[j].potential += phi * a.mass * f.potential;
            cross_energy += phi * a.mass * m * f.potential;
        }
    }
    for (i, slab) in slabs.iter().enumerate() {
        gas[i].acceleration /= slab.mass;
        cross[i].acceleration /= slab.mass;
    }
    for (v, &(_, m)) in dark.iter_mut().zip(particles) {
        v.acceleration /= m;
    }
    if !gas_self_energy.is_finite()
        || !cross_energy.is_finite()
        || gas
            .iter()
            .chain(&cross)
            .chain(&dark)
            .any(|p| !p.potential.is_finite() || !p.acceleration.is_finite())
    {
        return Err(Error::Nonrepresentable("periodic slab field"));
    }
    Ok(PlaneGravity {
        gas_from_gas: gas,
        gas_from_particles: cross,
        particles_from_gas: dark,
        gas_self_energy,
        cross_energy,
    })
}

#[cfg(test)]
mod tests;
