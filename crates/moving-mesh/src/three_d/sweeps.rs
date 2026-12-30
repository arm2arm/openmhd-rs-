//! Geometric conservation on one prescribed, fixed-domain substep.
//! Endpoint area quadrature and its shared graph correction are recorded separately.
mod distributed;
mod exact;
mod lattice;
mod local;
mod owned;
mod rows;
mod sparse;
use super::moments::Sum;
use super::{
    FaceKey3, GeometryEpoch3, GeometryError3, MotionRates3, Near3, SharedFace3, ValidatedGeometry3,
};
use galaxy_types::CellId;
pub use local::{LocalSweeps3, RetainedSweep3};
use mhd_parallel::{
    layout::{Layout, LocalLayout},
    partition::Partition,
    peers::{self, Peers},
};
pub use owned::{OwnedFaceSweep3, OwnedSweeps3, SweepStats3};
use std::collections::BTreeMap;
use std::ops::Range;

#[derive(Clone, Debug, PartialEq)]
pub enum SweepError3 {
    Geometry(GeometryError3),
    ChangedDomainOrOwners,
    ChangedTrajectory,
    InvalidTimestep,
    MovingWall,
    NonFinite,
    IncompatibleComponent {
        anchor: CellId,
        residual: f64,
        bound: f64,
    },
    SingularGraph,
    GraphSolveDidNotConverge,
    UnclosedCell {
        owner: CellId,
        relative: f64,
    },
    ExchangeCatalog,
    Distribution(String),
}
impl From<GeometryError3> for SweepError3 {
    fn from(value: GeometryError3) -> Self {
        Self::Geometry(value)
    }
}
impl std::fmt::Display for SweepError3 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "shared swept volume: {self:?}")
    }
}
impl std::error::Error for SweepError3 {}

/// Whether every entry is finite; the order of the test does not matter.
fn all_finite<const N: usize>(rows: &[[f64; N]]) -> bool {
    mhd_parallel::map_indexed(rows.len().div_ceil(FINITE_CHUNK), FINITE_GRAIN, |c| {
        let end = rows.len().min((c + 1) * FINITE_CHUNK);
        rows[c * FINITE_CHUNK..end]
            .iter()
            .flatten()
            .all(|x| x.is_finite())
    })
    .into_iter()
    .all(|finite| finite)
}
const FINITE_CHUNK: usize = 16384;
const FINITE_GRAIN: std::num::NonZeroUsize = std::num::NonZeroUsize::MIN;

/// Minimum rows per task for the per-face and per-owner exchange passes.
const EXCHANGE_GRAIN: std::num::NonZeroUsize = std::num::NonZeroUsize::new(1024).unwrap();

/// Largest accepted volume defect of a cell relative to its volume.
const CLOSURE: f64 = 1e-12;
/// Corrections of the remainder, only where one graph solve misses the limit.
const REFINEMENTS: usize = 2;

