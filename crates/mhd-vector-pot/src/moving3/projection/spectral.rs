//! Fourier candidate for the screened normal solve on a uniform periodic lattice.
use super::*;
use moving_mesh::three_d::operator_mesh::OperatorMesh3;
use rayon::prelude::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex64};

const MODE_GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();
const TILE_COLUMNS: usize = 64;

pub(super) struct PeriodicScreen {
    side: usize,
    owners: Vec<usize>,
    owner_slots: Vec<usize>,
    modes: Vec<NormalMode>,
    forward: Arc<dyn Fft<f64>>,
    inverse: Arc<dyn Fft<f64>>,
}

struct NormalMode {
    inverse_diagonal: Vec3,
    direction: [Complex64; 3],
    denominator: f64,
}

impl NormalMode {
    fn new(g: [Complex64; 3], volume: f64, screen: Vec3) -> Option<Self> {
        // With w = sqrt(V) g, the mode matrix is Q - w w*, where
        // Q = diag(|w|² + screen) and * denotes conjugate transpose.
        let w = g.map(|value| value * volume.sqrt());
        let squares = w.map(|value| value.norm_sqr());
        let squared_norm: f64 = squares.iter().sum();
        let inverse_diagonal = screen.map(|s| (squared_norm + s).recip());
        // Evaluate 1 - w* Q^-1 w as a positive sum, including at the
        // nearly longitudinal modes where subtraction loses digits.
        let denominator: f64 = if squared_norm == 0. {
            1.
        } else {
            (0..3)
                .map(|k| (squares[k] / squared_norm) * (screen[k] * inverse_diagonal[k]))
                .sum()
        };
        if !denominator.is_finite()
            || denominator <= 0.
            || inverse_diagonal.iter().any(|d| !d.is_finite() || *d <= 0.)
        {
            return None;
        }
        let direction = std::array::from_fn(|k| w[k] * inverse_diagonal[k]);
        Some(Self {
            inverse_diagonal,
            direction,
            denominator,
        })
    }

    fn solve(&self, rhs: [Complex64; 3]) -> [Complex64; 3] {
        let scale = self
            .direction
            .iter()
            .zip(rhs)
            .map(|(d, x)| d.conj() * x)
            .sum::<Complex64>()
            / self.denominator;
        std::array::from_fn(|k| self.inverse_diagonal[k] * rhs[k] + self.direction[k] * scale)
    }
}

impl PeriodicScreen {
    pub(super) fn build(
        mesh: &OperatorMesh3,
        first_curl_row: &[(usize, Vec3)],
        volumes: &[f64],
        screen: Vec3,
    ) -> Option<Self> {
        let domain = mesh.domain();
        if domain.boundary != Boundary3::Periodic
            || screen.iter().any(|s| !s.is_finite() || *s <= 0.)
        {
            return None;
        }
        let volume = volumes[0];
        let count = mesh.cells().len();
        let side = (count as f64).cbrt().round() as usize;
        if side < 2
            || side.checked_pow(3)? != count
            || volumes
                .iter()
                .any(|&v| (v / volume - 1.).abs() > 64. * f64::EPSILON)
        {
            return None;
        }
        let origin = mesh.cells()[0].centroid;
        let (owners, slots) = lattice_owners(mesh, side, origin, 32. * f64::EPSILON * side as f64)?;
        let stencil: Vec<_> = first_curl_row
            .iter()
            .map(|&(owner, weight)| (slots[owner], weight))
            .collect();
        Self::from_stencil(side, owners, slots, &stencil, volume, screen)
    }

