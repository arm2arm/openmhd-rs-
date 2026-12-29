//! Splits heavy cells and joins light ones to their neighbours.

use super::{Conserved, Gas, GasError, OWED, radius};
use crate::{
    system::{join, part_of},
    vector::{Vec3, add, dot, scale, sub},
    voronoi::{Mesh, WALL},
};

/// The cells after [`Gas::adapted`].
pub(crate) struct Adapted {
    pub sites: Vec<Vec3>,
    pub cells: Vec<Conserved>,
    pub mesh: Mesh,
    /// The old cell of each new one. A split cell has two.
    pub origins: Vec<usize>,
    pub joined: usize,
    pub split: usize,
}

impl Gas {
    /// The neighbours of a cell, each once.
    fn beside(&self, cell: usize) -> Vec<usize> {
        let faces = self.mesh.faces_of(cell).iter();
        let mut near: Vec<usize> = faces
            .map(|&index| &self.mesh.faces[index as usize])
            .filter(|face| face.right != WALL)
            .map(|face| (face.left as usize, face.right as usize))
            .map(|(left, right)| if left == cell { right } else { left })
            .filter(|&other| other != cell)
            .collect();
        near.sort_unstable();
        near.dedup();
        near
    }

    /// Joins the `light` cells to their neighbours and halves the `heavy` ones, both in
    /// this order. Returns nothing if there is none.
    ///
    /// A joined cell gives its contents to its neighbours in proportion to the volume they
    /// gain. The parts of a split cell share its contents by their volumes. Their sites
    /// start well apart, which moves the faces to the neighbours, and the volume that
    /// changes its owner takes its contents along. The neighbourhoods of all these
    /// cells are disjoint. The others wait for the next call.
    ///
    /// The mass changes its place without a force. `strength` times `pull` is the
    /// acceleration, and its work is added to what the cells are owed.
    pub(crate) fn adapted(
        &self,
        light: &[usize],
        heavy: &[usize],
        name: impl Fn(usize) -> u64,
        pull: &[Vec3],
        strength: f64,
    ) -> Result<Option<Adapted>, GasError> {
        let (count, mesh, domain) = (self.len(), &self.mesh, &self.domain);
        let mut busy = vec![false; count];
        let mut free = |cell: usize| {
            let near = self.beside(cell);
            if near.is_empty() || busy[cell] || near.iter().any(|&other| busy[other]) {
                return None;
            }
            busy[cell] = true;
            near.iter().for_each(|&other| busy[other] = true);
            Some((cell, near))
        };
        let joined: Vec<_> = light.iter().filter_map(|&cell| free(cell)).collect();
        let halved: Vec<_> = heavy.iter().filter_map(|&cell| free(cell)).collect();
        if joined.is_empty() && halved.is_empty() {
            return Ok(None);
        }
        let mut gone = vec![false; count];
        joined.iter().for_each(|(cell, _)| gone[*cell] = true);
        let mut origins: Vec<usize> = (0..count).filter(|&cell| !gone[cell]).collect();
        let mut place = vec![usize::MAX; count];
        for (new, &old) in origins.iter().enumerate() {
            place[old] = new;
        }
        let mut sites: Vec<Vec3> = origins.iter().map(|&cell| self.sites[cell]).collect();
        let mut cells: Vec<_> = origins.iter().map(|&cell| self.cells[cell]).collect();
        let kept = sites.len();
        for (cell, _) in &halved {
            let away = self.halves(*cell, name(*cell));
            let middle = self.center(*cell);
            sites[place[*cell]] = domain.wrap(sub(middle, away));
            sites.push(domain.wrap(add(middle, away)));
            origins.push(*cell);
        }
        let next = Mesh::new(&sites, self.domain).map_err(GasError::Mesh)?;
        let volume = |cell: usize| mesh.shapes[cell].volume;
        let gain = |cell: usize| next.shapes[place[cell]].volume - volume(cell);
        for (cell, near) in &joined {
            let whole = self.cells[*cell];
            let gains: Vec<f64> = near.iter().map(|&other| gain(other).max(0.0)).collect();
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
        }
        for (k, (cell, near)) in halved.iter().enumerate() {
            let (first, second) = (place[*cell], kept + k);
            for &other in near {
                let gain = gain(other);
                let (giver, taker) = if gain > 0.0 {
                    (*cell, place[other])
                } else {
                    (other, first)
                };
                let part = part_of(&self.cells[giver], gain.abs() / volume(giver));
                join(&mut cells[place[giver]], &part, -1.0);
                join(&mut cells[taker], &part, 1.0);
            }
            let (a, b) = (next.shapes[first].volume, next.shapes[second].volume);
            let part = part_of(&cells[first], b / (a + b));
            join(&mut cells[first], &part, -1.0);
            cells.push(part);
        }
        // Depths are those below the middle of the cell that left or split.
        let halves = halved.iter().enumerate();
        let halves = halves.map(|(k, (cell, near))| (*cell, near, vec![place[*cell], kept + k]));
        let left = joined.iter().map(|(cell, near)| (*cell, near, Vec::new()));
        for (cell, near, mut members) in left.chain(halves) {
            let origin = self.center(cell);
            let center = |new: usize| add(sites[new], next.shapes[new].center);
            let mut work = 0.0;
            for &new in &members {
                let away = domain.nearest_image(sub(center(new), origin));
                work += cells[new].mass * dot(pull[cell], away);
            }
            for &other in near {
                let (new, middle) = (place[other], self.center(other));
                let away = domain.nearest_image(sub(middle, origin));
                let old = dot(scale(0.5, add(pull[cell], pull[other])), away);
                let moved = domain.nearest_image(sub(center(new), middle));
                let deeper = dot(pull[other], moved);
                work += cells[new].mass * (old + deeper) - self.cells[other].mass * old;
                members.push(new);
            }
            let mass: f64 = members.iter().map(|&new| cells[new].mass).sum();
            for new in members {
                cells[new].tracers[OWED] += strength * work * cells[new].mass / mass;
            }
        }
        Ok(Some(Adapted {
            sites,
            cells,
            mesh: next,
            origins,
            joined: joined.len(),
            split: halved.len(),
        }))
    }

