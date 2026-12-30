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
//! This is for weak fields. The Riemann solver of the gas does not know the field, so
//! there is no dissipation in magnetic shocks beyond that of the gas.

use super::{Carried, Fits, turn};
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
        let field = |face: &Face| {
            // There is no field at a wall.
            if face.right == WALL {
                return [0.0; 3];
            }
            let left = at(face.left as usize, face.from_left);
            let right = at(face.right as usize, sub(face.from_left, face.offset));
            let none = [0.0; 3];
            scale(0.5, add(left.unwrap_or(none), right.unwrap_or(none)))
        };
        let field: Vec<_> = gas.mesh.faces.par_iter().map(field).collect();
        let faces = gas.mesh.faces.par_iter().zip(&field);
        let mut stress: Vec<_> = faces.map(|(face, b)| stress(*b, face.normal)).collect();
        let seep = self.damp(gas, fits, &field, &mut stress);
        let forces = forces(gas, &stress);
        let courant = (0..gas.len())
            .into_par_iter()
            .filter_map(|cell| {
                let b = fits[cell].as_ref()?.field([0.0; 3]);
                let density = gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
                let fast = gas.sound(cell).hypot((dot(b, b) / density).sqrt());
                Some(gas.thickness(cell) / fast)
            })
            .reduce(|| f64::INFINITY, f64::min);
        Pushes {
            forces,
            field,
            stress,
            seep,
            courant,
        }
    }

    /// Damps what the fits of two cells disagree on at their face, with the speed of
    /// Alfvén waves there. Adds the momentum to `stress` and returns the change of the potential.
    fn damp(&self, gas: &Gas, fits: &Fits, field: &[Vec3], stress: &mut [Vec3]) -> Vec<Vec3> {
        let part = |name: &str| std::env::var(name).map_or(0.0, |x| x.parse::<f64>().unwrap());
        let (thick, seeping) = (part("DAMP_V"), part("DAMP_A"));
        if thick == 0.0 && seeping == 0.0 {
            return Vec::new();
        }
        let still = [[0.0; 3]; 3];
        let turns: Vec<_> = (0..gas.len())
            .into_par_iter()
            .map(|i| fits[i].as_ref().map_or(still, |_| turn(gas, i)))
            .collect();
        let density = |cell: usize| gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
        // Velocity and potential at a face, seen from one side.
        let at = |cell: usize, from_site: Vec3| {
            let offset = sub(from_site, gas.mesh.shapes[cell].center);
            let v = gas.cells[cell].velocity();
            (
                add(v, turns[cell].map(|row| dot(row, offset))),
                fits[cell].as_ref().map_or([0.0; 3], |fit| fit.raw(offset)),
            )
        };
        let across: Vec<Vec3> = gas
            .mesh
            .faces
            .par_iter()
            .zip(field)
            .zip(stress)
            .map(|((face, b), stress)| {
                if *b == [0.0; 3] {
                    return [0.0; 3];
                }
                let (left, right) = (face.left as usize, face.right as usize);
                let mean = 0.5 * (density(left) + density(right));
                let speed = 0.5 * (dot(*b, *b) / mean).sqrt();
                let (v, a) = at(left, face.from_left);
                let (w, c) = at(right, sub(face.from_left, face.offset));
                *stress = shift(*stress, thick * speed * mean, sub(v, w));
                scale(seeping * speed * face.area, sub(a, c))
            })
            .collect();
        (0..gas.len())
            .into_par_iter()
            .map(|cell| {
                let faces = gas.mesh.faces_of(cell).iter();
                let sum = faces.fold([0.0; 3], |sum, &index| {
                    let left = gas.mesh.faces[index as usize].left as usize == cell;
                    shift(sum, if left { -1.0 } else { 1.0 }, across[index as usize])
                });
                scale(1.0 / gas.mesh.shapes[cell].volume, sum)
            })
            .collect()
    }

    /// Lets the forces act for a time. The heat of the gas stays. Returns the work on
    /// every cell.
    pub(crate) fn push(&mut self, gas: &mut Gas, forces: &[Vec3], time: f64) -> Vec<f64> {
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
        work
    }
}

#[cfg(test)]
pub(super) mod tests;
