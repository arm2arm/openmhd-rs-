//! A weak magnetic field that the gas carries along. It acts on the gas only with
//! [`Carried::force`], see [`force`], and warms it only with [`Carried::warming`].
//! Strong fields need [`Carried::damped`].
//!
//! The field is the curl of a vector potential A, known at the centres of the cells.
//! In ideal MHD, gas that is at x after a step and was at X(x) before it has
//! B(x) = ∇ × (∇X · A(X)). The gradient of any function may be added to A. With
//! the displacement ξ = X − x and the function −ξ · A(X), this becomes
//!
//! A'ᵢ(x) = Aᵢ(X) − Σ ξₖ ∂ₗAₖ(X) ∂ᵢXₗ,
//!
//! which is A − ξ × B to first order, the electric field v × B for a time dt. The
//! plain form ∇X · A(X) multiplies errors of the velocity gradient by A itself, which
//! is larger than the field times a cell by the size of the field in cells.
//! Here only derivatives of A enter.
//!
//! A(X) comes from a quadratic fit around the centre of the same cell before the step.
//! The gas moves less than a cell relative to it. Where a split or a merger moves a
//! centre, the fit gives A at the new one.
//!
//! A uniform field B₀ has no periodic potential. In a periodic box it is kept apart as
//! [`Carried::mean`]. With e = B₀ × ξ it adds eᵢ + ½ Σ eₖ ∂ᵢξₖ to the potential in a step, up to
//! the gradient of a function.
//!
//! This is a scheme of this project and not the one of Springel, Mayer & Pakmor (2026).

use super::resolution::{quadratic, rings};
use crate::{
    gas::{Gas, checked_gradients, sorted},
    vector::{Vec3, add, cross, dot, norm, scale, shift, sub},
    voronoi::WALL,
};
use rayon::prelude::*;
use sha2::{Digest, Sha256};

/// Part of the range of a cell and its neighbours by which a value read between
/// the centres may leave this range. It keeps smooth maxima.
const SLACK: f64 = 0.05;

/// A cell without a field gets none below this part of the largest potential. The fits
/// would otherwise carry tiny values one cell farther in every step.
const LEAST: f64 = 1e-8;

/// Part of the largest potential that may come next to a cell at a wall. Those cells
/// hold none.
const WALLED: f64 = 1e-4;

/// Kinds of files, and how many numbers stand between that of the linear fits and that of
/// the cells: the work, with heat what was given and taken, and in the later kinds the
/// growth, and 0 or 1 for `careful` and `damped`. With heat the energies of the cells
/// follow the potential. The last kind is for a uniform field or an expanding box. It
/// always has the work, the heat and the growth, then 0 or 1 for `careful`, `damped`,
/// `force` and `heat`, the three components of the uniform field and `grown`.
const KINDS: [(&[u8; 8], usize); 6] = [
    (b"carryA01", 0),
    (b"carryA02", 1),
    (b"carryA03", 3),
    (b"carryA04", 4),
    (b"carryA05", 6),
    (b"carryA06", 12),
];

/// The potential at the centre of every cell.
#[derive(Clone, Debug, PartialEq)]
pub struct Carried {
    pub potential: Vec<Vec3>,
    /// How often a linear fit replaced a quadratic one.
    pub linear: u64,
    /// Whether the field acts on the gas.
    pub force: bool,
    /// The kinetic energy that the gas got from the field.
    pub work: f64,
    /// Turns the energy that the field loses into heat, see [`heat`].
    pub heat: Option<Heat>,
    /// Damps waves of the size of a cell, see [`damp`]. Only with heat.
    pub damped: bool,
    /// Without damping, the most that a disturbance can have grown, as a power of e.
    pub growth: f64,
    /// Whether a run stops when its force may be unstable. Off only for tests of that.
    pub careful: bool,
    /// A uniform field on top of the curl of the potential. See [`Carried::uniform`].
    pub mean: Vec3,
    /// Magnetic energy from the expansion of a cosmological box so far, with heat only.
    /// See [`Carried::grow`].
    pub grown: f64,
}