#[derive(Clone, Copy, Debug)]
pub struct FaceSweep3 {
    /// Signed volume swept outward from the canonical left cell.
    pub raw: f64,
    pub correction: f64,
    /// Positive endpoint quadrature area divided by a fixed box area.
    pub weight: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct ComponentSweep3 {
    pub anchor: CellId,
    pub count: usize,
    pub raw_compatibility_residual: f64,
    /// Infinity-norm condition estimate of the grounded weighted Laplacian.
    pub grounded_condition_inf: f64,
}

#[derive(Clone, Debug)]
pub struct SharedSweeps3 {
    /// Present only on the opt-in owner-row solve. The legacy state
    /// catalogue and output scatter are still replicated.
    pub owned_stats: Option<SweepStats3>,
    pub start_epoch: GeometryEpoch3,
    pub end_epoch: GeometryEpoch3,
    predictor: bool,
    faces: BTreeMap<FaceKey3, FaceSweep3>,
    owners: Vec<CellId>,
    /// The cells of this peer if `faces` are only theirs.
    own: Option<Range<usize>>,
    /// Owner rows of every face in key order, and each owner's incident faces
    /// in the same order, so exchanges reproduce the canonical per-cell sums.
    incidence: Incidence,
    /// Index of each face, in key order, in the start and end geometries.
    endpoint_faces: Vec<[Option<usize>; 2]>,
    pub components: Vec<ComponentSweep3>,
    pub max_raw_relative_defect: f64,
    pub max_corrected_relative_defect: f64,
    /// Largest absolute face correction divided by the smaller adjacent
    /// volume across the two endpoints.
    pub max_relative_face_correction: f64,
}

/// [`SweepExchange3`] as rows: faces in the key order of [`SharedSweeps3::faces`],
/// cell increments in the order of [`SharedSweeps3::owners`].
pub struct SweepExchangeRows3<const N: usize> {
    pub faces: Vec<[f64; N]>,
    pub cell_increments: Vec<[f64; N]>,
}

pub struct SweepExchange3<const N: usize> {
    /// The single corrected exchange for every canonical face. Positive leaves the left owner.
    pub faces: BTreeMap<FaceKey3, [f64; N]>,
    pub cell_increments: BTreeMap<CellId, [f64; N]>,
}

/// Owner rows of one canonical face.
#[derive(Clone, Copy, Debug)]
enum FaceRows {
    /// Interior face between two distinct owners: (lo, hi).
    Pair(usize, usize),
    /// Interior face of an owner with its own periodic image; it exchanges nothing.
    SelfImage,
    Boundary(usize),
}

/// Index form of the canonical face catalog. `cell_faces[offsets[i]..offsets[i + 1]]`
/// lists owner `i`'s incident faces in ascending key order with the sign of
/// their contribution (`true` adds, `false` subtracts the face exchange).
#[derive(Clone, Debug, Default)]
struct Incidence {
    faces: Vec<FaceRows>,
    /// Graph correction of each face, in key order.
    corrections: Vec<f64>,
    offsets: Vec<usize>,
    cell_faces: Vec<(usize, bool)>,
}

impl Incidence {
    /// `rows` and `corrections` in key order for `n` owners.
    fn new(rows: Vec<FaceRows>, corrections: Vec<f64>, n: usize) -> Self {
        let mut counts = vec![0_usize; n + 1];
        for face in &rows {
            match *face {
                FaceRows::Pair(lo, hi) => {
                    counts[lo + 1] += 1;
                    counts[hi + 1] += 1;
                }
                FaceRows::Boundary(cell) => counts[cell + 1] += 1,
                FaceRows::SelfImage => {}
            }
        }
        for i in 0..n {
            counts[i + 1] += counts[i];
        }
        let offsets = counts.clone();
        let mut next = counts;
        let mut cell_faces = vec![(0, false); offsets[n]];
        let mut push = |cell: usize, entry| {
            cell_faces[next[cell]] = entry;
            next[cell] += 1;
        };
        for (j, face) in rows.iter().enumerate() {
            match *face {
                FaceRows::Pair(lo, hi) => {
                    push(lo, (j, false));
                    push(hi, (j, true));
                }
                FaceRows::Boundary(cell) => push(cell, (j, false)),
                FaceRows::SelfImage => {}
            }
        }
        Self {
            faces: rows,
            corrections,
            offsets,
            cell_faces,
        }
    }
}

/// Owner rows of ascending keys.
fn owner_rows(
    faces: &[UnionFace],
    index: &BTreeMap<CellId, usize>,
) -> Result<Vec<FaceRows>, SweepError3> {
    let row = |id: &CellId| index.get(id).copied().ok_or(SweepError3::ExchangeCatalog);
    mhd_parallel::map_indexed(faces.len(), EXCHANGE_GRAIN, |j| {
        Ok(match &faces[j].key {
            FaceKey3::Interior { lo, hi, .. } if lo == hi => FaceRows::SelfImage,
            FaceKey3::Interior { lo, hi, .. } => FaceRows::Pair(row(lo)?, row(hi)?),
            FaceKey3::Boundary { cell, .. } => FaceRows::Boundary(row(cell)?),
        })
    })
    .into_iter()
    .collect()
}

/// A face of the start or the end geometry.
struct UnionFace {
    key: FaceKey3,
    sweep: FaceSweep3,
    /// The last face of this key in each geometry.
    sources: [Option<usize>; 2],
}

fn touches(face: &SharedFace3, own: &Range<usize>) -> bool {
    own.contains(&(face.left as usize)) || face.right.is_some_and(|r| own.contains(&(r as usize)))
}

/// Merge the faces of both geometries in key order, or those of the cells
/// `own` only. `add` sees every face of a key, those of the start geometry
/// first.
fn face_union(
    geometries: [&ValidatedGeometry3; 2],
    own: Option<&Range<usize>>,
    mut add: impl FnMut(usize, usize, &mut FaceSweep3) -> Result<(), SweepError3>,
) -> Result<Vec<UnionFace>, SweepError3> {
    let key = |side: usize, i: usize| geometries[side].faces()[i].key;
    let order = [0, 1].map(|side| {
        let faces = geometries[side].faces();
        let mut order: Vec<_> = (0..faces.len())
            .filter(|&i| own.is_none_or(|own| touches(&faces[i], own)))
            .collect();
        if !order.is_sorted_by_key(|&i| key(side, i)) {
            order.sort_by_key(|&i| key(side, i));
        }
        order
    });
    let mut next = [0; 2];
    let mut union = Vec::with_capacity(order[0].len().max(order[1].len()));
    loop {
        let heads = [0, 1].map(|side| order[side].get(next[side]).map(|&i| key(side, i)));
        let Some(key_now) = heads.into_iter().flatten().min() else {
            return Ok(union);
        };
        let mut face = UnionFace {
            key: key_now,
            sweep: FaceSweep3 {
                raw: 0.0,
                correction: 0.0,
                weight: 0.0,
            },
            sources: [None; 2],
        };
        for side in 0..2 {
            while let Some(&i) = order[side].get(next[side]) {
                if key(side, i) != key_now {
                    break;
                }
                add(side, i, &mut face.sweep)?;
                face.sources[side] = Some(i);
                next[side] += 1;
            }
        }
        union.push(face);
    }
}

#[derive(Clone, Copy)]
struct Edge {
    left: usize,
    right: usize,
    raw: f64,
    weight: f64,
    /// Not known for an edge from a peer.
    key: Option<FaceKey3>,
}

/// All edges in key order from the edges of the own cells of each peer, or an
/// error in all of them. Left cells ascend with the keys, so the edges of the
/// left cells of all peers follow each other in this order.
fn gather_edges(
    peers: &dyn Peers,
    own: &Range<usize>,
    edges: Option<&[Edge]>,
) -> Result<Vec<Edge>, SweepError3> {
    let mut message = Vec::new();
    if let Some(edges) = edges {
        message.push(1.);
        for e in edges.iter().filter(|e| own.contains(&e.left)) {
            message.extend([e.left as f64, e.right as f64, e.raw, e.weight]);
        }
    }
    let failed = || SweepError3::Distribution("sweeps of a peer".into());
    let messages = peers::share(peers, message).map_err(SweepError3::Distribution)?;
    if messages.iter().any(Vec::is_empty) {
        return Err(failed());
    }
    let mut all = Vec::with_capacity(messages.iter().map(|m| m.len() / 4).sum());
    for message in messages {
        let (rows, rest) = message[1..].as_chunks::<4>();
        if !rest.is_empty() {
            return Err(failed());
        }
        all.extend(rows.iter().map(|&[left, right, raw, weight]| Edge {
            left: left as usize,
            right: right as usize,
            raw,
            weight,
            key: None,
        }));
    }
    Ok(all)
}

fn apply_correction<const N: usize>(
    flux: &mut [f64; N],
    correction: f64,
    left: &[f64; N],
    right: &[f64; N],
    predicted: Option<(&[f64; N], &[f64; N])>,
) {
    for (k, x) in flux.iter_mut().enumerate() {
        let mean = if let Some((a, b)) = predicted {
            0.25 * left[k] + 0.25 * right[k] + 0.25 * a[k] + 0.25 * b[k]
        } else {
            0.5 * left[k] + 0.5 * right[k]
        };
        *x = (-mean).mul_add(correction, *x);
    }
}

fn sum(values: impl IntoIterator<Item = f64>) -> f64 {
    let mut s = Sum::default();
    for v in values {
        s.add(v);
    }
    s.get()
}

// Grounding the smallest persistent ID leaves an SPD graph matrix. Factor a
// dense reference system; both the mesh size and this solver are bounded by
// the small-oracle profile. RHS vectors are not mean-subtracted.
fn cholesky(a: &mut [Vec<f64>]) -> Result<(), SweepError3> {
    for i in 0..a.len() {
        let (previous, rest) = a.split_at_mut(i);
        let row = &mut rest[0];
        for (j, prior) in previous.iter().enumerate() {
            let product = sum(row[..j].iter().zip(&prior[..j]).map(|(x, y)| x * y));
            row[j] = (row[j] - product) / prior[j];
        }
        let diagonal = row[i] - sum(row[..i].iter().map(|x| x * x));
        if !diagonal.is_finite() || diagonal <= 0.0 {
            return Err(SweepError3::SingularGraph);
        }
        row[i] = diagonal.sqrt();
    }
    Ok(())
}

fn solve(factor: &[Vec<f64>], mut v: Vec<f64>) -> Result<Vec<f64>, SweepError3> {
    for (i, row) in factor.iter().enumerate() {
        v[i] = (v[i] - sum(row[..i].iter().zip(&v[..i]).map(|(x, y)| x * y))) / row[i];
    }
    for i in (0..v.len()).rev() {
        v[i] = (v[i]
            - sum(factor[i + 1..]
                .iter()
                .zip(&v[i + 1..])
                .map(|(row, x)| row[i] * x)))
            / factor[i][i];
    }
    if !v.iter().all(|v| v.is_finite()) {
        return Err(SweepError3::NonFinite);
    }
    Ok(v)
}

/// The sum of the defects of connected cells, if it is only rounding.
fn compatible(
    anchor: CellId,
    nodes: impl Iterator<Item = usize> + Clone,
    defect: &[f64],
    scales: &[f64],
) -> Result<f64, SweepError3> {
    let residual = sum(nodes.clone().map(|i| defect[i]));
    let bound = (128.0 * f64::EPSILON) * sum(nodes.map(|i| scales[i]));
    if !residual.is_finite() || !bound.is_finite() {
        return Err(SweepError3::NonFinite);
    }
    if residual.abs() > bound {
        return Err(SweepError3::IncompatibleComponent {
            anchor,
            residual,
            bound,
        });
    }
    Ok(residual)
}

/// Volumes of the cells at both ends of a step.
struct Cells {
    owners: Vec<CellId>,
    /// End minus start.
    change: Vec<f64>,
    /// Sum of both.
    scales: Vec<f64>,
    largest: Vec<f64>,
    smallest: Vec<f64>,
}

impl Cells {
    fn new(start: &ValidatedGeometry3, end: &ValidatedGeometry3) -> Self {
        let each = |of: fn(f64, f64) -> f64| {
            let pairs = start.cells().iter().zip(end.cells());
            pairs.map(|(a, b)| of(a.volume, b.volume)).collect()
        };
        Self {
            owners: start.cells().iter().map(|c| c.generator.id).collect(),
            change: each(|a, b| b - a),
            scales: each(|a, b| a + b),
            largest: each(f64::max),
            smallest: each(f64::min),
        }
    }

