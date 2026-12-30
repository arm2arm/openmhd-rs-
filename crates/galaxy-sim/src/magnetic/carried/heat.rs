//! The energy that the carried field loses warms the gas.
//!
//! The work of the gas against the field is known, and so is the energy that passes from
//! cell to cell. In ideal MHD the magnetic energy of a cell changes by
//!
//! −(work of the field) − Σ A [p · v + e (v − w) · n]
//!
//! in a unit of time. p is the momentum through a face with normal n, e = B²/2, v the velocity
//! of the gas there and w that of the face. The energy in the fits is another one: they
//! smooth the field. The difference is heat, so that the energy of the gas and the field
//! together is conserved to rounding.
//!
//! The fits reach over two rings of neighbours, so the difference in a single cell means
//! little. The cells share it by mass over two rings. It has either sign: where the
//! fits give too much, the gas loses heat, at most half of what it has above its floor.
//! The rest waits in [`OWED`].

use super::{Carried, Fits, Pushes, divided};
use crate::{
    gas::{Conserved, ENTROPY, Gas, OWED, face_velocity, least},
    vector::{Vec3, add, dot, scale, shift, sub},
    voronoi::WALL,
};
use rayon::prelude::*;

/// How far the lost energy of a cell spreads. The fits smooth over as many rings.
const RINGS: usize = 2;

/// The account of the magnetic energy.
#[derive(Clone, Debug, PartialEq)]
pub struct Heat {
    /// Energy that the field of every cell should have. It differs from that of the
    /// fits only after cells split or merged, until the gas moves again.
    pub energy: Vec<f64>,
    /// Heat that cells got from the field so far, and heat that they gave to it.
    pub given: f64,
    pub taken: f64,
}

/// B²/2 at the centre times the volume, for every cell.
fn energies(gas: &Gas, fits: &Fits) -> Vec<f64> {
    let cells = fits.par_iter().zip(&gas.mesh.shapes);
    let energy = |(fit, shape): (&Option<Box<super::Fit>>, &crate::voronoi::Shape)| {
        fit.as_ref().map_or(0.0, |fit| {
            let b = fit.field([0.0; 3]);
            0.5 * shape.volume * dot(b, b)
        })
    };
    cells.map(energy).collect()
}

/// Gives heat to a cell, or takes it.
fn warm(q: &mut Conserved, heat: f64, floor: [f64; 2]) {
    let old = q.thermal();
    let most = 0.5 * (old - least(floor, q)).max(0.0);
    let paid = heat.max(-most);
    q.energy += paid;
    q.tracers[OWED] += heat - paid;
    if old > 0.0 {
        q.tracers[ENTROPY] *= (old + paid) / old;
    }
}

