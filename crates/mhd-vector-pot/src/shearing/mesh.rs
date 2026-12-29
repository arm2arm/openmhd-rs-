//! Exact Voronoi geometry of the lattice advected by the background orbit.
//! The radial neighbours change as rows slide past one another. All sites
//! remain centroids by inversion symmetry, including at a change of contact.

use super::{Config, Disc, Gravity, Vec3};
use mhd_core::dot;

#[derive(Clone, Copy, Debug)]
pub(super) struct Face {
    pub shift: [isize; 3],
    pub offset: Vec3,
    pub normal: Vec3,
    pub area: f64,
    pub weight: f64,
}

/// Geometry and auxiliary velocity grid at one Runge–Kutta evaluation.
#[derive(Clone, Debug)]
pub struct Mesh {
    pub(super) config: Config,
    pub(super) time: f64,
    pub(super) spacing: Vec3,
    pub(super) volume: f64,
    pub(super) faces: Vec<Face>,
    pub(super) walls: bool,
    upper: isize,
    fraction: f64,
}

impl Config {
    pub fn mesh(self, time: f64) -> Result<Mesh, String> {
        let [nx, ny, nz] = self.cells;
        let size = nx.checked_mul(ny).and_then(|n| n.checked_mul(nz));
        if nx < 4
            || ny < 4
            || (nz != 1 && nz < 4)
            || size.is_none_or(|n| n > isize::MAX as usize / 128)
            || !self.lengths.iter().all(|l| l.is_finite() && *l > 0.)
            || !self.orbit.rate.is_finite()
            || self.orbit.rate < 0.
            || !self.orbit.shear.is_finite()
            || self.orbit.shear >= 2.
            || !self.mean.iter().all(|b| b.is_finite())
            || !self.vertical_speed.is_finite()
            || !time.is_finite()
        {
            return Err("invalid shearing lattice, background or time".into());
        }
        let [a, b, c] = std::array::from_fn(|i| self.lengths[i] / self.cells[i] as f64);
        let volume = a * b * c;
        // The clipped faces below suffice for a >= b. More distant columns
        // could create faces on a narrow radial lattice.
        let shear = self.shear();
        let phase = shear * time * a / b;
        let jump = shear * self.lengths[0];
        if a < b
            || !volume.is_normal()
            || volume <= 0.
            || !phase.is_finite()
            || phase.abs() >= (1u64 << 48) as f64
            || !jump.is_finite()
            || !(jump * time).is_finite()
            || !(self.vertical_speed * time).is_finite()
        {
            return Err("shearing box needs dx >= dy and a representable image phase".into());
        }
        let mut upper = phase.ceil() as isize;
        let mut fraction = upper as f64 - phase;
        // A nonzero phase below one ulp of a row can round its complement
        // to a full row. Canonicalize the tie to a single radial face.
        if fraction * b == b {
            upper -= 1;
            fraction = 0.;
        }
        let d = fraction * b;
        let dimensions = if nz == 1 { 2. } else { 3. };
        let mut faces = Vec::with_capacity(4);
        let mut add = |shift, offset: Vec3, area: f64| -> Result<(), String> {
            let distance = dot(offset, offset).sqrt();
            let weight = area * distance / (2. * dimensions * volume);
            if !(area > 0. && weight > 0. && weight.is_finite() && distance.is_normal()) {
                return Err("invalid sheared Voronoi face".into());
            }
            faces.push(Face {
                shift,
                offset,
                normal: offset.map(|v| v / distance),
                area,
                weight,
            });
            Ok(())
        };
        // One orientation per face. The two radial bisectors meet at
        // y = d - b/2. Their projected lengths are b-d and d.
        add([1, upper, 0], [a, d, 0.], c * (b - d) * a.hypot(d) / a)?;
        if d > 0. {
            add(
                [1, upper - 1, 0],
                [a, d - b, 0.],
                c * d * a.hypot(d - b) / a,
            )?;
        }
        add([0, 1, 0], [0., b, 0.], c * (a - d * (b - d) / a))?;
        if nz > 1 {
            add([0, 0, 1], [0., 0., c], a * b)?;
        }
        Ok(Mesh {
            config: self,
            time,
            spacing: [a, b, c],
            volume,
            faces,
            walls: false,
            upper,
            fraction,
        })
    }
}

