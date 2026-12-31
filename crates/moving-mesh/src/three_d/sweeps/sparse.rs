//! Same grounded weighted graph as the dense reference, stored once per face.
//! All sums and edge traversals follow the deterministic reference ordering.
use super::{Edge, SweepError3, sum};

pub(super) struct GroundedGraph {
    /// Entries `ends[row]..ends[row + 1]` are the edges of a row in edge order.
    ends: Vec<usize>,
    /// The other row and the weight of each entry.
    entries: Vec<(u32, f64)>,
    diagonal: Vec<f64>,
    pub(super) norm_inf: f64,
}

/// Smallest number of rows worth one task of a matrix product.
const ROW_GRAIN: std::num::NonZeroUsize = std::num::NonZeroUsize::new(1024).unwrap();

/// Entries of one task of a vector update or a maximum.
const BLOCK: usize = 16384;
const ENTRY_GRAIN: std::num::NonZeroUsize = std::num::NonZeroUsize::new(BLOCK).unwrap();

impl GroundedGraph {
    /// `index` gives the row of every owner in this component, below `m`.
    pub(super) fn new(
        index: &[Option<usize>],
        m: usize,
        edges: &[Edge],
    ) -> Result<Self, SweepError3> {
        // Index m represents the zero-potential anchor. Edges in other
        // components have neither endpoint in this component's unknowns.
        u32::try_from(m).map_err(|_| SweepError3::SingularGraph)?;
        let place = |edge: &Edge| [edge.left, edge.right].map(|i| index[i].unwrap_or(m));
        let mut ends = vec![0; m + 1];
        for edge in edges {
            let [i, j] = place(edge);
            for row in [i, j].into_iter().filter(|&row| row < m) {
                ends[row + 1] += 1;
            }
        }
        for row in 0..m {
            ends[row + 1] += ends[row];
        }
        let mut next = ends.clone();
        let mut entries = vec![(0, 0.); ends[m]];
        let mut diagonal = vec![0.; m];
        let mut off_diagonal = vec![0.; m];
        for edge in edges {
            let [i, j] = place(edge);
            if i == m && j == m {
                continue;
            }
            if !edge.weight.is_finite() || edge.weight <= 0. {
                return Err(SweepError3::SingularGraph);
            }
            for (row, peer) in [(i, j), (j, i)] {
                if row < m {
                    entries[next[row]] = (peer as u32, edge.weight);
                    next[row] += 1;
                    diagonal[row] += edge.weight;
                    if peer < m {
                        off_diagonal[row] += edge.weight;
                    }
                }
            }
        }
        if !diagonal.iter().all(|d| d.is_finite() && *d > 0.) {
            return Err(SweepError3::SingularGraph);
        }
        let norm_inf = diagonal
            .iter()
            .zip(&off_diagonal)
            .map(|(d, o)| d + o)
            .fold(0., f64::max);
        if !norm_inf.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        Ok(Self {
            ends,
            entries,
            diagonal,
            norm_inf,
        })
    }

    /// The graph of all cells from its rows, each with its entries in edge
    /// order. No cell is grounded.
    pub(super) fn from_rows(
        ends: Vec<usize>,
        entries: Vec<(u32, f64)>,
    ) -> Result<Self, SweepError3> {
        let size = |row: usize| {
            let weights = entries[ends[row]..ends[row + 1]].iter().map(|e| e.1);
            let valid = weights.clone().all(|w| w.is_finite() && w > 0.);
            let size: f64 = weights.fold(0., |sum, w| sum + w);
            (valid && size.is_finite() && size > 0.).then_some(size)
        };
        let diagonal = mhd_parallel::map_indexed(ends.len() - 1, ROW_GRAIN, size);
        let diagonal: Option<Vec<_>> = diagonal.into_iter().collect();
        let diagonal = diagonal.ok_or(SweepError3::SingularGraph)?;
        let norm_inf = diagonal.iter().map(|d| d + d).fold(0., f64::max);
        if !norm_inf.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        Ok(Self {
            ends,
            entries,
            diagonal,
            norm_inf,
        })
    }

