//! Poisson solve in the labels X = x, Y = y + St x, Z = z − Wt.
//! Each generator is both a cell centre and a grid node. Deposit mass
//! once at its own node, and gather with the identical weights.
use super::{
    Config, GRAIN, Mesh, Sum, Vec3, parallel,
    store::{Store, sums},
};
use rustfft::{Fft, FftPlanner, num_complex::Complex64 as C};
use std::f64::consts::{PI, TAU};
use std::num::NonZeroUsize;
use std::sync::{Arc, Mutex};

/// The sheet uses surface density. A periodic volume has no uniform force.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Gravity {
    #[default]
    None,
    /// Razor-thin sheet with the given G and unit numerical depth.
    Sheet(f64),
    /// The periodic 3D density contrast with the given G.
    Periodic(f64),
    /// Vertical tide −nu²(z − Lz/2), vacuum self-gravity and reflecting
    /// vertical-field walls. Set either strength to zero for a control.
    Stratified { g: f64, nu: f64 },
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Disc {
    pub gravity: Gravity,
    /// The thermal decay time is beta / Omega.
    pub beta: Option<f64>,
    /// Limit face states, blend towards first order at steep jumps and damp
    /// grid-scale variations of A and phi.
    pub regularize: bool,
}

impl Disc {
    pub(super) fn validate(self, c: Config) -> Result<(), String> {
        let nz = c.cells[2];
        let valid = match self.gravity {
            Gravity::None => true,
            Gravity::Sheet(g) => nz == 1 && c.lengths[2] == 1. && g.is_finite() && g > 0.,
            Gravity::Periodic(g) => nz > 1 && g.is_finite() && g > 0.,
            Gravity::Stratified { g, nu } => {
                nz > 1
                    && g.is_finite()
                    && g >= 0.
                    && nu >= 0.
                    && (nu * nu).is_finite()
                    && c.vertical_speed == 0.
                    && c.mean[..2] == [0., 0.]
            }
        };
        if !valid
            || self.beta.is_some_and(|b| {
                !(b.is_finite() && b > 0. && c.orbit.rate > 0. && (c.orbit.rate / b).is_finite())
            })
        {
            return Err("invalid gravity, depth or cooling time for this disc".into());
        }
        Ok(())
    }
}

#[derive(Clone, Debug)]
pub struct Field {
    pub potential: Vec<f64>,
    pub acceleration: Vec<Vec3>,
    /// Integral of rho times (self-potential / 2 + external potential).
    pub energy: f64,
    /// Partial derivative of energy at fixed row masses, from dk_x/dt.
    pub shear_power: f64,
}

/// Plans are kept, because making one takes longer than using it on a small box.
static PLANNER: Mutex<Option<FftPlanner<f64>>> = Mutex::new(None);

fn plan(n: usize, inverse: bool) -> Arc<dyn Fft<f64>> {
    let mut planner = PLANNER.lock().unwrap_or_else(|broken| broken.into_inner());
    let planner = planner.get_or_insert_with(FftPlanner::new);
    if inverse {
        planner.plan_fft_inverse(n)
    } else {
        planner.plan_fft_forward(n)
    }
}

/// Lines that one task transforms.
const LINES: usize = 8;

fn transform(store: &Store, data: &mut [C], shape: [usize; 3], inverse: bool) {
    let mut stride = 1;
    for n in shape {
        if n == 1 {
            continue;
        }
        let fft = plan(n, inverse);
        let some = NonZeroUsize::new(LINES * n).unwrap();
        // A line's result does not depend on the other lines.
        if stride == 1 {
            parallel::update_blocks(data, some, |_, lines| fft.process(lines));
        } else {
            let block = n * stride;
            let (lines, _) = store.blocks(data.len(), some, C::default(), |first, lines| {
                for (j, line) in lines.chunks_exact_mut(n).enumerate() {
                    let id = first / n + j;
                    let start = id / stride * block + id % stride;
                    for (k, value) in line.iter_mut().enumerate() {
                        *value = data[start + k * stride];
                    }
                }
                fft.process(lines);
            });
            let row = NonZeroUsize::new(stride).unwrap();
            parallel::update_blocks(data, row, |first, row| {
                let (id, k) = (first / block * stride, first % block / stride);
                for (j, value) in row.iter_mut().enumerate() {
                    *value = lines[(id + j) * n + k];
                }
            });
        }
        stride *= n;
    }
}

fn signed(index: usize, n: usize) -> f64 {
    if index > n / 2 {
        index as f64 - n as f64
    } else {
        index as f64
    }
}

