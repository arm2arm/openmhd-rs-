//! Keeps the masses of the gas cells close to each other.
//!
//! Where cold gas collapses to a layer, a cell can lose almost all its gas to the
//! cells around it. What is left is hot and tiny, and all steps become as short as
//! its own. Other cells gather many times the mean mass, and what they hold is not
//! resolved. [`Universe::adapt`] joins and splits such cells after a step.

use super::{CosmicError, Universe};

impl Universe {
    /// Whether [`Universe::lightest`] or [`Universe::heaviest`] is in use.
    pub(super) fn adapts(&self) -> Result<bool, CosmicError> {
        if self.lightest <= 0.0 && self.heaviest <= 0.0 {
            return Ok(false);
        }
        if self.divided.is_some() || self.sources.is_some() {
            let what = "cells can only join or split in an undivided box without stars";
            return Err(CosmicError::Setup(what));
        }
        if self.heaviest > 0.0 && self.heaviest <= 2.0 * self.lightest {
            return Err(CosmicError::Setup("the halves of a cell would join again"));
        }
        Ok(true)
    }

    /// Joins the cells below [`Universe::lightest`] to their neighbours, the lightest
    /// first, and halves those above [`Universe::heaviest`], the heaviest first.
    /// `strength` times the pull is the acceleration, as in `flow`.
    pub(super) fn adapt(&mut self, strength: f64) -> Result<(), CosmicError> {
        let mass = |cell: usize| self.gas.cells[cell].mass;
        let mut light: Vec<usize> = Vec::new();
        let mut heavy: Vec<usize> = Vec::new();
        for cell in 0..self.gas.len() {
            if mass(cell) < self.lightest {
                light.push(cell);
            } else if self.heaviest > 0.0 && mass(cell) > self.heaviest {
                heavy.push(cell);
            }
        }
        light.sort_by(|&a, &b| mass(a).total_cmp(&mass(b)).then(a.cmp(&b)));
        heavy.sort_by(|&a, &b| mass(b).total_cmp(&mass(a)).then(a.cmp(&b)));
        let name = |cell: usize| cell as u64 ^ self.steps.rotate_left(32);
        let (gas, pull) = (&self.gas, &self.pull);
        let Some(new) = gas.adapted(&light, &heavy, name, pull, strength)? else {
            return Ok(());
        };
        let dark = self.gas.len()..self.pull.len();
        let rows = new.origins.into_iter().chain(dark);
        self.pull = rows.map(|row| self.pull[row]).collect();
        self.loads.clear();
        self.merged += new.joined as u64;
        self.split += new.split as u64;
        (self.gas.sites, self.gas.cells, self.gas.mesh) = (new.sites, new.cells, new.mesh);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        cosmic::{Accuracy, Energy, GAMMA},
        gas::{Gas, Motion, OWED, Primitive, TRACERS},
        system::part_of,
        vector::{dot, sub},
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
        assert!(universe.adapts().unwrap());
        universe.adapt(2.0).unwrap();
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
    fn splitting_conserves_all_and_gravity_pays_for_the_way() {
        let mut universe = uneven();
        universe.heaviest = 5.0 / 216.0;
        // Heavy cells away from the sides of the box, where places do not jump.
        for i in 0..216 {
            let far = sub(universe.gas.center(i), [0.5; 3]);
            if far.iter().all(|x| x.abs() < 0.25) {
                let cell = &mut universe.gas.cells[i];
                *cell = part_of(cell, 12.0);
            }
        }
        let pull = [0.3, -0.2, 0.5];
        universe.pull.fill(pull);
        let before = universe.gas.total();
        // The work on all mass in a uniform field.
        let depth = |universe: &Universe| {
            let gas = &universe.gas;
            let cells = gas.cells.iter().enumerate();
            cells.fold(0.0, |sum, (i, q)| {
                sum + q.mass * dot(pull, sub(gas.center(i), [0.5; 3]))
            })
        };
        let (old, heavy) = (depth(&universe), universe.heaviest);
        let above = |universe: &Universe| {
            let cells = universe.gas.cells.iter();
            cells.filter(|q| q.mass > heavy).count()
        };
        let first = above(&universe);
        assert!(universe.adapts().unwrap());
        universe.adapt(2.0).unwrap();
        let (gas, after) = (&universe.gas, universe.gas.total());
        assert!(universe.split >= 2);
        assert_eq!(gas.len() as u64, 216 + universe.split);
        assert_eq!(universe.pull.len(), gas.len());
        assert!((after.mass / before.mass - 1.0).abs() < 1e-14);
        assert!((after.energy / before.energy - 1.0).abs() < 1e-14);
        for k in 0..3 {
            assert!((after.momentum[k] - before.momentum[k]).abs() < 1e-15);
        }
        assert!(gas.cells.iter().all(|q| q.mass > 0.0 && q.thermal() > 0.0));
        let volume: f64 = gas.mesh.shapes.iter().map(|shape| shape.volume).sum();
        assert!((volume - 1.0).abs() < 1e-12);
        let (owed, work) = (
            after.tracers[OWED] - before.tracers[OWED],
            2.0 * (depth(&universe) - old),
        );
        assert!(
            (owed - work).abs() < 0.05 * work.abs().max(1e-5),
            "{owed} {work}"
        );
        // A few more rounds reach the cells whose neighbours were busy.
        assert!(first >= 5);
        for _ in 0..200 {
            universe.adapt(2.0).unwrap();
        }
        assert_eq!(above(&universe), 0);
    }

    #[test]
    fn a_split_box_goes_on_and_keeps_its_budgets() {
        let mut universe = uneven();
        (universe.lightest, universe.heaviest) = (0.5 / 216.0, 1.5 / 216.0);
        let (first, begin) = (universe.energy(), universe.gas.total());
        for _ in 0..12 {
            universe.step(1.0).unwrap();
        }
        assert!(universe.split > 0 && universe.merged > 0);
        let now = universe.energy();
        let released = universe.released_now().unwrap();
        let sum = |e: &Energy| e.thermal + e.owed + e.kinetic;
        let open = sum(&now) + released - sum(&first);
        assert!(open.abs() < 0.02 * now.kinetic, "{open} {}", now.kinetic);
        let end = universe.gas.total();
        assert!((end.mass / begin.mass - 1.0).abs() < 1e-13);
        let size = universe.momentum().1;
        for (end, begin) in end.momentum.iter().zip(begin.momentum) {
            assert!((end - begin).abs() < 1e-12 * size, "{end} {begin} {size}");
        }
    }

    #[test]
    fn adapting_needs_an_undivided_box_without_stars_and_can_stay_off() {
        let mut universe = uneven();
        let cells = universe.gas.len();
        assert!(!universe.adapts().unwrap());
        universe.step(0.501).unwrap();
        assert_eq!((universe.gas.len(), universe.merged), (cells, 0));
        (universe.lightest, universe.heaviest) = (0.5, 1.0);
        assert!(universe.adapts().is_err(), "halves would join again");
        universe.heaviest = 1.1;
        assert!(universe.adapts().unwrap());
        universe.divided = Some(0);
        assert!(universe.adapts().is_err());
    }
}
