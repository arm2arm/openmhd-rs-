//! Black holes that swallow gas, heat it and merge.
//!
//! The model is that of Khalatyan et al. (2008, MNRAS 387, 13), which follows
//! Springel, Di Matteo & Hernquist (2005, MNRAS 361, 776). See
//! `docs/galaxy/BLACK_HOLES.md` for the equations and the differences.

use crate::{
    gas::{Conserved, ENTROPY, Gas, OWED, entropy},
    search::Search,
    system::{Body, ENERGY, Kind, MASS, System, TIME, part_of},
    vector::{Vec3, norm, scale, shift, sub},
};
use galaxy_ism::constants::{LIGHT, PROTON, THOMSON};
use rayon::prelude::*;
use std::{collections::BTreeMap, f64::consts::PI};

/// Gravitational constant, m^3 kg^-1 s^-2 (CODATA 2022).
const NEWTON: f64 = 6.674_30e-11;
/// Largest part of its mass that a cell may lose in one step.
const LARGEST_BITE: f64 = 0.5;

/// Parameters of growth and feedback.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Holes {
    /// Factor of the Bondi rate, for dense gas that is not resolved.
    pub boost: f64,
    /// Released energy over the rest energy of the swallowed gas.
    pub efficiency: f64,
    /// Part of the released energy that heats the gas.
    pub coupling: f64,
    /// Number of cells that a hole feeds on.
    pub neighbours: usize,
}

impl Default for Holes {
    /// The values of Khalatyan et al. (2008).
    fn default() -> Self {
        Self {
            boost: 300.0,
            efficiency: 0.1,
            coupling: 0.05,
            neighbours: 40,
        }
    }
}

impl Holes {
    /// Rate of Bondi, Hoyle & Lyttleton in gas of the given density, with the
    /// given speeds of sound and of the hole through the gas.
    pub fn bondi(&self, gravity: f64, mass: f64, density: f64, sound: f64, speed: f64) -> f64 {
        let reach = gravity * mass;
        4.0 * PI * self.boost * reach * reach * density / (sound * sound + speed * speed).powf(1.5)
    }

    /// Time in which a hole at the Eddington limit grows by a factor e.
    pub fn eddington_time(&self) -> f64 {
        self.efficiency * THOMSON * LIGHT / (4.0 * PI * NEWTON * PROTON) / TIME
    }

    /// Energy released per swallowed mass.
    pub fn yielded(&self) -> f64 {
        self.efficiency * LIGHT * LIGHT * MASS / ENERGY
    }
}

/// The gas around a hole and what the hole took from it in the last step.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Meal {
    pub id: u64,
    /// Mass of the hole before the step.
    pub mass: f64,
    /// Radius of the kernel.
    pub radius: f64,
    pub density: f64,
    pub sound: f64,
    /// Speed of the hole relative to the gas.
    pub speed: f64,
    pub bondi: f64,
    pub eddington: f64,
    /// Rate at which the hole grew.
    pub rate: f64,
}

/// Cells in the kernel of a hole.
struct Near {
    /// Cells and their shares of the mass in the kernel, which add up to one.
    shares: Vec<(usize, f64)>,
    radius: f64,
    density: f64,
    sound: f64,
    velocity: Vec3,
}

/// The cubic spline of SPH, without its constant, at a distance of `x` radii.
fn spline(x: f64) -> f64 {
    if x < 0.5 {
        1.0 - 6.0 * x * x * (1.0 - x)
    } else {
        2.0 * (1.0 - x).max(0.0).powi(3)
    }
}

