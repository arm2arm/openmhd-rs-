//! Compressible gas on a moving Voronoi mesh.
//!
//! One step evaluates the fluxes twice, on the old and on the new mesh, and
//! takes their mean (Pakmor et al. 2016). Both evaluations use the gradients of
//! the old mesh. The new mesh serves again as the old one of the next step.

use crate::{
    cosmic::hilbert,
    vector::{Vec3, add, cross, dot, norm, scale, shift, sub},
    voronoi::{Domain, Face, Mesh, MeshError, Shape, WALL},
};
use mhd_parallel::peers::{Part, Peers, current, map_rows, noted, own_range, share_joined, timed};
use rayon::prelude::*;
use std::{num::NonZeroUsize, ops::Range, sync::Arc};

mod adapt;
mod divided;
#[cfg(test)]
pub(crate) mod planar;
mod reservoirs;
#[cfg(test)]
pub(crate) mod shock_entropy;
pub use divided::bounds;
use divided::{Course, flat, folded};

/// Number of quantities carried with the gas mass.
pub const TRACERS: usize = 4;
/// The tracer for work of gravity that the gas has not yet received. It is an
/// energy and may be negative. See `settle` in `system`.
pub const OWED: usize = 2;
/// The tracer for the gas mass times its entropy P / ρ^γ. Only used with
/// [`Gas::faint`].
pub const ENTROPY: usize = 3;
/// Part of the local range by which a face value may leave it.
const OVERSHOOT: f64 = 0.05;
/// Largest hole below zero that the floor of the thermal energy may fill, in
/// units of the floor. A step that makes a larger one fails.
const DEEPEST: f64 = 2.0;
const FIELDS: usize = 5 + TRACERS;
type Row = [f64; FIELDS];

/// Contents of a cell.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Conserved {
    pub mass: f64,
    pub momentum: Vec3,
    /// Thermal and kinetic energy.
    pub energy: f64,
    /// Masses of metals and cold clouds, the energy [`OWED`] and [`ENTROPY`].
    pub tracers: [f64; TRACERS],
}

impl Conserved {
    pub fn velocity(&self) -> Vec3 {
        scale(1.0 / self.mass, self.momentum)
    }

    pub fn thermal(&self) -> f64 {
        self.energy - 0.5 * dot(self.momentum, self.momentum) / self.mass
    }

    /// Changes the velocity and keeps the thermal energy.
    pub fn kick(&mut self, change: Vec3) {
        let before = self.momentum;
        self.momentum = shift(before, self.mass, change);
        self.energy += dot(before, change) + 0.5 * self.mass * dot(change, change);
    }
}

/// Mass, momentum and energy, or their fluxes, for an observer to whom all moves
/// faster along y by `boost`.
fn boosted(mut row: Row, boost: f64) -> Row {
    if boost != 0.0 {
        row[4] += boost * (row[2] + 0.5 * boost * row[0]);
        row[2] += boost * row[0];
    }
    row
}

/// State of the gas at a point.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Primitive {
    pub density: f64,
    pub velocity: Vec3,
    pub pressure: f64,
    /// Tracer masses per gas mass.
    pub tracers: [f64; TRACERS],
}

impl Primitive {
    fn row(&self) -> Row {
        let mut row = [0.0; FIELDS];
        row[0] = self.density;
        row[1..4].copy_from_slice(&self.velocity);
        row[4] = self.pressure;
        row[5..].copy_from_slice(&self.tracers);
        row
    }

    fn from_row(row: Row) -> Self {
        Self {
            density: row[0],
            velocity: [row[1], row[2], row[3]],
            pressure: row[4],
            tracers: std::array::from_fn(|k| row[5 + k]),
        }
    }

    /// The state for an observer to whom all moves faster along y by `boost`.
    fn boosted(mut self, boost: f64) -> Self {
        self.velocity[1] += boost;
        self
    }

    fn usable(&self) -> bool {
        self.density > 0.0
            && self.pressure > 0.0
            && self.density.is_finite()
            && self.pressure.is_finite()
    }

    /// The state behind a wall.
    fn mirrored(&self, normal: Vec3) -> Self {
        let velocity = shift(self.velocity, -2.0 * dot(self.velocity, normal), normal);
        Self { velocity, ..*self }
    }
}

/// Reasons for which a step is refused. The gas keeps its old state.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GasError {
    Mesh(MeshError),
    /// The step would leave a cell without mass or thermal energy.
    Empty(usize),
    /// Conservative donor transport could not keep a passive mass nonnegative.
    Reservoir(usize),
}

impl std::fmt::Display for GasError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Mesh(error) => error.fmt(formatter),
            Self::Empty(cell) => write!(formatter, "cell {cell} would lose all mass or energy"),
            Self::Reservoir(cell) => write!(formatter, "invalid passive mass in cell {cell}"),
        }
    }
}

impl std::error::Error for GasError {}

impl From<MeshError> for GasError {
    fn from(error: MeshError) -> Self {
        Self::Mesh(error)
    }
}

/// Motion of the sites.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Motion {
    /// The sites stay where they are.
    Fixed,
    /// The sites follow the gas and are steered towards the centres of their cells.
    Flow,
    /// The sites follow the gas only. For tests of the steering.
    Drift,
    /// As `Flow`, but flat cells are steered by [`Gas::layered`].
    Layered,
    /// As `Layered`, but the sites of a stack of flat cells move sideways together.
    /// See [`Gas::columns`]. Not for a divided mesh.
    Columns,
    /// As `Layered`, for layers that collapse faster than sound. The sites are
    /// steered as fast as their neighbours come nearer, and the time step also ends
    /// before two of them can meet.
    Collapsing,
    /// As `Collapsing`, but only cells with a face that is seen under a large angle
    /// are steered, as in Vogelsberger et al. (2012). See [`Gas::angle`].
    Angled,
    /// As `Collapsing`, but the sites of a stack of flat cells move sideways
    /// together as with `Columns`. Not for a divided mesh.
    Stacked,
}

impl Motion {
    /// The time step ends before two sites or the gas of their cells can meet, and
    /// flat cells are steered as fast as their neighbours come nearer.
    fn meets(self) -> bool {
        matches!(self, Self::Collapsing | Self::Angled | Self::Stacked)
    }
}

/// Stacks of flat cells.
pub(crate) struct Columns {
    /// The column of each cell, or [`Columns::NONE`].
    pub of: Vec<u32>,
    /// The direction from site to site in each column.
    pub axes: Vec<Vec3>,
}

impl Columns {
    pub const NONE: u32 = u32::MAX;

    /// Gives every site of a column the same sideways velocity.
    fn align(&self, velocities: &mut [Vec3], sideways: &[Vec3]) {
        velocities
            .par_iter_mut()
            .zip(&self.of)
            .filter(|(_, column)| **column != Self::NONE)
            .for_each(|(velocity, &column)| {
                let axis = self.axes[column as usize];
                *velocity = shift(sideways[column as usize], dot(*velocity, axis), axis);
            });
    }
}

enum SlipWork {
    FinalDensity,
    TransportedMass,
}

struct SlipTransfers<'a> {
    volumes: &'a [f64],
    donor_density: Option<&'a [f64]>,
}

/// The gas and its mesh.
#[derive(Clone)]
pub struct Gas {
    pub domain: Domain,
    pub gamma: f64,
    pub motion: Motion,
    pub sites: Vec<Vec3>,
    pub cells: Vec<Conserved>,
    pub mesh: Mesh,
    /// Least thermal energy per mass of the gas outside cold clouds, and of the
    /// clouds, whose mass is the second tracer. With zeros, a step that would
    /// empty a cell of thermal energy fails instead.
    pub floor: [f64; 2],
    /// Energy added so far to hold the floor.
    pub added: f64,
    /// In fast, cold flow the heat is a small difference of large energies, and
    /// errors of the fluxes spoil it. If this is not zero, the entropy is carried
    /// along. It gives the heat of a cell while the energy shows less than
    /// this part of ½ (r ∇v)², with the radius r of the cell. What the energy
    /// shows in excess or lacks goes to [`OWED`], so that energy plus [`OWED`]
    /// stays conserved. See [`Gas::trust_entropy`].
    pub faint: f64,
    /// Heat per mass up to which gas also never gets less than its entropy
    /// says. There, errors of many steps can add up to more than the heat.
    /// In hotter gas the energy is right: the entropy of a mixture is too high.
    pub cool: f64,
    /// Which cells of all are here, if the processes divide the gas. See [`Gas::divided`].
    part: Option<Arc<Part>>,
}

impl Gas {
    /// Builds the mesh and fills each cell from the state at its centre.
    pub fn new(
        domain: Domain,
        gamma: f64,
        motion: Motion,
        sites: Vec<Vec3>,
        state: impl Fn(Vec3) -> Primitive + Sync,
    ) -> Result<Self, GasError> {
        let mesh = Mesh::new(&sites, domain)?;
        let cells = (0..sites.len())
            .into_par_iter()
            .map(|cell| {
                let shape = &mesh.shapes[cell];
                let (place, steps) = domain.wrap_counted(add(sites[cell], shape.center));
                let q = state(place).boosted(domain.boost(steps));
                conserved(&q, shape.volume, gamma)
            })
            .collect();
        Ok(Self {
            domain,
            gamma,
            motion,
            sites,
            cells,
            mesh,
            floor: [0.0; 2],
            added: 0.0,
            faint: 0.0,
            cool: 0.0,
            part: None,
        })
    }

    /// Builds the mesh of a stored state.
    pub fn restore(
        domain: Domain,
        gamma: f64,
        motion: Motion,
        sites: Vec<Vec3>,
        cells: Vec<Conserved>,
    ) -> Result<Self, GasError> {
        let mesh = Mesh::new(&sites, domain)?;
        Ok(Self {
            domain,
            gamma,
            motion,
            sites,
            cells,
            mesh,
            floor: [0.0; 2],
            added: 0.0,
            faint: 0.0,
            cool: 0.0,
            part: None,
        })
    }

    /// Sets [`Gas::faint`] and the entropy of every cell from its heat.
    pub fn trust_entropy(&mut self, faint: f64) {
        self.faint = faint;
        let gamma = self.gamma;
        for (cell, shape) in self.cells.iter_mut().zip(&self.mesh.shapes) {
            cell.tracers[ENTROPY] = entropy(cell.thermal(), cell.mass, shape.volume, gamma);
        }
    }

    /// Divides the energy of a cell into heat and [`OWED`]. See [`Gas::faint`].
    fn sort_heat(&self, q: &mut Conserved, volume: f64, slopes: &[Vec3; FIELDS], size: f64) {
        if self.faint == 0.0 || q.mass <= 0.0 || q.tracers[ENTROPY] <= 0.0 {
            return;
        }
        let shear: f64 = (1..4).map(|k| dot(slopes[k], slopes[k])).sum();
        let unsure = self.faint * 0.5 * q.mass * size * size * shear;
        let old = q.thermal();
        let shown = old + q.tracers[OWED];
        // The inverse of `entropy`.
        let kept =
            q.tracers[ENTROPY] * (q.mass / volume).powf(self.gamma - 1.0) / (self.gamma - 1.0);
        let least = if kept > self.cool * q.mass { 0.0 } else { kept };
        let heat = if shown > unsure.max(least) {
            q.tracers[ENTROPY] = entropy(shown, q.mass, volume, self.gamma);
            shown
        } else {
            kept
        };
        q.energy += heat - old;
        q.tracers[OWED] = shown - heat;
    }

    pub fn len(&self) -> usize {
        self.cells.len()
    }

    pub fn is_empty(&self) -> bool {
        self.cells.is_empty()
    }

