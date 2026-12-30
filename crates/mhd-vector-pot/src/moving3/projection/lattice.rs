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
//! residual test accepts. For the same reason the transforms and their
//! messages have single precision, which costs about 1% more iterations.
use super::*;
use parallel::peers::{Peers, timed};
use parallel::profile::{capacity, metric, stage};
use rayon::prelude::*;
use rustfft::{
    Fft, FftNum, FftPlanner,
    num_complex::{Complex, Complex32, Complex64},
};
use std::ops::Range;
use std::sync::Mutex;

/// Rows used for the average.
const SAMPLES: usize = 4096;
/// Rows summed by one task. Sums are added in task order.
const SAMPLE_BATCH: usize = 64;
/// Largest offset between coupled cells along one lattice axis.
const MAX_REACH: i64 = 6;
const MODE_GRAIN: NonZeroUsize = NonZeroUsize::new(256).unwrap();
/// Groups of three lines in one task.
const LINE_GRAIN: usize = 4;

/// Inverse of one Hermitian block: its diagonal and entries 01, 02 and 12.
#[derive(Clone, Copy)]
struct Mode<T> {
    diagonal: [T; 3],
    upper: [Complex<T>; 3],
}

impl Mode<f64> {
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

    /// `scale` times this block in single precision.
    fn single(&self, scale: f64) -> Mode<f32> {
        let to = |v: Complex64| Complex32::new((scale * v.re) as f32, (scale * v.im) as f32);
        Mode {
            diagonal: self.diagonal.map(|v| (scale * v) as f32),
            upper: self.upper.map(to),
        }
    }
}

impl<T: FftNum> Mode<T> {
    fn apply(&self, [p, q, r]: [Complex<T>; 3]) -> [Complex<T>; 3] {
        let ([a, b, c], [x, y, z]) = (self.diagonal, self.upper);
        [
            p * a + x * q + y * r,
            x.conj() * p + q * b + z * r,
            y.conj() * p + z.conj() * q + r * c,
        ]
    }
}

/// Working copies of the three components, one line of each per entry. The
/// fields are real, so their transform at -z is the conjugate of that at z.
/// Only the first half of the modes over z is kept and sent.
struct Grids {
    /// Lines over y for each (x, z) with z in the first half.
    planes: Vec<Complex32>,
    /// Lines over z for each (x, y).
    rows: Vec<Complex32>,
    /// Lines over x for each (y, z) with z in the first half.
    pencils: Vec<Complex32>,
}