impl Mesh {
    pub(super) fn for_disc(c: Config, disc: Disc, time: f64) -> Result<Self, String> {
        let mut mesh = c.mesh(time)?;
        mesh.walls = matches!(disc.gravity, Gravity::Stratified { .. });
        Ok(mesh)
    }

    pub(super) fn wall(&self, cell: usize, shift: [isize; 3]) -> bool {
        if !self.walls || shift[2] == 0 {
            return false;
        }
        let [nx, ny, nz] = self.config.cells;
        let z = cell / (nx * ny);
        (shift[2] < 0 && z == 0) || (shift[2] > 0 && z + 1 == nz)
    }

    // At a vertical wall reflect the adjacent cell. Bit k indicates
    // odd parity of component k under reflection in the z plane.
    pub(super) fn sample<const N: usize>(
        &self,
        i: usize,
        shift: [isize; 3],
        odd: u8,
        get: impl Fn(usize) -> [f64; N],
    ) -> [f64; N] {
        if self.wall(i, shift) {
            let v = get(i);
            std::array::from_fn(|k| if odd & (1 << k) == 0 { v[k] } else { -v[k] })
        } else {
            get(self.adjacent(i, shift))
        }
    }

    pub(super) fn contact_count(&self) -> usize {
        let [nx, ny, nz] = self.config.cells;
        nx * ny * (nz * self.faces.len() + usize::from(self.walls))
    }

    // Positive-z faces supply the upper wall. Append one outward-facing
    // lower wall per column, with no neighbour across either boundary.
    pub(super) fn contact(&self, id: usize) -> (usize, Face, Option<usize>) {
        let count = self.config.cells.into_iter().product::<usize>() * self.faces.len();
        if id >= count {
            let mut bottom = *self.faces.last().unwrap();
            bottom.shift[2] = -1;
            bottom.offset[2] = -bottom.offset[2];
            bottom.normal[2] = -1.;
            return (id - count, bottom, None);
        }
        let i = id / self.faces.len();
        let f = self.faces[id % self.faces.len()];
        let j = (!self.wall(i, f.shift)).then(|| self.adjacent(i, f.shift));
        (i, f, j)
    }

    /// Contacts of a cell in the order of their numbers. The flag is set if the
    /// contact belongs to the cell and not to its neighbour.
    pub(super) fn contacts_of(&self, cell: usize) -> impl Iterator<Item = (usize, bool)> {
        let count = self.faces.len();
        let mut all = [(usize::MAX, false); 9];
        for (k, f) in self.faces.iter().enumerate() {
            all[2 * k] = (cell * count + k, true);
            let back = f.shift.map(|v| -v);
            if !self.wall(cell, back) {
                all[2 * k + 1] = (self.adjacent(cell, back) * count + k, false);
            }
        }
        let [nx, ny, nz] = self.config.cells;
        if self.walls && cell < nx * ny {
            all[8] = (nx * ny * nz * count + cell, true);
        }
        // The cell itself comes first if it is its own neighbour.
        all.sort_unstable_by_key(|&(id, own)| (id, !own));
        all.into_iter().take_while(|c| c.0 != usize::MAX)
    }

    pub fn volume(&self) -> f64 {
        self.volume
    }

    /// The first component of [`Self::position`].
    pub(super) fn x(&self, cell: usize) -> f64 {
        let a = self.spacing[0];
        (cell % self.config.cells[0]) as f64 * a + 0.5 * (a - self.config.lengths[0])
    }

    /// Site in the primary box. x is centred, y and z start at zero.
    pub fn position(&self, cell: usize) -> Vec3 {
        let [nx, ny, nz] = self.config.cells;
        assert!(cell < nx * ny * nz);
        let [_, b, c] = self.spacing;
        let [_, ly, lz] = self.config.lengths;
        let x = self.x(cell);
        let y = ((cell / nx % ny) as f64 + 0.5) * b;
        let z = ((cell / (nx * ny)) as f64 + 0.5) * c;
        [
            x,
            (y - self.config.shear() * self.time * x).rem_euclid(ly),
            (z + self.config.vertical_speed * self.time).rem_euclid(lz),
        ]
    }

