//! Fourier preconditioner for the screened normal operator on irregular cells.
//!
//! The operator A = Cᵀ V C + S is averaged over cells at fixed offset between
//! cell ordinals, read as a cubic lattice. That gives the closest matrix with
//! the same rows everywhere, and each Fourier mode of it is one 3×3 Hermitian
//! block. The average keeps the spread between rows, so short modes that no
//! single mean stencil annihilates are weighted correctly.
//!
//! The average uses a fixed sample of rows. Every sampled row contributes a
//! positive semidefinite block and the screen is positive, so the result is
//! symmetric positive definite for any cells. The ordering of the cells and
//! the sample change the iteration count, never the solution that the
//! residual test accepts.
use super::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex64};
use std::sync::OnceLock;

/// Rows used for the average.
const SAMPLES: usize = 4096;
/// Rows summed by one task. Sums are added in task order.
const SAMPLE_BATCH: usize = 64;
/// Largest offset between coupled cells along one lattice axis.
const MAX_REACH: i64 = 6;
const MODE_GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();

/// Inverse of one Hermitian block: its diagonal and entries 01, 02 and 12.
#[derive(Clone, Copy)]
struct Mode {
    diagonal: Vec3,
    upper: [Complex64; 3],
}

impl Mode {
    /// Invert the Hermitian block, or `None` if it is not positive definite.
    fn inverse([a, b, c]: Vec3, [x, y, z]: [Complex64; 3]) -> Option<Self> {
        let minors = [
            b * c - z.norm_sqr(),
            a * c - y.norm_sqr(),
            a * b - x.norm_sqr(),
        ];
        let determinant =
            a * minors[0] - x.norm_sqr() * c - y.norm_sqr() * b + 2. * (x * z * y.conj()).re;
        let scale = determinant.recip();
        (a > 0. && minors[2] > 0. && determinant > 0. && scale.is_finite()).then(|| Self {
            diagonal: minors.map(|m| m * scale),
            upper: [y * z.conj() - x * c, x * z - y * b, y * x.conj() - z * a].map(|m| m * scale),
        })
    }

    fn apply(&self, [p, q, r]: [Complex64; 3]) -> [Complex64; 3] {
        let ([a, b, c], [x, y, z]) = (self.diagonal, self.upper);
        [
            p * a + x * q + y * r,
            x.conj() * p + q * b + z * r,
            y.conj() * p + z.conj() * q + r * c,
        ]
    }
}

pub(super) struct Lattice {
    side: usize,
    modes: Vec<Mode>,
    forward: Arc<dyn Fft<f64>>,
    inverse: Arc<dyn Fft<f64>>,
}

/// Built by the first solve and shared by all solves with these rows. `None`
/// inside means that these cells admit no such average.
pub(super) type Cached = Arc<OnceLock<Option<Lattice>>>;

fn gcd(a: usize, b: usize) -> usize {
    if b == 0 { a } else { gcd(b, a % b) }
}

/// Offset between two ordinals in the shorter direction around the box.
fn offset(side: usize, from: usize, to: usize) -> [i64; 3] {
    let n = side as i64;
    let split = |i: usize| [i / (side * side), i / side % side, i % side].map(|v| v as i64);
    let (a, b) = (split(from), split(to));
    std::array::from_fn(|k| (b[k] - a[k] + n / 2).rem_euclid(n) - n / 2)
}