/// The planes x of one process, and the pencils for its range of y.
pub(super) struct Lattice {
    side: usize,
    /// Kept modes over z: 0 up to and with side / 2.
    half: usize,
    /// Range of planes, and of pencils, of each process.
    parts: Vec<Range<usize>>,
    rank: usize,
    /// Modes in the order (y, z, x), times `scale`.
    modes: Vec<Mode<f32>>,
    /// About the size of a diagonal entry, so that the modes are near one.
    scale: f64,
    forward: Arc<dyn Fft<f32>>,
    inverse: Arc<dyn Fft<f32>>,
    grids: Mutex<Grids>,
}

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
    pub(super) fn new(screen: &ScreenedCurl, peers: Option<&dyn Peers>) -> Option<Self> {
        let (rank, size) = peers.map_or((0, 1), |p| (p.rank(), p.size()));
        let count = screen.rows.len();
        let side = (count as f64).cbrt().round() as usize;
        if side < 4 || side.checked_pow(3)? != count {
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
        let rows = screen.selected_rows(&samples, peers)?;
        let reach = samples
            .iter()
            .zip(&rows)
            .flat_map(|(&i, row)| row.iter().map(move |&(j, _)| (i, j)))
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
            for (&i, row) in batches[b].iter().zip(&rows[b * SAMPLE_BATCH..]) {
                let row: Vec<_> = row.iter().map(|&(j, g)| (offset(side, i, j), g)).collect();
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
            let _fft = stage("setup_fft");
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
        let modes: Vec<_> = parallel::map_indexed(count, MODE_GRAIN, |i| {
            Mode::inverse(
                std::array::from_fn(|k| diagonal[k][i].re + mean[k]),
                upper.each_ref().map(|grid| grid[i]),
            )
        })
        .into_iter()
        .collect::<Option<_>>()?;
        metric(
            "tmp.full.symbols",
            diagonal.iter().chain(&upper).map(capacity).sum(),
        );
        metric("tmp.full.modes", capacity(&modes));
        let parts: Vec<_> = (0..size).map(|r| team::planes(side, size, r)).collect();
        let own = parts[rank].clone();
        let half = side / 2 + 1;
        let modes = (own.clone().flat_map(|y| (0..half).map(move |z| (y, z))))
            .flat_map(|(y, z)| (0..side).map(move |x| (x * side + y) * side + z))
            .map(|i| modes[i].single(mean[0]))
            .collect();
        let mut planner = FftPlanner::new();
        let forward = planner.plan_fft_forward(side);
        let inverse = planner.plan_fft_inverse(side);
        let grid = |lines: usize| vec![Complex32::default(); own.len() * lines * 3 * side];
        Some(Self {
            side,
            half,
            rank,
            modes,
            scale: mean[0],
            forward,
            inverse,
            grids: Mutex::new(Grids {
                planes: grid(half),
                rows: grid(side),
                pencils: grid(half),
            }),
            parts,
        })
    }

    /// Call `task(i, lines, scratch)` for the three lines of each entry.
    fn each(
        &self,
        grid: &mut [Complex32],
        task: impl Fn(usize, &mut [Complex32], &mut [Complex32]) + Sync + Send,
    ) {
        let (length, zero) = (3 * self.side, Complex32::default());
        let need = [&self.forward, &self.inverse].map(|f| f.get_inplace_scratch_len());
        let scratch = || vec![zero; need[0].max(need[1])];
        if parallel::team_size() == 1 {
            let mut scratch = scratch();
            for (i, lines) in grid.chunks_exact_mut(length).enumerate() {
                task(i, lines, &mut scratch);
            }
            return;
        }
        grid.par_chunks_exact_mut(length)
            .enumerate()
            .with_min_len(LINE_GRAIN)
            .for_each_init(scratch, |scratch, (i, lines)| task(i, lines, scratch));
    }

    /// Messages of `value(x, z, c, y)` for own x or y and the other index in
    /// the range of each peer. Both directions use the same order. One word
    /// carries the two halves of a number.
    fn swap(
        &self,
        peers: &dyn Peers,
        toward_pencils: bool,
        value: impl Fn(usize, usize, usize, usize) -> Complex32 + Sync + Send,
    ) -> Result<Vec<Vec<f64>>> {
        let _pack = stage("transpose_pack");
        let (half, own) = (self.half, &self.parts[self.rank]);
        let mut out = Vec::with_capacity(self.parts.len());
        let mut counts = Vec::with_capacity(self.parts.len());
        for (r, part) in self.parts.iter().enumerate() {
            let (x, y) = if toward_pencils {
                (own, part)
            } else {
                (part, own)
            };
            let cells = if r == self.rank {
                0
            } else {
                x.len() * half * 3 * y.len()
            };
            let mut message = vec![0.; cells];
            let pack = |(i, word): (usize, &mut f64)| {
                let (i, y_at) = (i / y.len(), y.start + i % y.len());
                let v = value(x.start + i / (3 * half), i / 3 % half, i % 3, y_at);
                *word = f64::from_bits(u64::from(v.re.to_bits()) << 32 | u64::from(v.im.to_bits()));
            };
            if parallel::team_size() == 1 {
                message.iter_mut().enumerate().for_each(pack);
            } else {
                message
                    .par_iter_mut()
                    .enumerate()
                    .with_min_len(MODE_GRAIN.get())
                    .for_each(pack);
            }
            out.push(message);
            counts.push(cells);
        }
        Ok(timed(Some(peers), "transpose", || {
            peers.exchange(out, &counts)
        })?)
    }

    /// Apply the inverse of the average to the owned planes. The transform
    /// passes run over z, y and x, and back in the opposite order. `size` is
    /// about the norm of `rhs`, and the same for all processes.
    pub(super) fn apply(
        &self,
        peers: Option<&dyn Peers>,
        rhs: &[Vec3],
        size: f64,
        output: &mut [Vec3],
    ) -> Result<()> {
        let (n, half) = (self.side, self.half);
        let own = &self.parts[self.rank];
        let first = own.start;
        let unit = size.recip();
        if !(unit.is_finite() && unit > 0.) {
            return Err("size of a preconditioned vector".into());
        }
        // The owner of each plane or pencil range.
        let mut owner = vec![0; n];
        for (r, part) in self.parts.iter().enumerate() {
            owner[part.clone()].fill(r);
        }
        let mut guard = self.grids.lock().unwrap_or_else(|e| e.into_inner());
        let Grids {
            planes,
            rows,
            pencils,
        } = &mut *guard;
        metric("local.fft_rows", capacity(rows));
        metric("local.fft_planes", capacity(planes));
        metric("local.fft_pencils", capacity(pencils));
        metric("local.fft_modes", capacity(&self.modes));
        self.each(rows, |i, lines, scratch| {
            // The first two components share one transform.
            for (z, r) in rhs[i * n..(i + 1) * n].iter().enumerate() {
                let r = r.map(|v| (unit * v) as f32);
                lines[z] = Complex32::new(r[0], r[1]);
                lines[2 * n + z] = r[2].into();
            }
            let (pair, last) = lines.split_at_mut(2 * n);
            let (sum, second) = pair.split_at_mut(n);
            self.forward.process_with_scratch(sum, scratch);
            self.forward.process_with_scratch(last, scratch);
            for z in 0..half {
                let (a, b) = (sum[z], sum[(n - z) % n].conj());
                second[z] = (a - b) * Complex32::new(0., -0.5);
                // The upper half is read above and not needed afterwards.
                sum[z] = 0.5 * (a + b);
            }
        });
        self.each(planes, |i, lines, scratch| {
            let (x, z) = (i / half, i % half);
            for (k, value) in lines.iter_mut().enumerate() {
                let (c, y) = (k / n, k % n);
                *value = rows[((x * n + y) * 3 + c) * n + z];
            }
            self.forward.process_with_scratch(lines, scratch);
        });
        // Position of (x, z, c, y) in lines over y, counting x from `first`.
        let place =
            |x: usize, z: usize, c: usize, y: usize| (((x - first) * half + z) * 3 + c) * n + y;
        let foreign = |message: &[f64], width: usize, x: usize, z: usize, c: usize, y: usize| {
            let word = message[((x * half + z) * 3 + c) * width + y].to_bits();
            Complex32::new(
                f32::from_bits((word >> 32) as u32),
                f32::from_bits(word as u32),
            )
        };
        let there = match peers {
            Some(peers) => self.swap(peers, true, |x, z, c, y| planes[place(x, z, c, y)])?,
            None => Vec::new(),
        };
        self.each(pencils, |i, lines, scratch| {
            let (y, z) = (i / half, i % half);
            for (k, value) in lines.iter_mut().enumerate() {
                let (c, x) = (k / n, k % n);
                let r = owner[x];
                *value = if r == self.rank {
                    planes[place(x, z, c, first + y)]
                } else {
                    foreign(&there[r], own.len(), x - self.parts[r].start, z, c, y)
                };
            }
            self.forward.process_with_scratch(lines, scratch);
            for x in 0..n {
                let at = [x, n + x, 2 * n + x];
                let solved = self.modes[i * n + x].apply(at.map(|k| lines[k]));
                for (k, v) in at.into_iter().zip(solved) {
                    lines[k] = v;
                }
            }
            self.inverse.process_with_scratch(lines, scratch);
        });
        let line = |x: usize, z: usize, c: usize, y: usize| {
            pencils[(((y - first) * half + z) * 3 + c) * n + x]
        };
        let back = match peers {
            Some(peers) => self.swap(peers, false, line)?,
            None => Vec::new(),
        };
        self.each(planes, |i, lines, scratch| {
            let (x, z) = (i / half, i % half);
            for (k, value) in lines.iter_mut().enumerate() {
                let (c, y) = (k / n, k % n);
                let r = owner[y];
                *value = if r == self.rank {
                    line(first + x, z, c, y)
                } else {
                    let part = &self.parts[r];
                    foreign(&back[r], part.len(), x, z, c, y - part.start)
                };
            }
            self.inverse.process_with_scratch(lines, scratch);
        });
        self.each(rows, |i, lines, scratch| {
            let (x, y) = (i / n, i % n);
            // Two real lines are the real and the imaginary part of one.
            let turn = Complex32::new(0., 1.);
            let at = |z: usize, c: usize| planes[((x * half + z) * 3 + c) * n + y];
            for z in 0..half {
                let (a, b, last) = (at(z, 0), at(z, 1), at(z, 2));
                let mirror = (n - z) % n;
                if mirror == z {
                    // Real up to rounding, like the fields.
                    lines[z] = Complex32::new(a.re, b.re);
                    lines[2 * n + z] = last.re.into();
                    continue;
                }
                lines[z] = a + turn * b;
                lines[2 * n + z] = last;
                lines[mirror] = a.conj() + turn * b.conj();
                lines[2 * n + mirror] = last.conj();
            }
            self.inverse.process_with_scratch(&mut lines[..n], scratch);
            self.inverse
                .process_with_scratch(&mut lines[2 * n..], scratch);
        });
        let scale = size / self.scale / n.pow(3) as f64;
        parallel::fill_indexed(output, MODE_GRAIN, |i| {
            let (line, z) = (i / n, i % n);
            let (pair, last) = (rows[3 * line * n + z], rows[(3 * line + 2) * n + z]);
            [pair.re, pair.im, last.re].map(|v| scale * f64::from(v))
        });
        Ok(())
    }
}

#[cfg(test)]
pub(super) mod tests {
    use super::*;
    use moving_mesh::parallel::with_threads;
    use moving_mesh::three_d::fit::SampleKey3;
    use moving_mesh::three_d::operator_mesh::MetricRadius3;

    /// The compact curl on a cubic lattice of `n³` displaced cells.
    pub(crate) fn displaced(n: usize) -> SharedFaceCurl3 {
        cubic(n, 0.3)
    }

    pub(crate) fn regular(n: usize) -> SharedFaceCurl3 {
        cubic(n, 0.)
    }

    fn cubic(n: usize, spread: f64) -> SharedFaceCurl3 {
        let sites: Vec<_> = (0..n.pow(3))
            .map(|i| {
                let index = [i / (n * n), i / n % n, i % n];
                Generator3 {
                    id: SampleKey3::from_words(73, i as u64, Image3::ZERO).owner,
                    position: std::array::from_fn(|k| {
                        let turn =
                            ((i * [29, 53, 71][k] + 7 * k) as f64 * 0.618_033_988_75).fract();
                        (index[k] as f64 + 0.35 + spread * turn) / n as f64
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

    pub(crate) fn values(n: usize) -> Vec<Vec3> {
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
        let lattice = Lattice::new(&screen, None).unwrap();
        let (x, y) = (values(512), values(515)[3..].to_vec());
        let apply = |v: &[Vec3]| {
            let mut out = vec![[f64::NAN; 3]; v.len()];
            lattice.apply(None, v, 9., &mut out).unwrap();
            out
        };
        let (px, py) = (apply(&x), apply(&y));
        let scale = (inner(&x, &px) * inner(&y, &py)).sqrt();
        assert!(inner(&x, &px) > 0. && inner(&y, &py) > 0.);
        assert!((inner(&y, &px) - inner(&x, &py)).abs() < 1e-6 * scale);
        let bits = |v: &[Vec3]| -> Vec<_> { v.iter().flatten().map(|a| a.to_bits()).collect() };
        for team in [1, 5] {
            let other = with_threads(team, || {
                let mut out = vec![[0.; 3]; x.len()];
                let other = Lattice::new(&screen, None).unwrap();
                other.apply(None, &x, 9., &mut out).unwrap();
                out
            });
            assert_eq!(bits(&px), bits(&other.unwrap()));
        }
    }

    /// Half of the modes give the same as all of them.
    #[test]
    fn half_of_the_modes_replaces_the_complete_transform() {
        for n in [7_usize, 8] {
            let screen = ScreenedCurl::new(
                &displaced(n),
                InductionCorrection3::MeshScaledResidualLattice,
            );
            let lattice = Lattice::new(&screen.unwrap(), None).unwrap();
            let x = values(n.pow(3));
            let mut found = vec![[0.; 3]; x.len()];
            lattice.apply(None, &x, 1e-30, &mut found).unwrap();
            let mut planner = FftPlanner::new();
            let forward = planner.plan_fft_forward(n);
            let inverse = planner.plan_fft_inverse(n);
            let mut fields: [Vec<Complex64>; 3] = std::array::from_fn(|c| {
                let mut grid: Vec<_> = x.iter().map(|v| v[c].into()).collect();
                spectral::transform(n, forward.as_ref(), &mut grid);
                grid
            });
            for i in 0..x.len() {
                let k = [i / (n * n), i / n % n, i % n];
                let kept = k[2] < lattice.half;
                let at = if kept { k } else { k.map(|v| (n - v) % n) };
                let mode = lattice.modes[(at[1] * lattice.half + at[2]) * n + at[0]];
                let mode = Mode {
                    diagonal: mode.diagonal.map(|v| f64::from(v) / lattice.scale),
                    upper: mode
                        .upper
                        .map(|v| Complex64::new(v.re.into(), v.im.into()) / lattice.scale),
                };
                let turn = |v: Complex64| if kept { v } else { v.conj() };
                let solved = mode.apply(fields.each_ref().map(|f| turn(f[i])));
                for (field, v) in fields.iter_mut().zip(solved) {
                    field[i] = turn(v);
                }
            }
            for field in &mut fields {
                spectral::transform(n, inverse.as_ref(), field);
            }
            let size = inner(&found, &found).sqrt();
            let error: f64 = (found.iter().enumerate())
                .flat_map(|(i, v)| (0..3).map(move |c| (i, c, v[c])))
                .map(|(i, c, v)| (v - fields[c][i].re / x.len() as f64).powi(2))
                .sum();
            assert!(error.sqrt() < 1e-6 * size, "{n}: {} {size}", error.sqrt());
        }
    }

    #[test]
    fn lattice_solve_agrees_with_the_diagonal_one_in_fewer_iterations() {
        for n in [6, 8] {
            let op = displaced(n);
            let screen = |method| ScreenedCurl::new(&op, method).unwrap();
            let plain = screen(InductionCorrection3::MeshScaledResidualOnePass);
            let fast = screen(InductionCorrection3::MeshScaledResidualLattice);
            assert!(team::Team::new(&fast).unwrap().share().has_lattice());
            let target = plain.curl(&values(n.pow(3)));
            let (a, slow) = plain.correction(&target, 1.).unwrap();
            let (b, quick) = fast.correction(&target, 1.).unwrap();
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

    /// The kept part has almost no curl, and what was removed carries it all.
    #[test]
    fn curl_free_part_keeps_a_gauge_change() {
        let op = displaced(6);
        let method = InductionCorrection3::MeshScaledResidualLattice;
        let screen = ScreenedCurl::new(&op, method).unwrap();
        let cells = op.mesh().cells();
        let gradient: Vec<Vec3> = (cells.iter())
            .map(|c| [(std::f64::consts::TAU * c.centroid[0]).cos(), 0., 0.])
            .collect();
        let size = |x: &[Vec3]| {
            let curl = screen.curl(x);
            inner(&curl, &curl).sqrt()
        };
        let (kept, iterations) = screen.curl_free_part(&gradient, 1e-3).unwrap();
        assert!(iterations > 0 && size(&kept) <= 2e-3 * size(&gradient));
        assert!(inner(&kept, &kept) > 1e-3 * inner(&gradient, &gradient));
        assert!(screen.curl_free_part(&gradient[1..], 1e-3).is_err());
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
        let make =
            |method| ScreenedCurl::from_rows(vec![0.5; 70], rows(70), method, [1.; 3]).unwrap();
        let fast = make(InductionCorrection3::MeshScaledResidualLattice);
        assert!(team::Team::new(&fast).is_none());
        let slow = make(InductionCorrection3::MeshScaledResidualOnePass);
        let target = values(70);
        let (a, b) = (
            fast.correction(&target, 1.).unwrap(),
            slow.correction(&target, 1.).unwrap(),
        );
        assert_eq!(a.1.iterations, b.1.iterations);
        assert!(a.0 == b.0);
    }
}
