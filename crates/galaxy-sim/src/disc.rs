//! Gas in a small box that orbits with a disk.
//!
//! x points away from the star, y along the orbit and z up. The box turns with the
//! orbit of its middle, so the gas feels the Coriolis force and the tide of the star
//! (Hill 1878; Goldreich & Lynden-Bell 1965). An undisturbed orbit is a flow along
//! y with the velocity -q Ω x, where x = 0 is the middle of the box.

use crate::{
    dust::Dust,
    gas::{Conserved, Gas, GasError, OWED},
    layer::Layer,
    system::settle,
    vector::{Vec3, dot, scale},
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
    /// Matter falls at most this part of the softening length in a step.
    pub fall: f64,
}

/// Loss of heat.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Cooling {
    None,
    /// The heat falls by a factor e in the time β / Ω (Gammie 2001).
    Beta(f64),
    /// The gas always has this ratio of pressure to density.
    Isothermal(f64),
}

/// Forces and cooling beyond those of the orbit.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Physics {
    /// The star pulls the gas to the middle plane with Ω² z.
    pub vertical: bool,
    /// Accuracy and constant G of the gas's own gravity.
    pub gravity: Option<(Layer, f64)>,
    pub cooling: Cooling,
}

impl Physics {
    pub const NONE: Self = Self {
        vertical: false,
        gravity: None,
        cooling: Cooling::None,
    };
}

/// Reasons for which a step fails.
#[derive(Clone, Debug, PartialEq)]
pub enum DiscError {
    Gas(GasError),
    Gravity(String),
}

impl std::fmt::Display for DiscError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gas(error) => error.fmt(formatter),
            Self::Gravity(error) => write!(formatter, "gravity: {error}"),
        }
    }
}

impl std::error::Error for DiscError {}

pub struct DiscBox {
    pub orbit: Orbit,
    pub limits: Limits,
    pub physics: Physics,
    pub gas: Gas,
    pub dust: Option<Dust>,
    pub time: f64,
    pub steps: u64,
    /// Steps of the gas that were refused and repeated with half the length.
    pub repeated: u64,
    /// Heat lost by cooling.
    pub cooled: f64,
    /// Acceleration of each cell by the star, only in z, and by the gas.
    pub pull: Vec<Vec3>,
    /// Potential of the gas in each cell. A constant in it is arbitrary.
    pub potential: Vec<f64>,
}

impl DiscBox {
    pub fn new(
        orbit: Orbit,
        limits: Limits,
        physics: Physics,
        gas: Gas,
    ) -> Result<Self, DiscError> {
        let mut disc = Self {
            orbit,
            limits,
            physics,
            gas,
            dust: None,
            time: 0.0,
            steps: 0,
            repeated: 0,
            cooled: 0.0,
            pull: Vec::new(),
            potential: Vec::new(),
        };
        disc.attract()?;
        Ok(disc)
    }

    /// Adds dust, whose mass also attracts.
    pub fn with_dust(mut self, dust: Dust) -> Result<Self, DiscError> {
        self.dust = Some(dust);
        self.attract()?;
        Ok(self)
    }

