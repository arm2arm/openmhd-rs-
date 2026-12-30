//! Damping of the smallest waves of the carried field, and a watch on what grows without it.
//!
//! The force on the gas and the motion of the field do not fit together exactly. In strong
//! fields neighbouring cells then push each other back and forth, more and more, even in gas
//! at rest. `SHOCK.md` in `benchmarks/galaxy/stellar-winds/magnetic` has the measurements.
//!
//! The damping acts on what the fits of two cells disagree on at their face. The momentum
//! ½ ρ s (vₗ − vᵣ) passes through each unit of the face, and [`SEEP`] times ½ s (Aₗ − Aᵣ) of the
//! potential, with the Alfvén speed s there. In a smooth field the fits agree nearly, and little
//! happens. The energy goes the way of [`super::heat`] and warms the gas.

use super::{Carried, Fits, turn};
use crate::{
    gas::Gas,
    vector::{Vec3, add, dot, scale, shift, sub},
};
use rayon::prelude::*;

/// Part of the disagreement in the potential that is damped, next to that in the velocity. With
/// less, slow growth remains. With more, the field itself decays.
const SEEP: f64 = 0.03;

/// Without damping a disturbance grows by at most exp(GROWTH r) while sound crosses a cell, for
/// the ratio r of magnetic to gas pressure. Measured in gas at rest: up to 0.48 on a mesh
/// that moves, and 0.72 on one at rest.
const GROWTH: f64 = 0.75;

/// Growth by this power of e, or a ratio of magnetic to gas pressure with damping, at which
/// a careful run stops. Damping has been tested up to this ratio.
const MOST: f64 = 1.0;

/// What the watch needs to know of the present state.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Signs {
    /// Upper limit of the growth in a unit of time.
    pub growth: f64,
    /// Largest ratio of magnetic to gas pressure.
    pub ratio: f64,
}

impl Carried {
    /// Lets the field act on the gas with heat, as [`Carried::warming`], and damps the waves of the
    /// size of a cell.
    pub fn damped(self, gas: &Gas) -> Result<Self, &'static str> {
        let mut field = self.warming(gas)?;
        field.damped = true;
        Ok(field)
    }

    pub(super) fn signs(gas: &Gas, fits: &Fits) -> Signs {
        let none = || Signs {
            growth: 0.0,
            ratio: 0.0,
        };
        (0..gas.len())
            .into_par_iter()
            .filter_map(|cell| {
                let b = fits[cell].as_ref()?.field([0.0; 3]);
                let ratio = 0.5 * dot(b, b) / gas.primitive(cell).pressure;
                let crossing = gas.mesh.shapes[cell].volume.cbrt() / gas.sound(cell);
                Some(Signs {
                    growth: GROWTH * ratio / crossing,
                    ratio,
                })
            })
            .reduce(none, |a, b| Signs {
                growth: a.growth.max(b.growth),
                ratio: a.ratio.max(b.ratio),
            })
    }

    /// Adds the growth during a step. A careful run stops before it can matter.
    pub(crate) fn watch(&mut self, signs: Signs, dt: f64) -> Result<(), &'static str> {
        if self.damped {
            if self.careful && signs.ratio > MOST {
                return Err("it is stronger than what its damping was tested with");
            }
            return Ok(());
        }
        let growth = self.growth + dt * signs.growth;
        if self.careful && growth > MOST {
            return Err("its force may have become unstable, see Carried::damped");
        }
        self.growth = growth;
        Ok(())
    }

    /// Adds the momentum that damping moves through each face to `stress`. Returns the change of
    /// the potential of every cell in a unit of time.
    pub(super) fn damp(
        &self,
        gas: &Gas,
        fits: &Fits,
        field: &[Vec3],
        stress: &mut [Vec3],
    ) -> Vec<Vec3> {
        if !self.damped {
            return Vec::new();
        }
        let cells = || (0..gas.len()).into_par_iter();
        let still = [[0.0; 3]; 3];
        let turns = cells().map(|i| fits[i].as_ref().map_or(still, |_| turn(gas, i)));
        let turns: Vec<_> = turns.collect();
        let density = |cell: usize| gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
        // Velocity and potential at a face, seen from one side.
        let at = |cell: usize, from_site: Vec3| {
            let offset = sub(from_site, gas.mesh.shapes[cell].center);
            let turned = turns[cell].map(|row| dot(row, offset));
            let a = fits[cell].as_ref().map_or([0.0; 3], |fit| fit.raw(offset));
            (add(gas.cells[cell].velocity(), turned), a)
        };
        let faces = gas.mesh.faces.par_iter().zip(field).zip(stress);
        let across: Vec<Vec3> = faces
            .map(|((face, b), stress)| {
                // There is no field at a wall.
                if *b == [0.0; 3] {
                    return [0.0; 3];
                }
                let (left, right) = (face.left as usize, face.right as usize);
                let density = 0.5 * (density(left) + density(right));
                let half = 0.5 * (dot(*b, *b) / density).sqrt();
                let (v, a) = at(left, face.from_left);
                let (w, c) = at(right, sub(face.from_left, face.offset));
                *stress = shift(*stress, half * density, sub(v, w));
                scale(SEEP * half * face.area, sub(a, c))
            })
            .collect();
        cells()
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
}

#[cfg(test)]
mod tests;
