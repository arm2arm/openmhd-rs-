//! Dust that drifts through the gas, as a fluid without pressure in the same cells.
//!
//! The dust moves relative to the mesh, which follows the gas. Its fluxes use the old
//! and the new mesh like those of the gas (see `gas`). Through a face goes what moves
//! towards it on each side, so crossing streams meet and mix (Huang & Bai 2022).
//!
//! Drag exchanges momentum between the gas and the dust of a cell. The exchange is
//! solved exactly, together with the pressure that pushes only the gas. The step may
//! therefore be much longer than the stopping time.
//!
//! Turbulence too small for the mesh can be replaced by a diffusion of the ratio of
//! dust to gas. The dust that it moves carries its momentum along.

use crate::{
    gas::{Gas, GasError, Moved, Prepared, face_velocity, gradients, limit},
    vector::{Vec3, add, dot, norm, scale, shift, sub},
    voronoi::{Mesh, WALL},
};
use mhd_parallel::peers::own_range;
use rayon::prelude::*;
use std::ops::Range;

/// Density and velocity.
type Row = [f64; 4];

/// Dust of a cell.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Grains {
    pub mass: f64,
    pub momentum: Vec3,
}

impl Grains {
    pub fn velocity(&self) -> Vec3 {
        if self.mass > 0.0 {
            scale(1.0 / self.mass, self.momentum)
        } else {
            [0.0; 3]
        }
    }

    pub fn kick(&mut self, change: Vec3) {
        self.momentum = shift(self.momentum, self.mass, change);
    }

    pub(crate) fn row(&self) -> Row {
        let [x, y, z] = self.momentum;
        [self.mass, x, y, z]
    }

    pub(crate) fn from_row([mass, x, y, z]: Row) -> Self {
        Self {
            mass,
            momentum: [x, y, z],
        }
    }
}

/// Time in which drag alone stops a grain in gas at rest.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Stopping {
    Constant(f64),
    /// This number over the density and the isothermal speed of sound of the gas:
    /// small grains (Epstein 1924). For round grains it is the density of a grain
    /// times its radius times √(π / 8).
    Epstein(f64),
}

pub struct Dust {
    pub stopping: Stopping,
    /// Coefficient of the diffusion of the ratio of dust to gas.
    pub diffusion: f64,
    pub cells: Vec<Grains>,
}

/// What a step needs from before.
pub struct Ready {
    states: Vec<Row>,
    slopes: Vec<[Vec3; 4]>,
    /// Density of the gas.
    around: Vec<f64>,
    /// Acceleration of the gas by its pressure.
    pressed: Vec<Vec3>,
    /// One over the stopping time.
    rates: Vec<f64>,
    /// Changes of the velocity of the dust during the step.
    pushes: Vec<Vec3>,
    /// Place of the first own cell, if the processes divide the gas.
    first: usize,
}

/// Numbers of a cell in [`Ready`].
const WORDS: usize = 24;

impl Ready {
    /// The same for the cells that `gas` holds after its step.
    fn renewed(&self, gas: &Gas) -> Self {
        let now = gas.own().start;
        let rows = gas.rows(|cell| -> [f64; WORDS] {
            let old = cell - now + self.first;
            let (state, slopes) = (self.states[old], flat(&self.slopes[old]));
            let (pressed, push) = (self.pressed[old], self.pushes[old]);
            std::array::from_fn(|k| match k {
                0..4 => state[k],
                4..16 => slopes[k - 4],
                16..19 => pressed[k - 16],
                19..22 => push[k - 19],
                22 => self.around[old],
                _ => self.rates[old],
            })
        });
        fn part<const N: usize>(rows: &[[f64; WORDS]], first: usize) -> Vec<[f64; N]> {
            let rows = rows.par_iter();
            rows.map(|row| std::array::from_fn(|k| row[first + k]))
                .collect()
        }
        let slopes = part(&rows, 4);
        Self {
            states: part(&rows, 0),
            slopes: slopes.par_iter().map(folded).collect(),
            pressed: part(&rows, 16),
            pushes: part(&rows, 19),
            around: part::<1>(&rows, 22).into_flattened(),
            rates: part::<1>(&rows, 23).into_flattened(),
            first: now,
        }
    }
}

fn flat(slopes: &[Vec3; 4]) -> [f64; 12] {
    std::array::from_fn(|k| slopes[k / 3][k % 3])
}

fn folded(flat: &[f64; 12]) -> [Vec3; 4] {
    std::array::from_fn(|k| std::array::from_fn(|axis| flat[3 * k + axis]))
}

fn boosted(mut row: Row, boost: f64) -> Row {
    row[2] += boost;
    row
}

fn speed(row: &Row) -> Vec3 {
    [row[1], row[2], row[3]]
}