    /// Velocity of a cell relative to the undisturbed orbit through its centre.
    pub fn wind(&self, cell: usize) -> Vec3 {
        let mut velocity = self.gas.cells[cell].velocity();
        velocity[1] -= self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]);
        velocity
    }

    /// Finds the gravity at the present places.
    fn attract(&mut self) -> Result<(), DiscError> {
        let (gas, domain) = (&self.gas, self.gas.domain);
        let matter: Vec<[f64; 4]> = (0..gas.len())
            .into_par_iter()
            .map(|cell| {
                let [x, y, z] = domain.wrap(gas.center(cell));
                let dust = self.dust.as_ref().map_or(0.0, |dust| dust.cells[cell].mass);
                [x, y, z, gas.cells[cell].mass + dust]
            })
            .collect();
        (self.pull, self.potential) = if let Some((layer, constant)) = self.physics.gravity {
            let found = layer.pull(&domain, &matter, constant);
            let found = found.map_err(DiscError::Gravity)?;
            (found.acceleration, found.potential)
        } else {
            (vec![[0.0; 3]; gas.len()], vec![0.0; gas.len()])
        };
        if self.physics.vertical {
            let square = self.orbit.rate * self.orbit.rate;
            for (pull, row) in self.pull.iter_mut().zip(&matter) {
                pull[2] -= square * (row[2] - 0.5 * domain.width[2]);
            }
        }
        Ok(())
    }

    /// Longest step that gravity and the orbit allow.
    fn fall_step(&self) -> f64 {
        let longest = self.limits.longest / self.orbit.rate;
        let Some((layer, _)) = &self.physics.gravity else {
            return longest;
        };
        let strongest = self.pull.par_iter().map(|a| dot(*a, *a));
        let strongest = strongest.reduce(|| 0.0, f64::max).sqrt();
        longest.min((2.0 * self.limits.fall * layer.softening / strongest).sqrt())
    }

    fn kick(&mut self, dt: f64) {
        let cells = self.gas.cells.par_iter_mut().zip(&self.pull);
        cells.for_each(|(cell, pull)| cell.kick(scale(dt, *pull)));
        if let Some(dust) = &mut self.dust {
            let cells = dust.cells.par_iter_mut().zip(&self.pull);
            cells.for_each(|(cell, pull)| cell.kick(scale(dt, *pull)));
        }
    }

    /// Coriolis force and tide for a time `dt` at fixed places. They turn the
    /// velocity relative to the orbit, by an exact rotation.
    fn turn(&mut self, dt: f64) {
        let (sin, cos) = (2.0 * self.orbit.rate * dt).sin_cos();
        let flows: Vec<f64> = (0..self.gas.len())
            .into_par_iter()
            .map(|cell| self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]))
            .collect();
        let change = |[u, v, _]: Vec3, flow: f64| {
            let v = v - flow;
            [u * (cos - 1.0) + v * sin, v * (cos - 1.0) - u * sin, 0.0]
        };
        let cells = self.gas.cells.par_iter_mut().zip(&flows);
        cells.for_each(|(cell, flow)| cell.kick(change(cell.velocity(), *flow)));
        if let Some(dust) = &mut self.dust {
            let cells = dust.cells.par_iter_mut().zip(&flows);
            cells.for_each(|(cell, flow)| cell.kick(change(cell.velocity(), *flow)));
        }
    }

    fn cool(&mut self, dt: f64) {
        let (rate, gamma) = (self.orbit.rate, self.gas.gamma);
        let heat = |q: &Conserved| match self.physics.cooling {
            Cooling::None => q.thermal(),
            Cooling::Beta(beta) => q.thermal() * (-dt * rate / beta).exp(),
            Cooling::Isothermal(ratio) => q.mass * ratio / (gamma - 1.0),
        };
        if self.physics.cooling == Cooling::None {
            return;
        }
        for q in &mut self.gas.cells {
            let change = heat(q) - q.thermal();
            q.energy += change;
            self.cooled -= change;
        }
    }

    /// Advances by one step that ends at `end` at the latest.
    pub fn step(&mut self, end: f64) -> Result<(), DiscError> {
        let left = end - self.time;
        let mut part = 1.0;
        let pace = {
            let prepared = self.gas.prepare();
            let dust = self.dust.as_ref().map_or(f64::INFINITY, |dust| {
                dust.courant(&self.gas, &prepared.velocities)
            });
            prepared.courant.min(dust)
        };
        let dt = loop {
            let safe = part * self.fall_step().min(self.limits.courant * pace);
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let dt = left / count;
            let before = self.gas.cells.clone();
            let dust_before = self.dust.as_ref().map(|dust| dust.cells.clone());
            self.kick(0.5 * dt);
            self.turn(0.5 * dt);
            let mut prepared = self.gas.prepare();
            let ready = self
                .dust
                .as_ref()
                .map(|dust| dust.prepare(&self.gas, &mut prepared, dt));
            match self.gas.step(&prepared, dt) {
                Ok(moved) => {
                    // As in `system`: the work of gravity on the mass that moved
                    // between cells. The Coriolis force does no work.
                    let floor = self.gas.floor;
                    let cells = self
                        .gas
                        .cells
                        .par_iter_mut()
                        .zip(&moved.lags)
                        .zip(&self.pull);
                    cells.for_each(|((cell, lag), pull)| {
                        cell.tracers[OWED] += dot(*lag, *pull);
                        settle(floor, cell);
                    });
                    if let (Some(dust), Some(ready)) = (&mut self.dust, &ready) {
                        dust.flow(&self.gas, ready, &moved, dt)
                            .map_err(DiscError::Gas)?;
                        dust.drag(&mut self.gas, ready, dt);
                    }
                    self.time = if count == 1.0 { end } else { self.time + dt };
                    break dt;
                }
                Err(error) => {
                    self.gas.cells = before;
                    if let (Some(dust), Some(before)) = (&mut self.dust, dust_before) {
                        dust.cells = before;
                    }
                    self.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(DiscError::Gas(error));
                    }
                }
            }
        };
        self.cool(dt);
        self.attract()?;
        self.turn(0.5 * dt);
        self.kick(0.5 * dt);
        self.steps += 1;
        Ok(())
    }
}