    /// Mean state of a cell.
    pub fn primitive(&self, cell: usize) -> Primitive {
        let (q, volume) = (&self.cells[cell], self.mesh.shapes[cell].volume);
        Primitive {
            density: q.mass / volume,
            velocity: q.velocity(),
            pressure: (self.gamma - 1.0) * q.thermal() / volume,
            tracers: q.tracers.map(|tracer| tracer / q.mass),
        }
    }

    /// Centre of mass of a cell.
    pub fn center(&self, cell: usize) -> Vec3 {
        add(self.sites[cell], self.mesh.shapes[cell].center)
    }

    /// Speed of sound in a cell.
    pub fn sound(&self, cell: usize) -> f64 {
        let q = &self.cells[cell];
        (self.gamma * (self.gamma - 1.0) * q.thermal() / q.mass)
            .max(0.0)
            .sqrt()
    }

    /// Radius of a round cell. For a flat cell, a length nearer to its thickness.
    pub(crate) fn thickness(&self, cell: usize) -> f64 {
        let area: f64 = self
            .mesh
            .faces_of(cell)
            .iter()
            .map(|&f| self.mesh.faces[f as usize].area)
            .sum();
        3.7 * self.mesh.shapes[cell].volume / area
    }

    /// Builds the mesh again after sites were added, removed or moved.
    pub fn remesh(&mut self) -> Result<(), GasError> {
        self.mesh = Mesh::new(&self.sites, self.domain)?;
        Ok(())
    }

    /// Puts the cells of a whole gas in order along a Peano–Hilbert curve and builds
    /// their mesh. Returns the old places in the new order, for [`sorted`].
    pub(crate) fn sort(&mut self) -> Result<Vec<usize>, GasError> {
        let keys = self.sites.par_iter().enumerate();
        let mut order: Vec<_> = keys.map(|(i, &x)| (hilbert(x, &self.domain), i)).collect();
        order.par_sort_unstable();
        let order: Vec<usize> = order.into_iter().map(|(_, i)| i).collect();
        let sites = sorted(&order, &self.sites);
        self.mesh = Mesh::new(&sites, self.domain)?;
        self.sites = sites;
        self.cells = sorted(&order, &self.cells);
        Ok(order)
    }

    /// Prepares a step: states, gradients and velocities of the sites.
    pub fn prepare(&self) -> Prepared {
        let states: Vec<_> = (0..self.len())
            .into_par_iter()
            .map(|cell| self.primitive(cell))
            .collect();
        // The limiter looks at the neighbours too.
        let free: Vec<_> = if self.part.is_some() {
            let free = self.rows(|cell| flat(&self.slopes(cell, &states)));
            free.par_iter().map(folded).collect()
        } else {
            let near = self.near(&self.mesh);
            (0..self.len())
                .into_par_iter()
                .with_min_len(64)
                .map(|cell| {
                    if near[cell] {
                        self.slopes(cell, &states)
                    } else {
                        [[0.0; 3]; FIELDS]
                    }
                })
                .collect()
        };
        let slopes = self.rows(|cell| flat(&self.limited(cell, &states, &free)));
        let slopes: Vec<[Vec3; FIELDS]> = slopes.par_iter().map(folded).collect();
        let collapsing = self.motion.meets();
        let wanted = |cell: usize| self.site_velocity(cell, &states[cell], &slopes[cell]);
        // The steering of flat cells and their thickness need all of their faces.
        let mut wanted: Vec<_> = if collapsing && self.part.is_some() {
            self.rows(wanted)
        } else {
            (0..self.len()).into_par_iter().map(wanted).collect()
        };
        let sizes: Vec<_> = if collapsing {
            let size = |cell: usize| radius(&self.mesh.shapes[cell]).min(self.widths(cell).1);
            self.rows(|cell| [size(cell)])
        } else {
            let shapes = self.mesh.shapes.par_iter();
            shapes.map(|shape| [radius(shape)]).collect()
        };
        let columns = matches!(self.motion, Motion::Columns | Motion::Stacked).then(|| {
            let columns = self.columns();
            let sideways = self.sideways(&columns, &wanted);
            columns.align(&mut wanted, &sideways);
            (columns, sideways)
        });
        let mut velocities: Vec<_> = if self.part.is_some() {
            self.rows(|cell| self.without_spin(cell, &wanted, &sizes))
        } else {
            (0..self.len())
                .into_par_iter()
                .map(|cell| self.without_spin(cell, &wanted, &sizes))
                .collect()
        };
        if let Some((columns, sideways)) = columns {
            // A close site outside the column may have pulled at one of its cells.
            columns.align(&mut velocities, &sideways);
        }
        // Radius over the fastest signal, relative to the moving site.
        let courant = self
            .own()
            .into_par_iter()
            .map(|cell| {
                let signal = self.sound(cell) + norm(sub(states[cell].velocity, velocities[cell]));
                self.thickness(cell) / signal
            })
            .reduce(|| f64::INFINITY, f64::min);
        let courant = if collapsing {
            courant.min(self.meeting(&states, &velocities))
        } else {
            courant
        };
        Prepared {
            states,
            slopes,
            velocities,
            courant: -self.most(-courant),
            push: Vec::new(),
        }
    }

    /// The own cells of this process and their neighbours, or all cells.
    fn near(&self, mesh: &Mesh) -> Vec<bool> {
        let own = own_range(mesh.len());
        let mut near = vec![own.len() == mesh.len(); mesh.len()];
        for cell in own {
            near[cell] = true;
            for &index in mesh.faces_of(cell) {
                let face = &mesh.faces[index as usize];
                near[face.left as usize] = true;
                if face.right != WALL {
                    near[face.right as usize] = true;
                }
            }
        }
        near
    }

    fn site_velocity(&self, cell: usize, state: &Primitive, slopes: &[Vec3; FIELDS]) -> Vec3 {
        if self.motion == Motion::Fixed {
            return [0.0; 3];
        }
        if self.motion == Motion::Drift {
            return state.velocity;
        }
        if self.motion == Motion::Angled {
            return shift(state.velocity, 1.0, self.turned_in(cell, slopes));
        }
        let round = self.steering(cell, slopes);
        if matches!(
            self.motion,
            Motion::Layered | Motion::Columns | Motion::Collapsing | Motion::Stacked
        ) && let Some((flat, push)) = self.layered(cell, slopes)
        {
            let mixed = shift(scale(1.0 - flat, round), flat, push);
            return shift(state.velocity, 1.0, mixed);
        }
        if round == [0.0; 3] {
            return state.velocity;
        }
        shift(state.velocity, 1.0, round)
    }

    /// Velocity that brings a site back to the centre of a round cell.
    fn steering(&self, cell: usize, slopes: &[Vec3; FIELDS]) -> Vec3 {
        let shape = &self.mesh.shapes[cell];
        let (radius, distance) = (radius(shape), norm(shape.center));
        // Springel (2010), Eq. (63), with the shear added to the speed of sound.
        let part = ((distance / (0.25 * radius) - 0.9) / 0.2).clamp(0.0, 1.0);
        if part == 0.0 {
            return [0.0; 3];
        }
        let speed = self.sound(cell) + radius * shear(slopes);
        scale(part * speed / distance, shape.center)
    }

    /// The largest angle under which a site sees a face: the radius of a circle with the
    /// area of the face, over the distance from the site to its plane.
    fn angle(&self, cell: usize) -> f64 {
        let seen = |&index: &u32| {
            let face = &self.mesh.faces[index as usize];
            let away = if face.right == WALL {
                dot(face.from_left, face.normal).abs()
            } else {
                0.5 * norm(face.offset)
            };
            (face.area / std::f64::consts::PI).sqrt() / away
        };
        let faces = self.mesh.faces_of(cell).iter();
        faces.map(seen).fold(0.0, f64::max)
    }

    /// Velocity that brings a site back to the centre of its cell if it is far from it
    /// for the size of a face. Vogelsberger et al. (2012), section 2.2.2, with
    /// β = 2.25 and half the speed of sound. A site off the centre of a cell without
    /// such a face stays there: pushing it moves the mesh out of dense gas. Flat
    /// cells follow [`Gas::layered`], in the same part.
    fn turned_in(&self, cell: usize, slopes: &[Vec3; FIELDS]) -> Vec3 {
        const LARGE: f64 = 2.25;
        let part = ((self.angle(cell) - 0.75 * LARGE) / (0.25 * LARGE)).clamp(0.0, 1.0);
        if part == 0.0 {
            return [0.0; 3];
        }
        let shape = &self.mesh.shapes[cell];
        // A site in the centre has no direction to go.
        let distance = norm(shape.center).max(1e-6 * radius(shape));
        let round = scale(part * 0.5 * self.sound(cell) / distance, shape.center);
        match self.layered(cell, slopes) {
            Some((flat, push)) => shift(scale(1.0 - flat, round), flat * part, push),
            None => round,
        }
    }

    /// How fast `b` comes nearer to `a`, for the velocities of the cells on the left
    /// and on the right of a face. Negative if they move apart.
    fn approach(face: &Face, a: Vec3, b: Vec3) -> f64 {
        let mut apart = sub(b, a);
        apart[1] += face.boost;
        -dot(apart, face.offset) / norm(face.offset)
    }

    /// How fast the gas of the neighbours moves in a flat cell's view: how fast
    /// those on top of it at most come nearer, and how fast those beside it at most
    /// move along the layer. `across` is from [`Gas::widths`].
    fn closing(&self, cell: usize, across: &[Vec3; 3]) -> [f64; 2] {
        let normal = |x: Vec3| -> Vec3 { std::array::from_fn(|k| dot(across[k], x)) };
        let velocity = |cell: u32| self.cells[cell as usize].velocity();
        let mut speeds = [0.0_f64; 2];
        for &index in self.mesh.faces_of(cell) {
            let face = &self.mesh.faces[index as usize];
            if face.right == WALL {
                continue;
            }
            let high = normal(face.offset);
            let (a, b) = (velocity(face.left), velocity(face.right));
            if 2.0 * dot(high, high) > dot(face.offset, face.offset) {
                speeds[0] = speeds[0].max(Self::approach(face, a, b));
            } else {
                let mut apart = sub(b, a);
                apart[1] += face.boost;
                speeds[1] = speeds[1].max(norm(sub(apart, normal(apart))));
            }
        }
        speeds
    }

    /// The shortest time in which two neighbouring sites, or the gas of their cells,
    /// would meet. The speed of sound says nothing about that in cold gas.
    fn meeting(&self, states: &[Primitive], velocities: &[Vec3]) -> f64 {
        let time = |&index: &u32| {
            let face = &self.mesh.faces[index as usize];
            if face.right == WALL {
                return f64::INFINITY;
            }
            let (left, right) = (face.left as usize, face.right as usize);
            let sites = Self::approach(face, velocities[left], velocities[right]);
            let gas = Self::approach(face, states[left].velocity, states[right].velocity);
            let speed = sites.max(gas);
            if speed > 0.0 {
                norm(face.offset) / speed
            } else {
                f64::INFINITY
            }
        };
        let own = self.own().into_par_iter();
        own.map(|cell| self.mesh.faces_of(cell).iter().map(time))
            .map(|times| times.fold(f64::INFINITY, f64::min))
            .reduce(|| f64::INFINITY, f64::min)
    }

