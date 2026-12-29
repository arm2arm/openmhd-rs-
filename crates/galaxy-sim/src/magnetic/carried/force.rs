//! The force of the carried field on the gas.
//!
//! The momentum that passes through a face from left to right in a unit of time is
//! A (B²/2 n − B (B · n)): magnetic pressure and tension. B on the face is the mean of what
//! the fits of the two cells give at its centre. What one cell gets the other loses, so
//! the momentum of the gas is conserved.
//!
//! The force changes the momentum of the gas and the kinetic energy that belongs to it.
//! Heat stays. Half of the push comes before a step of the gas and half after it, with
//! the field and the mesh of that time. The field moves with the velocity in between,
//! which makes this a leapfrog for magnetic waves.
//!
//! This is for weak fields. The Riemann solver of the gas does not know the field, so
//! there is no dissipation in magnetic shocks beyond that of the gas.

use super::{Carried, Fits};
use crate::{
    gas::Gas,
    vector::{Vec3, add, dot, scale, shift, sub},
    voronoi::WALL,
};
use rayon::prelude::*;

/// The force on every cell and the longest safe step over the Courant number.
pub(crate) struct Pushes {
    pub forces: Vec<Vec3>,
    pub courant: f64,
}

/// Momentum through a face from left to right for each unit of area and time.
fn stress(b: Vec3, normal: Vec3) -> Vec3 {
    shift(scale(0.5 * dot(b, b), normal), -dot(b, normal), b)
}

/// The force on every cell from the field at each face, seen from the left cell.
fn forces(gas: &Gas, field: impl Fn(usize) -> Option<Vec3> + Sync) -> Vec<Vec3> {
    let through: Vec<_> = (0..gas.mesh.faces.len())
        .into_par_iter()
        .map(|index| {
            let face = &gas.mesh.faces[index];
            field(index).map_or([0.0; 3], |b| scale(face.area, stress(b, face.normal)))
        })
        .collect();
    (0..gas.len())
        .into_par_iter()
        .map(|cell| {
            let faces = gas.mesh.faces_of(cell).iter();
            faces.fold([0.0; 3], |sum, &index| {
                let left = gas.mesh.faces[index as usize].left as usize == cell;
                shift(sum, if left { -1.0 } else { 1.0 }, through[index as usize])
            })
        })
        .collect()
}

impl Carried {
    pub(crate) fn pushes(&self, gas: &Gas, fits: &Fits) -> Pushes {
        let at = |cell: usize, from_site: Vec3| {
            let offset = sub(from_site, gas.mesh.shapes[cell].center);
            fits[cell].as_ref().map(|fit| fit.field(offset))
        };
        let forces = forces(gas, |index| {
            let face = &gas.mesh.faces[index];
            // There is no field at a wall.
            if face.right == WALL {
                return None;
            }
            let left = at(face.left as usize, face.from_left);
            let right = at(face.right as usize, sub(face.from_left, face.offset));
            let none = [0.0; 3];
            (left.is_some() || right.is_some())
                .then(|| scale(0.5, add(left.unwrap_or(none), right.unwrap_or(none))))
        });
        let courant = (0..gas.len())
            .into_par_iter()
            .filter_map(|cell| {
                let b = fits[cell].as_ref()?.field([0.0; 3]);
                let density = gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
                let fast = gas.sound(cell).hypot((dot(b, b) / density).sqrt());
                Some(gas.thickness(cell) / fast)
            })
            .reduce(|| f64::INFINITY, f64::min);
        Pushes { forces, courant }
    }

    /// Lets the forces act for a time. The heat of the gas stays.
    pub(crate) fn push(&mut self, gas: &mut Gas, forces: &[Vec3], time: f64) {
        let work: Vec<f64> = gas
            .cells
            .par_iter_mut()
            .zip(forces)
            .map(|(cell, force)| {
                if *force == [0.0; 3] {
                    return 0.0;
                }
                let before = cell.energy;
                cell.kick(scale(time / cell.mass, *force));
                cell.energy - before
            })
            .collect();
        self.work += work.iter().sum::<f64>();
    }
}

#[cfg(test)]
mod tests;