/// A around the centre of a cell.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Fit {
    value: Vec3,
    /// `slopes[k][l]` is ∂ₗAₖ.
    slopes: [Vec3; 3],
    /// For each component xx, yy, zz, xy, xz and yz.
    bends: [[f64; 6]; 3],
    low: Vec3,
    high: Vec3,
    linear: bool,
    /// The uniform field.
    mean: Vec3,
}

/// The fit of every cell, or none where the field is zero.
pub(crate) type Fits = Vec<Option<Box<Fit>>>;

/// What a step needs to know of the gas and the field before it.
pub struct Before {
    // Widening a moving mesh can change the number of ghosts before the owned rows.
    own: std::ops::Range<usize>,
    centers: Vec<Vec3>,
    velocities: Vec<Vec3>,
    /// Velocity gradients.
    pub(crate) turns: Vec<[Vec3; 3]>,
    pub(crate) fits: Fits,
    /// Change of the potential by damping in a unit of time, or nothing.
    pub(crate) seep: Vec<Vec3>,
    least: f64,
}

/// Sums over the field of all cells.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Summary {
    pub cells: usize,
    /// Σ V B² / 2.
    pub energy: f64,
    /// The part of `energy` in the component around the z axis.
    pub toroidal: f64,
    /// Σ V |B|.
    pub magnitude: f64,
    pub peak: f64,
    /// Largest ratio of magnetic to thermal pressure.
    pub ratio: f64,
    /// The part of `energy` in cells whose ratio is above 1/10.
    pub strong: f64,
    /// Σ V h |∇·B| / Σ V |B| with a linear fit and with the fluxes through the faces.
    pub divergence: [f64; 2],
    /// Cells without a fit. Their field counts as zero.
    pub failed: usize,
}

impl Summary {
    fn row(self) -> [f64; 9] {
        [
            self.cells as f64,
            self.energy,
            self.toroidal,
            self.magnitude,
            self.peak,
            self.ratio,
            self.strong,
            self.divergence[0],
            self.divergence[1],
        ]
    }

    fn from_row(row: [f64; 9], failed: usize) -> Self {
        let [
            cells,
            energy,
            toroidal,
            magnitude,
            peak,
            ratio,
            strong,
            d0,
            d1,
        ] = row;
        Self {
            cells: cells as usize,
            energy,
            toroidal,
            magnitude,
            peak,
            ratio,
            strong,
            divergence: [d0, d1],
            failed,
        }
    }
}

fn turn(gas: &Gas, i: usize) -> [Vec3; 3] {
    let here = gas.cells[i].velocity();
    checked_gradients(
        &gas.mesh,
        i,
        here,
        |j, _| gas.cells[j].velocity(),
        |n| shift(here, -2.0 * dot(n, here), n),
    )
    .unwrap_or([[0.0; 3]; 3])
}