    /// Largest defect relative to the volume of its cell.
    fn worst(&self, defect: &[f64]) -> f64 {
        defect
            .iter()
            .zip(&self.largest)
            .map(|(r, v)| r.abs() / v)
            .fold(0.0, f64::max)
    }

    /// The largest relative remainder if no further solve is due. An error if
    /// some cell stays open after the last one.
    fn closed(
        &self,
        remainder: &[f64],
        refine_above: f64,
        refinements: usize,
    ) -> Result<Option<f64>, SweepError3> {
        let mut worst = 0.0_f64;
        let mut open = None;
        for (i, r) in remainder.iter().enumerate() {
            let relative = r.abs() / self.largest[i];
            if !relative.is_finite() || relative > CLOSURE {
                open = open.or(Some(SweepError3::UnclosedCell {
                    owner: self.owners[i],
                    relative,
                }));
            }
            worst = worst.max(relative);
        }
        // A face correction is a small difference of potentials that grow
        // with the mesh, so the first solve leaves more on larger meshes.
        // Solve again for the remainder and add it to the faces.
        if (open.is_none() && worst <= refine_above)
            || refinements == REFINEMENTS
            || !worst.is_finite()
        {
            return open.map_or(Ok(Some(worst)), Err);
        }
        Ok(None)
    }

