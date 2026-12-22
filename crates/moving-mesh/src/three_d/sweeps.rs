//! Geometric conservation on one prescribed, fixed-domain substep.
//! Endpoint area quadrature and its shared graph correction are recorded separately.
mod distributed;
mod exact;
mod local;
mod sparse;
use super::moments::Sum;
use super::{FaceKey3, GeometryEpoch3, GeometryError3, MotionRates3, ValidatedGeometry3};
use galaxy_types::CellId;
pub use local::{LocalSweeps3, RetainedSweep3};
use mhd_parallel::{
    layout::{Layout, LocalLayout},
    partition::Partition,
};
use std::collections::BTreeMap;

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
    pub start_epoch: GeometryEpoch3,
    pub end_epoch: GeometryEpoch3,
    predictor: bool,
    faces: BTreeMap<FaceKey3, FaceSweep3>,
    owners: Vec<CellId>,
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
    fn new(
        faces: &BTreeMap<FaceKey3, FaceSweep3>,
        index: &BTreeMap<CellId, usize>,
    ) -> Result<Self, SweepError3> {
        let row = |id: &CellId| -> Result<usize, SweepError3> {
            index.get(id).copied().ok_or(SweepError3::ExchangeCatalog)
        };
        let rows = faces
            .keys()
            .map(|key| {
                Ok(match key {
                    FaceKey3::Interior { lo, hi, .. } if lo == hi => FaceRows::SelfImage,
                    FaceKey3::Interior { lo, hi, .. } => FaceRows::Pair(row(lo)?, row(hi)?),
                    FaceKey3::Boundary { cell, .. } => FaceRows::Boundary(row(cell)?),
                })
            })
            .collect::<Result<Vec<_>, SweepError3>>()?;
        let n = index.len();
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
        Ok(Self {
            faces: rows,
            corrections: faces.values().map(|s| s.correction).collect(),
            offsets,
            cell_faces,
        })
    }
}