/// Looks at the `count` nearest cells. The radius reaches to the next one.
fn look(gas: &Gas, search: &Search, x: Vec3, count: usize) -> Option<Near> {
    let mut near = Vec::new();
    let images: &[i8] = if gas.domain.periodic == [true; 3] {
        &[0, -1, 1]
    } else {
        &[0]
    };
    for i in images {
        for j in images {
            for k in images {
                let steps = [f64::from(*i), f64::from(*j), f64::from(*k)];
                let image = std::array::from_fn(|a| x[a] + steps[a] * gas.domain.width[a]);
                search.nearest(image, count + 1, &mut near);
            }
        }
    }
    let radius = near.last()?.0.sqrt();
    let (mut mass, mut volume, mut heat, mut momentum) = (0.0, 0.0, 0.0, [0.0; 3]);
    let mut shares = Vec::with_capacity(near.len());
    for (square, cell) in near {
        let (cell, weight) = (cell as usize, spline(square.sqrt() / radius));
        let q = &gas.cells[cell];
        if weight > 0.0 {
            mass += weight * q.mass;
            volume += weight * gas.mesh.shapes[cell].volume;
            heat += weight * q.thermal();
            momentum = shift(momentum, weight, q.momentum);
            shares.push((cell, weight * q.mass));
        }
    }
    shares.iter_mut().for_each(|(_, share)| *share /= mass);
    let sound = (gas.gamma * (gas.gamma - 1.0) * heat / mass)
        .max(0.0)
        .sqrt();
    (mass > 0.0 && sound > 0.0).then(|| Near {
        shares,
        radius,
        density: mass / volume,
        sound,
        velocity: scale(1.0 / mass, momentum),
    })
}

fn kinetic(body: &Body) -> f64 {
    0.5 * body.mass * norm(body.velocity).powi(2)
}

impl System {
    /// Lets all black holes swallow gas, heat it, and merge.
    ///
    /// The holes look at the same state of the gas in parallel. They then act one
    /// after the other, so the result does not depend on the number of threads.
    pub fn feed(&mut self, dt: f64) {
        self.meals.clear();
        let holes: Vec<usize> = (0..self.bodies.len())
            .filter(|&i| self.bodies[i].kind == Kind::Hole)
            .collect();
        if holes.is_empty() {
            return;
        }
        let search = Search::new(&self.gas.sites);
        let near: Vec<Option<Near>> = holes
            .par_iter()
            .map(|&hole| {
                let x = self.bodies[hole].position;
                look(&self.gas, &search, x, self.holes.neighbours)
            })
            .collect();
        let mut meals: Vec<Option<Meal>> = holes
            .iter()
            .zip(&near)
            .map(|(&hole, near)| Some(self.plan(hole, near.as_ref()?)))
            .collect();
        // Holes that want too much of a cell all get the same part of their wish.
        let mut wishes = BTreeMap::new();
        for (meal, near) in meals.iter().zip(&near) {
            if let (Some(meal), Some(near)) = (meal, near) {
                for &(cell, share) in &near.shares {
                    *wishes.entry(cell).or_insert(0.0) += share * meal.rate * dt;
                }
            }
        }
        for (meal, near) in meals.iter_mut().zip(&near) {
            if let (Some(meal), Some(near)) = (meal, near) {
                let part = near.shares.iter().fold(1.0_f64, |part, (cell, _)| {
                    part.min(LARGEST_BITE * self.gas.cells[*cell].mass / wishes[cell])
                });
                meal.rate *= part;
            }
        }
        for ((&hole, near), meal) in holes.iter().zip(&near).zip(&meals) {
            if let (Some(near), Some(meal)) = (near, meal) {
                self.swallow(hole, near, meal.rate * dt);
            }
        }
        self.meals = meals.into_iter().flatten().collect();
        self.join_holes(&holes, &near);
    }

    /// The gas around a hole and the rate at which it would like to grow.
    fn plan(&self, hole: usize, near: &Near) -> Meal {
        let (model, body) = (self.holes, &self.bodies[hole]);
        let speed = norm(sub(body.velocity, near.velocity));
        let gravity = self.settings.gravity;
        let bondi = model.bondi(gravity, body.mass, near.density, near.sound, speed);
        let eddington = body.mass / model.eddington_time();
        Meal {
            id: body.id,
            mass: body.mass,
            radius: near.radius,
            density: near.density,
            sound: near.sound,
            speed,
            bondi,
            eddington,
            rate: bondi.min(eddington),
        }
    }

