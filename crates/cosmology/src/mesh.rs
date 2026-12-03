use crate::{ComovingParticle, Error, Vec3, finite_vector, positive, wrap};
use rustfft::{Fft, FftPlanner, num_complex::Complex64};
use std::{f64::consts::PI, sync::Arc};

/// A cubic periodic mesh with matched cloud-in-cell assignment and gather.
pub struct ParticleMesh {
    side: usize,
    cells: usize,
    box_length: f64,
    cell_width: f64,
    wave_numbers: Vec<f64>,
    forward: Arc<dyn Fft<f64>>,
    inverse: Arc<dyn Fft<f64>>,
}

impl ParticleMesh {
    pub fn new(side: usize, box_length: f64) -> Result<Self, Error> {
        if side < 3 {
            return Err(Error::Invalid(
                "mesh dimension with no resolved gradient modes",
            ));
        }
        let cells = side.checked_pow(3).ok_or(Error::Allocation)?;
        // Check the largest individual buffer before planning the transforms.
        std::alloc::Layout::array::<Vec3>(cells).map_err(|_| Error::Allocation)?;
        positive(box_length, "periodic comoving box length")?;
        positive(box_length.powi(3), "comoving box volume")?;
        let cell_width = positive(box_length / side as f64, "force cell width")?;
        let fundamental = positive(2.0 * PI / box_length, "fundamental wavenumber")?;
        positive(fundamental * fundamental, "squared fundamental wavenumber")?;
        positive(
            3.0 * (fundamental * (side / 2) as f64).powi(2),
            "largest squared wavenumber",
        )?;
        let wave_numbers = (0..side)
            .map(|index| {
                let mode = if index <= side / 2 {
                    index as f64
                } else {
                    -((side - index) as f64)
                };
                fundamental * mode
            })
            .collect();
        let mut planner = FftPlanner::new();
        Ok(Self {
            side,
            cells,
            box_length,
            cell_width,
            wave_numbers,
            forward: planner.plan_fft_forward(side),
            inverse: planner.plan_fft_inverse(side),
        })
    }

    pub fn box_length(&self) -> f64 {
        self.box_length
    }

    pub fn cells_per_axis(&self) -> usize {
        self.side
    }

    /// Evaluate -grad_x(a Φ) in input order. The zero Fourier mode is omitted.
    pub fn forces(
        &self,
        particles: &[ComovingParticle],
        gravitational_constant: f64,
    ) -> Result<Vec<Vec3>, Error> {
        let volume = self.box_length.powi(3);
        let coefficient = positive(
            4.0 * PI * gravitational_constant / volume,
            "Fourier force scale",
        )?;
        let stencils =
            mhd_parallel::map(particles.len(), |i| self.stencil(particles[i].position()));
        let zero = Complex64::new(0.0, 0.0);
        let mut mass = allocate(self.cells, zero)?;
        for (particle, stencil) in particles.iter().zip(&stencils) {
            for &(index, weight) in stencil {
                mass[index].re += particle.mass() * weight;
            }
        }
        if mass.iter().any(|m| !m.re.is_finite()) {
            return Err(Error::Nonrepresentable("deposited mesh mass"));
        }

        let scratch_len = self
            .forward
            .get_inplace_scratch_len()
            .max(self.inverse.get_inplace_scratch_len());
        let mut scratch = allocate(scratch_len, zero)?;
        let mut line = allocate(self.side, zero)?;
        transform(
            self.side,
            self.forward.as_ref(),
            &mut mass,
            &mut line,
            &mut scratch,
        );
        if mass.iter().any(|z| !z.re.is_finite() || !z.im.is_finite()) {
            return Err(Error::Nonrepresentable("mesh mass spectrum"));
        }
        mass[0] = zero;

        let mut work = allocate(self.cells, zero)?;
        let mut field = allocate(self.cells, [0.0; 3])?;
        for axis in 0..3 {
            self.spectral_force(&mass, &mut work, axis, coefficient);
            transform(
                self.side,
                self.inverse.as_ref(),
                &mut work,
                &mut line,
                &mut scratch,
            );
            for (cell, vector) in work.iter().zip(&mut field) {
                vector[axis] = cell.re;
            }
        }

        mhd_parallel::map(particles.len(), |i| {
            let mut force = [0.0; 3];
            for &(index, weight) in &stencils[i] {
                for (value, g) in force.iter_mut().zip(field[index]) {
                    *value += weight * g;
                }
            }
            finite_vector(force, "particle-mesh force")
        })
        .into_iter()
        .collect()
    }