/// Momentum for an observer to whom all moves faster along y by `boost`.
fn carried(mut row: Row, boost: f64) -> Row {
    row[2] += boost * row[0];
    row
}

/// The velocity of the dust relative to the gas after `dt`, if drag stops it at the
/// `rate`, which includes the recoil of the gas, and `pressed` accelerates the gas.
fn relaxed(wind: Vec3, pressed: Vec3, rate: f64, dt: f64) -> Vec3 {
    let gone = -(-rate * dt).exp_m1();
    let reach = if rate > 0.0 { gone / rate } else { dt };
    shift(scale(1.0 - gone, wind), -reach, pressed)
}

impl Dust {
    /// Fills each cell from the density and velocity at its centre.
    pub fn new(gas: &Gas, stopping: Stopping, state: impl Fn(Vec3) -> (f64, Vec3) + Sync) -> Self {
        let cells = (0..gas.len()).into_par_iter().map(|cell| {
            let (place, steps) = gas.domain.wrap_counted(gas.center(cell));
            let (density, mut velocity) = state(place);
            velocity[1] += gas.domain.boost(steps);
            let mass = density * gas.mesh.shapes[cell].volume;
            Grains {
                mass,
                momentum: scale(mass, velocity),
            }
        });
        Self {
            stopping,
            diffusion: 0.0,
            cells: cells.collect(),
        }
    }

    /// One over the stopping time in a cell.
    pub fn rate(&self, gas: &Gas, cell: usize) -> f64 {
        match self.stopping {
            Stopping::Constant(time) => 1.0 / time,
            Stopping::Epstein(amount) => {
                let density = gas.cells[cell].mass / gas.mesh.shapes[cell].volume;
                density * gas.sound(cell) / gas.gamma.sqrt() / amount
            }
        }
    }

    /// Shortest time in which dust crosses a cell or spreads over it.
    pub fn courant(&self, gas: &Gas, velocities: &[Vec3]) -> f64 {
        // Copies of cells of other processes do not have all their faces here.
        let times = gas.own().into_par_iter().map(|cell| {
            let wind = norm(sub(self.cells[cell].velocity(), velocities[cell]));
            let size = gas.thickness(cell);
            size / (wind + self.diffusion / size)
        });
        -gas.most(-times.reduce(|| f64::INFINITY, f64::min))
    }

    /// Prepares a step of the length `dt`, and tells the gas of the drag in it.
    pub fn prepare(&self, gas: &Gas, prepared: &mut Prepared, dt: f64) -> Ready {
        let count = self.cells.len();
        let states: Vec<Row> = (0..count)
            .into_par_iter()
            .map(|cell| {
                let [x, y, z] = self.cells[cell].velocity();
                let density = self.cells[cell].mass / gas.mesh.shapes[cell].volume;
                [density, x, y, z]
            })
            .collect();
        let row = |other: usize, boost: f64| boosted(states[other], boost);
        let mirror = |cell: usize, normal: Vec3| {
            let velocity = speed(&states[cell]);
            let [x, y, z] = shift(velocity, -2.0 * dot(velocity, normal), normal);
            [states[cell][0], x, y, z]
        };
        let free = gas.rows(|cell| {
            let mirror = |normal| mirror(cell, normal);
            flat(&gradients(&gas.mesh, cell, states[cell], row, mirror))
        });
        let free: Vec<_> = free.par_iter().map(folded).collect();
        let slopes = gas.rows(|cell| {
            let (here, mirror) = (states[cell], |normal| mirror(cell, normal));
            let bounds = |k, free, floor| (free, if k == 0 { floor } else { f64::NEG_INFINITY });
            flat(&limit(&gas.mesh, cell, &free, here, row, mirror, bounds))
        });
        let slopes = slopes.par_iter().map(folded).collect();
        let cells = (0..count).into_par_iter();
        let pressed: Vec<Vec3> = cells.clone().map(|cell| prepared.pressed(cell)).collect();
        let rates: Vec<f64> = cells.clone().map(|cell| self.rate(gas, cell)).collect();
        let (pushes, recoils) = cells
            .map(|cell| {
                let ratio = states[cell][0] / prepared.states[cell].density;
                let wind = sub(speed(&states[cell]), prepared.states[cell].velocity);
                let rate = rates[cell] * (1.0 + ratio);
                let push = relaxed(wind, pressed[cell], rate, dt);
                // What drag adds: the change of the wind without that by pressure.
                let change = shift(sub(push, wind), dt, pressed[cell]);
                let part = 1.0 / (1.0 + ratio);
                (scale(part, change), scale(-ratio * part, change))
            })
            .unzip();
        prepared.push = recoils;
        Ready {
            states,
            slopes,
            around: prepared.states.iter().map(|state| state.density).collect(),
            pressed,
            rates,
            pushes,
            first: gas.own().start,
        }
    }

