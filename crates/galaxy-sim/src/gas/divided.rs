//! Gas whose cells are divided among processes. Each holds its own cells and
//! copies of their neighbours, and takes the same steps as one process with all.

use super::{
    Conserved, FIELDS, GRAIN, Gas, GasError, Motion, PIECE, Prepared, Primitive, Row, from_row,
    to_row,
};
use crate::{
    vector::{Vec3, add, shift},
    voronoi::{Domain, Face, Mesh, MeshError, Shape, WALL, divided},
};
use mhd_parallel::peers::{Part, Peers, current, map_rows, share, share_joined};
use rayon::prelude::*;
use std::{ops::Range, sync::Arc};

/// Where the sites go in a step.
pub(super) struct Course {
    pub sites: Vec<Vec3>,
    /// Velocities of the sites at the start and at the end.
    pub velocities: [Vec<Vec3>; 2],
    /// What each cell gains along y by leaving through a side in x. Empty if none does.
    pub turned: Vec<f64>,
}

/// Contents, shape, state, velocity of the site, site and gradients of a cell.
const WHOLE: usize = FIELDS + 5 + FIELDS + 6 + 3 * FIELDS;

pub(super) fn flat(slopes: &[Vec3; FIELDS]) -> [f64; 3 * FIELDS] {
    std::array::from_fn(|k| slopes[k / 3][k % 3])
}

pub(super) fn folded(flat: &[f64; 3 * FIELDS]) -> [Vec3; FIELDS] {
    std::array::from_fn(|k| std::array::from_fn(|axis| flat[3 * k + axis]))
}

fn shape_row(shape: &Shape) -> [f64; 5] {
    let [x, y, z] = shape.center;
    [shape.volume, shape.reach, x, y, z]
}

fn shape(row: [f64; 5]) -> Shape {
    let [volume, reach, x, y, z] = row;
    Shape {
        volume,
        center: [x, y, z],
        reach,
    }
}

fn part_of<const N: usize>(row: &[f64], first: usize) -> [f64; N] {
    std::array::from_fn(|k| row[first + k])
}

fn peers() -> Arc<dyn Peers> {
    current().expect("a divided gas needs its peers")
}

/// Bounds of nearly equal runs of cells for each process. The sums of the volume
/// solver run over pieces of cells, which stay whole.
pub fn bounds(cells: usize, size: usize) -> Vec<usize> {
    let pieces = cells.div_ceil(PIECE);
    (0..=size)
        .map(|rank| (pieces * rank / size * PIECE).min(cells))
        .collect()
}

/// Shapes and faces around the own cells of a new mesh.
pub(super) fn mesh(
    part: &Part,
    sites: &[Vec3],
    reach: &[f64],
    domain: Domain,
) -> Result<(Vec<Shape>, Vec<Face>), MeshError> {
    divided::build(&*peers(), part.bounds(), sites, reach, domain)
}

/// Global indices of the cells that some faces touch.
fn touched(faces: &[Face], name: impl Fn(u32) -> u32 + Sync + Send) -> Vec<u32> {
    let sides = faces
        .par_iter()
        .flat_map_iter(|face| [face.left, face.right]);
    sides.filter(|&cell| cell != WALL).map(name).collect()
}

fn renamed(faces: &mut [Face], place: impl Fn(u32) -> u32 + Sync + Send) {
    faces.par_iter_mut().for_each(|face| {
        face.left = place(face.left);
        if face.right != WALL {
            face.right = place(face.right);
        }
    });
}

fn here<T: Copy + Send + Sync>(part: &Part, all: &[T]) -> Vec<T> {
    let cells = (0..part.len()).into_par_iter();
    cells.map(|cell| all[part.name(cell)]).collect()
}

fn place(part: &Part, name: u32) -> u32 {
    part.place(name as usize).expect("a cell without a copy") as u32
}