impl Mesh {
    /// Solve from integrated masses in row order at this mesh's absolute time.
    pub fn gravity(&self, law: Gravity, mass: &[f64]) -> Result<Field, String> {
        let c = self.config;
        Disc {
            gravity: law,
            ..Disc::default()
        }
        .validate(c)?;
        let [nx, ny, nz] = c.cells;
        let n = nx * ny * nz;
        if mass.len() != n || !parallel::all(n, |i| mass[i].is_finite() && mass[i] >= 0.) {
            return Err("invalid masses on the shearing lattice".into());
        }
        let none = || Field {
            potential: vec![0.; n],
            acceleration: vec![[0.; 3]; n],
            energy: 0.,
            shear_power: 0.,
        };
        let (factor, power) = match law {
            Gravity::None => return Ok(none()),
            Gravity::Sheet(g) => (-2. * PI * g, 1.),
            Gravity::Periodic(g) => (-4. * PI * g, 2.),
            Gravity::Stratified { g, nu } => return self.layer(mass, g, nu).checked(),
        };
        let store = &self.store;
        let volume = self.volume * n as f64;
        let mean = mass.iter().sum::<f64>() / n as f64;
        let mut spectrum = store.map(n, |i| C::new((mass[i] - mean) / volume, 0.));
        transform(store, &mut spectrum, c.cells, false);
        let lz = c.lengths[2];
        // Two packed spectra and the mode's part of the shear power.
        let modes = store.map(n, |i| {
            let (ix, iy, iz) = (i % nx, i / nx % ny, i / nx / ny);
            // Drop modes with an ambiguous sign along the unsheared axes.
            if i == 0 || 2 * iy == ny || 2 * iz == nz {
                return (C::default(), C::default(), 0.);
            }
            let rho = spectrum[i];
            let [kx, ky, dx] = self.wavevector(ix, iy);
            let kz = TAU * signed(iz, nz) / lz;
            let k2 = kx * kx + ky * ky + kz * kz;
            let green = factor / if nz == 1 { k2.sqrt() } else { k2 };
            let phi = rho * green;
            let energy = 0.5 * volume * green * rho.norm_sqr();
            let sheared = power * energy * c.shear() * dx * ky / k2;
            // Pack two Hermitian spectra into one inverse transform.
            let xy = C::new(ky, -dx) * phi;
            let zp = C::new(0., -kz) * phi + phi * C::i();
            (xy, zp, sheared)
        });
        let mut xy = store.map(n, |i| modes[i].0);
        let mut zp = store.map(n, |i| modes[i].1);
        transform(store, &mut xy, c.cells, true);
        transform(store, &mut zp, c.cells, true);
        let [sheared] = sums(n, |i| [modes[i].2]);
        let [energy] = sums(n, |i| [0.5 * mass[i] * zp[i].im]);
        // A single layer pulls exactly along itself. The rounding of the transform would
        // tilt a field in this plane, and the cleaning would then limit the step.
        let up = |i: usize| if nz == 1 { 0. } else { zp[i].re };
        let acceleration = store.map(n, |i| [xy[i].re, xy[i].im, up(i)]);
        let field = Field {
            potential: store.map(n, |i| zp[i].im).into_vec(),
            acceleration: acceleration.into_vec(),
            energy,
            shear_power: -sheared,
        };
        field.checked()
    }

    fn wavevector(&self, ix: usize, iy: usize) -> [f64; 3] {
        let [nx, ny, _] = self.config.cells;
        let [lx, ly, _] = self.config.lengths;
        let ky = TAU * signed(iy, ny) / ly;
        // Choose opposite signs for conjugates on the radial Nyquist plane.
        let base = if 2 * ix == nx && ky < 0. {
            -(ix as f64)
        } else {
            signed(ix, nx)
        };
        let label = base + self.config.shear() * self.time * signed(iy, ny) * lx / ly;
        let count = nx as f64;
        let radial = label - count * (label / count).round();
        let kx = TAU * radial / lx;
        // The signed derivative of a Nyquist cosine is ambiguous.
        [kx, ky, if radial.abs() == 0.5 * count { 0. } else { kx }]
    }