    /// How flat a cell is, from 0 to 1, and the steering of a flat cell. None for
    /// a cell more than half as thick as it is wide.
    ///
    /// Two sites on top of each other are only a thickness apart. If one of them
    /// slips sideways by s, their common face tilts by s over the thickness, and
    /// its edge moves by the thickness as soon as s reaches twice the thickness
    /// squared over the width. The offset is therefore split. Across the layer it
    /// is compared with the thickness. Along the layer it is compared with the
    /// width, and the push is only as fast as the flow deforms the cell. The speed
    /// of sound would differ from layer to layer and shear the stack.
    ///
    /// In a collapse the gas falls onto a layer much faster than sound, and the site
    /// of the next layer moves with it although it lies at the edge that hardly moves.
    /// `Collapsing` therefore pushes across the layer as fast as the neighbours come
    /// nearer. Along the layer it compares with the cells beside, because the
    /// gradients in such a thin cell are wrong by more than what is needed.
    fn layered(&self, cell: usize, slopes: &[Vec3; FIELDS]) -> Option<(f64, Vec3)> {
        let shape = &self.mesh.shapes[cell];
        let (across, thickness, width) = self.widths(cell);
        let flat = (2.0 - 4.0 * thickness / width).clamp(0.0, 1.0);
        if flat == 0.0 {
            return None;
        }
        // The limits of a round cell, whose radius is 0.62 of its width.
        const RADIUS: f64 = 0.62;
        let part = |offset: f64, size: f64| {
            ((offset / (0.25 * RADIUS * size) - 0.9) / 0.2).clamp(0.0, 1.0)
        };
        let shear = shear(slopes);
        let normal: Vec3 = std::array::from_fn(|k| dot(across[k], shape.center));
        let along = sub(shape.center, normal);
        let offset = norm(normal);
        let share = part(offset, thickness);
        // Speed across the layer, and the rate at which an offset along it is taken back.
        let (speed, rate) = if self.motion.meets() {
            let [falling, sliding] = self.closing(cell, &across);
            (self.sound(cell) / 3.0 + falling, 2.0 * sliding / width)
        } else {
            // Volume over area is three times larger for a layer than for a cube of
            // its thickness, and so is the time step. The site must not overshoot.
            ((self.sound(cell) + RADIUS * thickness * shear) / 3.0, shear)
        };
        let mut push = [0.0; 3];
        if share > 0.0 {
            push = scale(share * speed / offset, normal);
        }
        Some((flat, shift(push, part(norm(along), width) * rate, along)))
    }

    /// The projection on the direction in which a cell is thinnest, its thickness
    /// there and its mean width in the other two.
    pub(crate) fn widths(&self, cell: usize) -> ([Vec3; 3], f64, f64) {
        // Σ A d dᵀ / 2V over the faces, with d from site to site. A box gives its
        // three widths.
        let mut t = [[0.0; 3]; 3];
        for &index in self.mesh.faces_of(cell) {
            let face = &self.mesh.faces[index as usize];
            let size = face.area / (2.0 * self.mesh.shapes[cell].volume);
            // A wall is a mirror.
            let apart = if face.right == WALL {
                scale(2.0 * dot(face.from_left, face.normal), face.normal)
            } else {
                face.offset
            };
            for (row, part) in t.iter_mut().zip(apart) {
                *row = shift(*row, size * part, apart);
            }
        }
        // The powers of the inverse tend to the projection on the least width.
        let mut p = [cross(t[1], t[2]), cross(t[2], t[0]), cross(t[0], t[1])];
        for _ in 0..7 {
            let trace = p[0][0] + p[1][1] + p[2][2];
            let q = p.map(|row| scale(1.0 / trace, row));
            p = std::array::from_fn(|i| std::array::from_fn(|j| dot(q[i], q[j])));
        }
        let trace = p[0][0] + p[1][1] + p[2][2];
        let p = p.map(|row| scale(1.0 / trace, row));
        let thickness: f64 = (0..3).map(|i| dot(p[i], t[i])).sum();
        let all = t[0][0] + t[1][1] + t[2][2];
        (p, thickness, 0.5 * (all - thickness))
    }

    /// The columns of the present mesh. Two cells belong together if one of them is
    /// flat, as in [`Gas::layered`], and the sites lie on top of each other: across
    /// its layer, with less than a quarter of its width between them sideways.
    pub(crate) fn columns(&self) -> Columns {
        let whole = self.part.is_none() && own_range(self.mesh.len()).len() == self.mesh.len();
        assert!(whole, "columns need the whole mesh in one process");
        let flat: Vec<_> = (0..self.len())
            .into_par_iter()
            .map(|cell| {
                let (across, thickness, width) = self.widths(cell);
                (thickness < 0.5 * width).then_some((across, width))
            })
            .collect();
        let above = |cell: u32, offset: Vec3| {
            flat[cell as usize].is_some_and(|(across, width)| {
                let normal: Vec3 = std::array::from_fn(|k| dot(across[k], offset));
                norm(sub(offset, normal)) < 0.25 * width
            })
        };
        let links: Vec<_> = self
            .mesh
            .faces
            .par_iter()
            .filter(|face| face.right != WALL && face.boost == 0.0)
            .filter(|face| above(face.left, face.offset) || above(face.right, face.offset))
            .map(|face| (face.left, face.right, face.offset))
            .collect();
        // Each cell points to one before it in its column, the first to itself.
        let mut first: Vec<u32> = (0..self.len() as u32).collect();
        let root = |first: &mut [u32], mut cell: u32| {
            while first[cell as usize] != cell {
                first[cell as usize] = first[first[cell as usize] as usize];
                cell = first[cell as usize];
            }
            cell
        };
        for &(left, right, _) in &links {
            let (a, b) = (root(&mut first, left), root(&mut first, right));
            first[a.max(b) as usize] = a.min(b);
        }
        let mut of = vec![Columns::NONE; self.len()];
        let mut axes: Vec<Vec3> = Vec::new();
        for &(left, right, offset) in &links {
            let head = root(&mut first, left) as usize;
            if of[head] == Columns::NONE {
                of[head] = axes.len() as u32;
                axes.push([0.0; 3]);
            }
            let column = of[head];
            (of[left as usize], of[right as usize]) = (column, column);
            let axis = &mut axes[column as usize];
            *axis = shift(*axis, 1.0_f64.copysign(dot(*axis, offset)), offset);
        }
        for axis in &mut axes {
            *axis = scale(1.0 / norm(*axis), *axis);
        }
        Columns { of, axes }
    }

    /// The mean velocity of each column by mass, without the part along it.
    fn sideways(&self, columns: &Columns, wanted: &[Vec3]) -> Vec<Vec3> {
        let mut sums = vec![([0.0; 3], 0.0); columns.axes.len()];
        for ((&column, cell), &velocity) in columns.of.iter().zip(&self.cells).zip(wanted) {
            if column != Columns::NONE {
                let (momentum, mass) = &mut sums[column as usize];
                *momentum = shift(*momentum, cell.mass, velocity);
                *mass += cell.mass;
            }
        }
        let mean = |((momentum, mass), &axis): ((Vec3, f64), &Vec3)| {
            let velocity = scale(1.0 / mass, momentum);
            shift(velocity, -dot(velocity, axis), axis)
        };
        sums.into_iter().zip(&columns.axes).map(mean).collect()
    }

    /// The velocity of a site without the part that makes it circle or approach a
    /// site much closer than the radius of the cell, such as the other half of a
    /// split cell.
    ///
    /// The face between two sites turns with their sideways motion over their
    /// distance. Close sites would spin it by a large angle in one step, and
    /// sites that nearly meet would exchange their cells.
    ///
    /// `sizes` holds the radius of each cell. In a stack of flat cells all neighbours
    /// are closer than that, and what they ask for cancels. `Collapsing` gives the
    /// thickness of flat cells instead.
    fn without_spin(&self, cell: usize, wanted: &[Vec3], sizes: &[[f64; 1]]) -> Vec3 {
        let mut velocity = wanted[cell];
        for &index in self.mesh.faces_of(cell) {
            let face = &self.mesh.faces[index as usize];
            if face.right == WALL {
                continue;
            }
            let (left, right) = (face.left as usize, face.right as usize);
            let size = sizes[left][0].min(sizes[right][0]);
            let square = dot(face.offset, face.offset);
            // All of it below a quarter of the radius, nothing above half.
            let part = (2.0 - 4.0 * square.sqrt() / size).clamp(0.0, 1.0);
            if part > 0.0 {
                let other = if left == cell { right } else { left };
                let mut apart = sub(wanted[other], wanted[cell]);
                let toward = if left == cell { 1.0 } else { -1.0 };
                apart[1] += toward * face.boost;
                let along = (toward * dot(apart, face.offset) / square).max(0.0);
                let unwanted = shift(apart, -toward * along, face.offset);
                velocity = shift(velocity, 0.5 * part, unwanted);
            }
        }
        velocity
    }

    /// Gradients of all fields, not limited.
    fn slopes(&self, cell: usize, states: &[Primitive]) -> [Vec3; FIELDS] {
        gradients(
            &self.mesh,
            cell,
            states[cell].row(),
            |other, boost| states[other].boosted(boost).row(),
            |normal| states[cell].mirrored(normal).row(),
        )
    }

    /// The part of a velocity beyond the range of the neighbours is also at most 5%
    /// of the speed of sound. Density, pressure and tracer masses keep half of the
    /// lowest value.
    fn limited(&self, cell: usize, states: &[Primitive], all: &[[Vec3; FIELDS]]) -> [Vec3; FIELDS] {
        limit(
            &self.mesh,
            cell,
            all,
            states[cell].row(),
            |other, boost| states[other].boosted(boost).row(),
            |normal| states[cell].mirrored(normal).row(),
            |k, free, floor| {
                if (1..4).contains(&k) {
                    (free.min(OVERSHOOT * self.sound(cell)), f64::NEG_INFINITY)
                } else if k == 5 + OWED {
                    (free, f64::NEG_INFINITY)
                } else {
                    (free, floor)
                }
            },
        )
    }

    /// Advances the gas by one step. Nothing changes if this returns an error.
    pub fn step(&mut self, prepared: &Prepared, dt: f64) -> Result<Moved, GasError> {
        self.transport(prepared, dt, false)
    }

    /// Like [`Self::step`], but count the actual mass of each volume correction
    /// in [`Moved::lags`]. This changes only the work diagnostic returned to
    /// the caller. The gas update and the default cosmology step are unchanged.
    pub fn step_with_transport_work(
        &mut self,
        prepared: &Prepared,
        dt: f64,
    ) -> Result<Moved, GasError> {
        self.transport_work(prepared, dt, false, SlipWork::TransportedMass)
    }

    /// The G3 source requires nonnegative metal and cold cloud masses.
    pub(crate) fn transport(
        &mut self,
        prepared: &Prepared,
        dt: f64,
        check_reservoirs: bool,
    ) -> Result<Moved, GasError> {
        self.transport_work(prepared, dt, check_reservoirs, SlipWork::FinalDensity)
    }