#[derive(Clone, Copy)]
struct Edge {
    left: usize,
    right: usize,
    weight: f64,
    key: FaceKey3,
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

fn solve_components(
    owners: &[CellId],
    defect: &[f64],
    scales: &[f64],
    edges: &[Edge],
) -> Result<(Vec<f64>, Vec<ComponentSweep3>), SweepError3> {
    let n = owners.len();
    let mut adjacency = vec![Vec::new(); n];
    for edge in edges {
        adjacency[edge.left].push(edge.right);
        adjacency[edge.right].push(edge.left);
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
            for &other in &adjacency[nodes[current]] {
                if !seen[other] {
                    seen[other] = true;
                    nodes.push(other);
                }
            }
            current += 1;
        }
        nodes.sort_unstable();
        let residual = sum(nodes.iter().map(|&i| defect[i]));
        let bound = (128.0 * f64::EPSILON) * sum(nodes.iter().map(|&i| scales[i]));
        if !residual.is_finite() || !bound.is_finite() {
            return Err(SweepError3::NonFinite);
        }
        if residual.abs() > bound {
            return Err(SweepError3::IncompatibleComponent {
                anchor: owners[anchor],
                residual,
                bound,
            });
        }
        let mut cond = 1.0;
        if nodes.len() > 1 {
            let index: BTreeMap<_, _> = nodes[1..]
                .iter()
                .enumerate()
                .map(|(i, &node)| (node, i))
                .collect();
            let m = index.len();
            let b: Vec<_> = nodes[1..].iter().map(|&i| defect[i]).collect();
            let (x, norm, row_sums) = if m > 127 {
                let graph = sparse::GroundedGraph::new(&index, edges)?;
                let ones = vec![1.; m];
                let (row_sums, x) =
                    mhd_parallel::overlap(|| graph.solve(&ones), || graph.solve(&b));
                (x?, graph.norm_inf, row_sums?)
            } else {
                let mut a = vec![vec![0.0; m]; m];
                for edge in edges {
                    let left = index.get(&edge.left).copied();
                    let right = index.get(&edge.right).copied();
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

impl SharedSweeps3 {
    /// Old-face Euler quadrature for the provisional state on the rebuilt volumes.
    pub fn euler(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        dt: f64,
    ) -> Result<Self, SweepError3> {
        Self::build::<LocalLayout>(start, old, end, None, dt, None, CLOSURE)
    }
    /// Endpoint trapezoid on the canonical face-key union for the final state.
    pub fn heun(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: &MotionRates3,
        dt: f64,
    ) -> Result<Self, SweepError3> {
        Self::build::<LocalLayout>(start, old, end, Some(new), dt, None, CLOSURE)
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
        Self::build(start, old, end, new, dt, Some((owners, layout)), CLOSURE)
    }

    pub fn faces(&self) -> &BTreeMap<FaceKey3, FaceSweep3> {
        &self.faces
    }

    fn build<L: Layout>(
        start: &ValidatedGeometry3,
        old: &MotionRates3,
        end: &ValidatedGeometry3,
        new: Option<&MotionRates3>,
        dt: f64,
        execution: Option<(&Partition, &L)>,
        refine_above: f64,
    ) -> Result<Self, SweepError3> {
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
        let mut faces = BTreeMap::<FaceKey3, FaceSweep3>::new();
        // The last face of each key in the start and end geometries.
        let mut sources = BTreeMap::<FaceKey3, [Option<usize>; 2]>::new();
        let stages = [
            (start, Some(old), if new.is_some() { 0.5 } else { 1.0 }),
            (end, new, 0.5),
        ];
        for (side, (geometry, rates, share)) in stages.into_iter().enumerate() {
            let endpoint = if let Some(r) = rates {
                Some(face_rows(
                    geometry.faces().len(),
                    |i| geometry.faces()[i].key,
                    execution,
                    |i| {
                        let f = &geometry.faces()[i];
                        let flux = r.face(geometry.face_ref(i)?)?.volume_flux;
                        Ok([flux, dt * (share * flux), share * (f.area / area_scale)])
                    },
                )?)
            } else {
                None
            };
            for (i, f) in geometry.faces().iter().enumerate() {
                sources.entry(f.key).or_insert([None; 2])[side] = Some(i);
                let entry = faces.entry(f.key).or_insert(FaceSweep3 {
                    raw: 0.0,
                    correction: 0.0,
                    weight: 0.0,
                });
                if let Some(rows) = &endpoint {
                    let [flux, raw, weight] = rows[i];
                    if f.right.is_none() && flux != 0.0 {
                        return Err(SweepError3::MovingWall);
                    }
                    entry.raw += raw;
                    entry.weight += weight;
                    if !entry.raw.is_finite() || !entry.weight.is_finite() || entry.weight <= 0.0 {
                        return Err(SweepError3::NonFinite);
                    }
                }
            }
        }
        let owners: Vec<_> = start.cells().iter().map(|c| c.generator.id).collect();
        let index: BTreeMap<_, _> = owners
            .iter()
            .copied()
            .enumerate()
            .map(|(i, id)| (id, i))
            .collect();
        let n = owners.len();
        let mut flux = vec![Sum::default(); n];
        let mut scales: Vec<_> = start
            .cells()
            .iter()
            .zip(end.cells())
            .map(|(a, b)| a.volume + b.volume)
            .collect();
        let volumes: Vec<_> = start
            .cells()
            .iter()
            .zip(end.cells())
            .map(|(a, b)| b.volume - a.volume)
            .collect();
        let cell_scales: Vec<_> = start
            .cells()
            .iter()
            .zip(end.cells())
            .map(|(a, b)| a.volume.max(b.volume))
            .collect();
        let mut edges = Vec::new();
        for (&key, f) in &faces {
            if let FaceKey3::Interior { lo, hi, .. } = key {
                if lo == hi || f.weight == 0.0 {
                    continue;
                }
                let (left, right) = (index[&lo], index[&hi]);
                flux[left].add(f.raw);
                flux[right].add(-f.raw);
                scales[left] += f.raw.abs();
                scales[right] += f.raw.abs();
                edges.push(Edge {
                    key,
                    left,
                    right,
                    weight: f.weight,
                });
            }
        }
        let defect: Vec<_> = volumes.iter().zip(flux).map(|(v, f)| v - f.get()).collect();
        let max_raw_relative_defect = defect
            .iter()
            .zip(&cell_scales)
            .map(|(r, v)| r.abs() / v)
            .fold(0.0, f64::max);
        let graph_rows = |lambda: &[f64]| {
            face_rows(
                edges.len(),
                |i| edges[i].key,
                execution,
                |i| {
                    let e = &edges[i];
                    Ok([e.weight * (lambda[e.left] - lambda[e.right])])
                },
            )
        };
        let (lambda, components) = solve_components(&owners, &defect, &scales, &edges)?;
        let mut corrections = graph_rows(&lambda)?;
        let mut refinements = 0;
        let max_corrected_relative_defect = loop {
            let mut corrected_flux = vec![Sum::default(); n];
            for (e, [correction]) in edges.iter().zip(&corrections) {
                let sweep = faces[&e.key].raw + correction;
                corrected_flux[e.left].add(sweep);
                corrected_flux[e.right].add(-sweep);
            }
            let mut remainder: Vec<_> = volumes
                .iter()
                .zip(corrected_flux)
                .map(|(v, f)| v - f.get())
                .collect();
            let mut worst = 0.0_f64;
            let mut open = None;
            for (i, r) in remainder.iter().enumerate() {
                let relative = r.abs() / cell_scales[i];
                if !relative.is_finite() || relative > CLOSURE {
                    open = open.or(Some(SweepError3::UnclosedCell {
                        owner: owners[i],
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
                match open {
                    Some(error) => return Err(error),
                    None => break worst,
                }
            }
            refinements += 1;
            if let [component] = components.as_slice() {
                // Rounded cell volumes need not add up exactly. The grounded
                // solve would leave the whole excess in one cell.
                let share = sum(remainder.iter().copied()) / component.count as f64;
                for r in &mut remainder {
                    *r -= share;
                }
            }
            let (lambda, _) = solve_components(&owners, &remainder, &scales, &edges)?;
            for ([total], [more]) in corrections.iter_mut().zip(graph_rows(&lambda)?) {
                *total += more;
            }
        };
        let mut max_relative_face_correction = 0.0_f64;
        for (e, [correction]) in edges.iter().zip(corrections) {
            let row = faces.get_mut(&e.key).expect("edge from face union");
            row.correction = correction;
            let volume = start.cells()[e.left]
                .volume
                .min(start.cells()[e.right].volume)
                .min(end.cells()[e.left].volume)
                .min(end.cells()[e.right].volume);
            max_relative_face_correction =
                max_relative_face_correction.max(correction.abs() / volume);
        }
        let incidence = Incidence::new(&faces, &index)?;
        let endpoint_faces = sources.into_values().collect();
        Ok(Self {
            start_epoch: start.epoch(),
            end_epoch: end.epoch(),
            predictor: new.is_none(),
            faces,
            owners,
            incidence,
            endpoint_faces,
            components,
            max_raw_relative_defect,
            max_corrected_relative_defect,
            max_relative_face_correction,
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
        if !all_finite(&exchange) {
            return Err(SweepError3::NonFinite);
        }
        let increments = mhd_parallel::map_indexed(self.owners.len(), EXCHANGE_GRAIN, |i| {
            let mut sums = [Sum::default(); N];
            let range = incidence.offsets[i]..incidence.offsets[i + 1];
            for &(j, adds) in &incidence.cell_faces[range] {
                for (acc, &x) in sums.iter_mut().zip(&exchange[j]) {
                    acc.add(if adds { x } else { -x });
                }
            }
            sums.map(Sum::get)
        });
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
            weight,
            key: FaceKey3::Interior {
                lo: id(left as u64),
                hi: id(right as u64),
                hi_image: Image3([image, 0, 0]),
            },
        }
    }

    #[test]
    fn opposite_defects_on_disconnected_components_are_rejected() {
        let owners = [id(0), id(1), id(2), id(3)];
        let edges = [edge(0, 1, 0, 1.0), edge(2, 3, 0, 1.0)];
        let result = solve_components(&owners, &[0.125, 0.0, -0.125, 0.0], &[1.0; 4], &edges);
        assert!(
            matches!(result,Err(SweepError3::IncompatibleComponent{anchor,residual,..}) if anchor==id(0) && residual==0.125)
        );
    }

    /// Defects of one Heun interval of the registered shear, first with one
    /// solve and then with its remainder corrected.
    fn shear_defects(n: usize, dt: f64) -> [f64; 2] {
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
        [CLOSURE, 0.].map(|above| {
            let (new, local) = (Some(&new), None::<(&Partition, &LocalLayout)>);
            let sweep = SharedSweeps3::build(&start, &old, &end, new, dt, local, above).unwrap();
            sweep.max_corrected_relative_defect
        })
    }

    #[test]
    fn correcting_the_remainder_closes_cells_more_tightly() {
        let [first, refined] = shear_defects(8, 1. / 400.);
        assert!(refined < 0.1 * first, "{first:.3e} {refined:.3e}");
    }

    #[test]
    fn parallel_image_edges_split_in_ratio_of_face_weights() {
        let owners = [id(0), id(1), id(2)];
        let edges = [edge(0, 1, 0, 1.0), edge(0, 1, 1, 3.0)];
        let (x, report) = solve_components(&owners, &[0.5, -0.5, 0.0], &[1.0; 3], &edges).unwrap();
        assert_eq!(x[0], 0.0);
        assert_eq!(x[2], 0.0);
        assert_eq!(report.len(), 2);
        assert!((x[0] - x[1] - 0.125).abs() < 1.0e-15);
        assert!((3.0 * (x[0] - x[1]) - 0.375).abs() < 1.0e-15);
    }
}
