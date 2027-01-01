//! The force of the carried field on the gas.
//!
//! The momentum that passes through a face from left to right in a unit of time is
//! A (B²/2 n − B (B · n)): magnetic pressure and tension. B on the face is the mean of what
//! the fits of the two cells give at its centre. What one cell gets the other loses, so
//! the momentum of the gas is conserved.
//!
//! The force changes the momentum of the gas and the kinetic energy that belongs to it.
//! Heat stays, except with [`super::heat`]. Half of the push comes before a step of the gas and half after it, with
//! the field and the mesh of that time. The field moves with the velocity in between,
//! which makes this a leapfrog for magnetic waves.
//!
//! In strong fields this is unstable, see [`super::damp`].
//!
//! This is for weak fields. The Riemann solver of the gas does not know the field, so
//! there is no dissipation in magnetic shocks beyond that of the gas.

use super::{Carried, Fits, damp::Signs, divided};
use crate::{
    gas::Gas,
    vector::{Vec3, add, dot, scale, shift, sub},
    voronoi::{Face, WALL},
};
use rayon::prelude::*;

/// The force on every cell and the longest safe step over the Courant number.
pub(crate) struct Pushes {
    pub forces: Vec<Vec3>,
    /// The field at every face.
    pub field: Vec<Vec3>,
    /// Momentum through a unit of every face from left to right in a unit of time.
    pub stress: Vec<Vec3>,
    /// Change of the potential of every cell in a unit of time by damping, or nothing.
    pub seep: Vec<Vec3>,
    pub courant: f64,
    pub signs: Signs,
}

/// Momentum through a face from left to right for each unit of area and time.
fn stress(b: Vec3, normal: Vec3) -> Vec3 {
    shift(scale(0.5 * dot(b, b), normal), -dot(b, normal), b)
}

/// The force on every cell from the momentum through each face.
fn forces(gas: &Gas, stress: &[Vec3]) -> Vec<Vec3> {
    let through: Vec<_> = (0..gas.mesh.faces.len())
        .into_par_iter()
        .map(|index| {
            let face = &gas.mesh.faces[index];
            scale(face.area, stress[index])
        })
        .collect();
    gas.rows(|cell| signed(gas, cell, &through))
}

fn signed(gas: &Gas, cell: usize, through: &[Vec3]) -> Vec3 {
    let faces = gas.mesh.faces_of(cell).iter();
    faces.fold([0.0; 3], |sum, &index| {
        let left = gas.mesh.faces[index as usize].left as usize == cell;
        shift(sum, if left { -1.0 } else { 1.0 }, through[index as usize])
    })
}

impl Carried {
    pub(crate) fn pushes(&self, gas: &Gas, fits: &Fits) -> Pushes {
        let at = |cell: usize, from_site: Vec3| {
            let offset = sub(from_site, gas.mesh.shapes[cell].center);
            fits[cell].as_ref().map(|fit| fit.field(offset))
        };
        let field = |face: &Face| {
            if face.right == WALL {
                return [0.0; 3];
            }
            let left = at(face.left as usize, face.from_left);
            let right = at(face.right as usize, sub(face.from_left, face.offset));
            let none = [0.0; 3];
            scale(0.5, add(left.unwrap_or(none), right.unwrap_or(none)))
        };
        let turns = self.damped.then(|| divided::turns(gas, fits));
        let flux = divided::faces(gas, |k| {
            let face = &gas.mesh.faces[k];
            let b = field(face);
            let mut s = stress(b, face.normal);
            let a = turns
                .as_ref()
                .map_or([0.; 3], |t| Self::damp_face(gas, fits, t, face, b, &mut s));
            [b[0], b[1], b[2], s[0], s[1], s[2], a[0], a[1], a[2]]
        });
        let field = flux.iter().map(|r| [r[0], r[1], r[2]]).collect();
        let stress: Vec<_> = flux.iter().map(|r| [r[3], r[4], r[5]]).collect();
        let seep = if self.damped {
            let across: Vec<_> = flux.iter().map(|r| [r[6], r[7], r[8]]).collect();
            gas.rows(|cell| {
                scale(
                    1.0 / gas.mesh.shapes[cell].volume,
                    signed(gas, cell, &across),
                )
            })
        } else {
            Vec::new()
        };
        drop(flux);
        let forces = forces(gas, &stress);
        let courant = gas
            .own()
            .into_par_iter()
            .filter_map(|cell| {
                let b = fits[cell].as_ref()?.field([0.0; 3]);
                let density = gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
                let fast = gas.sound(cell).hypot((dot(b, b) / density).sqrt());
                Some(gas.thickness(cell) / fast)
            })
            .reduce(|| f64::INFINITY, f64::min);
        let courant = -gas.most(-courant);
        Pushes {
            forces,
            field,
            stress,
            seep,
            courant,
            signs: Self::signs(gas, fits),
        }
    }

    /// Lets the forces act for a time. The heat of the gas stays. Returns the work on
    /// every cell.
    pub(crate) fn push(&mut self, gas: &mut Gas, forces: &[Vec3], time: f64) -> Vec<f64> {
        let own = gas.own();
        let mut work = vec![0.0; gas.len()];
        gas.cells[own.clone()]
            .par_iter_mut()
            .zip(&forces[own.clone()])
            .zip(&mut work[own.clone()])
            .for_each(|((cell, force), change)| {
                if *force == [0.0; 3] {
                    return;
                }
                let before = cell.energy;
                cell.kick(scale(time / cell.mass, *force));
                *change = cell.energy - before;
            });
        gas.refresh();
        let [total] = divided::totals(gas, [0.0], |[n]| {
            [work[own].iter().fold(n, |sum, x| sum + x)]
        });
        self.work += total;
        work
    }
}

#[cfg(test)]
pub(super) mod tests;