    /// Where the two parts of a split cell go, from its centre: along the widest
    /// of several directions, at most half of the way to the surface. The number
    /// `name` chooses the directions.
    pub(crate) fn halves(&self, cell: usize, name: u64) -> Vec3 {
        let mesh = &self.mesh;
        let shape = &mesh.shapes[cell];
        let reach = |along: Vec3| {
            mesh.faces_of(cell)
                .iter()
                .map(|&index| {
                    let face = &mesh.faces[index as usize];
                    let on_face = if face.left as usize == cell {
                        face.from_left
                    } else {
                        sub(face.from_left, face.offset)
                    };
                    let depth = dot(sub(on_face, shape.center), face.normal).abs();
                    depth / dot(along, face.normal).abs().max(1e-12)
                })
                .fold(f64::INFINITY, f64::min)
        };
        let (wide, along) = (0..8)
            .map(|k| direction(name.wrapping_add(k << 48)))
            .map(|along| (reach(along), along))
            .fold(
                (0.0, [0.0; 3]),
                |best, next| {
                    if next.0 > best.0 { next } else { best }
                },
            );
        let away = (0.5 * wide).min(0.4 * radius(shape));
        scale(away, along)
    }
}

/// A repeatable direction, evenly spread over the sphere.
fn direction(name: u64) -> Vec3 {
    let mut state = name;
    let mut next = || {
        state = state.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = state;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((z ^ (z >> 31)) >> 11) as f64 / (1_u64 << 53) as f64
    };
    let (height, angle) = (2.0 * next() - 1.0, std::f64::consts::TAU * next());
    let flat = (1.0 - height * height).sqrt();
    [flat * angle.cos(), flat * angle.sin(), height]
}