impl Gas {
    /// Gas divided among the current peers. Each process gives the sites, the
    /// contents and about the volumes of its own cells, those of [`bounds`] for
    /// `count` cells in all. Then [`Gas::sites`], [`Gas::cells`] and [`Gas::mesh`]
    /// also hold copies of neighbours, see [`Gas::own`]. All processes call
    /// [`Gas::refresh`], [`Gas::prepare`] and [`Gas::step`] together.
    pub fn divided(
        domain: Domain,
        gamma: f64,
        motion: Motion,
        count: usize,
        (sites, cells): (Vec<Vec3>, Vec<Conserved>),
        volumes: &[f64],
    ) -> Result<Self, GasError> {
        let peers = peers();
        let bounds = bounds(count, peers.size());
        let own = bounds[peers.rank() + 1] - bounds[peers.rank()];
        assert!(
            sites.len() == own && cells.len() == own && volumes.len() == own,
            "wrong number of own cells"
        );
        let reach: Vec<_> = volumes.iter().map(|&v| divided::guess(v)).collect();
        let (shapes, mut faces) = divided::build(&*peers, &bounds, &sites, &reach, domain)?;
        let part = Part::new(&*peers, &bounds, touched(&faces, |cell| cell));
        let part = part.map_err(|_| MeshError::Lost)?;
        let first = part.own().start;
        let rows = part.rows(GRAIN, |cell| shape_row(&shapes[cell - first]));
        renamed(&mut faces, |cell| place(&part, cell));
        let mesh = Mesh::from_faces(rows.into_iter().map(shape).collect(), faces);
        let sites = part.rows(GRAIN, |cell| sites[cell - first]);
        let cells = part.rows(GRAIN, |cell| to_row(&cells[cell - first]));
        Ok(Self {
            domain,
            gamma,
            motion,
            sites,
            cells: cells.into_iter().map(from_row).collect(),
            mesh,
            floor: [0.0; 2],
            added: 0.0,
            faint: 0.0,
            cool: 0.0,
            part: Some(Arc::new(part)),
        })
    }

    /// This gas, which all current peers hold as a whole, divided among them.
    /// Builds no mesh. See [`Gas::divided`].
    pub fn divide(&self) -> Result<Self, GasError> {
        assert!(self.part.is_none(), "the gas is divided already");
        let peers = peers();
        let bounds = bounds(self.len(), peers.size());
        let mine = bounds[peers.rank()] as u32..bounds[peers.rank() + 1] as u32;
        let faces = self.mesh.faces.par_iter().with_min_len(1024);
        let near = faces.filter(|face| mine.contains(&face.left) || mine.contains(&face.right));
        let mut faces: Vec<Face> = near.copied().collect();
        let part = Part::new(&*peers, &bounds, touched(&faces, |cell| cell));
        let part = part.map_err(|_| MeshError::Lost)?;
        renamed(&mut faces, |cell| place(&part, cell));
        Ok(Self {
            sites: here(&part, &self.sites),
            cells: here(&part, &self.cells),
            mesh: Mesh::from_faces(here(&part, &self.mesh.shapes), faces),
            part: Some(Arc::new(part)),
            ..*self
        })
    }

    /// The whole of a divided gas, for every process. Builds no mesh.
    pub fn unite(&self) -> Result<Self, GasError> {
        let part = self.part.as_ref().expect("the gas is not divided");
        let (peers, own) = (peers(), part.own());
        let rows = self.everywhere(|cell| -> [f64; 3 + FIELDS] {
            let (site, cell) = (self.sites[cell], to_row(&self.cells[cell]));
            std::array::from_fn(|k| if k < 3 { site[k] } else { cell[k - 3] })
        });
        let (sites, cells): (Vec<Vec3>, Vec<Conserved>) = rows
            .par_iter()
            .map(|row| (part_of(row, 0), from_row(part_of(row, 3))))
            .unzip();
        // The faces that others took from their cells come first.
        let faces = &self.mesh.faces;
        let before = faces.partition_point(|face| (face.left as usize) < own.start);
        let mut faces = faces[before..].to_vec();
        renamed(&mut faces, |cell| part.name(cell as usize) as u32);
        let own = (&self.mesh.shapes[own], &faces[..]);
        let mesh = Mesh::united(&*peers, part.bounds(), own, &sites, self.domain);
        Ok(Self {
            sites,
            cells,
            mesh: mesh.ok_or(MeshError::Lost)?,
            part: None,
            ..*self
        })
    }

