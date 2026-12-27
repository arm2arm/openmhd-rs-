//! Fourier candidate for the screened normal solve on a uniform periodic lattice.
use super::*;
use moving_mesh::three_d::operator_mesh::OperatorMesh3;
use rayon::prelude::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex64};

const MODE_GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();
const TILE_COLUMNS: usize = 64;

pub(super) struct PeriodicScreen {
    shape: [usize; 3],
    owners: Vec<usize>,
    owner_slots: Vec<usize>,
    modes: Vec<NormalMode>,
    forward: [Arc<dyn Fft<f64>>; 3],
    inverse: [Arc<dyn Fft<f64>>; 3],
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
        rectangular: bool,
    ) -> Option<Self> {
        let domain = mesh.domain();
        if domain.boundary != Boundary3::Periodic
            || screen.iter().any(|s| !s.is_finite() || *s <= 0.)
        {
            return None;
        }
        let volume = *volumes.first()?;
        let count = mesh.cells().len();
        if volumes.len() != count
            || !volume.is_finite()
            || volume <= 0.
            || volumes
                .iter()
                .any(|&v| !v.is_finite() || (v / volume - 1.).abs() > 64. * f64::EPSILON)
        {
            return None;
        }
        let origin = mesh.cells()[0].centroid;
        let shape = if rectangular {
            // Count sites on each axis line through owner zero. These are
            // only proposed dimensions. The complete periodic bijection
            // below rejects holes, off-grid points and duplicate slots.
            std::array::from_fn(|axis| {
                mesh.cells()
                    .iter()
                    .filter(|cell| {
                        (0..3).all(|k| {
                            k == axis
                                || (cell.centroid[k] - origin[k]).abs()
                                    <= 32. * f64::EPSILON * domain.width[k]
                        })
                    })
                    .count()
            })
        } else {
            [(count as f64).cbrt().round() as usize; 3]
        };
        let [nx, ny, nz] = shape;
        if shape.iter().any(|&n| n < 2) || nx.checked_mul(ny)?.checked_mul(nz)? != count {
            return None;
        }
        let spacing: Vec3 = std::array::from_fn(|k| domain.width[k] / shape[k] as f64);
        let mut owners = vec![usize::MAX; count];
        let mut owner_slots = Vec::with_capacity(count);
        for (i, cell) in mesh.cells().iter().enumerate() {
            let mut xyz = [0; 3];
            for (axis, coordinate) in xyz.iter_mut().enumerate() {
                let side = shape[axis];
                let fraction = (cell.centroid[axis] - origin[axis]) / spacing[axis];
                let nearest = fraction.round();
                if !nearest.is_finite()
                    || nearest.abs() > side as f64
                    || (nearest - fraction).abs() > 32. * f64::EPSILON * side as f64
                {
                    return None;
                }
                *coordinate = (nearest as isize).rem_euclid(side as isize) as usize;
            }
            let [x, y, z] = xyz;
            let slot = x + nx * (y + ny * z);
            if owners[slot] != usize::MAX {
                return None;
            }
            owners[slot] = i;
            owner_slots.push(slot);
        }

        let mut planner = FftPlanner::new();
        let forward = shape.map(|n| planner.plan_fft_forward(n));
        let inverse = shape.map(|n| planner.plan_fft_inverse(n));
        // C applies the row at offsets +delta, so its symbol uses the
        // unnormalized inverse FFT of the real stencil.
        let symbol: [Vec<Complex64>; 3] = std::array::from_fn(|axis| {
            let mut grid = vec![Complex64::default(); count];
            for &(owner, weight) in first_curl_row {
                grid[owner_slots[owner]].re = weight[axis];
            }
            transform_axes(shape, inverse.each_ref().map(AsRef::as_ref), &mut grid);
            grid
        });
        let modes = parallel::map_indexed(count, MODE_GRAIN, |i| {
            NormalMode::new(symbol.each_ref().map(|grid| grid[i]), volume, screen)
        })
        .into_iter()
        .collect::<Option<_>>()?;
        Some(Self {
            shape,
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
            transform_axes(
                self.shape,
                self.forward.each_ref().map(AsRef::as_ref),
                &mut grid,
            );
            grid
        });
        let [x, y, z] = &mut fields;
        for (((x, y), z), mode) in x.iter_mut().zip(y).zip(z).zip(&self.modes) {
            [*x, *y, *z] = mode.solve([*x, *y, *z]);
        }
        for grid in &mut fields {
            transform_axes(self.shape, self.inverse.each_ref().map(AsRef::as_ref), grid);
        }
        let scale = (self.owners.len() as f64).recip();
        parallel::fill_indexed(output, MODE_GRAIN, |i| {
            fields
                .each_ref()
                .map(|grid| scale * grid[self.owner_slots[i]].re)
        });
    }
}

