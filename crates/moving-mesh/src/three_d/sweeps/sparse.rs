//! Same grounded weighted graph as the dense reference, stored once per face.
//! All sums and edge traversals follow the deterministic reference ordering.
use super::{Edge, SweepError3, sum};

pub(super) struct GroundedGraph {
    /// The edges of each row in edge order: (peer, weight, row is the left end).
    rows: Vec<Vec<(usize, f64, bool)>>,
    diagonal: Vec<f64>,
    pub(super) norm_inf: f64,
}

/// Smallest number of rows worth one task of a matrix product.
const ROW_GRAIN: std::num::NonZeroUsize = std::num::NonZeroUsize::new(1024).unwrap();

impl GroundedGraph {
    /// `index` gives the row of every owner in this component, below `m`.
    pub(super) fn new(
        index: &[Option<usize>],
        m: usize,
        edges: &[Edge],
    ) -> Result<Self, SweepError3> {
        // Index m represents the zero-potential anchor. Edges in other
        // components have neither endpoint in this component's unknowns.
        let mut rows = vec![Vec::new(); m];
        let mut diagonal = vec![0.; m];
        let mut off_diagonal = vec![0.; m];
        for edge in edges {
            let i = index[edge.left].unwrap_or(m);
            let j = index[edge.right].unwrap_or(m);
            if i == m && j == m {
                continue;
            }
            if !edge.weight.is_finite() || edge.weight <= 0. {
                return Err(SweepError3::SingularGraph);
            }
            for (row, peer, left) in [(i, j, true), (j, i, false)] {
                if row < m {
                    rows[row].push((peer, edge.weight, left));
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
            rows,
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
        // Each row adds the fluxes of its edges in edge order, with the signs
        // of a loop over the edges.
        mhd_parallel::fill_indexed(out, ROW_GRAIN, |row| {
            self.rows[row].iter().fold(0., |sum, &(peer, w, left)| {
                let peer = x.get(peer).copied().unwrap_or(0.);
                if left {
                    sum + w * (x[row] - peer)
                } else {
                    sum - w * (peer - x[row])
                }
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
    let mut r = rhs.to_vec();
    let mut x = vec![0.; rhs.len()];
    let inf = |v: &[f64]| {
        v.iter().fold(0.0_f64, |a, b| {
            if b.is_finite() {
                a.max(b.abs())
            } else {
                f64::INFINITY
            }
        })
    };
    let dot = |a: &[f64], b: &[f64]| matrix.reduce(a.iter().zip(b).map(|(s, t)| s * t));
    let [scale] = matrix.maxima([inf(rhs)]);
    if !scale.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    if scale == 0. {
        return Ok(x);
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
        for (((x, r), p), q) in x.iter_mut().zip(&mut r).zip(&p).zip(&product) {
            *x += alpha * p;
            *r -= alpha * q;
        }
        // In particular the condition-number witness solves Lx=1. Its
        // attainable residual includes cancellation of O(||L|| ||x||).
        // The swept-volume exchange also has a separate per-cell GCL gate.
        let [peak, residual] = matrix.maxima([inf(&x), inf(&r)]);
        let tolerance = 1e-13 * scale + 32. * f64::EPSILON * norm_inf * peak;
        if !tolerance.is_finite() || !residual.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        let candidate = residual <= tolerance;
        if candidate || iteration % 64 == 63 {
            matrix.apply(&x, &mut product)?;
            for (q, b) in product.iter_mut().zip(rhs) {
                *q = b - *q;
            }
            let [check] = matrix.maxima([inf(&product)]);
            if !check.is_finite() {
                return Err(SweepError3::NonFinite);
            }
            if check <= tolerance {
                return Ok(x);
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
        let next_rz = matrix.reduce(r.iter().zip(diagonal).map(|(v, d)| v * (v / d)))?;
        let beta = next_rz / rz;
        for ((p, r), d) in p.iter_mut().zip(&r).zip(diagonal) {
            *p = r / d + beta * *p;
        }
        rz = next_rz;
    }
    Err(SweepError3::GraphSolveDidNotConverge)
}