    #[cfg(feature = "jittered-fft-preconditioner")]
    pub(super) fn build_jittered_preconditioner(
        mesh: &OperatorMesh3,
        rows: &[Vec<(usize, Vec3)>],
        volumes: &[f64],
        diagonal: &[Vec3],
        scales: &[f64],
    ) -> Option<Self> {
        let domain = mesh.domain();
        let count = mesh.cells().len();
        let side = (count as f64).cbrt().round() as usize;
        if domain.boundary != Boundary3::Periodic || side < 2 || side.checked_pow(3)? != count {
            return None;
        }
        // Recover the common lattice phase modulo one spacing. Centroid
        // perturbations may cross the domain seam without changing this fit.
        let spacing = domain.width.map(|width| width / side as f64);
        let mut origin = domain.anchor;
        for (axis, coordinate) in origin.iter_mut().enumerate() {
            let phase = mesh.cells().iter().fold(Complex64::default(), |sum, cell| {
                let fraction = (cell.centroid[axis] - domain.anchor[axis]) / spacing[axis];
                sum + Complex64::from_polar(1., std::f64::consts::TAU * fraction)
            });
            if !phase.re.is_finite() || !phase.im.is_finite() || phase.norm_sqr() == 0. {
                return None;
            }
            *coordinate += spacing[axis] * (phase.arg() / std::f64::consts::TAU);
        }
        let (owners, slots) = lattice_owners(mesh, side, origin, 0.5)?;
        let coordinates: Vec<_> = slots
            .iter()
            .map(|&slot| [slot % side, slot / side % side, slot / (side * side)])
            .collect();
        let mut averaged = vec![[0.; 3]; count];
        for (row, &origin) in rows.iter().zip(&coordinates) {
            for &(owner, weight) in row {
                let peer = coordinates[owner];
                let [x, y, z] = std::array::from_fn(|k| (peer[k] + side - origin[k]) % side);
                let coefficient = &mut averaged[x + side * (y + side * z)];
                *coefficient = add(*coefficient, weight);
            }
        }
        let inverse_count = (count as f64).recip();
        let stencil: Vec<_> = averaged
            .into_iter()
            .enumerate()
            .filter(|&(_, coefficient)| coefficient != [0.; 3])
            .map(|(slot, coefficient)| (slot, coefficient.map(|v| v * inverse_count)))
            .collect();
        let representative_volume = volumes.iter().sum::<f64>() * inverse_count;
        let screen = std::array::from_fn(|k| {
            diagonal
                .iter()
                .zip(scales)
                .map(|(d, s)| d[k] * s)
                .sum::<f64>()
                * inverse_count
        });
        // The inverse of the periodic normal model is the preconditioner.
        // CG still evaluates both actions of the real sparse curl.
        Self::from_stencil(side, owners, slots, &stencil, representative_volume, screen)
    }

    fn from_stencil(
        side: usize,
        owners: Vec<usize>,
        owner_slots: Vec<usize>,
        stencil: &[(usize, Vec3)],
        volume: f64,
        screen: Vec3,
    ) -> Option<Self> {
        if !volume.is_finite() || volume <= 0. || screen.iter().any(|s| !s.is_finite() || *s <= 0.)
        {
            return None;
        }
        let count = owners.len();
        let mut planner = FftPlanner::new();
        let forward = planner.plan_fft_forward(side);
        let inverse = planner.plan_fft_inverse(side);
        // C applies the row at offsets +delta, so its symbol uses the
        // unnormalized inverse FFT of the real stencil.
        let symbol: [Vec<Complex64>; 3] = std::array::from_fn(|axis| {
            let mut grid = vec![Complex64::default(); count];
            for &(slot, weight) in stencil {
                grid[slot].re = weight[axis];
            }
            transform(side, inverse.as_ref(), &mut grid);
            grid
        });
        let modes = parallel::map_indexed(count, MODE_GRAIN, |i| {
            NormalMode::new(symbol.each_ref().map(|grid| grid[i]), volume, screen)
        })
        .into_iter()
        .collect::<Option<_>>()?;
        Some(Self {
            side,
            owners,
            owner_slots,
            modes,
            forward,
            inverse,
        })
    }

    pub(super) fn solve(&self, rhs: &[Vec3], output: &mut [Vec3]) {
        let mut fields: [Vec<Complex64>; 3] = std::array::from_fn(|k| {
            let mut grid = parallel::map_indexed(self.owners.len(), MODE_GRAIN, |i| {
                Complex64::from(rhs[self.owners[i]][k])
            });
            transform(self.side, self.forward.as_ref(), &mut grid);
            grid
        });
        let [x, y, z] = &mut fields;
        for (((x, y), z), mode) in x.iter_mut().zip(y).zip(z).zip(&self.modes) {
            [*x, *y, *z] = mode.solve([*x, *y, *z]);
        }
        for grid in &mut fields {
            transform(self.side, self.inverse.as_ref(), grid);
        }
        let scale = (self.owners.len() as f64).recip();
        parallel::fill_indexed(output, MODE_GRAIN, |i| {
            fields
                .each_ref()
                .map(|grid| scale * grid[self.owner_slots[i]].re)
        });
    }
}