    fn transport_work(
        &mut self,
        prepared: &Prepared,
        dt: f64,
        check_reservoirs: bool,
        work: SlipWork,
    ) -> Result<Moved, GasError> {
        let domain = self.domain.later(dt);
        let mut course = self.course(prepared, domain, dt);
        // With a divided mesh, the new neighbours need the state too.
        let widened;
        let mut prepared = prepared;
        let mesh = if self.motion == Motion::Fixed {
            None
        } else if let Some(part) = self.part.clone() {
            let found = noted("gas mesh", || {
                let (sites, reach) = (&course.sites[part.own()], self.reach());
                divided::mesh(&part, sites, &reach, domain)
            })?;
            let (next, mesh) = noted("mesh copies", || self.widen(&part, prepared, found));
            widened = next;
            prepared = &widened;
            course = self.course(prepared, domain, dt);
            Some(mesh)
        } else {
            Some(noted("gas mesh", || Mesh::new(&course.sites, domain))?)
        };
        let Course {
            sites,
            velocities: [velocities, velocities_after],
            turned,
        } = course;
        let Prepared { states, slopes, .. } = prepared;
        let new_mesh = mesh.as_ref().unwrap_or(&self.mesh);
        let mut slopes = std::borrow::Cow::Borrowed(slopes);
        let mut trial = 0;
        let mut retries = 0;
        // They follow from the motion of the sites alone and serve all trials.
        let mut slips = None;
        let (mut cells, [first, second], slips, density) = loop {
            let slopes_now = &slopes[..];
            let predicted: Vec<_> = (0..self.len())
                .into_par_iter()
                .map(|cell| {
                    let mut next =
                        self.predict(&states[cell], &slopes_now[cell], velocities[cell], dt);
                    if let Some(push) = prepared.push.get(cell) {
                        next.velocity = add(next.velocity, *push);
                    }
                    let next = if next.usable() { next } else { states[cell] };
                    turned.get(cell).map_or(next, |boost| next.boosted(*boost))
                })
                .collect();
            let first = self.fluxes(&self.mesh, states, slopes_now, &prepared.velocities);
            #[cfg(test)]
            let first = planar::first(self, first);
            let second = self.fluxes(new_mesh, &predicted, slopes_now, &velocities_after);
            #[cfg(test)]
            let [first, second] = planar::tracked(
                self,
                planar::Endpoints {
                    mesh: new_mesh,
                    sites: &sites,
                    states: [states, &predicted],
                    slopes: slopes_now,
                    speeds: [&prepared.velocities, &velocities_after],
                    dt,
                    trial,
                },
                [first, second],
            );
            let slips: &mut Vec<f64> = slips.get_or_insert_with(|| {
                if mesh.is_some() {
                    noted("gas slips", || self.slips(new_mesh, [&first, &second], dt))
                } else {
                    Vec::new()
                }
            });
            let cells: Vec<_> = self
                .rows(|cell| {
                    let mut row = to_row(&self.cells[cell]);
                    for (mesh, fluxes) in [(&self.mesh, &first), (new_mesh, &second)] {
                        for &index in mesh.faces_of(cell) {
                            let left = mesh.faces[index as usize].left as usize == cell;
                            let factor = if left { -0.5 * dt } else { 0.5 * dt };
                            let mut flux = fluxes[index as usize].0;
                            if !left {
                                flux = boosted(flux, -mesh.faces[index as usize].boost);
                            }
                            for (value, flux) in row.iter_mut().zip(flux) {
                                *value += factor * flux;
                            }
                        }
                        if std::ptr::eq(fluxes, &first)
                            && let Some(boost) = turned.get(cell)
                        {
                            row = boosted(row, *boost);
                        }
                    }
                    if !slips.is_empty() {
                        for &index in new_mesh.faces_of(cell) {
                            let face = &new_mesh.faces[index as usize];
                            if face.right == WALL {
                                continue;
                            }
                            // The volume comes with the contents of the cell that gives it.
                            let slip = slips[index as usize];
                            let giver = if slip > 0.0 { face.right } else { face.left } as usize;
                            let gain = if face.left as usize == cell {
                                slip
                            } else {
                                -slip
                            };
                            let boost = match (giver == cell, face.left as usize == cell) {
                                (true, _) => 0.0,
                                (_, true) => face.boost,
                                (_, false) => -face.boost,
                            };
                            let given = predicted[giver].boosted(boost);
                            let old = to_row(&conserved(&given, gain, self.gamma));
                            for (value, change) in row.iter_mut().zip(old) {
                                *value += change;
                            }
                        }
                    }
                    let mut q = from_row(row);
                    let size = radius(&self.mesh.shapes[cell]);
                    let volume = new_mesh.shapes[cell].volume;
                    self.sort_heat(&mut q, volume, &prepared.slopes[cell], size);
                    to_row(&q)
                })
                .into_iter()
                .map(from_row)
                .collect();
            let bad: Vec<usize> = (0..self.len())
                .into_par_iter()
                .filter(|&cell| {
                    let q: &Conserved = &cells[cell];
                    !(q.mass > 0.0 && q.thermal() > 0.0 && q.energy.is_finite())
                })
                .collect();
            if trial == 3 || self.most(bad.len() as f64) <= 0.0 {
                if check_reservoirs
                    && let Some(flags) = self.reservoir_retry(new_mesh, &cells, retries)?
                {
                    for (gradient, flags) in slopes.to_mut().iter_mut().zip(flags) {
                        for k in 0..2 {
                            if flags[k] != 0.0 {
                                gradient[5 + k] = [0.0; 3];
                            }
                        }
                    }
                    retries += 1;
                    continue;
                }
                #[cfg(test)]
                planar::record(
                    self,
                    planar::Stage {
                        states,
                        slopes: slopes_now,
                        sites: &sites,
                        mesh: new_mesh,
                        predicted: &predicted,
                        cells: &cells,
                        speeds: [&prepared.velocities, &velocities_after],
                        fluxes: [&first, &second],
                        slips,
                        dt,
                        trial,
                    },
                );
                // Keep only the accepted trial. A boost changes velocity, never density.
                let density = match work {
                    SlipWork::TransportedMass if !slips.is_empty() => {
                        Some(predicted.iter().map(|q| q.density).collect::<Vec<_>>())
                    }
                    _ => None,
                };
                break (cells, [first, second], std::mem::take(slips), density);
            }
            // Cells without thermal energy, and their neighbours, repeat the
            // step without gradients. All faces stay conservative.
            trial += 1;
            let mut level = vec![[0.0]; self.len()];
            for mesh in [&self.mesh, new_mesh] {
                for &cell in &bad {
                    for &index in mesh.faces_of(cell) {
                        let face = &mesh.faces[index as usize];
                        level[face.left as usize] = [1.0];
                        if face.right != WALL {
                            level[face.right as usize] = [1.0];
                        }
                    }
                }
            }
            if let Some(part) = &self.part {
                part.renew(&mut level);
            }
            let slopes = slopes.to_mut().iter_mut().zip(&level);
            for (slopes, _) in slopes.filter(|(_, level)| **level == [1.0]) {
                *slopes = [[0.0; 3]; FIELDS];
            }
        };
        let mut added = Vec::new();
        if self.floor[0] > 0.0 {
            let own = self.own();
            for (cell, q) in cells.iter_mut().enumerate() {
                let least = least(self.floor, q);
                let missing = least - q.thermal();
                if q.mass > 0.0 && missing > 0.0 && missing <= (1.0 + DEEPEST) * least {
                    q.energy += missing;
                    if own.contains(&cell) {
                        added.push(missing);
                    }
                }
            }
            added = self.joined(added);
        }
        let added = added.iter().fold(0.0, |sum, part| sum + part);
        let bad = cells[self.own()]
            .par_iter()
            .position_first(|q| !(q.mass > 0.0 && q.thermal() > 0.0 && q.energy.is_finite()));
        let bad = bad.map(|cell| self.name(self.own().start + cell));
        // The lowest index of all processes.
        let lowest = -self.most(-bad.map_or(f64::INFINITY, |cell| cell as f64));
        if lowest.is_finite() {
            return Err(GasError::Empty(lowest as usize));
        }
        let speeds = [&velocities[..], &velocities_after];
        let transfers = SlipTransfers {
            volumes: &slips,
            donor_density: density.as_deref(),
        };
        let lags = self.lags(new_mesh, speeds, &cells, [&first, &second], transfers, dt);
        self.added += added;
        self.cells = cells;
        let old = mesh.map(|mesh| {
            self.sites = sites;
            self.domain = domain;
            std::mem::replace(&mut self.mesh, mesh)
        });
        Ok(Moved {
            lags,
            old,
            velocities: [velocities, velocities_after],
            turned,
            slips,
        })
    }

    /// See [`Moved::lags`]. Half of the mass through a face counts for each side,
    /// moved between the mean centres of the two cells.
    fn lags(
        &self,
        mesh: &Mesh,
        velocities: [&[Vec3]; 2],
        cells: &[Conserved],
        fluxes: [&[(Row, f64)]; 2],
        transfers: SlipTransfers<'_>,
        dt: f64,
    ) -> Vec<Vec3> {
        // Seen as at the start of the step or, after leaving through a side, at its end.
        let moved = |cell: usize, which: usize| {
            let turn = sub(mesh.shapes[cell].center, self.mesh.shapes[cell].center);
            shift(turn, dt, velocities[which][cell])
        };
        self.rows(|cell| {
            let (old, new) = (&self.cells[cell], &cells[cell]);
            let own = moved(cell, 0);
            let mut lag = scale(0.5 * (old.mass + new.mass), own);
            lag = shift(lag, -0.5 * dt, add(old.momentum, new.momentum));
            lag[1] += 0.5 * dt * new.mass * (velocities[1][cell][1] - velocities[0][cell][1]);
            for (which, mesh) in [&self.mesh, mesh].into_iter().enumerate() {
                for &index in mesh.faces_of(cell) {
                    let index = index as usize;
                    let face = &mesh.faces[index];
                    if face.right == WALL {
                        continue;
                    }
                    let (left, right) = (face.left as usize, face.right as usize);
                    let mut mass = 0.5 * dt * fluxes[which][index].0[0];
                    if which == 1 && !transfers.volumes.is_empty() {
                        let slip = transfers.volumes[index];
                        let giver = if slip > 0.0 { right } else { left };
                        mass -= match transfers.donor_density {
                            Some(density) => slip * density[giver],
                            None => slip * cells[giver].mass / mesh.shapes[giver].volume,
                        };
                    }
                    let centers = sub(mesh.shapes[right].center, mesh.shapes[left].center);
                    let sign = if which == 0 { 0.5 } else { -0.5 };
                    let mut parted = sub(moved(right, which), moved(left, which));
                    parted[1] += dt * face.boost;
                    let apart = shift(add(face.offset, centers), sign, parted);
                    lag = shift(lag, 0.5 * mass, apart);
                }
            }
            lag
        })
    }

    /// Linear Euler prediction at a moving site using its prepared, limited slopes.
    /// This excludes external forces. The caller must check positivity before use.
    pub fn forecast(&self, prepared: &Prepared, cell: usize, dt: f64) -> Primitive {
        self.predict(
            &prepared.states[cell],
            &prepared.slopes[cell],
            prepared.velocities[cell],
            dt,
        )
    }

    /// The state after `dt`, seen from the moving site.
    fn predict(
        &self,
        state: &Primitive,
        slopes: &[Vec3; FIELDS],
        velocity: Vec3,
        dt: f64,
    ) -> Primitive {
        let wind = sub(state.velocity, velocity);
        let divergence = slopes[1][0] + slopes[2][1] + slopes[3][2];
        let mut row = state.row();
        for (value, slope) in row.iter_mut().zip(slopes) {
            *value -= dt * dot(wind, *slope);
        }
        row[0] -= dt * state.density * divergence;
        row[4] -= dt * self.gamma * state.pressure * divergence;
        for k in 0..3 {
            row[1 + k] -= dt * slopes[4][k] / state.density;
        }
        Primitive::from_row(row)
    }