    /// Moves the dust between the cells, after the gas made the same step.
    pub fn flow(
        &mut self,
        gas: &Gas,
        ready: &mut Ready,
        moved: &Moved,
        dt: f64,
    ) -> Result<(), GasError> {
        if gas.part().is_some() {
            // The gas has copies of other cells now.
            let (now, first) = (gas.own().start, ready.first);
            let cells = gas.rows(|cell| self.cells[cell - now + first].row());
            self.cells = cells.into_par_iter().map(Grains::from_row).collect();
            *ready = ready.renewed(gas);
        }
        let count = self.cells.len();
        let (new, old) = (&gas.mesh, moved.old.as_ref().unwrap_or(&gas.mesh));
        let none = [[0.0; 3]; 4];
        let around: Vec<f64> = (0..count)
            .into_par_iter()
            .map(|cell| gas.cells[cell].mass / new.shapes[cell].volume)
            .collect();
        let spread = self.diffusion;
        let mut slopes = std::borrow::Cow::Borrowed(&ready.slopes);
        loop {
            let predicted: Vec<Row> = (0..count)
                .into_par_iter()
                .map(|cell| {
                    let (state, slopes) = (&ready.states[cell], &slopes[cell]);
                    let wind = sub(speed(state), moved.velocities[0][cell]);
                    let mut next: Row =
                        std::array::from_fn(|k| state[k] - dt * dot(wind, slopes[k]));
                    let divergence = slopes[1][0] + slopes[2][1] + slopes[3][2];
                    next[0] -= dt * state[0] * divergence;
                    if next[0] < 0.0 {
                        next = *state;
                    }
                    for k in 0..3 {
                        next[1 + k] += ready.pushes[cell][k];
                    }
                    boosted(next, moved.turned.get(cell).copied().unwrap_or(0.0))
                })
                .collect();
            let [start, end] = &moved.velocities;
            let near = |mesh: &Mesh| match gas.part() {
                // All faces of a divided mesh touch own cells.
                Some(_) => 0..mesh.len(),
                None => own_range(mesh.len()),
            };
            let states = &ready.states;
            let around_old = (spread, &ready.around[..]);
            let first = fluxes(old, near(old), states, &slopes, start, around_old);
            let second = fluxes(new, near(new), &predicted, &slopes, end, (spread, &around));
            let rows = gas.rows(|cell| {
                let mut row = self.cells[cell].row();
                for (mesh, fluxes) in [(old, &first), (new, &second)] {
                    for &index in mesh.faces_of(cell) {
                        let index = index as usize;
                        let left = mesh.faces[index].left as usize == cell;
                        let mut flux = fluxes[index];
                        if !left {
                            flux = carried(flux, -mesh.faces[index].boost);
                        }
                        let factor = if left { -0.5 * dt } else { 0.5 * dt };
                        row = std::array::from_fn(|k| row[k] + factor * flux[k]);
                    }
                    if std::ptr::eq(fluxes, &first)
                        && let Some(boost) = moved.turned.get(cell)
                    {
                        row = carried(row, *boost);
                    }
                }
                for &index in new.faces_of(cell) {
                    let face = &new.faces[index as usize];
                    if moved.slips.is_empty() || face.right == WALL {
                        continue;
                    }
                    let slip = moved.slips[index as usize];
                    let left = face.left as usize == cell;
                    let giver = if slip > 0.0 { face.right } else { face.left } as usize;
                    let boost = match (giver == cell, left) {
                        (true, _) => 0.0,
                        (_, true) => face.boost,
                        (_, false) => -face.boost,
                    };
                    let [density, x, y, z] = boosted(predicted[giver], boost);
                    let mass = density * if left { slip } else { -slip };
                    let given = [mass, mass * x, mass * y, mass * z];
                    row = std::array::from_fn(|k| row[k] + given[k]);
                }
                row
            });
            let bad: Vec<usize> = (0..count)
                .into_par_iter()
                .filter(|&cell| !(rows[cell][0] >= 0.0 && rows[cell].iter().all(|x| x.is_finite())))
                .collect();
            let own = gas.own();
            let worst = bad.iter().find(|&cell| own.contains(cell));
            let worst = worst.map_or(f64::INFINITY, |&cell| gas.name(cell) as f64);
            let worst = -gas.most(-worst);
            if worst.is_infinite() {
                self.cells = rows.into_par_iter().map(Grains::from_row).collect();
                return Ok(());
            }
            // Cells that lose all dust, and their neighbours, repeat the step without
            // gradients. After that, a failure is final.
            let mut level = vec![[0.0]; count];
            for mesh in [old, new] {
                for &cell in &bad {
                    for &index in mesh.faces_of(cell) {
                        let face = &mesh.faces[index as usize];
                        for side in [face.left, face.right] {
                            if side != WALL {
                                level[side as usize] = [1.0];
                            }
                        }
                    }
                }
            }
            if let Some(part) = gas.part() {
                part.renew(&mut level);
            }
            let mut changed = 0.0;
            for (slopes, _) in slopes
                .to_mut()
                .iter_mut()
                .zip(&level)
                .filter(|(_, level)| **level == [1.0])
            {
                if *slopes != none {
                    (*slopes, changed) = (none, 1.0);
                }
            }
            if gas.most(changed) == 0.0 {
                return Err(GasError::Empty(worst as usize));
            }
        }
    }