impl Fit {
    /// None if the field is zero in the cell and in its neighbours, or at a wall.
    fn new(
        gas: &Gas,
        (a, mean): (&[Vec3], Vec3),
        i: usize,
    ) -> Result<Option<Box<Self>>, &'static str> {
        Self::on(gas, (a, mean), i, None)
    }

    fn on(
        gas: &Gas,
        (a, mean): (&[Vec3], Vec3),
        i: usize,
        stencil: Option<&divided::Stencil>,
    ) -> Result<Option<Box<Self>>, &'static str> {
        let (mut low, mut high) = (a[i], a[i]);
        for &index in gas.mesh.faces_of(i) {
            let face = &gas.mesh.faces[index as usize];
            if face.right == WALL {
                return Ok(None);
            }
            let other = if face.left as usize == i {
                face.right
            } else {
                face.left
            };
            for k in 0..3 {
                low[k] = low[k].min(a[other as usize][k]);
                high[k] = high[k].max(a[other as usize][k]);
            }
        }
        if low == [0.0; 3] && high == [0.0; 3] && mean == [0.0; 3] {
            return Ok(None);
        }
        let h = gas.mesh.shapes[i].volume.cbrt();
        let points = if let Some(stencil) = stencil {
            stencil.points(gas, i, h)
        } else {
            let origin = gas.center(i);
            let (owners, _) = rings(gas, i);
            let place = |j: usize| gas.domain.nearest_image(sub(gas.center(j), origin));
            owners.iter().map(|&j| (place(j), a[j])).collect()
        };
        let mut fit = Self {
            value: a[i],
            slopes: [[0.0; 3]; 3],
            bends: [[0.0; 6]; 3],
            low,
            high,
            linear: false,
            mean,
        };
        let solution = quadratic(&points, h);
        if let Ok(all) = solution
            && all.as_flattened().iter().all(|x| x.is_finite())
        {
            for k in 0..3 {
                fit.slopes[k] = std::array::from_fn(|l| all[1 + l][k] / h);
                fit.bends[k] = std::array::from_fn(|l| all[4 + l][k] / (h * h));
            }
        } else {
            fit.linear = true;
            let none = |_: Vec3| a[i];
            fit.slopes = checked_gradients(&gas.mesh, i, a[i], |j, _| a[j], none)
                .ok_or("a cell has no gradient")?;
        }
        Ok(Some(Box::new(fit)))
    }

    /// The slopes at an offset from the centre.
    fn slopes(&self, [x, y, z]: Vec3) -> [Vec3; 3] {
        std::array::from_fn(|k| {
            let [xx, yy, zz, xy, xz, yz] = self.bends[k];
            let change = [
                xx * x + xy * y + xz * z,
                xy * x + yy * y + yz * z,
                xz * x + yz * y + zz * z,
            ];
            add(self.slopes[k], change)
        })
    }

    /// B at an offset from the centre.
    fn field(&self, offset: Vec3) -> Vec3 {
        let curl = curl(&self.slopes(offset));
        if self.mean == [0.0; 3] {
            curl
        } else {
            add(curl, self.mean)
        }
    }

    /// A at an offset from the centre.
    fn at(&self, offset: Vec3) -> Vec3 {
        let raw = self.raw(offset);
        std::array::from_fn(|k| {
            let slack = SLACK * (self.high[k] - self.low[k]);
            raw[k].clamp(self.low[k] - slack, self.high[k] + slack)
        })
    }

    /// The same without limits.
    fn raw(&self, offset: Vec3) -> Vec3 {
        let there = self.slopes(offset);
        std::array::from_fn(|k| {
            let mean = scale(0.5, add(self.slopes[k], there[k]));
            self.value[k] + dot(mean, offset)
        })
    }
}

impl Carried {
    /// Takes A from its value at the centre of every cell.
    pub fn new(gas: &Gas, potential: impl Fn(Vec3) -> Vec3 + Sync) -> Self {
        Self {
            potential: gas.rows(|i| potential(gas.center(i))),
            linear: 0,
            force: false,
            work: 0.0,
            heat: None,
            damped: false,
            growth: 0.0,
            careful: true,
            mean: [0.0; 3],
            grown: 0.0,
        }
    }

