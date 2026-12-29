//! Joins nearly empty cells to their neighbours.
//!
//! Where cold gas collapses to a layer, a cell can lose almost all its gas to the
//! cells around it. What is left is hot and tiny, and all steps become as short as
//! its own. [`Universe::merge`] removes such cells after a step.

use super::{CosmicError, Universe};
use crate::{
    gas::{GasError, OWED},
    system::{join, part_of},
    vector::{Vec3, add, dot, scale, sub},
    voronoi::{Mesh, WALL},
};
use rayon::prelude::*;

impl Universe {
    /// Whether [`Universe::lightest`] can be used with this box.
    pub(super) fn may_merge(&self) -> Result<bool, CosmicError> {
        if self.lightest <= 0.0 {
            return Ok(false);
        }
        if self.divided.is_some() || self.sources.is_some() {
            let what = "cells can only merge in an undivided box without stars";
            return Err(CosmicError::Setup(what));
        }
        Ok(true)
    }

    /// Removes cells lighter than [`Universe::lightest`], the lightest first. Each
    /// gives its contents to its neighbours in proportion to the volume they gain. The
    /// neighbourhoods of all removed cells are disjoint. `strength` times the pull is
    /// the acceleration, as in `flow`.
    pub(super) fn merge(&mut self, strength: f64) -> Result<(), CosmicError> {
        let count = self.gas.len();
        let mut light: Vec<usize> = (0..count)
            .into_par_iter()
            .filter(|&cell| self.gas.cells[cell].mass < self.lightest)
            .collect();
        if light.is_empty() {
            return Ok(());
        }
        light.sort_by(|&a, &b| {
            let mass = |cell: usize| self.gas.cells[cell].mass;
            mass(a).total_cmp(&mass(b)).then(a.cmp(&b))
        });
        let mesh = &self.gas.mesh;
        let mut busy = vec![false; count];
        let mut gone = vec![false; count];
        let mut removed: Vec<(usize, Vec<usize>)> = Vec::new();
        for cell in light {
            let faces = mesh.faces_of(cell).iter();
            let mut near: Vec<usize> = faces
                .map(|&index| &mesh.faces[index as usize])
                .filter(|face| face.right != WALL)
                .map(|face| (face.left as usize, face.right as usize))
                .map(|(left, right)| if left == cell { right } else { left })
                .filter(|&other| other != cell)
                .collect();
            near.sort_unstable();
            near.dedup();
            if near.is_empty() || busy[cell] || near.iter().any(|&other| busy[other]) {
                continue;
            }
            (busy[cell], gone[cell]) = (true, true);
            near.iter().for_each(|&other| busy[other] = true);
            removed.push((cell, near));
        }
        if removed.is_empty() {
            return Ok(());
        }
        let mut place = vec![usize::MAX; count];
        let left: Vec<usize> = (0..count).filter(|&cell| !gone[cell]).collect();
        for (new, &old) in left.iter().enumerate() {
            place[old] = new;
        }
        let sites: Vec<Vec3> = left.iter().map(|&cell| self.gas.sites[cell]).collect();
        let next = Mesh::new(&sites, self.gas.domain).map_err(GasError::Mesh)?;
        let mut cells: Vec<_> = left.iter().map(|&cell| self.gas.cells[cell]).collect();
        let domain = &self.gas.domain;
        for (cell, near) in &removed {
            let whole = self.gas.cells[*cell];
            let volume = |other: usize| mesh.shapes[other].volume;
            let gains: Vec<f64> = near
                .iter()
                .map(|&other| (next.shapes[place[other]].volume - volume(other)).max(0.0))
                .collect();
            let all: f64 = gains.iter().sum();
            let mut rest = whole;
            for (&other, gain) in near.iter().zip(&gains) {
                let share = if all > 0.0 {
                    gain / all
                } else {
                    1.0 / near.len() as f64
                };
                let part = part_of(&whole, share);
                join(&mut cells[place[other]], &part, 1.0);
                join(&mut rest, &part, -1.0);
            }
            // Rounding.
            join(&mut cells[place[near[0]]], &rest, 1.0);
            // The mass changed its place, and gravity did not pay for it. Depths
            // are those below the middle of the cell that left.
            let (origin, pull) = (self.gas.center(*cell), self.pull[*cell]);
            let mut work = 0.0;
            for &other in near {
                let away = domain.nearest_image(sub(self.gas.center(other), origin));
                let mean = scale(0.5, add(pull, self.pull[other]));
                let old = dot(mean, away);
                let moved = sub(next.shapes[place[other]].center, mesh.shapes[other].center);
                let deeper = dot(self.pull[other], moved);
                work +=
                    cells[place[other]].mass * (old + deeper) - self.gas.cells[other].mass * old;
            }
            let mass: f64 = near.iter().map(|&other| cells[place[other]].mass).sum();
            for &other in near {
                let cell = &mut cells[place[other]];
                cell.tracers[OWED] += strength * work * cell.mass / mass;
            }
        }
        self.merged += removed.len() as u64;
        self.pull = left
            .iter()
            .copied()
            .chain(count..self.pull.len())
            .map(|row| self.pull[row])
            .collect();
        self.loads.clear();
        (self.gas.sites, self.gas.cells, self.gas.mesh) = (sites, cells, next);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        cosmic::{Accuracy, GAMMA},
        gas::{Gas, Motion, Primitive, TRACERS},
        voronoi::Domain,
    };
    use cosmology::FlatLambdaCdm;