impl Lattice {
    pub(super) fn new(screen: &ScreenedCurl) -> Option<Self> {
        let count = screen.rows.len();
        let side = (count as f64).cbrt().round() as usize;
        if side < 4 || side.checked_pow(3)? != count || screen.restricted.is_some() {
            return None;
        }
        if !screen.diagonal.iter().flatten().all(|&d| d > 0.) {
            return None;
        }
        // Distinct rows spread over all three axes.
        let mut stride = (count as f64 * 0.618_033_988_749_895) as usize | 1;
        while gcd(stride, count) != 1 {
            stride += 2;
        }
        let samples: Vec<_> = (0..count.min(SAMPLES))
            .map(|k| k * stride % count)
            .collect();
        let reach = samples
            .iter()
            .flat_map(|&i| screen.rows[i].iter().map(move |&(j, _)| (i, j)))
            .flat_map(|(i, j)| offset(side, i, j))
            .map(i64::abs)
            .max()?;
        if reach > MAX_REACH {
            return None;
        }
        // products[d][3 a + b] is the sum of V g_a(p) g_b(p + d).
        let window = (4 * reach + 1) as usize;
        let batches: Vec<_> = samples.chunks(SAMPLE_BATCH).collect();
        let partial = parallel::map_indexed(batches.len(), NonZeroUsize::MIN, |b| {
            let mut sums = vec![[0.; 9]; window.pow(3)];
            for &i in batches[b] {
                let row: Vec<_> = screen.rows[i]
                    .iter()
                    .map(|&(j, g)| (offset(side, i, j), g))
                    .collect();
                for &(p, left) in &row {
                    let left = left.map(|v| screen.volumes[i] * v);
                    for &(q, right) in &row {
                        let slot =
                            (0..3).fold(0, |s, k| s * window + (q[k] - p[k] + 2 * reach) as usize);
                        for (k, sum) in sums[slot].iter_mut().enumerate() {
                            *sum += left[k / 3] * right[k % 3];
                        }
                    }
                }
            }
            sums
        });
        let mut products = vec![[0.; 9]; window.pow(3)];
        for part in partial {
            for (total, value) in products.iter_mut().zip(part) {
                for (t, v) in total.iter_mut().zip(value) {
                    *t += v;
                }
            }
        }
        // The symbols of the diagonal entries and of the entries 01, 02, 12.
        // A has the entries δ_ab Σ_c T_cc - T_ba.
        let mut planner = FftPlanner::new();
        let forward = planner.plan_fft_forward(side);
        let inverse = planner.plan_fft_inverse(side);
        let scale = (samples.len() as f64).recip();
        let symbol = |entry: &dyn Fn(&[f64; 9]) -> f64| {
            let mut grid = vec![Complex64::default(); count];
            for (slot, sums) in products.iter().enumerate() {
                let d = [
                    slot / (window * window),
                    slot / window % window,
                    slot % window,
                ];
                let place = d.iter().fold(0, |s, &v| {
                    s * side + (v as i64 - 2 * reach).rem_euclid(side as i64) as usize
                });
                grid[place].re += scale * entry(sums);
            }
            spectral::transform(side, inverse.as_ref(), &mut grid);
            grid
        };
        let diagonal = [
            symbol(&|t| t[4] + t[8]),
            symbol(&|t| t[0] + t[8]),
            symbol(&|t| t[0] + t[4]),
        ];
        let upper = [symbol(&|t| -t[3]), symbol(&|t| -t[6]), symbol(&|t| -t[7])];
        let mean: Vec3 = std::array::from_fn(|k| {
            let entries = screen.diagonal.iter().enumerate();
            let sum: f64 = entries
                .map(|(i, d)| screen.screen_scales.as_ref().map_or(1., |s| s[i]) * d[k])
                .sum();
            sum / count as f64
        });
        let modes = parallel::map_indexed(count, MODE_GRAIN, |i| {
            Mode::inverse(
                std::array::from_fn(|k| diagonal[k][i].re + mean[k]),
                upper.each_ref().map(|grid| grid[i]),
            )
        })
        .into_iter()
        .collect::<Option<_>>()?;
        Some(Self {
            side,
            modes,
            forward,
            inverse,
        })
    }