    // Each plane deposits surface density. Two sweeps sum the vacuum
    // Green function and its first distance moment in O(nz) per mode.
    // No source ever wraps through z. The k=0 sheet remains gravitating.
    fn layer(&self, mass: &[f64], g: f64, nu: f64) -> Field {
        let [nx, ny, nz] = self.config.cells;
        let [lx, ly, lz] = self.config.lengths;
        let (area, dz) = (lx * ly, self.spacing[2]);
        let (n, plane, store) = (mass.len(), nx * ny, &self.store);
        let tide = |i: usize| {
            let z = (i / plane) as f64 * dz + 0.5 * (dz - lz);
            (nu * nu * z, z)
        };
        let mut field = Field {
            potential: vec![],
            acceleration: vec![],
            energy: 0.,
            shear_power: 0.,
        };
        if g > 0. {
            let shape = [nx, ny, 1];
            let mut sigma = store.map(n, |i| C::new(mass[i] / area, 0.));
            transform(store, &mut sigma, shape, false);
            // The two spectra of all planes, one mode after the other.
            let zero = [C::default(); 2];
            let column = NonZeroUsize::new(nz).unwrap();
            let (modes, power) = store.blocks(n, column, zero, |first, out| {
                let mode = first / nz;
                self.profile(g, mode, |j| sigma[mode + j * plane], out)
            });
            let at = |i: usize| i % plane * nz + i / plane;
            let mut xy = store.map(n, |i| modes[at(i)][0]);
            let mut zp = store.map(n, |i| modes[at(i)][1]);
            transform(store, &mut xy, shape, true);
            transform(store, &mut zp, shape, true);
            let mut sheared = Sum::default();
            power.into_iter().for_each(|x| sheared.add(x));
            field.shear_power = sheared.total();
            let pull = |i: usize| [xy[i].re, xy[i].im, zp[i].re - tide(i).0];
            field.acceleration = store.map(n, pull).into_vec();
            field.potential = store.map(n, |i| zp[i].im).into_vec();
        } else {
            field.acceleration = store.map(n, |i| [0., 0., -tide(i).0]).into_vec();
            field.potential = store.map(n, |_| 0.).into_vec();
        }
        let twice = |i: usize| field.potential[i] + tide(i).0 * tide(i).1;
        [field.energy] = sums(n, |i| [0.5 * mass[i] * twice(i)]);
        parallel::update_indexed(&mut field.potential, GRAIN, |i, phi| {
            *phi += 0.5 * tide(i).0 * tide(i).1;
        });
        field
    }

    /// The spectra of the pull and the potential in all planes for one mode of the
    /// surface densities `sigma`, and its part of the shear power.
    fn profile(&self, g: f64, mode: usize, sigma: impl Fn(usize) -> C, out: &mut [[C; 2]]) -> f64 {
        let [nx, ny, _] = self.config.cells;
        let area = self.config.lengths[0] * self.config.lengths[1];
        let dz = self.spacing[2];
        let iy = mode / nx;
        out.fill([C::default(); 2]);
        if 2 * iy == ny {
            return 0.;
        }
        let [kx, ky, dx] = self.wavevector(mode % nx, iy);
        let k = kx.hypot(ky);
        let decay = (-k * dz).exp();
        let advance = |(sum, moment): (C, C), local: C| {
            let next = (sum + local) * decay;
            (next, moment * decay + dz * next)
        };
        let mut lower = (C::default(), C::default());
        for (j, slot) in out.iter_mut().enumerate() {
            *slot = [lower.0, lower.1];
            lower = advance(lower, sigma(j));
        }
        let mut upper = (C::default(), C::default());
        let mut power = Sum::default();
        for (j, slot) in out.iter_mut().enumerate().rev() {
            let ([lo, moment], here) = (*slot, sigma(j));
            let distance = moment + upper.1;
            let phi = if mode == 0 {
                TAU * g * distance
            } else {
                let sum = lo + here + upper.0;
                let derivative = (TAU * g / k) * (distance + sum / k);
                let dk = self.config.shear() * dx * ky / k;
                power.add(0.5 * area * dk * (here.conj() * derivative).re);
                (-TAU * g / k) * sum
            };
            let gz = TAU * g * (upper.0 - lo);
            *slot = [C::new(ky, -dx) * phi, gz + C::i() * phi];
            upper = advance(upper, here);
        }
        power.total()
    }
}

impl Field {
    /// Gives the arrays back.
    pub(super) fn done(self, store: &Store) {
        store.keep(self.potential);
        store.keep(self.acceleration);
    }

    fn checked(self) -> Result<Self, String> {
        if !self.energy.is_finite()
            || !self.shear_power.is_finite()
            || !parallel::all(self.potential.len(), |i| {
                self.potential[i].is_finite() && self.acceleration[i].iter().all(|x| x.is_finite())
            })
        {
            return Err("nonfinite disc gravity".into());
        }
        Ok(self)
    }
}