    /// Flux times area through the faces of the own cells of this process, from
    /// left to right, and the volume that the face sweeps per time.
    fn fluxes(
        &self,
        mesh: &Mesh,
        states: &[Primitive],
        slopes: &[[Vec3; FIELDS]],
        velocities: &[Vec3],
    ) -> Vec<(Row, f64)> {
        let reconstruct = |cell: usize, place: Vec3| {
            let offset = sub(place, mesh.shapes[cell].center);
            let mut row = states[cell].row();
            for (value, slope) in row.iter_mut().zip(&slopes[cell]) {
                *value += dot(*slope, offset);
            }
            let state = Primitive::from_row(row);
            if state.usable() { state } else { states[cell] }
        };
        // All faces of a divided mesh touch own cells.
        let own = match self.part {
            Some(_) => 0..mesh.len(),
            None => own_range(mesh.len()),
        };
        mesh.faces
            .par_iter()
            .with_min_len(256)
            .map(|face| {
                let left = face.left as usize;
                if !own.contains(&left) && !own.contains(&(face.right as usize)) {
                    return ([0.0; FIELDS], 0.0);
                }
                let inner = reconstruct(left, face.from_left);
                let (row, sweep) = if face.right == WALL {
                    let mut row = riemann(
                        &inner,
                        &inner.mirrored(face.normal),
                        face.normal,
                        self.gamma,
                    );
                    row[0] = 0.0;
                    row[4..].fill(0.0);
                    (row, 0.0)
                } else {
                    let right = face.right as usize;
                    let outer = reconstruct(right, sub(face.from_left, face.offset));
                    let outer = outer.boosted(face.boost);
                    let frame = face_velocity(face, velocities);
                    let row = moving_flux(&inner, &outer, face.normal, frame, self.gamma);
                    (row, dot(frame, face.normal))
                };
                (row.map(|flux| flux * face.area), sweep * face.area)
            })
            .collect()
    }

    /// Volumes to move through the faces so that each cell changes its volume by
    /// exactly what its faces sweep. Positive values go from right to left.
    ///
    /// The motion of the faces is known at both ends of the step only, so the
    /// swept volumes are slightly wrong. The corrections are the smallest ones,
    /// weighted by the size of the faces: conjugate gradients on the cell graph.
    fn slips(&self, mesh: &Mesh, fluxes: [&[(Row, f64)]; 2], dt: f64) -> Vec<f64> {
        let missing = |cell: usize| {
            let mut volume = mesh.shapes[cell].volume - self.mesh.shapes[cell].volume;
            for (mesh, fluxes) in [&self.mesh, mesh].into_iter().zip(fluxes) {
                for &index in mesh.faces_of(cell) {
                    let face = &mesh.faces[index as usize];
                    let left = face.left as usize == cell;
                    let mut sweep = fluxes[index as usize].1;
                    if !left {
                        // The motion of the face as this cell sees it.
                        sweep -= face.boost * face.normal[1] * face.area;
                    }
                    let sweep = 0.5 * dt * sweep;
                    volume -= if left { sweep } else { -sweep };
                }
            }
            [volume]
        };
        let missing = if self.part.is_some() {
            let own = self.own().into_par_iter().with_min_len(GRAIN.get());
            own.map(missing).collect()
        } else {
            map_rows(mesh.len(), GRAIN, missing)
        };
        let missing = missing.into_flattened();
        // The volumes balance for any weights. Those of single precision need less memory.
        let weight = |index: u32| {
            let face = &mesh.faces[index as usize];
            if face.right == WALL {
                0.0
            } else {
                (face.area / norm(face.offset)) as f32
            }
        };
        // Many short loops in a row. A worker thread starts them sooner.
        let x = if let Some(part) = &self.part {
            // Only this thread talks to the others.
            Graph::new(mesh, part.own(), weight).solve(missing, Some(part))
        } else {
            let own = 0..mesh.len();
            rayon::scope(|_| Graph::new(mesh, own, weight).solve(missing, None))
        };
        (0..mesh.faces.len() as u32)
            .into_par_iter()
            .map(|index| {
                let face = &mesh.faces[index as usize];
                if face.right == WALL {
                    0.0
                } else {
                    f64::from(weight(index)) * (x[face.left as usize] - x[face.right as usize])
                }
            })
            .collect()
    }

    /// Sums of mass, momentum, energy and tracers.
    pub fn total(&self) -> Conserved {
        let mut total = Conserved::default();
        for q in &self.cells {
            total.mass += q.mass;
            total.momentum = add(total.momentum, q.momentum);
            total.energy += q.energy;
            for k in 0..TRACERS {
                total.tracers[k] += q.tracers[k];
            }
        }
        total
    }
}

/// Gradients of the fields of a cell: least squares over the neighbours. `row` gives
/// the fields of another cell with a velocity added along y, and `mirror` those
/// behind a wall.
pub(crate) fn gradients<const N: usize>(
    mesh: &Mesh,
    cell: usize,
    here: [f64; N],
    row: impl Fn(usize, f64) -> [f64; N],
    mirror: impl Fn(Vec3) -> [f64; N],
) -> [Vec3; N] {
    checked_gradients(mesh, cell, here, row, mirror).unwrap_or([[0.0; 3]; N])
}

/// Expose a singular fit to diagnostic callers. The hydro routine above
/// keeps its original constant reconstruction on those cells.
pub(crate) fn checked_gradients<const N: usize>(
    mesh: &Mesh,
    cell: usize,
    here: [f64; N],
    row: impl Fn(usize, f64) -> [f64; N],
    mirror: impl Fn(Vec3) -> [f64; N],
) -> Option<[Vec3; N]> {
    let center = mesh.shapes[cell].center;
    let mut matrix = [[0.0; 3]; 3];
    let mut right = [[0.0; 3]; N];
    for &index in mesh.faces_of(cell) {
        let face = &mesh.faces[index as usize];
        let (there, offset);
        if face.right == WALL {
            there = mirror(face.normal);
            let depth = dot(sub(face.from_left, center), face.normal);
            offset = scale(2.0 * depth, face.normal);
        } else {
            let left = face.left as usize == cell;
            let other = if left { face.right } else { face.left } as usize;
            let place = if left {
                face.offset
            } else {
                scale(-1.0, face.offset)
            };
            there = row(other, if left { face.boost } else { -face.boost });
            offset = sub(add(place, mesh.shapes[other].center), center);
        }
        let weight = face.area / dot(offset, offset);
        for a in 0..3 {
            for b in 0..3 {
                matrix[a][b] += weight * offset[a] * offset[b];
            }
        }
        for k in 0..N {
            right[k] = shift(right[k], weight * (there[k] - here[k]), offset);
        }
    }
    let inverse = invert(matrix)?;
    Some(right.map(|r| inverse.map(|line| dot(line, r))))
}

/// Shrinks the gradients `all[cell]` so that no value at a face centre leaves the
/// range of the cell and its neighbours, with one exception. The value may go as
/// far as the neighbour's own gradient puts it. At a smooth maximum or minimum both
/// sides agree there, for a parabola exactly. Next to a jump they do not, because
/// the gradient beyond it is small.
///
/// Beyond that, 5% of the range is free. Without it the noise of a moving mesh
/// triggers the limiter in smooth flow, and sound waves lose their second order.
/// `bounds` may change this part, and half of the lowest value as the least one,
/// for each field. See [`gradients`] for `row` and `mirror`.
pub(crate) fn limit<const N: usize>(
    mesh: &Mesh,
    cell: usize,
    all: &[[Vec3; N]],
    here: [f64; N],
    row: impl Fn(usize, f64) -> [f64; N],
    mirror: impl Fn(Vec3) -> [f64; N],
    bounds: impl Fn(usize, f64, f64) -> (f64, f64),
) -> [Vec3; N] {
    let center = mesh.shapes[cell].center;
    let mut slopes = all[cell];
    let (mut low, mut high) = (here, here);
    // The face centre from the centre of the cell, and the neighbour's value there.
    let sides: Vec<_> = mesh
        .faces_of(cell)
        .iter()
        .map(|&index| {
            let face = &mesh.faces[index as usize];
            if face.right == WALL {
                let there = mirror(face.normal);
                return (sub(face.from_left, center), there, there);
            }
            let left = face.left as usize == cell;
            let from_right = sub(face.from_left, face.offset);
            let (other, near, far) = if left {
                (face.right as usize, face.from_left, from_right)
            } else {
                (face.left as usize, from_right, face.from_left)
            };
            let there = row(other, if left { face.boost } else { -face.boost });
            let place = sub(far, mesh.shapes[other].center);
            let beyond = std::array::from_fn(|k| there[k] + dot(all[other][k], place));
            (sub(near, center), there, beyond)
        })
        .collect();
    for (_, there, _) in &sides {
        for k in 0..N {
            low[k] = low[k].min(there[k]);
            high[k] = high[k].max(there[k]);
        }
    }
    for k in 0..N {
        let mut part = 1.0_f64;
        let (free, floor) = bounds(k, OVERSHOOT * (high[k] - low[k]), 0.5 * low[k]);
        for (place, _, beyond) in &sides {
            let change = dot(slopes[k], *place);
            let room = if change > 0.0 {
                high[k].max(beyond[k]) + free - here[k]
            } else {
                (low[k].min(beyond[k]) - free).max(floor) - here[k]
            };
            if change != 0.0 {
                part = part.min(room / change);
            }
        }
        slopes[k] = scale(part, slopes[k]);
    }
    slopes
}

/// Velocity at the centre of the face between two cells, from those of their sites.
pub(crate) fn face_velocity(face: &Face, velocities: &[Vec3]) -> Vec3 {
    let (a, mut b) = (
        velocities[face.left as usize],
        velocities[face.right as usize],
    );
    b[1] += face.boost;
    let from_middle = shift(face.from_left, -0.5, face.offset);
    let turn = dot(sub(a, b), from_middle) / dot(face.offset, face.offset);
    shift(scale(0.5, add(a, b)), turn, face.offset)
}

/// Fewest cells that a thread takes at once.
pub(crate) const GRAIN: NonZeroUsize = NonZeroUsize::new(64).unwrap();

/// What a step needs from the old mesh.
pub struct Prepared {
    pub states: Vec<Primitive>,
    slopes: Vec<[Vec3; FIELDS]>,
    pub velocities: Vec<Vec3>,
    /// Smallest cell radius over signal speed. For [`Motion::Collapsing`] and
    /// [`Motion::Angled`] also not longer than two neighbouring sites need to meet.
    pub courant: f64,
    /// What other matter adds to the velocity of each cell during the step, or
    /// nothing. Only the fluxes at the end of the step use it. The caller changes
    /// the momentum of the cells afterwards.
    pub push: Vec<Vec3>,
}

impl Prepared {
    /// Acceleration of a cell by its pressure.
    pub fn pressed(&self, cell: usize) -> Vec3 {
        scale(-1.0 / self.states[cell].density, self.slopes[cell][4])
    }
}

/// What a step did, for other matter in the same cells.
pub struct Moved {
    /// How much farther the mass of each cell moved than its momentum says: the sum
    /// of mass times displacement, minus momentum times the time. It is small, and
    /// gravity needs it to do the right amount of work.
    pub lags: Vec<Vec3>,
    /// The mesh before the step, if it changed.
    pub(crate) old: Option<Mesh>,
    /// Velocities of the sites at the start and at the end.
    pub(crate) velocities: [Vec<Vec3>; 2],
    /// What each cell gained along y by leaving through a side in x. Empty if none did.
    pub(crate) turned: Vec<f64>,
    /// Volumes moved through the faces of the new mesh, from right to left, or nothing.
    pub(crate) slips: Vec<f64>,
}

/// Radius of a sphere with the volume of the cell.
pub fn radius(shape: &Shape) -> f64 {
    (0.75 / std::f64::consts::PI * shape.volume).cbrt()
}

/// Size of the velocity gradient.
fn shear(slopes: &[Vec3; FIELDS]) -> f64 {
    (1..4)
        .map(|k| dot(slopes[k], slopes[k]))
        .sum::<f64>()
        .sqrt()
}