    pub(super) fn apply(&self, rhs: &[Vec3], output: &mut [Vec3]) {
        let mut fields: [Vec<Complex64>; 3] = std::array::from_fn(|k| {
            let mut grid =
                parallel::map_indexed(rhs.len(), MODE_GRAIN, |i| Complex64::from(rhs[i][k]));
            spectral::transform(self.side, self.forward.as_ref(), &mut grid);
            grid
        });
        let solved = parallel::map_indexed(rhs.len(), MODE_GRAIN, |i| {
            self.modes[i].apply(fields.each_ref().map(|grid| grid[i]))
        });
        for (k, grid) in fields.iter_mut().enumerate() {
            parallel::fill_indexed(grid, MODE_GRAIN, |i| solved[i][k]);
            spectral::transform(self.side, self.inverse.as_ref(), grid);
        }
        let scale = (rhs.len() as f64).recip();
        parallel::fill_indexed(output, MODE_GRAIN, |i| {
            fields.each_ref().map(|grid| scale * grid[i].re)
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::parallel::with_threads;
    use moving_mesh::three_d::fit::SampleKey3;
    use moving_mesh::three_d::operator_mesh::MetricRadius3;

    /// The compact curl on a cubic lattice of `n³` displaced cells.
    fn displaced(n: usize) -> SharedFaceCurl3 {
        let sites: Vec<_> = (0..n.pow(3))
            .map(|i| {
                let index = [i / (n * n), i / n % n, i % n];
                Generator3 {
                    id: SampleKey3::from_words(73, i as u64, Image3::ZERO).owner,
                    position: std::array::from_fn(|k| {
                        let turn =
                            ((i * [29, 53, 71][k] + 7 * k) as f64 * 0.618_033_988_75).fract();
                        (index[k] as f64 + 0.35 + 0.3 * turn) / n as f64
                    }),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let g = HalfSpaceOracle3::build_indexed_periodic(domain, &sites).unwrap();
        SharedFaceCurl3::from_validated_metric_radius(&g, MetricRadius3::TwoAndAHalfWidths).unwrap()
    }

    fn values(n: usize) -> Vec<Vec3> {
        (0..n)
            .map(|i| std::array::from_fn(|k| ((5 * i + 3 * k) as f64).sin()))
            .collect()
    }

    #[test]
    fn inverse_block_times_block_is_the_identity() {
        let (d, u) = (
            [3., 2.5, 4.],
            [
                Complex64::new(0.4, -0.7),
                Complex64::new(-0.2, 0.5),
                Complex64::new(0.9, 0.3),
            ],
        );
        let block = Mode {
            diagonal: d,
            upper: u,
        };
        let inverse = Mode::inverse(d, u).unwrap();
        for k in 0..3 {
            let mut unit = [Complex64::default(); 3];
            unit[k].re = 1.;
            for (j, value) in inverse.apply(block.apply(unit)).into_iter().enumerate() {
                assert!((value - f64::from(u8::from(j == k))).norm() < 1e-14);
            }
        }
        // One eigenvalue is negative.
        assert!(Mode::inverse([1., 1., 1.], [Complex64::new(2., 0.), u[1], u[2]]).is_none());
    }

    #[test]
    fn lattice_average_is_symmetric_positive_and_independent_of_the_team() {
        let op = displaced(8);
        let screen = ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidualLattice);
        let screen = screen.unwrap();
        let lattice = screen.lattice().unwrap();
        let (x, y) = (values(512), values(515)[3..].to_vec());
        let apply = |v: &[Vec3]| {
            let mut out = vec![[f64::NAN; 3]; v.len()];
            lattice.apply(v, &mut out);
            out
        };
        let (px, py) = (apply(&x), apply(&y));
        let scale = (inner(&x, &px) * inner(&y, &py)).sqrt();
        assert!(inner(&x, &px) > 0. && inner(&y, &py) > 0.);
        assert!((inner(&y, &px) - inner(&x, &py)).abs() < 1e-13 * scale);
        let bits = |v: &[Vec3]| -> Vec<_> { v.iter().flatten().map(|a| a.to_bits()).collect() };
        for team in [1, 5] {
            let other = with_threads(team, || {
                let mut out = vec![[0.; 3]; x.len()];
                Lattice::new(&screen).unwrap().apply(&x, &mut out);
                out
            });
            assert_eq!(bits(&px), bits(&other.unwrap()));
        }
    }

    #[test]
    fn lattice_solve_agrees_with_the_diagonal_one_in_fewer_iterations() {
        for n in [6, 8] {
            let op = displaced(n);
            let screen = |method| ScreenedCurl::new(&op, method).unwrap();
            let plain = screen(InductionCorrection3::MeshScaledResidualOnePass);
            let fast = screen(InductionCorrection3::MeshScaledResidualLattice);
            let target = plain.curl(&values(n.pow(3)));
            let (a, slow) = plain.solve(&target, 1.).unwrap();
            let (b, quick) = fast.solve(&target, 1.).unwrap();
            assert!(slow.true_residual <= 1e-9 && quick.true_residual <= 1e-9);
            assert!(
                2 * quick.iterations < slow.iterations,
                "{} {}",
                quick.iterations,
                slow.iterations
            );
            let (a, b) = (plain.curl(&a), plain.curl(&b));
            let gap: Vec<_> = a.iter().zip(&b).map(|(&x, &y)| sub(x, y)).collect();
            assert!(inner(&gap, &gap).sqrt() <= 1e-9 * inner(&a, &a).sqrt());
        }
    }

    /// Cells that are no cube fall back to the diagonal preconditioner.
    #[test]
    fn a_count_that_is_no_cube_keeps_the_diagonal_iterates() {
        let rows = |n: usize| {
            (0..n)
                .map(|i| {
                    let v =
                        |j: usize| std::array::from_fn(|k| ((7 * i + 13 * j + 5 * k) as f64).sin());
                    [(i + 1) % n, (i + n - 1) % n, i]
                        .map(|j| (j, v(j)))
                        .into_iter()
                        .collect::<BTreeMap<_, Vec3>>()
                })
                .collect::<Vec<_>>()
        };
        let make = |method| ScreenedCurl::from_rows(vec![0.5; 70], rows(70), method).unwrap();
        let fast = make(InductionCorrection3::MeshScaledResidualLattice);
        assert!(fast.lattice().is_none());
        let slow = make(InductionCorrection3::MeshScaledResidualOnePass);
        let target = values(70);
        let (a, b) = (
            fast.solve(&target, 1.).unwrap(),
            slow.solve(&target, 1.).unwrap(),
        );
        assert_eq!(a.1.iterations, b.1.iterations);
        assert!(a.0 == b.0);
    }
}