fn lattice_owners(
    mesh: &OperatorMesh3,
    side: usize,
    origin: Vec3,
    tolerance: f64,
) -> Option<(Vec<usize>, Vec<usize>)> {
    let count = mesh.cells().len();
    let spacing = mesh.domain().width.map(|width| width / side as f64);
    let mut owners = vec![usize::MAX; count];
    let mut owner_slots = Vec::with_capacity(count);
    for (i, cell) in mesh.cells().iter().enumerate() {
        let mut xyz = [0; 3];
        for (axis, coordinate) in xyz.iter_mut().enumerate() {
            let fraction = (cell.centroid[axis] - origin[axis]) / spacing[axis];
            let nearest = fraction.round();
            if !nearest.is_finite()
                || nearest.abs() > side as f64
                || (nearest - fraction).abs() > tolerance
            {
                return None;
            }
            *coordinate = (nearest as isize).rem_euclid(side as isize) as usize;
        }
        let [x, y, z] = xyz;
        let slot = x + side * (y + side * z);
        if owners[slot] != usize::MAX {
            return None;
        }
        owners[slot] = i;
        owner_slots.push(slot);
    }
    Some((owners, owner_slots))
}

// Use the same plane and bounded-column layout as the particle-mesh FFT.
fn transform(n: usize, fft: &dyn Fft<f64>, grid: &mut [Complex64]) {
    let plane_cells = n * n;
    let scratch_len = fft.get_inplace_scratch_len();
    let zero = Complex64::default();
    let horizontal =
        |plane: &mut [Complex64], line: &mut [Complex64], scratch: &mut [Complex64]| {
            fft.process_with_scratch(plane, scratch);
            for x in 0..n {
                transform_line(fft, plane, line, scratch, x, n);
            }
        };
    if parallel::team_size() == 1 || n < 16 {
        let mut scratch = vec![zero; scratch_len];
        let mut line = vec![zero; n];
        for plane in grid.chunks_exact_mut(plane_cells) {
            horizontal(plane, &mut line, &mut scratch);
        }
        for base in 0..plane_cells {
            transform_line(fft, grid, &mut line, &mut scratch, base, plane_cells);
        }
        return;
    }
    grid.par_chunks_mut(plane_cells).for_each_init(
        || (vec![zero; n], vec![zero; scratch_len]),
        |(line, scratch), plane| horizontal(plane, line, scratch),
    );
    let mut tile = vec![zero; TILE_COLUMNS.min(plane_cells) * n];
    for start in (0..plane_cells).step_by(TILE_COLUMNS) {
        let end = (start + TILE_COLUMNS).min(plane_cells);
        let values = &mut tile[..(end - start) * n];
        for (z, plane) in grid.chunks_exact(plane_cells).enumerate() {
            for (line, value) in values.chunks_exact_mut(n).zip(&plane[start..end]) {
                line[z] = *value;
            }
        }
        values.par_chunks_mut(n * 8).for_each_init(
            || vec![zero; scratch_len],
            |scratch, lines| fft.process_with_scratch(lines, scratch),
        );
        for (z, plane) in grid.chunks_exact_mut(plane_cells).enumerate() {
            for (line, value) in values.chunks_exact(n).zip(&mut plane[start..end]) {
                *value = line[z];
            }
        }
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
    for (i, &value) in line.iter().enumerate() {
        grid[base + i * stride] = value;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn periodic_fft_matches_one_and_four_threads() {
        let side: usize = 16;
        let grid: Vec<_> = (0..side.pow(3))
            .map(|i| Complex64::new((i % 23) as f64, (i % 17) as f64))
            .collect();
        let mut planner = FftPlanner::new();
        for fft in [
            planner.plan_fft_forward(side),
            planner.plan_fft_inverse(side),
        ] {
            let mut reference = grid.clone();
            transform(side, fft.as_ref(), &mut reference);
            let mut actual = grid.clone();
            parallel::with_threads(4, || transform(side, fft.as_ref(), &mut actual)).unwrap();
            for (a, b) in actual.into_iter().zip(reference) {
                assert_eq!(
                    [a.re.to_bits(), a.im.to_bits()],
                    [b.re.to_bits(), b.im.to_bits()]
                );
            }
        }
    }
}