/// Mass times P / ρ^γ.
pub(crate) fn entropy(thermal: f64, mass: f64, volume: f64, gamma: f64) -> f64 {
    (gamma - 1.0) * thermal * (volume / mass).powf(gamma - 1.0)
}

/// Contents of a volume with a uniform state.
pub fn conserved(q: &Primitive, volume: f64, gamma: f64) -> Conserved {
    let mass = q.density * volume;
    Conserved {
        mass,
        momentum: scale(mass, q.velocity),
        energy: volume * q.pressure / (gamma - 1.0) + 0.5 * mass * dot(q.velocity, q.velocity),
        tracers: q.tracers.map(|tracer| mass * tracer),
    }
}

fn to_row(q: &Conserved) -> Row {
    let mut row = [0.0; FIELDS];
    row[0] = q.mass;
    row[1..4].copy_from_slice(&q.momentum);
    row[4] = q.energy;
    row[5..].copy_from_slice(&q.tracers);
    row
}

fn from_row(row: Row) -> Conserved {
    Conserved {
        mass: row[0],
        momentum: [row[1], row[2], row[3]],
        energy: row[4],
        tracers: std::array::from_fn(|k| row[5 + k]),
    }
}

/// Flux through a face that moves with the velocity `frame`.
fn moving_flux(left: &Primitive, right: &Primitive, normal: Vec3, frame: Vec3, gamma: f64) -> Row {
    let rest = |q: &Primitive| Primitive {
        velocity: sub(q.velocity, frame),
        ..*q
    };
    let mut row = riemann(&rest(left), &rest(right), normal, gamma);
    let momentum = [row[1], row[2], row[3]];
    row[4] += dot(frame, momentum) + 0.5 * row[0] * dot(frame, frame);
    for k in 0..3 {
        row[1 + k] += row[0] * frame[k];
    }
    row
}

/// HLLC flux of Toro, Spruce & Speares (1994) through a face at rest.
fn riemann(left: &Primitive, right: &Primitive, normal: Vec3, gamma: f64) -> Row {
    let (ul, ur) = (dot(left.velocity, normal), dot(right.velocity, normal));
    let cl = (gamma * left.pressure / left.density).sqrt();
    let cr = (gamma * right.pressure / right.density).sqrt();
    // Roe averages bound the wave speeds (Einfeldt 1988).
    let (wl, wr) = (left.density.sqrt(), right.density.sqrt());
    let part = wl / (wl + wr);
    let enthalpy =
        |q: &Primitive, c: f64| c * c / (gamma - 1.0) + 0.5 * dot(q.velocity, q.velocity);
    let mean = add(
        scale(part, left.velocity),
        scale(1.0 - part, right.velocity),
    );
    let h = part * enthalpy(left, cl) + (1.0 - part) * enthalpy(right, cr);
    let c = ((gamma - 1.0) * (h - 0.5 * dot(mean, mean)))
        .max(0.0)
        .sqrt();
    let u = dot(mean, normal);
    let sl = (ul - cl).min(u - c);
    let sr = (ur + cr).max(u + c);
    let (ml, mr) = (left.density * (sl - ul), right.density * (sr - ur));
    let middle = (right.pressure - left.pressure + ul * ml - ur * mr) / (ml - mr);
    let (q, un, speed) = if middle >= 0.0 {
        (left, ul, sl)
    } else {
        (right, ur, sr)
    };
    let energy = q.pressure / (gamma - 1.0) + 0.5 * q.density * dot(q.velocity, q.velocity);
    // Flux of the chosen side.
    let mut mass = q.density * un;
    let mut momentum = shift(scale(mass, q.velocity), q.pressure, normal);
    let mut power = un * (energy + q.pressure);
    if (middle >= 0.0 && sl < 0.0) || (middle < 0.0 && sr > 0.0) {
        let density = q.density * (speed - un) / (speed - middle);
        let star = shift(q.velocity, middle - un, normal);
        let specific =
            energy / q.density + (middle - un) * (middle + q.pressure / (q.density * (speed - un)));
        mass += speed * (density - q.density);
        momentum = shift(
            shift(momentum, speed * density, star),
            -speed * q.density,
            q.velocity,
        );
        power += speed * (density * specific - energy);
    }
    let mut row = [0.0; FIELDS];
    row[0] = mass;
    row[1..4].copy_from_slice(&momentum);
    row[4] = power;
    let source = if mass >= 0.0 { left } else { right };
    for k in 0..TRACERS {
        row[5 + k] = mass * source.tracers[k];
    }
    row
}

/// The first values of a table in another order.
pub(crate) fn sorted<T: Copy>(order: &[usize], all: &[T]) -> Vec<T> {
    order.iter().map(|&i| all[i]).collect()
}

/// The sum over the own cells of all processes. It does not depend on their number,
/// since pieces of [`PIECE`] cells are added first.
pub(crate) fn summed(own: &[Conserved], value: impl Fn(&Conserved) -> f64 + Sync) -> f64 {
    let pieces = own.par_chunks(PIECE);
    let pieces: Vec<f64> = pieces.map(|cells| cells.iter().map(&value).sum()).collect();
    let pieces = match current().filter(|peers| peers.size() > 1) {
        None => pieces,
        Some(peers) => {
            share_joined(&*peers, pieces).unwrap_or_else(|error| panic!("lost contact: {error}"))
        }
    };
    pieces.iter().sum()
}

/// Least thermal energy of a cell for [`Gas::floor`].
pub(crate) fn least(floor: [f64; 2], q: &Conserved) -> f64 {
    let cold = q.tracers[1].clamp(0.0, q.mass.max(0.0));
    floor[0] * (q.mass - cold) + floor[1] * cold
}

/// Cells whose products are added before the sums of all pieces are. The
/// rounding of a sum then does not depend on the threads.
const PIECE: usize = 1024;

/// The faces of up to [`PIECE`] cells in a row. A face between two of them is stored
/// once, with the later cell.
#[derive(Default)]
struct Piece {
    /// For each cell, where its entries end in `inner` and in `outer`.
    ends: Vec<[u32; 2]>,
    /// Place of the earlier cell in the piece, and the weight of the face.
    inner: Vec<u16>,
    inner_weights: Vec<f32>,
    /// Place of a cell of another piece in the mesh.
    outer: Vec<u32>,
    outer_weights: Vec<f32>,
}

impl Piece {
    /// For each cell the entries of the two kinds.
    fn rows(&self) -> impl DoubleEndedIterator<Item = [Range<usize>; 2]> + ExactSizeIterator {
        (0..self.ends.len()).map(|k| {
            let from = k.checked_sub(1).map_or([0; 2], |k| self.ends[k]);
            [0, 1].map(|i| from[i] as usize..self.ends[k][i] as usize)
        })
    }

    fn inner(&self, range: Range<usize>) -> impl Iterator<Item = (usize, f64)> {
        let places = self.inner[range.clone()].iter();
        let weights = &self.inner_weights[range];
        // Less than PIECE already. This spares the check of the bounds.
        places
            .zip(weights)
            .map(|(&j, &w)| (usize::from(j) % PIECE, f64::from(w)))
    }

    fn outer(&self, range: Range<usize>) -> impl Iterator<Item = (usize, f64)> {
        let places = self.outer[range.clone()].iter();
        let weights = &self.outer_weights[range];
        places
            .zip(weights)
            .map(|(&j, &w)| (j as usize, f64::from(w)))
    }
}

/// The own cells and the weights of the faces between them. All reads of an
/// iteration come from the main memory, so the entries are small.
struct Graph {
    own: Range<usize>,
    /// Number of cells, with copies.
    count: usize,
    pieces: Vec<Piece>,
    /// Sum of the weights of a cell, and its inverse.
    diagonal: Vec<[f64; 2]>,
    volumes: Vec<f64>,
}

impl Graph {
    /// A face at a wall has no weight.
    fn new(mesh: &Mesh, own: Range<usize>, weight: impl Fn(u32) -> f32 + Sync) -> Self {
        let mut diagonal = vec![[0.0; 2]; own.len()];
        let pieces = diagonal
            .par_chunks_mut(PIECE)
            .enumerate()
            .map(|(index, diagonal)| {
                let first = own.start + index * PIECE;
                let mut piece = Piece::default();
                for (k, diagonal) in diagonal.iter_mut().enumerate() {
                    let cell = first + k;
                    let mut sum = 0.0;
                    for &index in mesh.faces_of(cell) {
                        let face = &mesh.faces[index as usize];
                        // Nothing moves through a wall or to the image of the cell itself.
                        if face.right == WALL || face.right == face.left {
                            continue;
                        }
                        let left = face.left as usize == cell;
                        let other = if left { face.right } else { face.left };
                        let weight = weight(index);
                        sum += f64::from(weight);
                        match (other as usize).checked_sub(first) {
                            Some(place) if place < k => {
                                piece.inner.push(place as u16);
                                piece.inner_weights.push(weight);
                            }
                            // The later cell has the entry.
                            Some(place) if place < PIECE && first + place < own.end => {}
                            _ => {
                                piece.outer.push(other);
                                piece.outer_weights.push(weight);
                            }
                        }
                    }
                    *diagonal = [sum, if sum > 0.0 { sum.recip() } else { 0.0 }];
                    let ends = [piece.inner.len(), piece.outer.len()];
                    piece.ends.push(ends.map(|end| end as u32));
                }
                piece
            })
            .collect();
        Self {
            pieces,
            diagonal,
            volumes: (mesh.shapes[own.clone()].iter())
                .map(|shape| shape.volume)
                .collect(),
            own,
            count: mesh.len(),
        }
    }