    /// The values of the cells here from a table of all cells.
    pub(crate) fn here<T: Copy + Send + Sync>(&self, all: &[T]) -> Vec<T> {
        match &self.part {
            Some(part) => here(part, all),
            None => all.to_vec(),
        }
    }

    /// Rows of all cells for every process, each from the process with the cell.
    pub(crate) fn everywhere<const N: usize>(
        &self,
        row: impl Fn(usize) -> [f64; N] + Sync + Send,
    ) -> Vec<[f64; N]> {
        let own: Vec<_> = self.own().into_par_iter().map(row).collect();
        if self.part.is_none() {
            return own;
        }
        let all = share_joined(&*peers(), own.into_flattened());
        let all = all.unwrap_or_else(|error| panic!("lost contact: {error}"));
        all.as_chunks().0.to_vec()
    }

    /// Calls `work` for every cell here with its place and its index among all.
    pub(crate) fn each(&mut self, work: impl Fn(usize, usize, &mut Conserved) + Sync + Send) {
        let part = self.part.as_deref();
        let cells = self.cells.par_iter_mut().enumerate();
        cells.for_each(|(place, cell)| {
            work(place, part.map_or(place, |part| part.name(place)), cell);
        });
    }

    /// Which cells are here, if the gas is divided.
    pub fn part(&self) -> Option<&Part> {
        self.part.as_deref()
    }

    /// Places of the cells that belong to this process. All, unless the gas is divided.
    pub fn own(&self) -> Range<usize> {
        self.part.as_ref().map_or(0..self.len(), |part| part.own())
    }

    /// Index of a cell among all.
    pub fn name(&self, cell: usize) -> usize {
        self.part.as_ref().map_or(cell, |part| part.name(cell))
    }

    /// Number of all cells.
    pub fn count(&self) -> usize {
        let part = self.part.as_ref();
        part.map_or(self.len(), |part| part.bounds()[part.bounds().len() - 1])
    }

    /// Brings the copies of cells up to date after a change of the own ones.
    pub fn refresh(&mut self) {
        if let Some(part) = &self.part {
            let rows = part.rows(GRAIN, |cell| to_row(&self.cells[cell]));
            self.cells = rows.into_par_iter().map(from_row).collect();
        }
    }

    /// Replaces the contents of the own cells, and with them those of the copies.
    pub(crate) fn fill(&mut self, cell: impl Fn(usize) -> Conserved + Sync + Send) {
        let rows = self.rows(|place| to_row(&cell(place)));
        self.cells = rows.into_par_iter().map(from_row).collect();
    }

    /// Rows of all cells here, each found by the process to which the cell belongs.
    pub(crate) fn rows<const N: usize>(
        &self,
        work: impl Fn(usize) -> [f64; N] + Sync + Send,
    ) -> Vec<[f64; N]> {
        match &self.part {
            Some(part) => part.rows(GRAIN, work),
            None => map_rows(self.len(), GRAIN, work),
        }
    }

    /// The largest value of all processes that divide the gas.
    pub(crate) fn most(&self, value: f64) -> f64 {
        let mut value = [value];
        if self.part.is_some() {
            let done = peers().most(&mut value);
            done.unwrap_or_else(|error| panic!("lost contact: {error}"));
        }
        value[0]
    }

    /// The values of all processes that divide the gas, in the order of the cells.
    pub(super) fn joined(&self, own: Vec<f64>) -> Vec<f64> {
        if self.part.is_none() {
            return own;
        }
        let all = share(&*peers(), own);
        all.unwrap_or_else(|error| panic!("lost contact: {error}"))
            .concat()
    }

    /// Distance of the farthest corner of each own cell, with room for a step.
    pub(super) fn reach(&self) -> Vec<f64> {
        let shapes = self.mesh.shapes[self.own()].iter();
        shapes.map(|shape| 1.05 * shape.reach).collect()
    }