impl Carried {
    /// Lets the field act on the gas, and the energy that it loses warm the gas.
    pub fn warming(mut self, gas: &Gas) -> Result<Self, &'static str> {
        self.force = true;
        self.heat = Some(Heat {
            energy: energies(gas, &self.fits(gas)?),
            given: 0.0,
            taken: 0.0,
        });
        Ok(self)
    }

    /// By how much the magnetic energy of every cell changes during a push that took
    /// `time` and did `work` on the gas, or nothing without an account. `turns` holds the
    /// velocity gradients, `sites` the velocities of the sites and `slips` the volumes
    /// that moved from the right to the left of each face.
    pub(crate) fn exchange(
        &self,
        gas: &Gas,
        (fits, pushes): (&Fits, &Pushes),
        turns: Option<&[[Vec3; 3]]>,
        (sites, slips): (&[Vec3], &[f64]),
        work: &[f64],
        time: f64,
    ) -> Vec<f64> {
        if self.heat.is_none() {
            return Vec::new();
        }
        let own: Vec<_>;
        let turns = match turns {
            Some(turns) => turns,
            None => {
                own = divided::turns(gas, fits);
                &own
            }
        };
        // Halfway through the push. The work is the force times this velocity.
        let velocity = |cell: usize| {
            let q = &gas.cells[cell];
            shift(q.velocity(), -0.5 * time / q.mass, pushes.forces[cell])
        };
        let through = divided::faces(gas, |index| {
            let (face, b) = (&gas.mesh.faces[index], pushes.field[index]);
            if face.right == WALL {
                return [0.0];
            }
            let (left, right) = (face.left as usize, face.right as usize);
            let slip = slips.get(index).map_or(0.0, |&slip| {
                let giver = if slip > 0.0 { right } else { left };
                let b = fits[giver].as_ref().map_or([0.0; 3], |f| f.field([0.0; 3]));
                0.5 * slip * dot(b, b)
            });
            if b == [0.0; 3] {
                return [-slip];
            }
            let at = |cell: usize, from_site: Vec3| {
                let offset = sub(from_site, gas.mesh.shapes[cell].center);
                add(velocity(cell), turns[cell].map(|row| dot(row, offset)))
            };
            let v = scale(
                0.5,
                add(
                    at(left, face.from_left),
                    at(right, sub(face.from_left, face.offset)),
                ),
            );
            let past = dot(sub(v, face_velocity(face, sites)), face.normal);
            let power = dot(pushes.stress[index], v) + 0.5 * dot(b, b) * past;
            [time * face.area * power - slip]
        })
        .into_flattened();
        gas.rows(|cell| {
            let faces = gas.mesh.faces_of(cell).iter();
            [faces.fold(-work[cell], |sum, &index| {
                let left = gas.mesh.faces[index as usize].left as usize == cell;
                sum + if left { -1.0 } else { 1.0 } * through[index as usize]
            })]
        })
        .into_flattened()
    }

    /// Adds the energy gained by every cell when the scale factor of the box grew by
    /// `ratio`, see [`Carried::grow`]. `fits` are those after the step, and the account still
    /// holds the energies before it.
    pub(crate) fn gain(&mut self, gas: &Gas, fits: &Fits, ratio: f64) {
        let Some(heat) = &mut self.heat else {
            return;
        };
        let now = energies(gas, fits);
        let gains = heat.energy.par_iter_mut().zip(&now).map(|(old, new)| {
            let gain = 0.5 * ((ratio - 1.0) * *old + (1.0 - 1.0 / ratio) * new);
            *old += gain;
            gain
        });
        let gains: Vec<f64> = gains.collect();
        let [total] = divided::totals(gas, [0.0], |[n]| {
            [gains[gas.own()].iter().fold(n, |sum, g| sum + g)]
        });
        self.grown += total;
    }

    /// Adds the changes to the account.
    pub(crate) fn book(&mut self, change: &[f64]) {
        if let Some(heat) = &mut self.heat {
            let cells = heat.energy.par_iter_mut().zip(change);
            cells.for_each(|(energy, change)| *energy += change);
        }
    }

    /// Turns the energy that the fits lack into heat.
    pub(crate) fn settle(&mut self, gas: &mut Gas, fits: &Fits) {
        let Some(heat) = &mut self.heat else {
            return;
        };
        let now = energies(gas, fits);
        let cells = heat.energy.par_iter().zip(&now);
        let mut lost: Vec<f64> = cells.map(|(should, is)| should - is).collect();
        heat.energy = now;
        for _ in 0..RINGS {
            #[cfg(test)]
            if super::stages::crossing::keep_local() {
                break;
            }
            lost = spread(gas, &lost);
        }
        let floor = gas.floor;
        let own = gas.own();
        let cells = gas.cells[own.clone()]
            .par_iter_mut()
            .zip(&lost[own.clone()]);
        cells
            .filter(|(_, lost)| **lost != 0.0)
            .for_each(|(cell, lost)| warm(cell, *lost, floor));
        let [given, taken] = divided::totals(gas, [0.0; 2], |start| {
            lost[own].iter().fold(start, |[give, take], x| {
                [give + x.max(0.), take + (-x).max(0.)]
            })
        });
        heat.given += given;
        heat.taken += taken;
        gas.refresh();
    }
}

/// Shares what every cell has with its neighbours, by mass.
fn spread(gas: &Gas, all: &[f64]) -> Vec<f64> {
    let near = |cell: usize| {
        gas.mesh.faces_of(cell).iter().filter_map(move |&index| {
            let face = &gas.mesh.faces[index as usize];
            let left = face.left as usize == cell;
            let other = if left { face.right } else { face.left };
            (other != WALL).then_some(other as usize)
        })
    };
    let mass = |cell: usize| gas.cells[cell].mass;
    // Each owner computes the shares on its complete face list. The next
    // ring uses the newly exchanged shares, including those across ranks.
    let parts = gas
        .rows(|cell| {
            [match all[cell] {
                0.0 => 0.0,
                x => x / near(cell).fold(mass(cell), |sum, other| sum + mass(other)),
            }]
        })
        .into_flattened();
    let gain = |cell: usize| near(cell).fold(parts[cell], |sum, other| sum + parts[other]);
    gas.rows(|cell| [mass(cell) * gain(cell)]).into_flattened()
}

#[cfg(test)]
pub(super) mod tests;

#[cfg(test)]
pub(crate) mod frozen;