    fn stencil(&self, position: Vec3) -> [(usize, f64); 8] {
        let axes = position.map(|x| {
            let u = wrap(x, self.box_length) / self.cell_width;
            let base = u.floor();
            let upper = u - base;
            let index = base as usize % self.side;
            ([index, (index + 1) % self.side], [1.0 - upper, upper])
        });
        std::array::from_fn(|corner| {
            let (x, y, z) = (corner & 1, (corner >> 1) & 1, corner >> 2);
            let index = axes[0].0[x] + self.side * (axes[1].0[y] + self.side * axes[2].0[z]);
            let weight = axes[0].1[x] * axes[1].1[y] * axes[2].1[z];
            (index, weight)
        })
    }

    fn spectral_force(&self, mass: &[Complex64], field: &mut [Complex64], axis: usize, scale: f64) {
        let n = self.side;
        for (flat, value) in field.iter_mut().enumerate() {
            let index = [flat % n, flat / n % n, flat / (n * n)];
            let k = index.map(|i| self.wave_numbers[i]);
            // An even mesh's Nyquist mode has no real spectral gradient along
            // that axis. Retain its full magnitude in Poisson's denominator.
            if k[axis] == 0.0 || (n % 2 == 0 && index[axis] == n / 2) {
                *value = Complex64::new(0.0, 0.0);
            } else {
                let k2 = k.iter().map(|value| value * value).sum::<f64>();
                // Input is mass per node. The inverse FFT is unnormalized,
                // so converting the spectrum to density contributes 1/L³.
                *value = Complex64::new(0.0, scale * (k[axis] / k2)) * mass[flat];
            }
        }
    }
}

fn allocate<T: Clone>(size: usize, value: T) -> Result<Vec<T>, Error> {
    let mut buffer = Vec::new();
    buffer
        .try_reserve_exact(size)
        .map_err(|_| Error::Allocation)?;
    buffer.resize(size, value);
    Ok(buffer)
}

fn transform(
    n: usize,
    fft: &dyn Fft<f64>,
    grid: &mut [Complex64],
    line: &mut [Complex64],
    scratch: &mut [Complex64],
) {
    // Consecutive x-lines can be transformed as a batch.
    fft.process_with_scratch(grid, scratch);
    for z in 0..n {
        for x in 0..n {
            transform_line(fft, grid, line, scratch, z * n * n + x, n);
        }
    }
    for base in 0..n * n {
        transform_line(fft, grid, line, scratch, base, n * n);
    }
}

fn transform_line(
    fft: &dyn Fft<f64>,
    grid: &mut [Complex64],
    line: &mut [Complex64],
    scratch: &mut [Complex64],
    base: usize,
    stride: usize,
) {
    for (i, slot) in line.iter_mut().enumerate() {
        *slot = grid[base + i * stride];
    }
    fft.process_with_scratch(line, scratch);
    for (i, value) in line.iter().enumerate() {
        grid[base + i * stride] = *value;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn odd_mesh_transform_round_trips_three_axes() {
        let mesh = ParticleMesh::new(5, 1.0).unwrap();
        let signal: Vec<_> = (0..mesh.cells)
            .map(|i| Complex64::new((i as f64).sin(), (i as f64 / 3.0).cos()))
            .collect();
        let mut work = signal.clone();
        let mut line = vec![Complex64::default(); mesh.side];
        let scratch_len = mesh
            .forward
            .get_inplace_scratch_len()
            .max(mesh.inverse.get_inplace_scratch_len());
        let mut scratch = vec![Complex64::default(); scratch_len];
        transform(
            mesh.side,
            mesh.forward.as_ref(),
            &mut work,
            &mut line,
            &mut scratch,
        );
        transform(
            mesh.side,
            mesh.inverse.as_ref(),
            &mut work,
            &mut line,
            &mut scratch,
        );
        for (reference, measured) in signal.into_iter().zip(work) {
            assert!((reference - measured / mesh.cells as f64).norm() < 3e-15);
        }
    }
}