// Use the same plane and bounded-column layout as the particle-mesh FFT.
pub(super) fn transform(n: usize, fft: &dyn Fft<f64>, grid: &mut [Complex64]) {
    transform_axes([n; 3], [fft; 3], grid);
}

fn transform_axes(
    [nx, ny, nz]: [usize; 3],
    [fx, fy, fz]: [&dyn Fft<f64>; 3],
    grid: &mut [Complex64],
) {
    let plane_cells = nx * ny;
    debug_assert_eq!(grid.len(), plane_cells * nz);
    debug_assert_eq!([fx.len(), fy.len(), fz.len()], [nx, ny, nz]);
    let scratch_len = fx
        .get_inplace_scratch_len()
        .max(fy.get_inplace_scratch_len())
        .max(fz.get_inplace_scratch_len());
    let zero = Complex64::default();
    let horizontal =
        |plane: &mut [Complex64], line: &mut [Complex64], scratch: &mut [Complex64]| {
            fx.process_with_scratch(plane, scratch);
            for x in 0..nx {
                transform_line(fy, plane, line, scratch, x, nx);
            }
        };
    if parallel::team_size() == 1 || nx.min(ny).min(nz) < 16 {
        let mut scratch = vec![zero; scratch_len];
        let mut line = vec![zero; ny.max(nz)];
        for plane in grid.chunks_exact_mut(plane_cells) {
            horizontal(plane, &mut line[..ny], &mut scratch);
        }
        for base in 0..plane_cells {
            transform_line(fz, grid, &mut line[..nz], &mut scratch, base, plane_cells);
        }
        return;
    }
    grid.par_chunks_mut(plane_cells).for_each_init(
        || (vec![zero; ny], vec![zero; scratch_len]),
        |(line, scratch), plane| horizontal(plane, line, scratch),
    );
    let mut tile = vec![zero; TILE_COLUMNS.min(plane_cells) * nz];
    for start in (0..plane_cells).step_by(TILE_COLUMNS) {
        let end = (start + TILE_COLUMNS).min(plane_cells);
        let values = &mut tile[..(end - start) * nz];
        for (z, plane) in grid.chunks_exact(plane_cells).enumerate() {
            for (line, value) in values.chunks_exact_mut(nz).zip(&plane[start..end]) {
                line[z] = *value;
            }
        }
        values.par_chunks_mut(nz * 8).for_each_init(
            || vec![zero; scratch_len],
            |scratch, lines| fz.process_with_scratch(lines, scratch),
        );
        for (z, plane) in grid.chunks_exact_mut(plane_cells).enumerate() {
            for (line, value) in values.chunks_exact(nz).zip(&mut plane[start..end]) {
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

#[cfg(test)]
mod rectangular {
    use super::*;
    use moving_mesh::three_d::fit::SampleKey3;

    #[test]
    fn unequal_lengths_match_an_impulse_and_invert() {
        let shape = [5, 6, 9];
        let mut planner = FftPlanner::new();
        let f = shape.map(|n| planner.plan_fft_forward(n));
        let b = shape.map(|n| planner.plan_fft_inverse(n));
        let mut grid = vec![Complex64::default(); 270];
        let at = 2 + 5 * (3 + 6 * 4);
        grid[at] = Complex64::new(0.25, -0.75);
        let source = grid.clone();
        transform_axes(shape, f.each_ref().map(AsRef::as_ref), &mut grid);
        for (i, &v) in grid.iter().enumerate() {
            let cycles =
                (i % 5) as f64 * 2. / 5. + (i / 5 % 6) as f64 * 3. / 6. + (i / 30) as f64 * 4. / 9.;
            let expected = source[at] * Complex64::from_polar(1., -std::f64::consts::TAU * cycles);
            assert!((v - expected).norm() < 1e-13);
        }
        transform_axes(shape, b.each_ref().map(AsRef::as_ref), &mut grid);
        for (actual, old) in grid.iter().zip(source) {
            assert!((*actual / 270. - old).norm() < 1e-14);
        }
    }

    #[test]
    fn rectangular_tiles_match_one_and_four_threads() {
        // The last tile is partial, and all three planning lengths differ.
        let shape = [17, 18, 20];
        let mut planner = FftPlanner::new();
        let data: Vec<_> = (0..17 * 18 * 20)
            .map(|i| Complex64::new((i % 17) as f64, (i % 23) as f64))
            .collect();
        for plans in [
            shape.map(|n| planner.plan_fft_forward(n)),
            shape.map(|n| planner.plan_fft_inverse(n)),
        ] {
            let fft = plans.each_ref().map(AsRef::as_ref);
            let mut reference = data.clone();
            let mut actual = data.clone();
            parallel::with_threads(1, || transform_axes(shape, fft, &mut reference)).unwrap();
            parallel::with_threads(4, || transform_axes(shape, fft, &mut actual)).unwrap();
            for (a, b) in reference.iter().zip(actual) {
                assert_eq!(
                    [a.re.to_bits(), a.im.to_bits()],
                    [b.re.to_bits(), b.im.to_bits()]
                );
            }
        }
    }

    fn operator(uneven: bool) -> Result<SharedFaceCurl3> {
        // The total is a perfect cube despite the different axis counts.
        let sites: Vec<_> = (0..512)
            .map(|i| {
                let slot = (73 * i + 19) % 512;
                let mut position =
                    [slot % 4, slot / 4 % 8, slot / 32].map(|v| (v as f64 + 0.5) / 8.);
                if uneven && slot % 4 == 2 {
                    position[0] += 1. / 64.;
                }
                Generator3 {
                    id: SampleKey3::from_words(11, i as u64, Image3::ZERO).owner,
                    position,
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [0.5, 1., 2.],
            boundary: Boundary3::Periodic,
        };
        let geometry = HalfSpaceOracle3::try_supported_product(domain, &sites)?.unwrap();
        Ok(SharedFaceCurl3::from_validated(geometry.geometry())?)
    }

    #[test]
    fn rectangular_plan_checks_coordinates_and_volume() -> Result<()> {
        let op = operator(true)?;
        let screen = ScreenedCurl::new(&op, InductionCorrection3::RectangularResidual)?;
        assert!(!screen.uses_fourier());
        // Even a forged uniform volume array cannot hide off-grid centroids.
        assert!(
            PeriodicScreen::build(op.mesh(), &screen.rows[0], &[1. / 512.; 512], [1.; 3], true)
                .is_none()
        );
        Ok(())
    }

    #[test]
    fn rectangular_screen_matches_iterative_shuffled_owners() -> Result<()> {
        let op = operator(false)?;
        let fft = ScreenedCurl::new(&op, InductionCorrection3::RectangularResidual)?;
        let iterative = ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidual)?;
        assert_eq!(fft.periodic.as_ref().unwrap().shape, [4, 8, 16]);
        assert!(!iterative.uses_fourier());
        assert_eq!(fft.scales(), iterative.scales());
        let defect: Vec<Vec3> = (0..512)
            .map(|i| std::array::from_fn(|k| ((13 * i * (k + 1) + 37 * k) % 97) as f64 / 64.))
            .collect();
        let (direct, report) = fft.correction(&defect, 1. / 32.)?;
        let (cg, reference) = iterative.correction(&defect, 1. / 32.)?;
        assert!(report.iterations == 0 && report.rhs_norm > 1e-30 && report.true_residual <= 1e-11);
        assert!(reference.iterations > 0);
        let error: Vec<_> = direct.iter().zip(&cg).map(|(&a, &b)| sub(a, b)).collect();
        assert!(inner(&error, &error).sqrt() < 1e-9 * inner(&cg, &cg).sqrt());
        Ok(())
    }
}