    /// Conjugate gradients, until the largest rest relative to the volume of
    /// its cell is a millionth of the first one. The result covers the copies of a
    /// divided mesh too.
    ///
    /// Before each step, one Gauss-Seidel sweep forth and one back within every piece
    /// smooth the rest. With D the diagonal, L the entries before it in the piece and
    /// U those after it, the matrix is A = D + L + U + C, and the sweeps apply the
    /// inverse of (D + L) D⁻¹ (D + U). Eisenstat (1981) found that they cost nothing
    /// if the iteration runs on (D + L)⁻¹ A (D + U)⁻¹: for t = (D + U)⁻¹ p the
    /// product is t + (D + L)⁻¹ (p - D t + C t).
    fn solve(&self, missing: Vec<f64>, part: Option<&Part>) -> Vec<f64> {
        let count = missing.len();
        let zero = || vec![0.0; count];
        let (mut x, mut image, mut along, mut swept) = (zero(), zero(), zero(), zero());
        // The rest after the sweep forth, and the true one.
        let (mut smooth, mut rest) = (zero(), missing);
        // (D + U)⁻¹ p with places for the copies.
        let mut direction = vec![[0.0]; self.count];
        let peers = part.map(|part| {
            let peers = current().expect("a divided gas needs its peers");
            // Each process adds two numbers for each of its pieces.
            let words = |ends: &[usize]| 2 * (ends[1] - ends[0]).div_ceil(PIECE);
            let mut counts: Vec<_> = part.bounds().windows(2).map(words).collect();
            counts[peers.rank()] = 0;
            (peers, counts)
        });
        let mut found = vec![[0.0_f64; 2]; self.pieces.len()];
        // The pieces of all processes follow each other in the same order.
        let gathered = |found: &[[f64; 2]]| match &peers {
            Some((peers, counts)) => joined_pieces(&**peers, counts, found),
            None => found.to_vec(),
        };
        // The sum of a product and the largest rest, as left by the pieces.
        let total = |found: &[[f64; 2]]| {
            let found = gathered(found);
            let sum: f64 = found.iter().map(|piece| piece[0]).sum();
            let most = found.iter().fold(0.0, |most, piece| piece[1].max(most));
            (sum, most)
        };
        let look = |smooth: &[f64], rest: &[f64], first: usize| {
            let own = smooth.iter().zip(&self.diagonal[first..]);
            let sum = own.map(|(s, [d, _])| s * s * d).sum::<f64>();
            let own = rest.iter().zip(&self.volumes[first..]);
            [
                sum,
                own.fold(0.0, |most: f64, (r, v)| (r.abs() / v).max(most)),
            ]
        };
        // What leaves one cell enters another, so only a sum of zero has a solution.
        // Rounding in the large cells leaves a sum that is large for small ones. The
        // iteration would first stop to improve and then diverge.
        rest.par_chunks(PIECE)
            .zip(self.volumes.par_chunks(PIECE))
            .zip(&mut found)
            .for_each(|((rest, volumes), found)| {
                *found = [rest.iter().sum(), volumes.iter().sum()];
            });
        let [sum, volume] = gathered(&found).iter().fold([0.0; 2], |sum, piece| {
            [sum[0] + piece[0], sum[1] + piece[1]]
        });
        rest.par_iter_mut()
            .zip(&self.volumes)
            .for_each(|(rest, own)| *rest -= sum / volume * own);
        smooth
            .par_chunks_mut(PIECE)
            .zip(rest.par_chunks(PIECE))
            .zip(self.pieces.par_iter().zip(&mut found))
            .enumerate()
            .for_each(|(index, ((smooth, rest), (piece, found)))| {
                let first = index * PIECE;
                let mut done = [0.0; PIECE];
                for (k, [inner, _]) in piece.rows().enumerate() {
                    let sum = piece
                        .inner(inner)
                        .fold(rest[k], |s, (j, w)| s + w * done[j]);
                    done[k] = sum * self.diagonal[first + k][1];
                }
                smooth.copy_from_slice(&done[..smooth.len()]);
                *found = look(smooth, rest, first);
            });
        let (mut size, mut largest) = total(&found);
        // Relative to the first mismatch, so that the error falls with the step.
        let goal = (1e-6 * largest).max(1e-14);
        let mut part_of_last = 0.0;
        for _ in 0..200 {
            if largest <= goal || size == 0.0 {
                break;
            }
            // The next p, and the sweep back.
            direction[self.own.clone()]
                .par_chunks_mut(PIECE)
                .zip(along.par_chunks_mut(PIECE))
                .zip(smooth.par_chunks(PIECE))
                .zip(&self.pieces)
                .enumerate()
                .for_each(|(index, (((direction, along), smooth), piece))| {
                    let diagonal = &self.diagonal[index * PIECE..][..along.len()];
                    let mut open = [0.0; PIECE];
                    let own = along.iter_mut().zip(smooth).zip(diagonal);
                    for (open, ((p, s), [d, _])) in open.iter_mut().zip(own) {
                        *p = s * d + part_of_last * *p;
                        *open = *p;
                    }
                    for (k, [inner, _]) in piece.rows().enumerate().rev() {
                        let t = open[k] * diagonal[k][1];
                        direction[k] = [t];
                        for (j, w) in piece.inner(inner) {
                            open[j] += w * t;
                        }
                    }
                });
            if let Some(part) = part {
                part.renew(&mut direction);
            }
            let home = &direction[self.own.clone()];
            // The sweep forth, and the product with the matrix itself.
            swept
                .par_chunks_mut(PIECE)
                .zip(image.par_chunks_mut(PIECE))
                .zip(along.par_chunks(PIECE))
                .zip(home.par_chunks(PIECE))
                .zip(self.pieces.par_iter().zip(&mut found))
                .enumerate()
                .for_each(
                    |(index, ((((swept, image), along), home), (piece, found)))| {
                        let diagonal = &self.diagonal[index * PIECE..][..along.len()];
                        // The direction, and what the sweep adds to it.
                        let mut done = [[0.0; 2]; PIECE];
                        let mut product = 0.0;
                        for (k, [inner, outer]) in piece.rows().enumerate() {
                            let [t] = home[k];
                            let [d, inverse] = diagonal[k];
                            let far = piece.outer(outer);
                            let open = far.fold(along[k], |sum, (j, w)| sum - w * direction[j][0]);
                            let mut near = [0.0; 2];
                            for (j, w) in piece.inner(inner) {
                                near[0] += w * done[j][0];
                                near[1] += w * done[j][1];
                            }
                            let more = (open - d * t + near[1]) * inverse;
                            done[k] = [t, more];
                            image[k] = open - near[0];
                            swept[k] = t + more;
                            product += along[k] * swept[k];
                        }
                        *found = [product, 0.0];
                    },
                );
            let step = size / total(&found).0;
            x.par_chunks_mut(PIECE)
                .zip(smooth.par_chunks_mut(PIECE))
                .zip(rest.par_chunks_mut(PIECE))
                .zip(&mut found)
                .enumerate()
                .for_each(|(index, (((x, smooth), rest), found))| {
                    let first = index * PIECE;
                    for (x, [t]) in x.iter_mut().zip(&home[first..]) {
                        *x += step * t;
                    }
                    for (s, q) in smooth.iter_mut().zip(&swept[first..]) {
                        *s -= step * q;
                    }
                    for (r, a) in rest.iter_mut().zip(&image[first..]) {
                        *r -= step * a;
                    }
                    *found = look(smooth, rest, first);
                });
            let (next, most) = total(&found);
            largest = most;
            part_of_last = next / size;
            size = next;
        }
        let Some(part) = part else {
            return x;
        };
        part.rows(GRAIN, |cell| [x[cell - self.own.start]])
            .into_flattened()
    }
}

fn joined_pieces(peers: &dyn Peers, counts: &[usize], own: &[[f64; 2]]) -> Vec<[f64; 2]> {
    let words = own.as_flattened().to_vec();
    let all = timed(Some(peers), "volume sums", || peers.gather(words, counts));
    let all = all.unwrap_or_else(|error| panic!("lost contact: {error}"));
    all.as_chunks::<2>().0.to_vec()
}