    /// Exchanges momentum with the gas. The kinetic energy that is lost heats the gas.
    pub fn drag(&mut self, gas: &mut Gas, ready: &Ready, dt: f64) {
        let after: Vec<f64> = (0..self.cells.len())
            .into_par_iter()
            .map(|cell| self.rate(gas, cell))
            .collect();
        let pairs = self.cells.par_iter_mut().zip(&mut gas.cells);
        pairs.enumerate().for_each(|(cell, (dust, gas))| {
            if dust.mass <= 0.0 {
                return;
            }
            let ratio = dust.mass / gas.mass;
            let rate = 0.5 * (ready.rates[cell] + after[cell]) * (1.0 + ratio);
            let wind = sub(dust.velocity(), gas.velocity());
            // The step of the gas has added its pressure already.
            let free = shift(wind, dt, ready.pressed[cell]);
            let left = relaxed(free, ready.pressed[cell], rate, dt);
            let change = scale(dust.mass / (1.0 + ratio), sub(left, wind));
            dust.momentum = add(dust.momentum, change);
            gas.momentum = sub(gas.momentum, change);
            // Half of the reduced mass times the change of the square of the wind.
            let reduced = dust.mass / (1.0 + ratio);
            let lost = 0.5 * reduced * (dot(wind, wind) - dot(left, left));
            let velocity = scale(1.0 / gas.mass, gas.momentum);
            let before = scale(1.0 / gas.mass, add(gas.momentum, change));
            let moving = 0.5 * gas.mass * (dot(velocity, velocity) - dot(before, before));
            gas.energy += moving + lost;
        });
    }

    /// Sums of mass and momentum.
    pub fn total(&self) -> Grains {
        self.cells
            .iter()
            .fold(Grains::default(), |sum, cell| Grains {
                mass: sum.mass + cell.mass,
                momentum: add(sum.momentum, cell.momentum),
            })
    }
}

/// Mass and momentum per time through the faces of the own cells, from left to right.
/// `spread` is the diffusion and `around` the density of the gas.
fn fluxes(
    mesh: &Mesh,
    own: Range<usize>,
    states: &[Row],
    slopes: &[[Vec3; 4]],
    velocities: &[Vec3],
    (spread, around): (f64, &[f64]),
) -> Vec<Row> {
    let at = |cell: usize, place: Vec3| -> Row {
        let offset = sub(place, mesh.shapes[cell].center);
        let row: Row = std::array::from_fn(|k| states[cell][k] + dot(slopes[cell][k], offset));
        if row[0] >= 0.0 { row } else { states[cell] }
    };
    mesh.faces
        .par_iter()
        .with_min_len(256)
        .map(|face| {
            let (left, right) = (face.left as usize, face.right as usize);
            if !own.contains(&left) && !own.contains(&right) {
                return [0.0; 4];
            }
            let inner = at(left, face.from_left);
            let (outer, frame) = if face.right == WALL {
                let velocity = speed(&inner);
                let [x, y, z] = shift(velocity, -2.0 * dot(velocity, face.normal), face.normal);
                ([inner[0], x, y, z], [0.0; 3])
            } else {
                let outer = at(right, sub(face.from_left, face.offset));
                (boosted(outer, face.boost), face_velocity(face, velocities))
            };
            let out = dot(sub(speed(&inner), frame), face.normal).max(0.0) * inner[0];
            let back = dot(sub(speed(&outer), frame), face.normal).min(0.0) * outer[0];
            let mut spreads = 0.0;
            if spread > 0.0 && face.right != WALL {
                let centers = sub(mesh.shapes[right].center, mesh.shapes[left].center);
                let apart = dot(add(face.offset, centers), face.normal);
                let part = |cell: usize| states[cell][0] / around[cell];
                let density = 0.5 * (around[left] + around[right]);
                spreads = spread * density * (part(left) - part(right)) / apart;
            }
            let out = out + spreads.max(0.0);
            let back = back + spreads.min(0.0);
            let mut flux = [out + back, 0.0, 0.0, 0.0];
            for k in 1..4 {
                flux[k] = out * inner[k] + back * outer[k];
            }
            flux.map(|value| value * face.area)
        })
        .collect()
}
