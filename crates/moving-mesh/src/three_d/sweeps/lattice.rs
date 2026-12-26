//! The graph solve of the sweeps with a Fourier preconditioner.
//!
//! The iterations of the diagonal preconditioner grow with the number of cells
//! along the box. Here the weights are averaged over all faces with the same offset
//! between their cell ordinals, read as a cubic lattice. This average has equal
//! rows, and Fourier modes invert it. The order of the cells and the average change
//! the number of iterations, never the residual that ends them. If the cells are no
//! such lattice or the iteration is slow, the caller uses the diagonal.
use super::sparse::{GroundedGraph, Matrix};
use super::{Edge, SweepError3};
use mhd_parallel::map_indexed;
use rayon::prelude::*;
use rustfft::{Fft, FftPlanner, num_complex::Complex64};
use std::num::NonZeroUsize;
use std::sync::Arc;

/// Largest offset between the cells of an averaged face along one axis.
const REACH: usize = 3;
/// Offsets along one axis.
const SPAN: usize = 2 * REACH + 1;
/// Iterations before the caller falls back to the diagonal.
const LIMIT: usize = 100;
/// Entries of one partial sum.
const BLOCK: usize = 4096;

/// The inverse of the averaged graph on `side`³ cells.
struct Average {
    side: usize,
    /// Kept modes over z. Those at -z are their conjugates.
    half: usize,
    /// Inverse of each mode in the order (y, z, x), with the scale of the transforms.
    inverse_modes: Vec<f64>,
    forward: Arc<dyn Fft<f64>>,
    inverse: Arc<dyn Fft<f64>>,
}

/// `work(i, chunk, scratch)` for the chunks of `values`.
fn each<T: Send>(
    values: &mut [T],
    length: usize,
    scratch: usize,
    work: impl Fn(usize, &mut [T], &mut [Complex64]) + Sync + Send,
) {
    let scratch = || vec![Complex64::default(); scratch];
    if mhd_parallel::team_size() == 1 {
        let mut scratch = scratch();
        for (i, chunk) in values.chunks_exact_mut(length).enumerate() {
            work(i, chunk, &mut scratch);
        }
        return;
    }
    values
        .par_chunks_exact_mut(length)
        .enumerate()
        .for_each_init(scratch, |scratch, (i, chunk)| work(i, chunk, scratch));
}

impl Average {
    fn new(cells: usize, edges: &[Edge]) -> Option<Self> {
        let side = (cells as f64).cbrt().round() as usize;
        if side <= SPAN || side.checked_pow(3)? != cells {
            return None;
        }
        let place = |i: usize| [i / (side * side), i / side % side, i % side];
        let mut weights = [0.; SPAN * SPAN * SPAN];
        let mut total = 0.;
        for edge in edges {
            let (a, b) = (place(edge.left), place(edge.right));
            let shifted = [0, 1, 2].map(|k| (b[k] + side + REACH - a[k]) % side);
            total += edge.weight;
            if shifted.iter().all(|&s| s < SPAN) {
                weights[(shifted[0] * SPAN + shifted[1]) * SPAN + shifted[2]] += edge.weight;
            }
        }
        let kept: f64 = weights.iter().sum();
        if !total.is_finite() || kept < 0.5 * total {
            return None;
        }
        let mut planner = FftPlanner::new();
        let mut average = Self {
            side,
            half: side / 2 + 1,
            inverse_modes: Vec::new(),
            forward: planner.plan_fft_forward(side),
            inverse: planner.plan_fft_inverse(side),
        };
        // One row of the averaged graph. It is even, so its transform is real.
        let mut row = vec![0.; cells];
        for (slot, &weight) in weights.iter().enumerate() {
            let shifted = [slot / (SPAN * SPAN), slot / SPAN % SPAN, slot % SPAN];
            let there = shifted.map(|s| (s + side - REACH) % side);
            let back = there.map(|d| (side - d) % side);
            row[0] += 2. * weight;
            for d in [there, back] {
                row[(d[0] * side + d[1]) * side + d[2]] -= weight;
            }
        }
        let modes = average.spectrum(&row);
        // The transforms multiply by the number of cells, and so does the sum of rows.
        average.inverse_modes = modes
            .iter()
            .enumerate()
            .map(|(k, mode)| if k == 0 { 0. } else { mode.re.recip() })
            .collect();
        let valid = |&m: &f64| m.is_finite() && m > 0.;
        average.inverse_modes[1..]
            .iter()
            .all(valid)
            .then_some(average)
    }

    fn scratch(&self) -> usize {
        let need = [&self.forward, &self.inverse].map(|f| f.get_inplace_scratch_len());
        // One line more for the passes that read across the grid.
        need[0].max(need[1]) + self.side
    }