    /// Unwrapped position and azimuthal velocity jump of the radial copy.
    /// The residual potential, cleaning scalar, magnetic field and peculiar
    /// velocity are unchanged. The physical momentum and energy are boosted.
    pub fn image(&self, mut position: Vec3, copies: i32) -> (Vec3, f64) {
        let dx = f64::from(copies) * self.config.lengths[0];
        let jump = -self.config.shear() * dx;
        position[0] += dx;
        position[1] += jump * self.time;
        (position, jump)
    }

    /// The exact affine auxiliary field. Its only nonzero gradient is
    /// dU_y/dx = -q Ω. No periodic interpolation of the velocity jump.
    pub fn auxiliary(&self, x: f64) -> Vec3 {
        [0., -self.config.shear() * x, self.config.vertical_speed]
    }

    pub(super) fn adjacent(&self, cell: usize, shift: [isize; 3]) -> usize {
        let [nx, ny, nz] = self.config.cells;
        let wrap = |a: usize, s: isize, n: usize| (a as isize + s).rem_euclid(n as isize) as usize;
        let i = wrap(cell % nx, shift[0], nx);
        let j = wrap(cell / nx % ny, shift[1], ny);
        let k = wrap(cell / (nx * ny), shift[2], nz);
        (k * ny + j) * nx + i
    }

    // Product of three centred binomial averages. In x, interpolate the
    // two adjacent rows at fixed physical y, just as for the curl below.
    // Both shifts of a pair have identical weights, even at a row change.
    pub(super) fn binomial<const N: usize>(
        &self,
        values: &[[f64; N]],
        axis: usize,
    ) -> Vec<[f64; N]> {
        super::parallel::map(values.len(), |i| {
            let pair = |shift: [isize; 3]| -> [f64; N] {
                let a = self.sample(i, shift, super::POLAR, |j| values[j]);
                let b = self.sample(i, shift.map(|v| -v), super::POLAR, |j| values[j]);
                std::array::from_fn(|k| 0.5 * (a[k] + b[k]))
            };
            let side = match axis {
                0 => {
                    let a = pair([1, self.upper, 0]);
                    let b = pair([1, self.upper - 1, 0]);
                    std::array::from_fn(|k| a[k] + self.fraction * (b[k] - a[k]))
                }
                1 => pair([0, 1, 0]),
                2 => pair([0, 0, 1]),
                _ => unreachable!(),
            };
            std::array::from_fn(|k| 0.5 * (values[i][k] + side[k]))
        })
    }

    // The coefficient of the positive neighbour in the centred horizontal
    // derivative below. Radial faces interpolate to constant physical y.
    // These are derivative weights, not the physical Voronoi face areas.
    pub(super) fn horizontal_weight(&self, face: Face) -> (usize, f64) {
        if face.shift[0] == 0 {
            (1, 0.5 / self.spacing[1])
        } else {
            let fraction = if face.shift[1] == self.upper {
                1. - self.fraction
            } else {
                self.fraction
            };
            (0, 0.5 * fraction / self.spacing[0])
        }
    }

    // Central differences at constant *physical* y. On either side of x,
    // interpolate the two bracketing rows. The image shift is already in
    // the lattice basis, including at i = 0 and i = nx-1.
    pub(super) fn gradient<const N: usize>(
        &self,
        cell: usize,
        odd: u8,
        get: impl Fn(usize) -> [f64; N],
    ) -> [[f64; N]; 3] {
        let diff = |s: [isize; 3]| -> [f64; N] {
            let plus = self.sample(cell, s, odd, &get);
            let minus = self.sample(cell, s.map(|n| -n), odd, &get);
            std::array::from_fn(|i| plus[i] - minus[i])
        };
        let [a, b, c] = self.spacing;
        let high = diff([1, self.upper, 0]);
        let low = diff([1, self.upper - 1, 0]);
        let x = std::array::from_fn(|i| (high[i] + self.fraction * (low[i] - high[i])) / (2. * a));
        let y = diff([0, 1, 0]).map(|v| v / (2. * b));
        let z = if self.config.cells[2] == 1 {
            [0.; N]
        } else {
            diff([0, 0, 1]).map(|v| v / (2. * c))
        };
        [x, y, z]
    }
}