    /// Largest correction relative to the smaller volume of its two cells.
    fn largest_correction(&self, edges: &[Edge], corrections: &[f64]) -> f64 {
        let relative = |(e, correction): (&Edge, &f64)| {
            correction.abs() / self.smallest[e.left].min(self.smallest[e.right])
        };
        edges
            .iter()
            .zip(corrections)
            .map(relative)
            .fold(0., f64::max)
    }
}

/// Rounded cell volumes need not add up exactly. The grounded solve would
/// leave the whole excess in one cell, so give each its share.
fn spread(remainder: &mut [f64]) {
    let share = sum(remainder.iter().copied()) / remainder.len() as f64;
    for r in remainder {
        *r -= share;
    }
}

/// Corrections of some edges in their order, and measures of all.
struct Balance {
    corrections: Vec<f64>,
    components: Vec<ComponentSweep3>,
    max_raw_relative_defect: f64,
    max_corrected_relative_defect: f64,
    max_relative_face_correction: f64,
}

/// Correct all edges of a mesh.
fn balance_alone<L: Layout>(
    cells: &Cells,
    edges: &[Edge],
    execution: Option<(&Partition, &L)>,
    refine_above: f64,
    condition: bool,
) -> Result<Balance, SweepError3> {
    let n = cells.owners.len();
    let mut flux = vec![Sum::default(); n];
    let mut scales = cells.scales.clone();
    for e in edges {
        flux[e.left].add(e.raw);
        flux[e.right].add(-e.raw);
        scales[e.left] += e.raw.abs();
        scales[e.right] += e.raw.abs();
    }
    let remaining = |flux: Vec<Sum>| -> Vec<f64> {
        let pairs = cells.change.iter().zip(flux);
        pairs.map(|(v, f)| v - f.get()).collect()
    };
    let defect = remaining(flux);
    let max_raw_relative_defect = cells.worst(&defect);
    let graph_rows = |lambda: &[f64]| {
        face_rows(
            edges.len(),
            |i| edges[i].key.expect("edge of a complete mesh"),
            execution,
            |i| {
                let e = &edges[i];
                Ok([e.weight * (lambda[e.left] - lambda[e.right])])
            },
        )
    };
    let owners = &cells.owners;
    let (lambda, components) = solve_components(owners, &defect, &scales, edges, condition)?;
    let mut corrections = graph_rows(&lambda)?;
    let mut refinements = 0;
    let max_corrected_relative_defect = loop {
        let mut corrected_flux = vec![Sum::default(); n];
        for (e, [correction]) in edges.iter().zip(&corrections) {
            let sweep = e.raw + correction;
            corrected_flux[e.left].add(sweep);
            corrected_flux[e.right].add(-sweep);
        }
        let mut remainder = remaining(corrected_flux);
        if let Some(worst) = cells.closed(&remainder, refine_above, refinements)? {
            break worst;
        }
        refinements += 1;
        if let [_] = components.as_slice() {
            spread(&mut remainder);
        }
        // Only the first solve can report the condition of the graph.
        let (lambda, _) = solve_components(owners, &remainder, &scales, edges, false)?;
        for ([total], [more]) in corrections.iter_mut().zip(graph_rows(&lambda)?) {
            *total += more;
        }
    };
    let corrections = corrections.into_flattened();
    let max_relative_face_correction = cells.largest_correction(edges, &corrections);
    Ok(Balance {
        corrections,
        components,
        max_raw_relative_defect,
        max_corrected_relative_defect,
        max_relative_face_correction,
    })
}

/// Potentials whose differences balance `defect`, and a report of each
/// component. Its condition estimate needs one more solve and is NaN unless
/// `condition` asks for it. Without it, cells on a lattice have a faster solve
/// that ends at the same residual.
fn solve_components(
    owners: &[CellId],
    defect: &[f64],
    scales: &[f64],
    edges: &[Edge],
    condition: bool,
) -> Result<(Vec<f64>, Vec<ComponentSweep3>), SweepError3> {
    let n = owners.len();
    // Entries `ends[i]..ends[i + 1]` are the neighbours of owner `i`.
    let mut ends = vec![0; n + 1];
    for edge in edges {
        ends[edge.left + 1] += 1;
        ends[edge.right + 1] += 1;
    }
    for i in 0..n {
        ends[i + 1] += ends[i];
    }
    let mut next = ends.clone();
    let mut adjacency = vec![0; ends[n]];
    for edge in edges {
        for (from, to) in [(edge.left, edge.right), (edge.right, edge.left)] {
            adjacency[next[from]] = to;
            next[from] += 1;
        }
    }
    let mut seen = vec![false; n];
    let mut lambda = vec![0.0; n];
    let mut reports = Vec::new();
    for anchor in 0..n {
        if seen[anchor] {
            continue;
        }
        let mut nodes = vec![anchor];
        seen[anchor] = true;
        let mut current = 0;
        while current < nodes.len() {
            for &other in &adjacency[ends[nodes[current]]..ends[nodes[current] + 1]] {
                if !seen[other] {
                    seen[other] = true;
                    nodes.push(other);
                }
            }
            current += 1;
        }
        nodes.sort_unstable();
        let residual = compatible(owners[anchor], nodes.iter().copied(), defect, scales)?;
        let mut cond = 1.0;
        if nodes.len() > 1 {
            // Row of every owner, for those of this component.
            let mut index = vec![None; n];
            for (i, &node) in nodes[1..].iter().enumerate() {
                index[node] = Some(i);
            }
            let m = nodes.len() - 1;
            let b: Vec<_> = nodes[1..].iter().map(|&i| defect[i]).collect();
            let quick = match m + 1 == n && m > 127 && !condition {
                true => lattice::solve_edges(defect, edges)?,
                false => None,
            };
            let (x, norm, row_sums) = if let Some(x) = quick {
                mhd_parallel::profile::metric("sweep.global.lattice", 1);
                (x[1..].to_vec(), 1., Vec::new())
            } else if m > 127 {
                mhd_parallel::profile::metric("sweep.global.sparse", 1);
                let graph = sparse::GroundedGraph::new(&index, m, edges)?;
                let (row_sums, x) = if condition {
                    let ones = vec![1.; m];
                    mhd_parallel::overlap(|| graph.solve(&ones), || graph.solve(&b))
                } else {
                    (Ok(Vec::new()), graph.solve(&b))
                };
                (x?, graph.norm_inf, row_sums?)
            } else {
                mhd_parallel::profile::metric("sweep.global.dense", 1);
                let mut a = vec![vec![0.0; m]; m];
                for edge in edges {
                    let left = index[edge.left];
                    let right = index[edge.right];
                    if let Some(i) = left {
                        a[i][i] += edge.weight;
                    }
                    if let Some(i) = right {
                        a[i][i] += edge.weight;
                    }
                    if let (Some(i), Some(j)) = (left, right) {
                        a[i][j] -= edge.weight;
                        a[j][i] -= edge.weight;
                    }
                }
                let norm = a
                    .iter()
                    .map(|r| sum(r.iter().map(|x| x.abs())))
                    .fold(0.0, f64::max);
                cholesky(&mut a)?;
                (solve(&a, b)?, norm, solve(&a, vec![1.; m])?)
            };
            // A grounded graph Laplacian has nonnegative inverse; its maximum
            // row sum follows from one additional solve with an all-ones RHS.
            cond = norm * row_sums.into_iter().fold(0.0, f64::max);
            if !cond.is_finite() {
                return Err(SweepError3::NonFinite);
            }
            if !condition {
                cond = f64::NAN;
            }
            for (&i, value) in nodes[1..].iter().zip(x) {
                lambda[i] = value;
            }
        }
        reports.push(ComponentSweep3 {
            anchor: owners[anchor],
            count: nodes.len(),
            raw_compatibility_residual: residual,
            grounded_condition_inf: cond,
        });
    }
    Ok((lambda, reports))
}

// The key selects the same writer through time, even if that face is absent at one endpoint.
fn face_rows<L: Layout, const N: usize>(
    n: usize,
    key: impl Fn(usize) -> FaceKey3,
    execution: Option<(&Partition, &L)>,
    compute: impl Fn(usize) -> Result<[f64; N], SweepError3> + Sync + Send,
) -> Result<Vec<[f64; N]>, SweepError3> {
    let Some((part, layout)) = execution else {
        return mhd_parallel::map_indexed(n, std::num::NonZeroUsize::MIN, compute)
            .into_iter()
            .collect();
    };
    if part.ranks() != layout.ranks() {
        return Err(SweepError3::Distribution(
            "inconsistent sweep rank count".into(),
        ));
    }
    let owners = (0..n)
        .map(|i| match key(i) {
            FaceKey3::Interior { lo, hi, .. } => part.face_owner(lo.entity(), Some(hi.entity())),
            FaceKey3::Boundary { cell, .. } => part.owner(cell.entity()),
        })
        .collect::<Result<Vec<_>, _>>()
        .map_err(SweepError3::Distribution)?;
    layout
        .rows(&owners, |i| compute(i).map_err(|e| e.to_string()))
        .map_err(SweepError3::Distribution)
}

#[derive(Clone, Copy, PartialEq)]
enum SolveMode {
    Condition,
    Reference,
    Owned,
}

impl SharedSweeps3 {
    /// Old-face Euler quadrature for the provisional state on the rebuilt volumes.
    pub fn euler(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        dt: f64,
    ) -> Result<Self, SweepError3> {
        Self::build::<LocalLayout>(
            start,
            old,
            end,
            None,
            dt,
            None,
            CLOSURE,
            SolveMode::Condition,
        )
    }
    /// Endpoint trapezoid on the canonical face-key union for the final state.
    pub fn heun(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: &MotionRates3,
        dt: f64,
    ) -> Result<Self, SweepError3> {
        Self::build::<LocalLayout>(
            start,
            old,
            end,
            Some(new),
            dt,
            None,
            CLOSURE,
            SolveMode::Condition,
        )
    }
    /// [`Self::heun`] with the rates `new`, or [`Self::euler`] without them,
    /// but without the condition of the graph. It needs a second solve that
    /// takes longer than the first, and is NaN here. The corrections come from a
    /// faster solve with the same residual and can differ by it.
    /// With near faces, set OPENMHD_OWNED_SWEEPS=1 on every peer to
    /// distribute the graph. A full endpoint pair stays on the reference.
    pub fn for_step(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: Option<&MotionRates3>,
        dt: f64,
    ) -> Result<Self, SweepError3> {
        let mode = if std::env::var_os("OPENMHD_OWNED_SWEEPS").is_some_and(|s| s == "1") {
            SolveMode::Owned
        } else {
            SolveMode::Reference
        };
        Self::build::<LocalLayout>(start, old, end, new, dt, None, CLOSURE, mode)
    }
    /// Rank-owned endpoint flux quadrature and graph-edge corrections.
    /// Supply endpoint rates for Heun or omit them for Euler. The small grounded
    /// reference solve and the compensated per-cell reductions keep their original order.
    pub fn on_layout<L: Layout>(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: Option<&MotionRates3>,
        dt: f64,
        owners: &Partition,
        layout: &L,
    ) -> Result<Self, SweepError3> {
        Self::build(
            start,
            old,
            end,
            new,
            dt,
            Some((owners, layout)),
            CLOSURE,
            SolveMode::Condition,
        )
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, FaceSweep3> {
        &self.faces
    }

    #[allow(clippy::too_many_arguments)]
    fn build<L: Layout>(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: Option<&MotionRates3>,
        dt: f64,
        execution: Option<(&Partition, &L)>,
        refine_above: f64,
        mode: SolveMode,
    ) -> Result<Self, SweepError3> {
        let condition = mode == SolveMode::Condition;
        if !dt.is_finite() || dt <= 0.0 {
            return Err(SweepError3::InvalidTimestep);
        }
        if start.domain() != end.domain()
            || !start
                .cells()
                .iter()
                .map(|c| c.generator.id)
                .eq(end.cells().iter().map(|c| c.generator.id))
        {
            return Err(SweepError3::ChangedDomainOrOwners);
        }
        if old.epoch() != start.epoch() || new.is_some_and(|r| r.epoch() != end.epoch()) {
            return Err(GeometryError3::EpochMismatch.into());
        }
        if new.is_some_and(|r| r.trajectory_digest() != old.trajectory_digest()) {
            return Err(SweepError3::ChangedTrajectory);
        }
        let l = start.domain().width.into_iter().fold(0.0, f64::max);
        let area_scale = l * l;
        if !area_scale.is_finite() || area_scale <= 0.0 {
            return Err(SweepError3::NonFinite);
        }
        let stages = [
            (start, Some(old), if new.is_some() { 0.5 } else { 1.0 }),
            (end, new, 0.5),
        ];
        let mut endpoints = [None, None];
        for (rows, (geometry, rates, share)) in endpoints.iter_mut().zip(stages) {
            if let Some(r) = rates {
                *rows = Some(face_rows(
                    geometry.faces().len(),
                    |i| geometry.faces()[i].key,
                    execution,
                    |i| {
                        let f = &geometry.faces()[i];
                        let flux = r.face(geometry.face_ref(i)?)?.volume_flux;
                        Ok([flux, dt * (share * flux), share * (f.area / area_scale)])
                    },
                )?);
            }
        }
        let geometries = [start, end];
        // Peers with near faces balance the graph of all cells together. Each
        // keeps the result on the faces of its own cells. One of the two meshes
        // can be complete, such as regular cells at the start of a path.
        let own = match geometries.map(|g| g.near().map(Near3::own)) {
            [None, None] => None,
            [Some(a), Some(b)] if a != b => {
                return Err(SweepError3::Distribution("peers of a sweep".into()));
            }
            [a, b] if execution.is_none() => a.or(b),
            _ => {
                return Err(SweepError3::Distribution(
                    "near faces of a partition".into(),
                ));
            }
        };
        let peers = own.as_ref().and_then(|_| peers::current());
        if own.is_some() && peers.is_none() {
            return Err(SweepError3::Distribution("missing peers".into()));
        }
        let union = face_union(geometries, own.as_ref(), |side, i, entry| {
            if let Some(rows) = &endpoints[side] {
                let [flux, raw, weight] = rows[i];
                if geometries[side].faces()[i].right.is_none() && flux != 0.0 {
                    return Err(SweepError3::MovingWall);
                }
                entry.raw += raw;
                entry.weight += weight;
                if !entry.raw.is_finite() || !entry.weight.is_finite() || entry.weight <= 0.0 {
                    return Err(SweepError3::NonFinite);
                }
            }
            Ok(())
        });
        if !condition && let (Some(own), Some(peers)) = (&own, &peers) {
            let enabled = mode == SolveMode::Owned;
            let mut modes = [f64::from(enabled), f64::from(!enabled)];
            peers.most(&mut modes).map_err(SweepError3::Distribution)?;
            if modes == [1., 1.] {
                return Err(SweepError3::Distribution("inconsistent sweep modes".into()));
            }
            if enabled && peers.size() > 1 {
                return owned::near::balance(
                    peers.clone(),
                    own.clone(),
                    start,
                    end,
                    new.is_none(),
                    union,
                );
            }
        }
        let reason = match &own {
            None if mode == SolveMode::Owned => "sweep.fallback.full_geometry",
            None => "sweep.global.full_geometry",
            Some(_) if mode == SolveMode::Owned => "sweep.fallback.single_rank",
            Some(_) if condition => "sweep.global.condition_reference",
            Some(_) => "sweep.global.near_reference",
        };
        mhd_parallel::profile::metric(reason, 1);
        let cells = Cells::new(start, end);
        if mhd_parallel::profile::active() {
            use mhd_parallel::profile::{capacity, metric};
            metric("tmp.full.sweep_ids", capacity(&cells.owners));
            metric("tmp.full.sweep_change", capacity(&cells.change));
            metric("tmp.full.sweep_cell_scales", capacity(&cells.scales));
            metric("tmp.full.sweep_largest", capacity(&cells.largest));
            metric("tmp.full.sweep_smallest", capacity(&cells.smallest));
        }
        let index: BTreeMap<_, _> = cells
            .owners
            .iter()
            .copied()
            .enumerate()
            .map(|(i, id)| (id, i))
            .collect();
        // The edges and the position of each among the faces.
        let local = union.and_then(|faces| {
            let rows = owner_rows(&faces, &index)?;
            let mut edges = Vec::with_capacity(faces.len());
            let mut positions = Vec::with_capacity(faces.len());
            for (j, (face, row)) in faces.iter().zip(&rows).enumerate() {
                if let FaceRows::Pair(left, right) = *row
                    && face.sweep.weight != 0.0
                {
                    positions.push(j);
                    edges.push(Edge {
                        key: Some(face.key),
                        left,
                        right,
                        raw: face.sweep.raw,
                        weight: face.sweep.weight,
                    });
                }
            }
            Ok((faces, rows, edges, positions))
        });
        let mine = local.as_ref().ok().map(|local| local.2.as_slice());
        let shared = match (&own, &peers) {
            (Some(own), Some(peers)) => {
                let peers = &**peers;
                match rows::balance(peers, own, &cells, mine, refine_above) {
                    Ok(None) => Some(gather_edges(peers, own, mine).and_then(|all| {
                        mhd_parallel::profile::metric("sweep.global.edge_gather", 1);
                        let (part, above) = (None::<(&Partition, &L)>, refine_above);
                        let mut found = balance_alone(&cells, &all, part, above, condition)?;
                        let corrections = all.iter().zip(found.corrections);
                        found.corrections = corrections
                            .filter(|(e, _)| own.contains(&e.left) || own.contains(&e.right))
                            .map(|(_, correction)| correction)
                            .collect();
                        Ok(found)
                    })),
                    Ok(Some(found)) => Some(Ok(found)),
                    Err(error) => Some(Err(error)),
                }
            }
            _ => None,
        };
        let (mut faces, rows, edges, positions) = local?;
        if mhd_parallel::profile::active() {
            use mhd_parallel::profile::{capacity, metric};
            let full = own.is_none();
            metric(
                if full {
                    "tmp.full.edges"
                } else {
                    "tmp.local.edges"
                },
                capacity(&edges),
            );
            metric(
                if full {
                    "tmp.full.union_faces"
                } else {
                    "tmp.local.union_faces"
                },
                capacity(&faces),
            );
        }
        let balance = match shared {
            Some(found) => found?,
            None => balance_alone(&cells, &edges, execution, refine_above, condition)?,
        };
        if balance.corrections.len() != positions.len() {
            return Err(SweepError3::ExchangeCatalog);
        }
        for (j, correction) in positions.into_iter().zip(balance.corrections) {
            faces[j].sweep.correction = correction;
        }
        let corrections = faces.iter().map(|f| f.sweep.correction).collect();
        let incidence = Incidence::new(rows, corrections, cells.owners.len());
        let endpoint_faces = faces.iter().map(|f| f.sources).collect();
        let faces = faces.into_iter().map(|f| (f.key, f.sweep)).collect();
        Ok(Self {
            owned_stats: None,
            start_epoch: start.epoch(),
            end_epoch: end.epoch(),
            predictor: new.is_none(),
            faces,
            owners: cells.owners,
            own,
            incidence,
            endpoint_faces,
            components: balance.components,
            max_raw_relative_defect: balance.max_raw_relative_defect,
            max_corrected_relative_defect: balance.max_corrected_relative_defect,
            max_relative_face_correction: balance.max_relative_face_correction,
        })
    }

    /// Apply -Ubar*delta once to a supplied integrated physical exchange (or
    /// induction diagnostic) then scatter opposite signs. Densities must be
    /// old only for Euler, old and provisional for Heun.
    pub fn exchanges<const N: usize>(
        &self,
        physical: &BTreeMap<FaceKey3, [f64; N]>,
        old: &BTreeMap<CellId, [f64; N]>,
        predicted: Option<&BTreeMap<CellId, [f64; N]>>,
    ) -> Result<SweepExchange3<N>, SweepError3> {
        let owned =
            |q: &BTreeMap<CellId, [f64; N]>| q.keys().copied().eq(self.owners.iter().copied());
        if !physical.keys().eq(self.faces.keys())
            || !owned(old)
            || predicted.is_some_and(|q| !owned(q))
        {
            return Err(SweepError3::ExchangeCatalog);
        }
        let rows = |q: &BTreeMap<CellId, [f64; N]>| q.values().copied().collect::<Vec<_>>();
        let physical: Vec<_> = physical.values().copied().collect();
        let predicted = predicted.map(rows);
        let rows = self.exchange_rows(&physical, &rows(old), predicted.as_deref())?;
        Ok(SweepExchange3 {
            faces: self.faces.keys().copied().zip(rows.faces).collect(),
            cell_increments: self
                .owners
                .iter()
                .copied()
                .zip(rows.cell_increments)
                .collect(),
        })
    }

    /// Cell owners in the order of both endpoint geometries' cells.
    pub fn owners(&self) -> &[CellId] {
        &self.owners
    }

    /// For each face of [`Self::faces`] in key order, its index in the start
    /// and in the end geometry's faces, or `None` where that endpoint lacks it.
    pub fn endpoint_faces(&self) -> &[[Option<usize>; 2]] {
        &self.endpoint_faces
    }

    /// [`Self::exchanges`] on rows: `physical` follows the key order of
    /// [`Self::faces`], and `old` and `predicted` follow [`Self::owners`].
    /// Returns the corrected face exchanges and the cell increments in those orders.
    pub fn exchange_rows<const N: usize>(
        &self,
        physical: &[[f64; N]],
        old: &[[f64; N]],
        predicted: Option<&[[f64; N]]>,
    ) -> Result<SweepExchangeRows3<N>, SweepError3> {
        let valid = |q: &[[f64; N]]| q.len() == self.owners.len() && all_finite(q);
        if physical.len() != self.faces.len()
            || !valid(old)
            || predicted.is_some() == self.predictor
            || predicted.is_some_and(|q| !valid(q))
        {
            return Err(SweepError3::ExchangeCatalog);
        }
        // Each face exchange is independent. Each owner then adds its incident
        // exchanges in ascending key order, the order of the serial reference sum.
        let incidence = &self.incidence;
        let exchange = mhd_parallel::map_indexed(physical.len(), EXCHANGE_GRAIN, |j| {
            let mut ex = physical[j];
            if let FaceRows::Pair(lo, hi) = incidence.faces[j] {
                apply_correction(
                    &mut ex,
                    incidence.corrections[j],
                    &old[lo],
                    &old[hi],
                    predicted.map(|q| (&q[lo], &q[hi])),
                );
            }
            ex
        });
        let finite = all_finite(&exchange);
        if self.own.is_none() && !finite {
            return Err(SweepError3::NonFinite);
        }
        let increment = |i: usize| {
            let mut sums = [Sum::default(); N];
            let range = incidence.offsets[i]..incidence.offsets[i + 1];
            for &(j, adds) in &incidence.cell_faces[range] {
                for (acc, &x) in sums.iter_mut().zip(&exchange[j]) {
                    acc.add(if adds { x } else { -x });
                }
            }
            sums.map(Sum::get)
        };
        let count = self.owners.len();
        let increments = match &self.own {
            None => mhd_parallel::map_indexed(count, EXCHANGE_GRAIN, increment),
            Some(own) => {
                let failed = || SweepError3::Distribution("exchanges of a peer".into());
                let peers = peers::current().ok_or_else(failed)?;
                let mine = finite.then(|| {
                    mhd_parallel::map_indexed(own.len(), EXCHANGE_GRAIN, |k| {
                        increment(own.start + k)
                    })
                });
                let write = |row: &[f64; N], out: &mut Vec<f64>| out.extend(row);
                peers::share_rows(&*peers, count, mine, write, |words| words.floats())
                    .ok_or_else(failed)?
            }
        };
        if !all_finite(&increments) {
            return Err(SweepError3::NonFinite);
        }
        Ok(SweepExchangeRows3 {
            faces: exchange,
            cell_increments: increments,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::Image3;
    use galaxy_types::EntityId;

    fn id(i: u64) -> CellId {
        CellId::new(EntityId::new(8, i))
    }
    fn edge(left: usize, right: usize, image: i64, weight: f64) -> Edge {
        Edge {
            left,
            right,
            raw: 0.,
            weight,
            key: Some(FaceKey3::Interior {
                lo: id(left as u64),
                hi: id(right as u64),
                hi_image: Image3([image, 0, 0]),
            }),
        }
    }

    #[test]
    fn opposite_defects_on_disconnected_components_are_rejected() {
        let owners = [id(0), id(1), id(2), id(3)];
        let edges = [edge(0, 1, 0, 1.0), edge(2, 3, 0, 1.0)];
        let result = solve_components(&owners, &[0.125, 0.0, -0.125, 0.0], &[1.0; 4], &edges, true);
        assert!(
            matches!(result,Err(SweepError3::IncompatibleComponent{anchor,residual,..}) if anchor==id(0) && residual==0.125)
        );
    }

    /// Call `work` with the geometry and motion at both ends of one interval
    /// of the registered shear.
    fn shear<T>(
        n: usize,
        dt: f64,
        work: impl Fn([(&ValidatedGeometry3, &MotionRates3); 2]) -> T,
    ) -> T {
        use crate::three_d::{
            Boundary3, Domain3, Generator3, HalfSpaceOracle3, generator_endpoints3,
            prescribed_motion_rates3,
        };
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let at = |j: usize| (j as f64 + 0.5) / n as f64;
        let sine = |j: usize| {
            let k = j % (n / 2);
            let half = (std::f64::consts::TAU * at(k.min(n / 2 - 1 - k))).sin();
            0.05 * if j < n / 2 { half } else { -half }
        };
        let cells = |i: usize| [i % n, (i / n) % n, i / (n * n)];
        let sites: Vec<_> = (0..n.pow(3))
            .map(|i| Generator3 {
                id: id(i as u64),
                position: cells(i).map(at),
                winding: Image3::ZERO,
            })
            .collect();
        let speeds = sites
            .iter()
            .enumerate()
            .map(|(i, s)| {
                let [x, y, z] = cells(i).map(sine);
                (s.id, [y, z, x])
            })
            .collect();
        let build = |s: &[_]| HalfSpaceOracle3::build_indexed_periodic(domain, s).unwrap();
        let start = build(&sites);
        let end = build(&generator_endpoints3(&start, &speeds, dt).unwrap());
        let old = prescribed_motion_rates3(&start, &speeds, [0.; 3]).unwrap();
        let new = prescribed_motion_rates3(&end, &speeds, [0.; 3]).unwrap();
        work([(&start, &old), (&end, &new)])
    }

    #[test]
    fn peers_with_near_faces_repeat_the_sweeps_of_one_process() {
        use crate::three_d::{HalfSpaceOracle3, prescribed_motion_rates3};
        let dt = 1. / 400.;
        shear(8, dt, |ends| {
            let [(start, old), (end, new)] = ends;
            let speeds: BTreeMap<_, _> = {
                // The rates hold no velocities, so repeat those of the shear.
                let n = 8;
                let sine = |j: usize| {
                    let at = |j: usize| (j as f64 + 0.5) / n as f64;
                    let k = j % (n / 2);
                    let half = (std::f64::consts::TAU * at(k.min(n / 2 - 1 - k))).sin();
                    0.05 * if j < n / 2 { half } else { -half }
                };
                let ids = start.cells().iter().map(|c| c.generator.id);
                ids.enumerate()
                    .map(|(i, id)| {
                        let [x, y, z] = [i % n, (i / n) % n, i / (n * n)].map(sine);
                        (id, [y, z, x])
                    })
                    .collect()
            };
            let q = |g: &ValidatedGeometry3| -> Vec<[f64; 2]> {
                g.cells()
                    .iter()
                    .map(|c| [c.volume.sqrt(), 1. / c.volume])
                    .collect()
            };
            for new in [None, Some(new)] {
                let alone = SharedSweeps3::for_step(start, old, end, new, dt).unwrap();
                let physical = |key: &FaceKey3| match key {
                    FaceKey3::Interior { lo, hi, .. } => {
                        [lo.entity().counter(), hi.entity().counter()].map(|c| (c as f64).sin())
                    }
                    FaceKey3::Boundary { .. } => unreachable!(),
                };
                let predicted = new.map(|_| q(end));
                let rows = |s: &SharedSweeps3| {
                    let faces: Vec<_> = s.faces.keys().map(physical).collect();
                    s.exchange_rows(&faces, &q(start), predicted.as_deref())
                        .unwrap()
                };
                let expected = rows(&alone);
                let size = 3;
                let found = mhd_parallel::peers::local::run(size, |_| {
                    let peers = peers::current().unwrap();
                    let [a, b] = [start, end].map(|g| {
                        let sites: Vec<_> = g.cells().iter().map(|c| c.generator).collect();
                        let build = HalfSpaceOracle3::build_supported_indexed_periodic_near;
                        let s = build(g.domain(), &sites, &*peers).unwrap();
                        let rates = prescribed_motion_rates3(s.geometry(), &speeds, [0.; 3]);
                        (s, rates.unwrap())
                    });
                    let new = new.map(|_| &b.1);
                    let ends = (a.0.geometry(), b.0.geometry());
                    let build = |mode| {
                        SharedSweeps3::build::<LocalLayout>(
                            ends.0, &a.1, ends.1, new, dt, None, CLOSURE, mode,
                        )
                        .unwrap()
                    };
                    let sweep = build(SolveMode::Reference);
                    let distributed = build(SolveMode::Owned);
                    let rows = rows(&sweep);
                    (sweep, rows, distributed)
                });
                for (rank, (sweep, rows, distributed)) in found.iter().enumerate() {
                    let own = peers::range(rank, size, start.cells().len());
                    assert!(sweep.owned_stats.is_none());
                    let stats = distributed.owned_stats.unwrap();
                    assert_eq!(stats.rows, own.len());
                    assert!(stats.rows + stats.ghosts < start.cells().len());
                    assert!(stats.iterations > 0);
                    assert!(distributed.max_corrected_relative_defect <= CLOSURE);
                    assert_eq!(sweep.endpoint_faces(), distributed.endpoint_faces());
                    assert!(sweep.faces.keys().eq(distributed.faces.keys()));
                    for (key, f) in &distributed.faces {
                        let other = &alone.faces[key];
                        assert_eq!(f.raw.to_bits(), other.raw.to_bits());
                        assert_eq!(f.weight.to_bits(), other.weight.to_bits());
                        assert!((f.correction - other.correction).abs() <= CLOSURE / 512.);
                    }
                    let ids: std::collections::BTreeSet<_> =
                        start.cells()[own].iter().map(|c| c.generator.id).collect();
                    let mut kept = alone
                        .faces
                        .iter()
                        .zip(&expected.faces)
                        .filter(|((k, _), _)| {
                            matches!(k, FaceKey3::Interior { lo, hi, .. }
                            if ids.contains(lo) || ids.contains(hi))
                        });
                    for ((k, a), x) in sweep.faces.iter().zip(&rows.faces) {
                        let ((l, b), y) = kept.next().unwrap();
                        assert_eq!(k, l);
                        let bits =
                            |f: &FaceSweep3| [f.raw, f.weight, f.correction].map(f64::to_bits);
                        assert_eq!(bits(a), bits(b));
                        assert_eq!(x.map(f64::to_bits), y.map(f64::to_bits));
                    }
                    assert!(kept.next().is_none());
                    assert_eq!(rows.cell_increments, expected.cell_increments);
                    let worst = |s: &SharedSweeps3| {
                        [
                            s.max_raw_relative_defect,
                            s.max_corrected_relative_defect,
                            s.max_relative_face_correction,
                        ]
                        .map(f64::to_bits)
                    };
                    assert_eq!(worst(sweep), worst(&alone));
                }
            }
        });
    }

    #[test]
    fn a_step_differs_in_the_condition_and_the_solve() {
        let dt = 1. / 400.;
        shear(8, dt, |[(start, old), (end, new)]| {
            let pairs = [
                (SharedSweeps3::euler(start, old, end, dt), None),
                (SharedSweeps3::heun(start, old, end, new, dt), Some(new)),
            ];
            for (full, new) in pairs {
                let full = full.unwrap();
                let step = SharedSweeps3::for_step(start, old, end, new, dt).unwrap();
                assert!(full.faces.keys().eq(step.faces.keys()));
                let mut largest = 0_f64;
                for (a, b) in full.faces.values().zip(step.faces.values()) {
                    let bits = |f: &FaceSweep3| [f.raw, f.weight].map(f64::to_bits);
                    assert_eq!(bits(a), bits(b));
                    // The two solves end at the same residual.
                    assert!((a.correction - b.correction).abs() < 1e-14 / 512.);
                    largest = largest.max(a.correction.abs());
                }
                assert!(largest > 1e-11 / 512.);
                assert!(full.components[0].grounded_condition_inf > 1.);
                assert!(step.components[0].grounded_condition_inf.is_nan());
            }
        });
    }

    #[test]
    fn correcting_the_remainder_closes_cells_more_tightly() {
        // First with one solve and then with its remainder corrected.
        let dt = 1. / 400.;
        let [first, refined] = shear(8, dt, |[(start, old), (end, new)]| {
            [CLOSURE, 0.].map(|above| {
                let (new, local) = (Some(new), None::<(&Partition, &LocalLayout)>);
                let sweep = SharedSweeps3::build(
                    start,
                    old,
                    end,
                    new,
                    dt,
                    local,
                    above,
                    SolveMode::Condition,
                );
                sweep.unwrap().max_corrected_relative_defect
            })
        });
        assert!(refined < 0.1 * first, "{first:.3e} {refined:.3e}");
    }

    #[test]
    fn parallel_image_edges_split_in_ratio_of_face_weights() {
        let owners = [id(0), id(1), id(2)];
        let edges = [edge(0, 1, 0, 1.0), edge(0, 1, 1, 3.0)];
        let (x, report) =
            solve_components(&owners, &[0.5, -0.5, 0.0], &[1.0; 3], &edges, true).unwrap();
        assert_eq!(x[0], 0.0);
        assert_eq!(x[2], 0.0);
        assert_eq!(report.len(), 2);
        assert!((x[0] - x[1] - 0.125).abs() < 1.0e-15);
        assert!((3.0 * (x[0] - x[1]) - 0.375).abs() < 1.0e-15);
    }
}