    pub(super) fn solve(&self, rhs: &[f64]) -> Result<Vec<f64>, SweepError3> {
        pcg(self, &self.diagonal, self.norm_inf, rhs.len(), rhs)
    }
}

/// Identical iteration, convergence tests and refinement for serial and
/// partitioned graphs. The latter exchanges only the endpoint halo of x.
pub(super) trait Matrix {
    fn apply(&self, x: &[f64], out: &mut [f64]) -> Result<(), SweepError3>;
    fn reduce(&self, products: impl Iterator<Item = f64>) -> Result<f64, SweepError3>;
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N];
}

impl Matrix for GroundedGraph {
    fn reduce(&self, products: impl Iterator<Item = f64>) -> Result<f64, SweepError3> {
        Ok(sum(products))
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        local
    }

    fn apply(&self, x: &[f64], out: &mut [f64]) -> Result<(), SweepError3> {
        // Each row adds the fluxes of its edges in edge order. At the right
        // end of an edge w (x - p) has the bits of -w (p - x), so the sums are
        // those of a loop over the edges.
        mhd_parallel::fill_indexed(out, ROW_GRAIN, |row| {
            let entries = &self.entries[self.ends[row]..self.ends[row + 1]];
            entries.iter().fold(0., |sum, &(peer, w)| {
                let peer = x.get(peer as usize).copied().unwrap_or(0.);
                sum + w * (x[row] - peer)
            })
        });
        Ok(())
    }
}

pub(super) fn pcg(
    matrix: &impl Matrix,
    diagonal: &[f64],
    norm_inf: f64,
    unknowns: usize,
    rhs: &[f64],
) -> Result<Vec<f64>, SweepError3> {
    solve_with_report(matrix, diagonal, norm_inf, unknowns, rhs).map(|(x, ..)| x)
}