    /// A field that is the same everywhere, in a periodic box.
    pub fn uniform(gas: &Gas, mean: Vec3) -> Result<Self, &'static str> {
        Self::new(gas, |_| [0.0; 3]).with_mean(gas, mean)
    }

    /// Adds a uniform field to that of the potential.
    pub fn with_mean(mut self, gas: &Gas, mean: Vec3) -> Result<Self, &'static str> {
        if gas.domain.periodic != [true; 3] {
            return Err("a uniform field needs a periodic box");
        }
        self.mean = mean;
        Ok(self)
    }

    /// Multiplies the field by the root of `ratio`, by which the scale factor of a box grew.
    /// In the variables of [`crate::cosmic`] the comoving field a² B stays, and its energy
    /// is a (a² B)² / 2. The field here is √a times the comoving one, so that its energy has
    /// the usual form.
    pub(crate) fn grow(&mut self, ratio: f64) {
        let root = ratio.sqrt();
        self.potential
            .par_iter_mut()
            .for_each(|a| *a = scale(root, *a));
        self.mean = scale(root, self.mean);
    }

    pub(crate) fn sort(&mut self, order: &[usize]) {
        self.potential = sorted(order, &self.potential);
        if let Some(heat) = &mut self.heat {
            heat.energy = sorted(order, &heat.energy);
        }
    }

    /// To be called before the gas moves.
    pub fn before(&self, gas: &Gas) -> Result<Before, &'static str> {
        Ok(self.before_with(gas, self.fits(gas)?))
    }

    pub(crate) fn fits(&self, gas: &Gas) -> Result<Fits, &'static str> {
        if gas.part().is_some() {
            return divided::fits(gas, &self.potential, self.mean);
        }
        let cells = (0..gas.len()).into_par_iter();
        cells
            .map(|i| Fit::new(gas, (&self.potential, self.mean), i))
            .collect()
    }

    pub(crate) fn before_with(&self, gas: &Gas, fits: Fits) -> Before {
        let cells = || (0..gas.len()).into_par_iter();
        Before {
            own: gas.own(),
            centers: cells().map(|i| gas.center(i)).collect(),
            velocities: cells().map(|i| gas.cells[i].velocity()).collect(),
            turns: divided::turns(gas, &fits),
            fits,
            seep: Vec::new(),
            least: gas.most(self.least()),
        }
    }

    /// Follows the same cells through a step of the gas that took the time `dt`.
    pub fn advance(&mut self, before: &Before, gas: &Gas, dt: f64) -> Result<(), &'static str> {
        let own = gas.own();
        let same = before.own.len() == own.len() && self.potential.len() == before.fits.len();
        if gas.most(f64::from(!same)) != 0.0 {
            return Err("the cells changed during a step");
        }
        let identity = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]];
        // m n, and v m from the left.
        let times = |m: &[Vec3; 3], n: &[Vec3; 3]| m.map(|row| left(row, n));
        let next: Result<Vec<_>, &'static str> = own
            .clone()
            .into_par_iter()
            .map(|i| {
                let old_place = before.own.start + (i - own.start);
                let Some(fit) = &before.fits[old_place] else {
                    return Ok([0.0; 3]);
                };
                let moved = sub(gas.center(i), before.centers[old_place]);
                let moved = gas.domain.nearest_image(moved);
                let (new, old) = (gas.cells[i].velocity(), before.velocities[old_place]);
                let (late, early) = (turn(gas, i), &before.turns[old_place]);
                // Heun's rule back in time, and its derivative.
                let first = shift(moved, -dt, new);
                let there = add(old, early.map(|row| dot(row, first)));
                let origin = shift(moved, -0.5 * dt, add(new, there));
                let back: [Vec3; 3] = std::array::from_fn(|k| shift(identity[k], -dt, late[k]));
                let early = times(early, &back);
                let map: [Vec3; 3] =
                    std::array::from_fn(|k| shift(identity[k], -0.5 * dt, add(late[k], early[k])));
                let way = sub(origin, moved);
                let along = left(way, &fit.slopes(origin));
                let mut a = sub(fit.at(origin), left(along, &map));
                if self.mean != [0.0; 3] {
                    let e = cross(self.mean, way);
                    a = shift(a, 0.5, add(e, left(e, &map)));
                }
                if let Some(seep) = before.seep.get(old_place) {
                    a = shift(a, dt, *seep);
                }
                if !a.iter().all(|x| x.is_finite()) {
                    return Err("it is not finite");
                }
                let faint = fit.value == [0.0; 3] && norm(a) < before.least;
                Ok(if faint { [0.0; 3] } else { a })
            })
            .collect();
        if gas.part().is_some() {
            if gas.most(f64::from(next.is_err())) != 0.0 {
                return Err("a divided potential is not finite");
            }
            let next = next?;
            self.potential = gas.rows(|i| next[i - own.start]);
            if let Some(heat) = &mut self.heat {
                heat.energy = gas
                    .rows(|i| [heat.energy[before.own.start + (i - own.start)]])
                    .into_flattened();
            }
        } else {
            self.potential = next?;
        }
        let linear = before.fits[before.own.clone()]
            .par_iter()
            .flatten()
            .filter(|fit| fit.linear)
            .count();
        let [total] = divided::totals(gas, [0.0], |[n]| [n + linear as f64]);
        self.linear += total as u64;
        if gas.most(f64::from(self.touches_wall(gas))) != 0.0 {
            return Err("it reaches a wall");
        }
        Ok(())
    }

    /// Below this a cell without a potential gets none.
    fn least(&self) -> f64 {
        if self.mean == [0.0; 3] {
            LEAST * self.largest()
        } else {
            0.0
        }
    }

    fn largest(&self) -> f64 {
        let all = self.potential.par_iter().map(|a| norm(*a));
        all.reduce(|| 0.0, f64::max)
    }

    fn touches_wall(&self, gas: &Gas) -> bool {
        let most = WALLED * gas.most(self.largest());
        let strong = |cell: u32| norm(self.potential[cell as usize]) > most;
        let mut walled = vec![false; gas.len()];
        let faces = gas.mesh.faces.iter();
        let walls = faces.filter(|face| face.right == WALL);
        walls.for_each(|face| walled[face.left as usize] = true);
        gas.mesh.faces.par_iter().any(|face| {
            face.right != WALL
                && (walled[face.left as usize] && strong(face.right)
                    || walled[face.right as usize] && strong(face.left))
        })
    }

    /// Reads A at new centres. Each place comes with the old cell that holds it.
    pub(crate) fn remap(
        &mut self,
        gas: &Gas,
        places: &[(usize, Vec3)],
    ) -> Result<(), &'static str> {
        let least = self.least();
        let rows: Result<Vec<_>, &'static str> = places
            .par_iter()
            .map(|&(cell, center)| {
                let offset = gas.domain.nearest_image(sub(center, gas.center(cell)));
                if offset == [0.0; 3] {
                    return Ok((self.potential[cell], false));
                }
                Ok(Fit::new(gas, (&self.potential, self.mean), cell)?.map_or(
                    ([0.0; 3], false),
                    |fit| {
                        let a = fit.at(offset);
                        let faint = fit.value == [0.0; 3] && norm(a) < least;
                        (if faint { [0.0; 3] } else { a }, fit.linear)
                    },
                ))
            })
            .collect();
        let rows = rows?;
        self.linear += rows.iter().filter(|row| row.1).count() as u64;
        self.potential = rows.into_iter().map(|row| row.0).collect();
        Ok(())
    }

    /// B in every cell from the same fits, and zero where there is none. Returns the
    /// number of those cells too.
    pub fn field(&self, gas: &Gas) -> (Vec<Vec3>, usize) {
        if gas.part().is_some() {
            let Ok(fits) = self.fits(gas) else {
                return (vec![[0.0; 3]; gas.len()], gas.count());
            };
            let failed = fits[gas.own()]
                .iter()
                .flatten()
                .filter(|fit| fit.linear)
                .count();
            let [total] = divided::totals(gas, [0.0], |[n]| [n + failed as f64]);
            let rows = fits
                .into_par_iter()
                .map(|fit| match fit {
                    Some(f) if !f.linear => f.field([0.0; 3]),
                    _ => [0.0; 3],
                })
                .collect();
            return (rows, total as usize);
        }
        let all: Vec<_> = (0..gas.len())
            .into_par_iter()
            .map(|i| match Fit::new(gas, (&self.potential, self.mean), i) {
                Ok(None) => ([0.0; 3], false),
                Ok(Some(fit)) if !fit.linear => (fit.field([0.0; 3]), false),
                _ => ([0.0; 3], true),
            })
            .collect();
        let failed = all.iter().filter(|row| row.1).count();
        (all.into_iter().map(|row| row.0).collect(), failed)
    }

    /// Sums over the field, with the axis through `middle`.
    pub fn summary(&self, gas: &Gas, middle: Vec3) -> Summary {
        self.summary_with_field(gas, middle).0
    }

    /// Retain the same centre samples used for the sums. The returned
    /// field has the same zero placeholders as [Self::field]. Check
    /// [Summary::failed] before using these values as physical samples.
    pub fn summary_with_field(&self, gas: &Gas, middle: Vec3) -> (Summary, Vec<Vec3>) {
        let (b, failed) = self.field(gas);
        let divergence: Vec<_> = gas
            .own()
            .into_par_iter()
            .map(|i| super::resolution::divergence(gas, &b, i))
            .collect();
        let row = divided::totals(gas, [0.0; 9], |row| {
            let mut sum = Summary::from_row(row, failed);
            for (i, divergence) in gas.own().zip(divergence) {
                let b = b[i];
                let volume = gas.mesh.shapes[i].volume;
                for (sum, d) in sum.divergence.iter_mut().zip(divergence) {
                    *sum += volume * volume.cbrt() * d.abs();
                }
                if b == [0.0; 3] {
                    continue;
                }
                let [x, y, _] = sub(gas.center(i), middle);
                let around = (x * b[1] - y * b[0]) / x.hypot(y).max(f64::MIN_POSITIVE);
                let energy = 0.5 * volume * dot(b, b);
                let ratio = 0.5 * dot(b, b) / gas.primitive(i).pressure;
                sum.cells += 1;
                sum.energy += energy;
                sum.toroidal += 0.5 * volume * around * around;
                sum.magnitude += volume * norm(b);
                sum.peak = sum.peak.max(norm(b));
                sum.ratio = sum.ratio.max(ratio);
                sum.strong += if ratio > 0.1 { energy } else { 0.0 };
            }
            sum.row()
        });
        let mut sum = Summary::from_row(row, failed);
        sum.divergence = sum.divergence.map(|d| d / sum.magnitude);
        (sum, b)
    }

    /// The potential as bytes that belong to one restart file.
    pub fn to_bytes(&self, state: &[u8]) -> Vec<u8> {
        let kind = match (&self.heat, self.force) {
            _ if self.mean != [0.0; 3] || self.grown != 0.0 => 5,
            (Some(_), _) => 4,
            (None, true) => 3,
            (None, false) => 0,
        };
        let mut out = KINDS[kind].0.to_vec();
        out.extend(Sha256::digest(state));
        out.extend(self.linear.to_le_bytes());
        if kind == 5 {
            let [given, taken] = self.heat.as_ref().map_or([0.0; 2], |h| [h.given, h.taken]);
            let flags = [self.careful, self.damped, self.force, self.heat.is_some()];
            let [careful, damped, force, heat] = flags.map(f64::from);
            let [x, y, z] = self.mean;
            let heat_and_growth = [self.work, given, taken, self.growth];
            let flags = [careful, damped, force, heat];
            let numbers = heat_and_growth.into_iter().chain(flags);
            let numbers = numbers.chain([x, y, z, self.grown]);
            out.extend(numbers.flat_map(|x| x.to_le_bytes()));
        } else if self.force {
            out.extend(self.work.to_le_bytes());
        }
        if let Some(heat) = self.heat.as_ref().filter(|_| kind != 5) {
            out.extend(heat.given.to_le_bytes());
            out.extend(heat.taken.to_le_bytes());
        }
        if self.force && kind != 5 {
            let flags = [self.careful, self.damped].map(f64::from);
            let numbers = [self.growth, flags[0], flags[1]];
            out.extend(numbers.iter().flat_map(|x| x.to_le_bytes()));
        }
        out.extend((self.potential.len() as u64).to_le_bytes());
        let numbers = self.potential.as_flattened().iter();
        out.extend(numbers.flat_map(|x| x.to_le_bytes()));
        if let Some(heat) = &self.heat {
            out.extend(heat.energy.iter().flat_map(|x| x.to_le_bytes()));
        }
        let digest = Sha256::digest(&out);
        out.extend(digest);
        out
    }

    /// Reads the potential that was saved with the restart file `state`.
    pub fn from_bytes(bytes: &[u8], state: &[u8]) -> Result<Self, &'static str> {
        let body = bytes.len().checked_sub(32).ok_or("the file is too short")?;
        let (body, digest) = bytes.split_at(body);
        let kind = KINDS.iter().find(|(kind, _)| body.starts_with(*kind));
        let sums = kind.map_or(0, |kind| kind.1);
        if Sha256::digest(body).as_slice() != digest || body.len() < 56 + 8 * sums || kind.is_none()
        {
            return Err("the file is damaged or of another kind");
        }
        let whole = sums == 12;
        let mut heated = sums == 3 || sums == 6;
        let later = sums > 3;
        if Sha256::digest(state).as_slice() != &body[8..40] {
            return Err("the file belongs to another state");
        }
        let numbers = body[40..].as_chunks::<8>().0;
        let first = numbers[0];
        let (sums, numbers) = numbers[1..].split_at(sums);
        let sums: Vec<f64> = sums.iter().map(|x| f64::from_le_bytes(*x)).collect();
        if whole {
            heated = sums[7] != 0.0;
        }
        let count = u64::from_le_bytes(numbers[0]);
        let values = numbers[1..].iter().map(|x| f64::from_le_bytes(*x));
        let mut values: Vec<f64> = values.collect();
        let each = if heated { 4 } else { 3 };
        if body.len() % 8 != 0
            || count.checked_mul(each) != Some(values.len() as u64)
            || !values.iter().chain(&sums).all(|x| x.is_finite())
        {
            return Err("the file has no valid potential");
        }
        let energy = values.split_off(3 * count as usize);
        // Where the growth and the two flags after it stand.
        let watch = if whole {
            3
        } else {
            sums.len().saturating_sub(3)
        };
        Ok(Self {
            potential: values.as_chunks().0.to_vec(),
            linear: u64::from_le_bytes(first),
            heat: heated.then(|| Heat {
                energy,
                given: sums[1],
                taken: sums[2],
            }),
            work: sums.first().copied().unwrap_or(0.0),
            force: !sums.is_empty() && (!whole || sums[6] != 0.0),
            // The older kinds did not count the growth.
            growth: if later { sums[watch] } else { 0.0 },
            careful: !later || sums[watch + 1] != 0.0,
            damped: later && sums[watch + 2] != 0.0,
            mean: if whole {
                [8, 9, 10].map(|k| sums[k])
            } else {
                [0.0; 3]
            },
            grown: if whole { sums[11] } else { 0.0 },
        })
    }
}

/// v m: the sum over the rows of m times the components of v.
fn left(v: Vec3, m: &[Vec3; 3]) -> Vec3 {
    let first = shift(scale(v[0], m[0]), v[1], m[1]);
    shift(first, v[2], m[2])
}

fn curl([x, y, z]: &[Vec3; 3]) -> Vec3 {
    [z[1] - y[2], x[2] - z[0], y[0] - x[1]]
}

mod damp;
mod divided;
mod force;
mod heat;
pub(crate) use force::Pushes;
pub use heat::Heat;

#[cfg(test)]
mod tests;

#[cfg(test)]
pub(crate) mod stages;

#[cfg(test)]
pub(crate) use heat::frozen;