    /// The modes of real `values` in the order (y, z, x).
    fn spectrum(&self, values: &[f64]) -> Vec<Complex64> {
        let (n, half, zero) = (self.side, self.half, Complex64::default());
        let mut planes = vec![zero; n * n * half];
        each(
            &mut planes,
            n * half,
            self.scratch(),
            |x, plane, scratch| {
                let (line, scratch) = scratch.split_at_mut(n);
                for y in 0..n {
                    let from = (x * n + y) * n;
                    for (slot, &v) in line.iter_mut().zip(&values[from..from + n]) {
                        *slot = v.into();
                    }
                    self.forward.process_with_scratch(line, scratch);
                    plane[y * half..(y + 1) * half].copy_from_slice(&line[..half]);
                }
                for z in 0..half {
                    for (y, slot) in line.iter_mut().enumerate() {
                        *slot = plane[y * half + z];
                    }
                    self.forward.process_with_scratch(line, scratch);
                    for (y, &v) in line.iter().enumerate() {
                        plane[y * half + z] = v;
                    }
                }
            },
        );
        let mut pencils = vec![zero; planes.len()];
        each(
            &mut pencils,
            half * n,
            self.scratch(),
            |y, part, scratch| {
                for (z, line) in part.chunks_exact_mut(n).enumerate() {
                    for (x, slot) in line.iter_mut().enumerate() {
                        *slot = planes[(x * n + y) * half + z];
                    }
                    self.forward.process_with_scratch(line, scratch);
                }
            },
        );
        pencils
    }

    fn apply(&self, rhs: &[f64], out: &mut [f64]) {
        let (n, half) = (self.side, self.half);
        let mut pencils = self.spectrum(rhs);
        each(&mut pencils, n, self.scratch(), |i, line, scratch| {
            for (v, m) in line.iter_mut().zip(&self.inverse_modes[i * n..]) {
                *v *= *m;
            }
            self.inverse.process_with_scratch(line, scratch);
        });
        each(out, n * n, self.scratch() + n * half, |x, out, scratch| {
            let (plane, scratch) = scratch.split_at_mut(n * half);
            let (line, scratch) = scratch.split_at_mut(n);
            for z in 0..half {
                for (y, slot) in line.iter_mut().enumerate() {
                    *slot = pencils[(y * half + z) * n + x];
                }
                self.inverse.process_with_scratch(line, scratch);
                for (y, &v) in line.iter().enumerate() {
                    plane[y * half + z] = v;
                }
            }
            for (y, out) in out.chunks_exact_mut(n).enumerate() {
                let kept = &plane[y * half..(y + 1) * half];
                line[..half].copy_from_slice(kept);
                for z in half..n {
                    line[z] = kept[n - z].conj();
                }
                self.inverse.process_with_scratch(line, scratch);
                for (slot, v) in out.iter_mut().zip(&*line) {
                    *slot = v.re;
                }
            }
        });
    }
}

/// Partial sums of fixed blocks, added in their order.
fn dot(a: &[f64], b: &[f64]) -> f64 {
    let part = |k: usize| {
        let range = k * BLOCK..a.len().min((k + 1) * BLOCK);
        let pairs = a[range.clone()].iter().zip(&b[range]);
        pairs.map(|(x, y)| x * y).sum::<f64>()
    };
    map_indexed(a.len().div_ceil(BLOCK), NonZeroUsize::MIN, part)
        .into_iter()
        .sum()
}

fn largest(v: &[f64]) -> f64 {
    let part = |k: usize| {
        let block = &v[k * BLOCK..v.len().min((k + 1) * BLOCK)];
        block.iter().fold(0., |a: f64, b| match b.is_finite() {
            true => a.max(b.abs()),
            false => f64::INFINITY,
        })
    };
    map_indexed(v.len().div_ceil(BLOCK), NonZeroUsize::MIN, part)
        .into_iter()
        .fold(0., f64::max)
}