    /// Moves gas of the mass `wanted` into a hole and heats the rest.
    fn swallow(&mut self, hole: usize, near: &Near, wanted: f64) {
        let (model, body) = (self.holes, &mut self.bodies[hole]);
        let heat = model.coupling * model.yielded() * wanted;
        let old = kinetic(body);
        let (mut mass, mut momentum) = (body.mass, scale(body.mass, body.velocity));
        let mut taken = 0.0;
        for &(cell, share) in &near.shares {
            let q = &mut self.gas.cells[cell];
            let mut bite = part_of(q, share * wanted / q.mass);
            // What gravity owes the gas stays with the gas.
            bite.tracers[OWED] = 0.0;
            mass += bite.mass;
            momentum = shift(momentum, 1.0, bite.momentum);
            body.metals += bite.tracers[0];
            taken += bite.energy;
            *q = Conserved {
                mass: q.mass - bite.mass,
                momentum: shift(q.momentum, -1.0, bite.momentum),
                energy: q.energy - bite.energy + share * heat,
                tracers: std::array::from_fn(|k| q.tracers[k] - bite.tracers[k]),
            };
            if self.gas.faint > 0.0 {
                let volume = self.gas.mesh.shapes[cell].volume;
                q.tracers[ENTROPY] = entropy(q.thermal(), q.mass, volume, self.gas.gamma);
            }
        }
        self.ledger.accreted += mass - body.mass;
        body.mass = mass;
        body.velocity = scale(1.0 / mass, momentum);
        self.ledger.fed += heat;
        self.ledger.swallowed += taken - (kinetic(body) - old);
    }

    /// Merges two holes that lie in the kernels of each other and move with less
    /// than the speed of sound relative to each other. A hole merges at most once
    /// in a step.
    fn join_holes(&mut self, holes: &[usize], near: &[Option<Near>]) {
        let mut busy = vec![false; holes.len()];
        let mut gone = Vec::new();
        for a in 0..holes.len() {
            for b in a + 1..holes.len() {
                let (Some(first), Some(second)) = (&near[a], &near[b]) else {
                    continue;
                };
                let (x, y) = (self.bodies[holes[a]], self.bodies[holes[b]]);
                let apart = norm(self.gas.domain.nearest_image(sub(y.position, x.position)));
                let speed = norm(sub(y.velocity, x.velocity));
                if busy[a]
                    || busy[b]
                    || apart >= first.radius.min(second.radius)
                    || speed >= first.sound.min(second.sound)
                {
                    continue;
                }
                (busy[a], busy[b]) = (true, true);
                let (kept, lost) = if y.mass > x.mass { (b, a) } else { (a, b) };
                let (kept, lost) = (holes[kept], holes[lost]);
                let (heavy, light) = (self.bodies[kept], self.bodies[lost]);
                let mass = heavy.mass + light.mass;
                let part = light.mass / mass;
                let gap = self
                    .gas
                    .domain
                    .nearest_image(sub(light.position, heavy.position));
                let merged = Body {
                    mass,
                    position: self.gas.domain.wrap(shift(heavy.position, part, gap)),
                    velocity: shift(heavy.velocity, part, sub(light.velocity, heavy.velocity)),
                    metals: heavy.metals + light.metals,
                    ..heavy
                };
                self.ledger.swallowed += kinetic(&heavy) + kinetic(&light) - kinetic(&merged);
                self.ledger.united += 1;
                self.bodies[kept] = merged;
                gone.push(lost);
            }
        }
        gone.sort_unstable();
        for hole in gone.into_iter().rev() {
            self.bodies.remove(hole);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_eddington_limit_has_the_known_luminosity() {
        let model = Holes::default();
        // 10^8 solar masses, in erg/s.
        let rate = 0.01 / model.eddington_time();
        let power = rate * model.yielded() * ENERGY / TIME * 1e7;
        assert!((power / 1.26e46 - 1.0).abs() <= 0.01, "{power:e}");
    }

    #[test]
    fn the_spline_is_smooth() {
        assert_eq!((spline(0.0), spline(0.5), spline(1.0)), (1.0, 0.25, 0.0));
        let slope = |x: f64| (spline(x + 1e-6) - spline(x - 1e-6)) / 2e-6;
        assert!((slope(0.5 - 1e-5) - slope(0.5 + 1e-5)).abs() < 1e-3);
    }
}