/// Return the accepted iteration and the explicitly recomputed residual.
pub(super) fn solve_with_report(
    matrix: &impl Matrix,
    diagonal: &[f64],
    norm_inf: f64,
    unknowns: usize,
    rhs: &[f64],
) -> Result<(Vec<f64>, usize, f64), SweepError3> {
    let mut r = rhs.to_vec();
    let mut x = vec![0.; rhs.len()];
    // The team works on the entries, which do not depend on each other. Only
    // the ordered sums stay on one thread.
    let inf = |v: &[f64]| {
        let blocks = v.len().div_ceil(BLOCK);
        mhd_parallel::map_indexed(blocks, std::num::NonZeroUsize::MIN, |b| {
            let block = &v[b * BLOCK..v.len().min((b + 1) * BLOCK)];
            block.iter().fold(0.0_f64, |a, b| {
                if b.is_finite() {
                    a.max(b.abs())
                } else {
                    f64::INFINITY
                }
            })
        })
        .into_iter()
        .fold(0., f64::max)
    };
    let each = |v: &mut [f64], work: &(dyn Fn(usize, &mut f64) + Sync)| {
        mhd_parallel::update_indexed(v, ENTRY_GRAIN, work)
    };
    let dot = |a: &[f64], b: &[f64]| matrix.reduce(a.iter().zip(b).map(|(s, t)| s * t));
    let [scale] = matrix.maxima([inf(rhs)]);
    if !scale.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    if scale == 0. {
        return Ok((x, 0, 0.));
    }
    let mut p: Vec<_> = r.iter().zip(diagonal).map(|(a, d)| a / d).collect();
    let mut rz = dot(&r, &p)?;
    let mut product = vec![0.; rhs.len()];
    for iteration in 0..(2 * unknowns).clamp(64, 4096) {
        matrix.apply(&p, &mut product)?;
        let curvature = dot(&p, &product)?;
        if !curvature.is_finite() || curvature <= 0. || !rz.is_finite() || rz <= 0. {
            return Err(SweepError3::SingularGraph);
        }
        let alpha = rz / curvature;
        each(&mut r, &|i, r| *r -= alpha * product[i]);
        // The sum for the next direction shares the time of the remaining
        // updates. It is wasted only if the iteration ends here.
        let (peaks, next_rz) = mhd_parallel::overlap(
            || {
                each(&mut x, &|i, x| *x += alpha * p[i]);
                [inf(&x), inf(&r)]
            },
            || matrix.reduce(r.iter().zip(diagonal).map(|(v, d)| v * (v / d))),
        );
        // In particular the condition-number witness solves Lx=1. Its
        // attainable residual includes cancellation of O(||L|| ||x||).
        // The swept-volume exchange also has a separate per-cell GCL gate.
        let [peak, residual] = matrix.maxima(peaks);
        let tolerance = 1e-13 * scale + 32. * f64::EPSILON * norm_inf * peak;
        if !tolerance.is_finite() || !residual.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        let candidate = residual <= tolerance;
        if candidate || iteration % 64 == 63 {
            matrix.apply(&x, &mut product)?;
            each(&mut product, &|i, q| *q = rhs[i] - *q);
            let [check] = matrix.maxima([inf(&product)]);
            if !check.is_finite() {
                return Err(SweepError3::NonFinite);
            }
            if check <= tolerance {
                return Ok((x, iteration + 1, check));
            }
            if candidate {
                r.copy_from_slice(&product);
                for ((p, r), d) in p.iter_mut().zip(&r).zip(diagonal) {
                    *p = r / d;
                }
                rz = dot(&r, &p)?;
                continue;
            }
        }
        let next_rz = next_rz?;
        let beta = next_rz / rz;
        each(&mut p, &|i, p| *p = r[i] / diagonal[i] + beta * *p);
        rz = next_rz;
    }
    Err(SweepError3::GraphSolveDidNotConverge)
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::CellId;

    /// A periodic lattice of n³ cells with uneven weights, grounded at cell 0.
    fn lattice(n: usize) -> (GroundedGraph, Vec<f64>) {
        let at = |x: usize, y: usize, z: usize| (x % n * n + y % n) * n + z % n;
        let id = CellId::new(galaxy_types::EntityId::new(1, 1));
        let key = super::super::FaceKey3::Boundary {
            cell: id,
            patch: crate::three_d::BoundaryPatch3(0),
        };
        let mut edges = Vec::new();
        for i in 0..n * n * n {
            let (x, y, z) = (i / (n * n), i / n % n, i % n);
            for (k, right) in [at(x + 1, y, z), at(x, y + 1, z), at(x, y, z + 1)]
                .into_iter()
                .enumerate()
            {
                let weight = 1. + ((7 * i + 3 * k) % 11) as f64 / 7.;
                edges.push(Edge {
                    left: i,
                    right,
                    raw: 0.,
                    weight,
                    key: Some(key),
                });
            }
        }
        let index: Vec<_> = (0..n * n * n).map(|i| i.checked_sub(1)).collect();
        let m = n * n * n - 1;
        let rhs = (0..m).map(|i| ((13 * i) % 29) as f64 - 14.).collect();
        (GroundedGraph::new(&index, m, &edges).unwrap(), rhs)
    }

    #[test]
    fn a_team_solves_the_graph_with_the_same_bits() {
        let (graph, rhs) = lattice(30);
        let solve = |threads| {
            let x = mhd_parallel::with_threads(threads, || graph.solve(&rhs)).unwrap();
            x.unwrap()
        };
        let alone = solve(1);
        let mut found = vec![0.; rhs.len()];
        graph.apply(&alone, &mut found).unwrap();
        for (a, b) in found.iter().zip(&rhs) {
            assert!((a - b).abs() < 1e-9);
        }
        for threads in [2, 5] {
            let x = solve(threads);
            assert!(
                x.iter()
                    .zip(&alone)
                    .all(|(a, b)| a.to_bits() == b.to_bits())
            );
        }
    }
}