    /// Gas with irregular cells, some of them nearly empty.
    fn uneven() -> Universe {
        let mut state = 7_u64;
        let mut random = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 33) as f64 / (1_u64 << 31) as f64
        };
        let sites = (0..216).map(|_| [random(), random(), random()]).collect();
        let domain = Domain::cube(1.0, true);
        let mut gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |x| Primitive {
            density: 1.0 + 0.3 * (6.0 * x[0]).sin(),
            velocity: [x[1] - 0.5, 0.3 * x[2], -0.2 * x[0]],
            pressure: 0.1 + 0.05 * x[2],
            tracers: [0.0; TRACERS],
        })
        .unwrap();
        for cell in gas.cells.iter_mut().step_by(9) {
            *cell = part_of(cell, 1e-3);
        }
        // The mean density of the cosmology is 1.
        let all = gas.total().mass;
        gas.cells
            .iter_mut()
            .for_each(|cell| *cell = part_of(cell, 1.0 / all));
        let accuracy = Accuracy {
            mesh: 32,
            softening: 0.01,
            opening: 0.3,
            longest: 0.02,
            fall: 0.01,
            courant: 0.3,
            gas_steps: 4,
            cool: 0.0,
        };
        let background = FlatLambdaCdm::new(1.0, 1.0, 3.0 / (8.0 * std::f64::consts::PI)).unwrap();
        Universe::new(background, accuracy, 0.5, gas, Vec::new()).unwrap()
    }

    #[test]
    fn merging_conserves_all_and_gravity_pays_for_the_way() {
        let mut universe = uneven();
        universe.lightest = 0.05 / 216.0;
        let pull = [0.3, -0.2, 0.5];
        universe.pull.fill(pull);
        let before = universe.gas.total();
        let old: Vec<_> = (0..216)
            .map(|cell| (universe.gas.sites[cell], universe.gas.center(cell)))
            .collect();
        let masses: Vec<_> = universe.gas.cells.iter().map(|q| q.mass).collect();
        assert!(universe.may_merge().unwrap());
        universe.merge(2.0).unwrap();
        let (gas, after) = (&universe.gas, universe.gas.total());
        // Those next to a removed cell wait for the next step.
        assert!(universe.merged >= 5, "{} merged", universe.merged);
        assert_eq!(gas.len() as u64 + universe.merged, 216);
        assert_eq!(universe.pull.len(), gas.len());
        assert!((after.mass / before.mass - 1.0).abs() < 1e-14);
        assert!((after.energy / before.energy - 1.0).abs() < 1e-14);
        for k in 0..3 {
            assert!((after.momentum[k] - before.momentum[k]).abs() < 1e-15);
        }
        let volume: f64 = gas.mesh.shapes.iter().map(|shape| shape.volume).sum();
        assert!((volume - 1.0).abs() < 1e-12);
        // In a uniform field the work is that on the centre of all mass. The gas that
        // stayed moved with its cells, the rest to the nearest cells that took it.
        let owed = after.tracers[OWED] - before.tracers[OWED];
        let mut work = 0.0;
        for (cell, (site, middle)) in old.iter().enumerate() {
            if let Some(new) = gas.sites.iter().position(|x| x == site) {
                let moved = gas.domain.nearest_image(sub(gas.center(new), *middle));
                work += masses[cell] * dot(pull, moved);
                let gain = gas.cells[new].mass - masses[cell];
                if gain.abs() > 1e-12 * masses[cell] {
                    let (giver, _) = old
                        .iter()
                        .enumerate()
                        .filter(|(other, (site, _))| {
                            masses[*other] < 0.05 / 216.0 && !gas.sites.contains(site)
                        })
                        .map(|(_, (_, center))| {
                            let way = gas.domain.nearest_image(sub(gas.center(new), *center));
                            (way, dot(way, way))
                        })
                        .min_by(|a, b| a.1.total_cmp(&b.1))
                        .unwrap();
                    work += gain * dot(pull, giver);
                }
            }
        }
        let size = work.abs().max(1e-6);
        assert!((owed - 2.0 * work).abs() < 0.05 * size, "{owed} {work}");
    }

    #[test]
    fn merging_needs_an_undivided_box_without_stars_and_can_stay_off() {
        let mut universe = uneven();
        let cells = universe.gas.len();
        assert!(!universe.may_merge().unwrap());
        universe.step(0.501).unwrap();
        assert_eq!((universe.gas.len(), universe.merged), (cells, 0));
        universe.divided = Some(0);
        universe.lightest = 1e-3;
        assert!(universe.may_merge().is_err());
    }
}