fn invert(m: [[f64; 3]; 3]) -> Option<[[f64; 3]; 3]> {
    let minor = |a: usize, b: usize, c: usize, d: usize| m[a][c] * m[b][d] - m[a][d] * m[b][c];
    let first = [minor(1, 2, 1, 2), -minor(1, 2, 0, 2), minor(1, 2, 0, 1)];
    let determinant = dot(m[0], first);
    let size = m[0][0] + m[1][1] + m[2][2];
    if determinant.abs() <= 1e-12 * size.powi(3) || !determinant.is_finite() {
        return None;
    }
    let cofactors = [
        first,
        [-minor(0, 2, 1, 2), minor(0, 2, 0, 2), -minor(0, 2, 0, 1)],
        [minor(0, 1, 1, 2), -minor(0, 1, 0, 2), minor(0, 1, 0, 1)],
    ];
    Some(std::array::from_fn(|a| {
        std::array::from_fn(|b| cofactors[b][a] / determinant)
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 6 x 6 columns of 60 flat cells, ten times as wide as thick, in a resting gas.
    /// One site may be moved.
    fn stack(motion: Motion, moved: Vec3) -> (Gas, usize) {
        let mut sites: Vec<Vec3> = (0..6 * 6 * 60)
            .map(|i| {
                let at = |k: usize, n: f64| (k as f64 + 0.5) / n;
                [at(i % 6, 6.0), at(i / 6 % 6, 6.0), at(i / 36, 60.0)]
            })
            .collect();
        let cell = 2 + 6 * 3 + 36 * 30;
        sites[cell] = shift(sites[cell], 1.0, moved);
        let gas = Gas::new(Domain::cube(1.0, true), 5.0 / 3.0, motion, sites, |_| {
            Primitive {
                density: 1.0,
                velocity: [0.0; 3],
                pressure: 1.0,
                tracers: [0.0; TRACERS],
            }
        });
        (gas.unwrap(), cell)
    }

    #[test]
    fn widths_of_a_flat_cell() {
        let (gas, cell) = stack(Motion::Layered, [0.0; 3]);
        let (across, thickness, width) = gas.widths(cell);
        assert!((thickness * 60.0 - 1.0).abs() < 1e-9, "{thickness}");
        assert!((width * 6.0 - 1.0).abs() < 1e-9, "{width}");
        assert!((across[2][2] - 1.0).abs() < 1e-9, "{across:?}");
        assert_eq!(
            gas.layered(cell, &[[0.0; 3]; FIELDS]),
            Some((1.0, [0.0; 3]))
        );
    }

    /// Sites that slip along their layer stay in the stack, and those that move
    /// across it come back. The older rule pushes the first ones sideways.
    #[test]
    fn flat_cells_are_steered_across_their_layer() {
        let slip = [0.004, 0.0, 0.0];
        let push = |motion, moved| {
            let (gas, cell) = stack(motion, moved);
            gas.site_velocity(cell, &gas.primitive(cell), &[[0.0; 3]; FIELDS])
        };
        let old = push(Motion::Flow, slip);
        assert!(old[0].abs() > 0.1, "{old:?}");
        for motion in [Motion::Layered, Motion::Angled] {
            let new = push(motion, slip);
            assert!(new[0].abs() < 1e-9 && new[1].abs() < 1e-9, "{new:?}");
            let back = push(motion, [0.0, 0.0, 0.4 / 60.0]);
            assert!(back[2] < -0.1, "{back:?}");
            assert!(back[0].abs() + back[1].abs() < 1e-9, "{back:?}");
        }
    }

    /// Round cells with sites away from their centres, in a gas at rest.
    fn scattered(motion: Motion, part: f64) -> Gas {
        let mut state = 5_u64;
        let mut random = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 11) as f64 / (1_u64 << 53) as f64 - 0.5
        };
        let sites = (0..512)
            .map(|i| [i % 8, i / 8 % 8, i / 64].map(|k| (k as f64 + 0.5 + part * random()) / 8.0))
            .collect();
        let still = |_| Primitive {
            density: 1.0,
            velocity: [0.0; 3],
            pressure: 1.0,
            tracers: [0.0; TRACERS],
        };
        Gas::new(Domain::cube(1.0, true), 5.0 / 3.0, motion, sites, still).unwrap()
    }

    /// Reflecting walls let us check all face transfers from endpoint data alone.
    #[test]
    fn work_tracks_the_first_mass_moment() {
        let sites = scattered(Motion::Fixed, 0.6).sites;
        let domain = Domain::cube(1.0, false);
        let state = |[x, y, z]: Vec3| Primitive {
            density: 1.0 + x + 0.5 * y * z,
            velocity: [0.4 - x, 0.3 * z, y * x - 0.25],
            pressure: 1.0,
            tracers: [0.0; TRACERS],
        };
        let moment = |gas: &Gas| {
            (0..gas.len()).fold([0.0; 3], |sum, i| {
                shift(sum, gas.cells[i].mass, gas.center(i))
            })
        };
        let dt = 0.01;
        for motion in [Motion::Fixed, Motion::Collapsing] {
            let mut gas = Gas::new(domain, 5.0 / 3.0, motion, sites.clone(), state).unwrap();
            let mut control = gas.clone();
            let opening = moment(&gas);
            let before = gas.total();
            let ready = gas.prepare();
            let old = control.step(&ready, dt).unwrap();
            let new = gas.step_with_transport_work(&ready, dt).unwrap();
            assert_eq!(gas.cells, control.cells);
            assert_eq!(gas.sites, control.sites);
            assert_eq!(new.slips, old.slips);
            let after = gas.total();
            assert!((after.mass - before.mass).abs() < 1e-12);
            let change = sub(moment(&gas), opening);
            let expected = shift(change, -0.5 * dt, add(before.momentum, after.momentum));
            let error = |step: &Moved| {
                let lag = step.lags.iter().copied().fold([0.0; 3], add);
                norm(sub(lag, expected))
            };
            let (prior, actual) = (error(&old), error(&new));
            eprintln!("{motion:?} final-density={prior:e} transported={actual:e}");
            assert!(actual < 1e-12, "{actual:e}");
            if motion == Motion::Fixed {
                assert_eq!(old.lags, new.lags);
            } else {
                assert!(new.slips.iter().any(|&v| v != 0.0));
                assert!(prior > 1e-12, "{prior:e}");
            }
        }
    }

    #[test]
    fn work_survives_periodic_wraps_and_partitioning() {
        let sites = scattered(Motion::Fixed, 0.6).sites;
        let domain = Domain::cube(1.0, true);
        let build = |boost| {
            let state = |[x, y, z]: Vec3| Primitive {
                density: 1.0 + x + 0.5 * y * z,
                velocity: add(boost, [0.4 - x, 0.3 * z, y * x - 0.25]),
                pressure: 1.0,
                tracers: [0.0; TRACERS],
            };
            let motion = Motion::Collapsing;
            Gas::new(domain, 5.0 / 3.0, motion, sites.clone(), state).unwrap()
        };
        let advance = |gas: &mut Gas| {
            let ready = gas.prepare();
            gas.step_with_transport_work(&ready, 0.01).unwrap().lags
        };
        let mut rest = build([0.0; 3]);
        let start = build([8.0, -6.0, 4.0]);
        let mut moving = start.clone();
        let (a, b) = (advance(&mut rest), advance(&mut moving));
        let mut crossed = 0;
        let mut lag = 0.0_f64;
        let mut mass = 0.0_f64;
        for i in 0..start.len() {
            if norm(sub(start.sites[i], moving.sites[i])) > 0.5 {
                crossed += 1;
            }
            lag = lag.max(norm(sub(a[i], b[i])));
            mass = mass.max((rest.cells[i].mass - moving.cells[i].mass).abs());
        }
        eprintln!("Periodic crossed={crossed} lag={lag:e} mass={mass:e}");
        assert!(crossed > 0 && lag < 1e-12 && mass < 1e-12);
        for gas in [&rest, &moving] {
            assert!((gas.total().mass - start.total().mass).abs() < 1e-12);
        }

        let pieces = mhd_parallel::peers::local::run(3, |_| {
            let mut gas = start.divide().unwrap();
            let lags = advance(&mut gas);
            for i in gas.own() {
                let j = gas.name(i);
                assert_eq!(gas.sites[i], moving.sites[j]);
                assert_eq!(gas.cells[i], moving.cells[j]);
            }
            lags[gas.own()].to_vec()
        });
        assert_eq!(pieces.concat(), b);
    }

    /// A site off the centre of its cell stays there as long as no face is seen under a
    /// large angle, and goes back at half the speed of sound otherwise.
    #[test]
    fn only_wide_faces_steer() {
        let cube = scattered(Motion::Angled, 0.0).angle(100);
        assert!((cube - 2.0 / std::f64::consts::PI.sqrt()).abs() < 1e-9);

        let (old, new) = (scattered(Motion::Flow, 0.8), scattered(Motion::Angled, 0.8));
        let sound = (5.0_f64 / 3.0).sqrt();
        let slopes = [[0.0; 3]; FIELDS];
        let push = |gas: &Gas, cell| gas.site_velocity(cell, &gas.primitive(cell), &slopes);
        let (mut left, mut full) = (0, 0);
        for cell in 0..new.len() {
            let (angle, pushed) = (new.angle(cell), push(&new, cell));
            if angle < 1.6875 {
                assert_eq!(pushed, [0.0; 3]);
                left += usize::from(push(&old, cell) != [0.0; 3]);
            } else if angle > 2.25 && new.layered(cell, &slopes).is_none() {
                let center = new.mesh.shapes[cell].center;
                assert!((norm(pushed) - 0.5 * sound).abs() < 1e-12);
                assert!((dot(pushed, center) - norm(pushed) * norm(center)).abs() < 1e-12);
                full += 1;
            }
        }
        assert!(left > 20 && full > 20, "{left} {full}");
    }

    /// The gas of each layer slides and the gas of each cell moves up or down. The
    /// sites of a column stay on top of each other, and columns keep their own motion.
    #[test]
    fn columns_move_together() {
        for (own, shared) in [
            (Motion::Layered, Motion::Columns),
            (Motion::Collapsing, Motion::Stacked),
        ] {
            slide(own, shared);
        }
    }

    fn slide(own: Motion, shared: Motion) {
        let (mut gas, _) = stack(own, [0.0; 3]);
        for (i, cell) in gas.cells.iter_mut().enumerate() {
            let (column, layer) = ((i % 36) as f64, (i / 36) as f64);
            let q = Primitive {
                density: 1.0 + 0.5 * (0.3 * layer).sin(),
                velocity: [
                    0.02 * (1.7 * layer).sin() + 0.01 * column.cos(),
                    0.02 * (2.9 * layer).cos(),
                    0.005 * (0.2 * layer + column).sin(),
                ],
                pressure: 1.0,
                tracers: [0.0; TRACERS],
            };
            *cell = conserved(&q, gas.mesh.shapes[i].volume, gas.gamma);
        }
        let start = gas.sites.clone();
        // The largest sideways distance between the sites of a column, per width.
        let slip = |gas: &Gas| {
            let apart = |i: usize| {
                let moved = |i: usize| sub(gas.sites[i], start[i]).map(|x| x - x.round());
                let slip = sub(moved(i), moved(i % 36));
                slip[0].hypot(slip[1]) * 6.0
            };
            (0..gas.len()).map(apart).fold(0.0, f64::max)
        };
        let mut layered = Gas::restore(
            gas.domain,
            gas.gamma,
            own,
            gas.sites.clone(),
            gas.cells.clone(),
        )
        .unwrap();
        gas.motion = shared;

        let columns = gas.columns();
        assert_eq!(columns.axes.len(), 36);
        assert!((0..gas.len()).all(|i| columns.of[i] == columns.of[i % 36]));
        assert!(columns.axes.iter().all(|a| a[2].abs() > 1.0 - 1e-12));
        let (own, shared) = (layered.prepare(), gas.prepare());
        for column in 0..36 {
            let cells = || (column..gas.len()).step_by(36);
            let mass: f64 = cells().map(|i| gas.cells[i].mass).sum();
            for k in 0..2 {
                let momentum: f64 = cells().map(|i| gas.cells[i].momentum[k]).sum();
                for i in cells() {
                    assert!((shared.velocities[i][k] - momentum / mass).abs() < 1e-12);
                }
            }
            for i in cells() {
                assert!((shared.velocities[i][2] - own.velocities[i][2]).abs() < 1e-3);
            }
        }
        assert_ne!(shared.velocities[0][0], shared.velocities[1][0]);
        for gas in [&mut gas, &mut layered] {
            for _ in 0..12 {
                let prepared = gas.prepare();
                gas.step(&prepared, 0.3 * prepared.courant).unwrap();
            }
        }
        let (together, alone) = (slip(&gas), slip(&layered));
        println!("{:?}: {together:.2e} {alone:.2e}", gas.motion);
        assert!(together < 1e-12 && alone > 1e-3, "{together} {alone}");
    }

    /// Cells as thick as wide keep the older rule to the last bit.
    #[test]
    fn round_cells_keep_their_steering() {
        let mut state = 5_u64;
        let mut random = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 11) as f64 / (1_u64 << 53) as f64
        };
        let sites: Vec<Vec3> = (0..512)
            .map(|i| [i % 8, i / 8 % 8, i / 64].map(|k| (k as f64 + 0.2 + 0.6 * random()) / 8.0))
            .collect();
        let mut gas = Gas::new(
            Domain::cube(1.0, true),
            5.0 / 3.0,
            Motion::Flow,
            sites,
            |x| Primitive {
                density: 1.0 + 0.3 * x[0],
                velocity: [x[1], 0.2, x[0] * x[2]],
                pressure: 1.0,
                tracers: [0.0; TRACERS],
            },
        )
        .unwrap();
        let old = gas.prepare();
        gas.motion = Motion::Layered;
        let (mut same, mut steered) = (0, 0);
        for cell in 0..gas.len() {
            if gas.layered(cell, &old.slopes[cell]).is_none() {
                let q = &old.states[cell];
                let new = gas.site_velocity(cell, q, &old.slopes[cell]);
                gas.motion = Motion::Flow;
                assert_eq!(new, gas.site_velocity(cell, q, &old.slopes[cell]));
                gas.motion = Motion::Layered;
                same += 1;
                steered += usize::from(new != q.velocity);
            }
        }
        assert!(same > 450 && steered > 50, "{same} {steered}");
        // A lattice of cubes has no columns.
        let sites = (0..512).map(|i| [i % 8, i / 8 % 8, i / 64].map(|k| (k as f64 + 0.5) / 8.0));
        let (sites, cells) = (sites.collect(), gas.cells.clone());
        let gas = Gas::restore(gas.domain, gas.gamma, Motion::Columns, sites, cells).unwrap();
        assert!(gas.columns().axes.is_empty());
    }

    /// Cells in clumps within clumps, as in a galaxy. The volumes differ by ten
    /// orders of magnitude, and the changes of all volumes do not quite add up to zero.
    #[test]
    fn volumes_balance_in_cells_of_all_sizes() {
        let mut state = 5_u64;
        let mut random = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 11) as f64 / (1_u64 << 53) as f64
        };
        let sites: Vec<Vec3> = (0..6000)
            .map(|k| {
                let size = 0.99 * 10_f64.powf(-0.8 * f64::from(k % 5));
                std::array::from_fn(|_| 0.5 + size * (random() - 0.5))
            })
            .collect();
        let mesh = Mesh::new(&sites, Domain::cube(1.0, false)).unwrap();
        let volumes: Vec<_> = mesh.shapes.iter().map(|shape| shape.volume).collect();
        let weight = |index: u32| {
            let face = &mesh.faces[index as usize];
            if face.right == WALL {
                0.0
            } else {
                (face.area / norm(face.offset)) as f32
            }
        };
        let mut missing = vec![0.0; mesh.len()];
        let part = |cell: u32| 1e-3 * volumes[cell as usize];
        for face in mesh.faces.iter().filter(|face| face.right != WALL) {
            let moved = (random() - 0.5) * part(face.left).min(part(face.right));
            missing[face.left as usize] += moved;
            missing[face.right as usize] -= moved;
        }
        missing.iter_mut().for_each(|value| *value += 1e-15);
        let worst = |rest: &[f64]| {
            let parts = rest.iter().zip(&volumes);
            parts.fold(0.0, |most: f64, (rest, volume)| {
                most.max(rest.abs() / volume)
            })
        };
        let first = worst(&missing);
        let x = Graph::new(&mesh, 0..mesh.len(), weight).solve(missing.clone(), None);
        for (index, face) in (0..).zip(&mesh.faces).filter(|(_, f)| f.right != WALL) {
            let (left, right) = (face.left as usize, face.right as usize);
            let moved = f64::from(weight(index)) * (x[left] - x[right]);
            missing[left] -= moved;
            missing[right] += moved;
        }
        let last = worst(&missing);
        println!("{first:.2e} {last:.2e}");
        assert!(last < 1e-5 * first, "{first} {last}");
    }
}
