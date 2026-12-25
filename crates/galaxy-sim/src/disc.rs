//! Gas in a small box that orbits with a disk.
//!
//! x points away from the star, y along the orbit and z up. The box turns with the
//! orbit of its middle, so the gas feels the Coriolis force and the tide of the star
//! (Hill 1878; Goldreich & Lynden-Bell 1965). An undisturbed orbit is a flow along
//! y with the velocity -q Ω x, where x = 0 is the middle of the box.

use crate::{
    gas::{Conserved, Gas, GasError},
    vector::Vec3,
    voronoi::{Domain, Shear},
};
use rayon::prelude::*;

/// Motion of the box around the star.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orbit {
    /// Angular velocity Ω.
    pub rate: f64,
    /// q = -d ln Ω / d ln r, 3/2 around a point mass.
    pub shear: f64,
}

impl Orbit {
    /// A box whose sides in x slide with the flow. Its walls, if any, are in z.
    pub fn domain(&self, width: Vec3, closed: bool) -> Domain {
        let mut domain = Domain::cube(0.0, true).with_width(width);
        domain.periodic[2] = !closed;
        domain.shear = Shear {
            rate: self.shear * self.rate,
            moved: 0.0,
        };
        domain
    }

    /// Velocity along y of the undisturbed orbit at the place x in `domain`.
    pub fn flow(&self, domain: &Domain, x: f64) -> f64 {
        -self.shear * self.rate * (x - 0.5 * domain.width[0])
    }
}

/// How a box is advanced.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Limits {
    /// Step of the gas over the time that a signal needs to cross a cell.
    pub courant: f64,
    /// Longest step times Ω.
    pub longest: f64,
}

pub struct DiscBox {
    pub orbit: Orbit,
    pub limits: Limits,
    pub gas: Gas,
    pub time: f64,
    pub steps: u64,
    /// Steps of the gas that were refused and repeated with half the length.
    pub repeated: u64,
}

impl DiscBox {
    pub fn new(orbit: Orbit, limits: Limits, gas: Gas) -> Self {
        Self {
            orbit,
            limits,
            gas,
            time: 0.0,
            steps: 0,
            repeated: 0,
        }
    }

    /// Velocity of a cell relative to the undisturbed orbit through its centre.
    pub fn wind(&self, cell: usize) -> Vec3 {
        let mut velocity = self.gas.cells[cell].velocity();
        velocity[1] -= self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]);
        velocity
    }

    /// Coriolis force and tide for a time `dt` at fixed places. They turn the
    /// velocity relative to the orbit, by an exact rotation.
    fn turn(&mut self, dt: f64) {
        let (sin, cos) = (2.0 * self.orbit.rate * dt).sin_cos();
        let flows: Vec<f64> = (0..self.gas.len())
            .into_par_iter()
            .map(|cell| self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]))
            .collect();
        let cells = self.gas.cells.par_iter_mut();
        cells
            .zip(flows)
            .for_each(|(cell, flow): (&mut Conserved, f64)| {
                let [u, v, _] = cell.velocity();
                let v = v - flow;
                cell.kick([u * (cos - 1.0) + v * sin, v * (cos - 1.0) - u * sin, 0.0]);
            });
    }

    /// Advances by one step that ends at `end` at the latest.
    pub fn step(&mut self, end: f64) -> Result<(), GasError> {
        let left = end - self.time;
        let mut part = 1.0;
        loop {
            let prepared = self.gas.prepare();
            let safe = self.limits.courant * prepared.courant;
            let safe = part * safe.min(self.limits.longest / self.orbit.rate);
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let dt = left / count;
            let before = self.gas.cells.clone();
            self.turn(0.5 * dt);
            let prepared = self.gas.prepare();
            match self.gas.step(&prepared, dt) {
                Ok(_) => {
                    self.turn(0.5 * dt);
                    self.time = if count == 1.0 { end } else { self.time + dt };
                    self.steps += 1;
                    return Ok(());
                }
                Err(error) => {
                    self.gas.cells = before;
                    self.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(error);
                    }
                }
            }
        }
    }
}