    pub(super) fn course(&self, prepared: &Prepared, domain: Domain, dt: f64) -> Course {
        let mut velocities = prepared.velocities.clone();
        let mut sites = self.sites.clone();
        // Cells that leave through a side in x come back as their own image there.
        let mut turns = Vec::new();
        for (cell, (site, velocity)) in sites.iter_mut().zip(&mut velocities).enumerate() {
            let (moved, steps) = domain.wrap_counted(shift(*site, dt, *velocity));
            // A site stops at a wall. The gas may still flow along it.
            if domain.contains(moved) {
                *site = moved;
                if steps != 0.0 {
                    turns.push((cell, -domain.boost(steps)));
                }
            } else {
                for k in (0..3).filter(|&k| !domain.periodic[k]) {
                    velocity[k] = 0.0;
                }
                let (moved, steps) = domain.wrap_counted(shift(*site, dt, *velocity));
                *site = moved;
                if steps != 0.0 {
                    turns.push((cell, -domain.boost(steps)));
                }
            }
        }
        let mut turned = vec![0.0; if turns.is_empty() { 0 } else { self.len() }];
        let mut after = velocities.clone();
        for &(cell, boost) in &turns {
            turned[cell] = boost;
            after[cell][1] += boost;
        }
        Course {
            sites,
            velocities: [velocities, after],
            turned,
        }
    }

    /// Adds copies of the new neighbours of the own cells and drops those of cells
    /// that touch them neither in the old nor in the new mesh.
    pub(super) fn widen(
        &mut self,
        part: &Part,
        prepared: &Prepared,
        (shapes, mut faces): (Vec<Shape>, Vec<Face>),
    ) -> (Prepared, Mesh) {
        let mut copies = touched(&self.mesh.faces, |cell| part.name(cell as usize) as u32);
        copies.extend(touched(&faces, |cell| cell));
        let next = Part::new(&*peers(), part.bounds(), copies);
        let next = next.unwrap_or_else(|error| panic!("lost contact: {error}"));
        // The own cells keep their order.
        let (before, now) = (part.own().start, next.own().start);
        let rows = next.rows(GRAIN, |cell| -> [f64; WHOLE] {
            let old = cell - now + before;
            let mut row = [0.0; WHOLE];
            let mut at = 0;
            let mut put = |values: &[f64]| {
                row[at..at + values.len()].copy_from_slice(values);
                at += values.len();
            };
            put(&to_row(&self.cells[old]));
            put(&shape_row(&self.mesh.shapes[old]));
            put(&prepared.states[old].row());
            put(&prepared.velocities[old]);
            put(&self.sites[old]);
            put(&flat(&prepared.slopes[old]));
            row
        });
        let states = FIELDS + 5;
        let motion = states + FIELDS;
        self.cells = (rows.par_iter())
            .map(|row| from_row(part_of::<FIELDS>(row, 0) as Row))
            .collect();
        self.sites = rows
            .par_iter()
            .map(|row| part_of(row, motion + 3))
            .collect();
        let old = rows.par_iter().map(|row| shape(part_of(row, FIELDS)));
        let mut old_faces = std::mem::take(&mut self.mesh.faces);
        renamed(&mut old_faces, |cell| {
            place(&next, part.name(cell as usize) as u32)
        });
        self.mesh = Mesh::from_faces(old.collect(), old_faces);
        renamed(&mut faces, |cell| place(&next, cell));
        let new = next.rows(GRAIN, |cell| shape_row(&shapes[cell - now]));
        let mesh = Mesh::from_faces(new.into_iter().map(shape).collect(), faces);
        let prepared = Prepared {
            states: (rows.par_iter())
                .map(|row| Primitive::from_row(part_of(row, states)))
                .collect(),
            slopes: (rows.par_iter())
                .map(|row| folded(&part_of(row, motion + 6)))
                .collect(),
            velocities: rows.par_iter().map(|row| part_of(row, motion)).collect(),
            courant: prepared.courant,
            push: if prepared.push.is_empty() {
                Vec::new()
            } else {
                next.rows(GRAIN, |cell| prepared.push[cell - now + before])
            },
        };
        self.part = Some(Arc::new(next));
        (prepared, mesh)
    }

    /// Centre of mass of a cell, moved back into a periodic box.
    pub fn home(&self, cell: usize) -> Vec3 {
        let center = add(self.sites[cell], self.mesh.shapes[cell].center);
        self.domain.wrap(center)
    }
}
