//! Poisson solve in the labels X = x, Y = y + St x, Z = z − Wt.
//! Each generator is both a cell centre and a grid node. Deposit mass
//! once at its own node, and gather with the identical weights.
use super::{Config, Mesh, Vec3};
use rustfft::{FftPlanner, num_complex::Complex64 as C};
use std::f64::consts::{PI, TAU};

/// The sheet uses surface density. A periodic volume has no uniform force.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Gravity {
    #[default]
    None,
    /// Razor-thin sheet with the given G and unit numerical depth.
    Sheet(f64),
    /// The periodic 3D density contrast with the given G.
    Periodic(f64),
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Disc {
    pub gravity: Gravity,
    /// The thermal decay time is beta / Omega.
    pub beta: Option<f64>,
    /// Limit face states, blend towards first order at steep jumps and damp
    /// grid-scale variations of A and phi with fourth differences.
    pub regularize: bool,
}

impl Disc {
    pub(super) fn validate(self, c: Config) -> Result<(), String> {
        let nz = c.cells[2];
        let valid = match self.gravity {
            Gravity::None => true,
            Gravity::Sheet(g) => nz == 1 && c.lengths[2] == 1. && g.is_finite() && g > 0.,
            Gravity::Periodic(g) => nz > 1 && g.is_finite() && g > 0.,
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
    /// Integral of rho Phi / 2.
    pub energy: f64,
    /// Partial derivative of energy at fixed row masses, from dk_x/dt.
    pub shear_power: f64,
}

fn transform(data: &mut [C], shape: [usize; 3], inverse: bool, planner: &mut FftPlanner<f64>) {
    let mut stride = 1;
    for n in shape {
        if n == 1 {
            continue;
        }
        let fft = if inverse {
            planner.plan_fft_inverse(n)
        } else {
            planner.plan_fft_forward(n)
        };
        let mut scratch = vec![C::default(); fft.get_inplace_scratch_len()];
        if stride == 1 {
            fft.process_with_scratch(data, &mut scratch);
        } else {
            let mut line = vec![C::default(); n];
            for block in data.chunks_exact_mut(n * stride) {
                for j in 0..stride {
                    for (k, v) in line.iter_mut().enumerate() {
                        *v = block[k * stride + j];
                    }
                    fft.process_with_scratch(&mut line, &mut scratch);
                    for (k, v) in line.iter().enumerate() {
                        block[k * stride + j] = *v;
                    }
                }
            }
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
        if mass.len() != n || !mass.iter().all(|m| m.is_finite() && *m >= 0.) {
            return Err("invalid masses on the shearing lattice".into());
        }
        let mut field = Field {
            potential: vec![0.; n],
            acceleration: vec![[0.; 3]; n],
            energy: 0.,
            shear_power: 0.,
        };
        let (factor, power) = match law {
            Gravity::None => return Ok(field),
            Gravity::Sheet(g) => (-2. * PI * g, 1.),
            Gravity::Periodic(g) => (-4. * PI * g, 2.),
        };
        let volume = self.volume * n as f64;
        let mean = mass.iter().sum::<f64>() / n as f64;
        let mut spectrum: Vec<_> = mass
            .iter()
            .map(|m| C::new((m - mean) / volume, 0.))
            .collect();
        let mut planner = FftPlanner::new();
        transform(&mut spectrum, c.cells, false, &mut planner);
        let [lx, ly, lz] = c.lengths;
        let mut xy = vec![C::default(); n];
        let mut zp = vec![C::default(); n];
        for (i, rho) in spectrum.into_iter().enumerate() {
            let (ix, iy, iz) = (i % nx, i / nx % ny, i / nx / ny);
            // Drop modes with an ambiguous sign along the unsheared axes.
            if i == 0 || 2 * iy == ny || 2 * iz == nz {
                continue;
            }
            let ky = TAU * signed(iy, ny) / ly;
            let kz = TAU * signed(iz, nz) / lz;
            // Assign opposite signs to conjugates on the radial Nyquist
            // plane, even when the shear offset rounds to a whole period.
            let base = if 2 * ix == nx && ky < 0. {
                -(ix as f64)
            } else {
                signed(ix, nx)
            };
            let label = base + c.shear() * self.time * signed(iy, ny) * lx / ly;
            let count = nx as f64;
            let radial = label - count * (label / count).round();
            let kx = TAU * radial / lx;
            let k2 = kx * kx + ky * ky + kz * kz;
            let green = factor / if nz == 1 { k2.sqrt() } else { k2 };
            let phi = rho * green;
            // A radial Nyquist cosine has no unique signed derivative.
            let dx = if radial.abs() == 0.5 * count { 0. } else { kx };
            let energy = 0.5 * volume * green * rho.norm_sqr();
            field.shear_power -= power * energy * c.shear() * dx * ky / k2;
            // Pack two Hermitian spectra into one inverse transform.
            xy[i] = C::new(ky, -dx) * phi;
            zp[i] = C::new(0., -kz) * phi + phi * C::i();
        }
        transform(&mut xy, c.cells, true, &mut planner);
        transform(&mut zp, c.cells, true, &mut planner);
        for i in 0..n {
            field.acceleration[i] = [xy[i].re, xy[i].im, zp[i].re];
            field.potential[i] = zp[i].im;
            field.energy += 0.5 * mass[i] * field.potential[i];
        }
        if !field.energy.is_finite()
            || !field.shear_power.is_finite()
            || !field.acceleration.iter().flatten().all(|x| x.is_finite())
        {
            return Err("nonfinite disc gravity".into());
        }
        Ok(field)
    }
}