/// Potentials of one connected graph of all cells for a `defect` that sums to
/// zero up to rounding, with zero in the first cell. `None` if the diagonal has
/// to do it. The rounded sum is spread over all cells.
pub(super) fn solve(defect: &[f64], edges: &[Edge]) -> Result<Option<Vec<f64>>, SweepError3> {
    let n = defect.len();
    let Some(average) = Average::new(n, edges) else {
        return Ok(None);
    };
    let every: Vec<_> = (0..n).map(Some).collect();
    let graph = GroundedGraph::new(&every, n, edges)?;
    let mean = super::sum(defect.iter().copied()) / n as f64;
    let rhs: Vec<_> = defect.iter().map(|d| d - mean).collect();
    let scale = largest(&rhs);
    let mut x = vec![0.; n];
    if scale == 0. {
        return Ok(Some(x));
    }
    if !scale.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    let grain = NonZeroUsize::new(BLOCK).unwrap();
    let mut r = rhs.clone();
    let mut z = vec![0.; n];
    average.apply(&r, &mut z);
    let mut p = z.clone();
    let mut product = vec![0.; n];
    let mut rz = dot(&r, &z);
    for _ in 0..LIMIT {
        graph.apply(&p, &mut product)?;
        let curvature = dot(&p, &product);
        if !(curvature.is_finite() && curvature > 0. && rz.is_finite() && rz > 0.) {
            return Ok(None);
        }
        let alpha = rz / curvature;
        mhd_parallel::update_indexed(&mut x, grain, |i, x| *x += alpha * p[i]);
        mhd_parallel::update_indexed(&mut r, grain, |i, r| *r -= alpha * product[i]);
        // The test of the solve with the diagonal.
        let tolerance = 1e-13 * scale + 32. * f64::EPSILON * graph.norm_inf * largest(&x);
        if largest(&r) <= tolerance {
            graph.apply(&x, &mut r)?;
            mhd_parallel::update_indexed(&mut r, grain, |i, r| *r = rhs[i] - *r);
            if largest(&r) <= tolerance {
                let ground = x[0];
                mhd_parallel::update_indexed(&mut x, grain, |_, x| *x -= ground);
                return Ok(Some(x));
            }
            // Start again from the remainder that rounding has left.
            average.apply(&r, &mut z);
            rz = dot(&r, &z);
            p.copy_from_slice(&z);
            continue;
        }
        average.apply(&r, &mut z);
        let next = dot(&r, &z);
        let beta = next / rz;
        rz = next;
        mhd_parallel::update_indexed(&mut p, grain, |i, p| *p = z[i] + beta * *p);
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A periodic lattice of n³ cells with uneven weights and a defect of zero sum.
    fn graph(n: usize, name: impl Fn(usize) -> usize) -> (Vec<Edge>, Vec<f64>) {
        let at = |x: usize, y: usize, z: usize| (x % n * n + y % n) * n + z % n;
        let mut edges = Vec::new();
        for i in 0..n * n * n {
            let (x, y, z) = (i / (n * n), i / n % n, i % n);
            let near = [
                at(x + 1, y, z),
                at(x, y + 1, z),
                at(x + 1, y + n - 1, z + 1),
            ];
            for (k, right) in near.into_iter().chain([at(x, y, z + 1)]).enumerate() {
                edges.push(Edge {
                    left: name(i),
                    right: name(right),
                    raw: 0.,
                    weight: 1. + ((7 * i + 3 * k) % 11) as f64 / 7.,
                    key: None,
                });
            }
        }
        let mut defect: Vec<_> = (0..n * n * n).map(|i| ((13 * i) % 29) as f64).collect();
        let mean = defect.iter().sum::<f64>() / defect.len() as f64;
        defect.iter_mut().for_each(|d| *d -= mean);
        (edges, defect)
    }

    #[test]
    fn agrees_with_the_diagonal_and_does_not_depend_on_the_team() {
        for n in [9, 16] {
            let (edges, defect) = graph(n, |i| i);
            let index: Vec<_> = (0..defect.len()).map(|i| i.checked_sub(1)).collect();
            let reference = GroundedGraph::new(&index, defect.len() - 1, &edges).unwrap();
            let reference = reference.solve(&defect[1..]).unwrap();
            let alone = solve(&defect, &edges).unwrap().unwrap();
            assert_eq!(alone[0], 0.);
            for (a, b) in alone[1..].iter().zip(&reference) {
                assert!((a - b).abs() < 1e-9, "{a} {b}");
            }
            for threads in [2, 5] {
                let team = mhd_parallel::with_threads(threads, || solve(&defect, &edges));
                let team = team.unwrap().unwrap().unwrap();
                assert!(
                    team.iter()
                        .zip(&alone)
                        .all(|(a, b)| a.to_bits() == b.to_bits())
                );
            }
        }
    }

    #[test]
    fn cells_without_a_lattice_are_left_to_the_diagonal() {
        // An order that has nothing to do with the places.
        let mut order: Vec<_> = (0..729).collect();
        order.sort_by_key(|i| (31 * i * i + 17 * i) % 1009);
        let (edges, defect) = graph(9, |i| order[i]);
        assert!(solve(&defect, &edges).unwrap().is_none());
        assert!(solve(&defect[1..], &edges[..5]).unwrap().is_none());
    }
}
