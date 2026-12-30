//! S10–S12. Cache the shared-face curl rows for both actions in each normal solve.
use super::*;
use crate::operators3::{Row, read_row, write_row};
use mhd_core::cross;
use std::ops::Range;

mod columns;
mod divided;
pub(super) use columns::ColumnExchange;
mod distributed;
mod lattice;
mod light;
mod one_pass;
mod retained;
pub(super) use retained::Retained;
type Coefficients = Arc<[Vec<(usize, Vec3)>]>;
mod spectral;
#[cfg(test)]
mod strips;
mod team;
pub(super) use distributed::Partitioned;
use spectral::PeriodicScreen;
#[allow(unused_imports, reason = "owner stage call site belongs to #557")]
pub(super) use team::OwnedStage;
pub(super) use team::follows_ranges;

pub(super) struct ScreenedCurl {
    // Full cell ordinals remain valid. Foreign row and column vectors
    // are empty on an intermediate owner-local operator.
    restricted: Option<Vec<usize>>,
    // Before the caller thread exchanges off-rank coefficients, an owned
    // assembly cannot be used for either a dense or partitioned solve.
    pending: Option<Vec<Row<Vec3>>>,
    // Cells of this process if the peers divide the matrix. Other rows and
    // columns are empty then, but the diagonal is complete.
    divided: Option<Range<usize>>,
    rows: Coefficients,
    // Keep the copied coefficients next to their source row indices so each
    // transpose action can read a column sequentially in scatter order.
    transpose: Coefficients,
    volumes: Vec<f64>,
    diagonal: Vec<Vec3>,
    screen_scales: Option<Vec<f64>>,
    periodic: Option<PeriodicScreen>,
    method: InductionCorrection3,
    pub(super) require_true_residual: bool,
    one_pass: one_pass::Cached,
    team: team::Cached,
}

const CELL_GRAIN: NonZeroUsize = NonZeroUsize::new(64).unwrap();
const FACE_BATCH: NonZeroUsize = NonZeroUsize::new(4096).unwrap();
/// Cells per task of the elementwise updates in one solver iteration.
const VECTOR_GRAIN: NonZeroUsize = NonZeroUsize::new(1024).unwrap();
const SOLVE_TOLERANCE: f64 = 1e-11;

/// The two increments of one refined projection, for all cells.
pub(super) type Parts = [Vec<Vec3>; 2];

/// Projections of earlier stages, the newest first. The next one starts from
/// the best combination of them (Fischer 1998), so it needs fewer iterations.
#[derive(Clone, Default)]
pub(super) struct Earlier(pub(super) Vec<Arc<Parts>>);

impl Earlier {
    /// More of them do not help: the residual left by four is not smooth in time.
    pub(super) const DEPTH: usize = 4;

    pub(super) fn add(&mut self, parts: Arc<Parts>) {
        self.0.insert(0, parts);
        self.0.truncate(Self::DEPTH);
    }

    fn own(&self, part: usize, cells: Range<usize>) -> Vec<&[Vec3]> {
        self.0
            .iter()
            .map(|parts| &parts[part][cells.clone()])
            .collect()
    }
}

/// Where a solve starts and when it may stop.
#[derive(Default)]
pub(super) struct Start<'a> {
    /// Solutions of similar systems.
    earlier: Vec<&'a [Vec3]>,
    /// Residual norm that is small enough, if larger than the usual one.
    floor: f64,
}

pub(super) fn sum_of(parts: &Parts) -> Vec<Vec3> {
    parts[0]
        .iter()
        .zip(&parts[1])
        .map(|(&a, &b)| add(a, b))
        .collect()
}

fn inner(a: &[Vec3], b: &[Vec3]) -> f64 {
    a.iter().zip(b).map(|(&x, &y)| dot(x, y)).sum()
}

impl ScreenedCurl {
    /// Share the immutable forward and transpose coefficients only for a
    /// complete ordinary solve. The per-cell preconditioner is copied. A
    /// partial column exchange and a Fourier plan keep their own setup.
    pub(super) fn share_complete(&self, method: InductionCorrection3) -> Option<Self> {
        if self.restricted.is_some()
            || self.pending.is_some()
            || self.periodic.is_some()
            || self.method != method
            || self.require_true_residual
        {
            return None;
        }
        Some(Self {
            restricted: None,
            pending: None,
            divided: self.divided.clone(),
            rows: Arc::clone(&self.rows),
            transpose: Arc::clone(&self.transpose),
            volumes: self.volumes.clone(),
            diagonal: self.diagonal.clone(),
            screen_scales: self.screen_scales.clone(),
            periodic: None,
            method,
            require_true_residual: false,
            one_pass: Arc::clone(&self.one_pass),
            team: Arc::clone(&self.team),
        })
    }

    #[cfg(test)]
    pub(super) fn shares_coefficients(&self, other: &Self) -> bool {
        Arc::ptr_eq(&self.rows, &other.rows) && Arc::ptr_eq(&self.transpose, &other.transpose)
    }

    /// Cell motion follows the same structural dependencies as the forward
    /// action, including zero weights with nonzero time derivative.
    pub(super) fn motion_plan<'a>(
        &self,
        cells: &'a [usize],
        size: usize,
    ) -> Result<parallel::halo::PeerPlan<'a>> {
        if self.pending.is_some() || cells.len() != self.rows.len() {
            return Err("incomplete motion column map".into());
        }
        let ids = self.restricted.as_deref().ok_or("missing motion rows")?;
        distributed::peer_plan(cells, size, ids, &self.rows, &self.transpose)
    }

    pub(super) fn can_restrict(
        method: InductionCorrection3,
        mut volumes: impl Iterator<Item = f64>,
    ) -> bool {
        !method.mesh_scaled()
            || volumes
                .next()
                .is_some_and(|first| volumes.any(|v| (v / first - 1.).abs() > 64. * f64::EPSILON))
    }

    pub(super) fn new(op: &SharedFaceCurl3, method: InductionCorrection3) -> Result<Self> {
        Self::assemble(op, method, None)
    }

    // Test-only uniform cubic tube. Keep the sparse product, preconditioner
    // and Fourier candidate on precisely the same diagonal.
    #[cfg(test)]
    pub(super) fn tube_screen(op: &SharedFaceCurl3, weight: f64) -> Result<(Self, Vec3)> {
        if !weight.is_finite() || weight <= 0. {
            return Err("invalid tube screen weight".into());
        }
        let mut screen = Self::new(op, InductionCorrection3::RectangularResidual)?;
        let scales = screen.screen_scales.as_mut().ok_or("missing tube scales")?;
        if scales.iter().any(|&s| s != scales[0]) {
            return Err("nonuniform tube grid".into());
        }
        scales.fill(weight);
        let diagonal = screen.diagonal[0].map(|d| d * weight);
        screen.periodic = Some(
            PeriodicScreen::build(op.mesh(), &screen.rows[0], &screen.volumes, diagonal, true)
                .ok_or("expected rectangular Fourier candidate")?,
        );
        Ok((screen, diagonal))
    }

    pub(super) fn assemble(
        op: &SharedFaceCurl3,
        method: InductionCorrection3,
        indices: Option<&[usize]>,
    ) -> Result<Self> {
        let mesh = op.mesh();
        let volumes: Vec<_> = mesh.cell_metrics().map(|c| c.volume).collect();
        if indices.is_some_and(|ids| {
            ids.windows(2).any(|p| p[0] >= p[1]) || ids.last().is_some_and(|&i| i >= volumes.len())
        }) {
            return Err("invalid moving matrix owner order".into());
        }
        if indices.is_some() && method.one_pass() {
            return Err("the one-pass normal product needs the complete matrix".into());
        }
        // A uniform-volume metric can admit an FFT. Keep the complete
        // matrix for its unmodified spectral eligibility check.
        let indices = indices.filter(|_| Self::can_restrict(method, volumes.iter().copied()));
        if op.targets().is_some_and(|ids| Some(ids) != indices) {
            return Err("quadratic fits and screen rows disagree".into());
        }
        let mask = indices.map(|ids| {
            let mut selected = vec![false; volumes.len()];
            for &i in ids {
                selected[i] = true;
            }
            selected
        });
        let relevant = mask
            .as_ref()
            .filter(|_| !op.owner_columns())
            .map(|selected| {
                (0..volumes.len())
                    .map(|k| op.routing_owners(k).any(|i| selected[i]))
                    .collect::<Vec<_>>()
            });
        // Rows of the cells in `own`. The others stay empty.
        let assemble = |own: Range<usize>| -> Result<Vec<Row<Vec3>>> {
            let mut cell_rows = vec![Row::<Vec3>::default(); volumes.len()];
            // Evaluate each shared-face row once. Accumulate its two oriented
            // contributions in face order, including across batch boundaries.
            parallel::accumulate_ordered(
                &mut cell_rows,
                op.moment_count(),
                FACE_BATCH,
                |slot| -> Result<_> {
                    let j = op.moment_face(slot);
                    let f = mesh.endpoints_at(j);
                    let right = f.right.ok_or("periodic face without neighbour")?;
                    if f.left == right || !(own.contains(&f.left) || own.contains(&right)) {
                        return Ok(None);
                    }
                    if let (Some(keep), Some(touches)) = (&mask, &relevant)
                        && !keep[f.left]
                        && !keep[right]
                    {
                        if !touches[f.left] && !touches[right] {
                            return Ok(None);
                        }
                        return Ok(Some((right, op.weights_for(j, Some(keep))?)));
                    }
                    Ok(Some((right, op.face_row(j)?)))
                },
                |slot, computed| {
                    let left = mesh.endpoints_at(op.moment_face(slot)).left;
                    let right = computed.as_ref().map(|(right, _)| *right);
                    [right.and(Some(left)), right].map(|i| i.filter(|i| own.contains(i)))
                },
                |slot, computed, i, row| -> Result<()> {
                    let Some((_, weights)) = computed else {
                        return Ok(());
                    };
                    let f = &mesh.face_at(op.moment_face(slot));
                    let oriented_area = if i == f.left { f.area } else { -f.area };
                    let foreign = mask.as_ref().filter(|keep| !keep[i]);
                    let kept = weights.iter().filter(|(source, _)| {
                        foreign.is_none_or(|keep| !op.owner_columns() && keep[**source])
                    });
                    row.merge(kept.map(|(&source, &w)| (source, w)), |g, weight| {
                        for (x, n) in g.iter_mut().zip(f.normal) {
                            *x += oriented_area * n * weight;
                        }
                    });
                    Ok(())
                },
            )?;
            Ok(cell_rows)
        };
        let peers = parallel::peers::current().filter(|p| p.size() > 1 && indices.is_none());
        if let Some(peers) = &peers {
            // The direct Fourier solve needs equal volumes and complete rows.
            let own = team::own_cells(volumes.len(), method, peers.rank(), peers.size());
            if let Some(own) = own.filter(|_| Self::can_restrict(method, volumes.iter().copied())) {
                let mine = assemble(own.clone()).map(|mut rows| rows.drain(own.clone()).collect());
                if let Some(part) = Self::divide(
                    &**peers,
                    &volumes,
                    own,
                    mine.ok(),
                    method,
                    mesh.domain().width,
                )? {
                    return Ok(part);
                }
            }
        }
        let shared = peers.and_then(|peers| {
            let own = parallel::peers::range(peers.rank(), peers.size(), volumes.len());
            let mine = assemble(own.clone()).map(|mut rows| rows.drain(own).collect());
            let (write, read) = (write_row, read_row);
            parallel::peers::share_rows(&*peers, volumes.len(), mine.ok(), write, read)
        });
        let cell_rows = match shared {
            Some(rows) => rows,
            None if mesh.has_near_rows() => return Err("a peer has no curl rows".into()),
            None => assemble(0..volumes.len())?,
        };
        if op.owner_columns() {
            return Ok(Self {
                restricted: Some(
                    indices
                        .ok_or("owner columns require restricted projection rows")?
                        .to_vec(),
                ),
                pending: Some(cell_rows),
                divided: None,
                volumes,
                rows: Arc::default(),
                transpose: Arc::default(),
                diagonal: Vec::new(),
                screen_scales: None,
                periodic: None,
                method,
                require_true_residual: false,
                one_pass: Arc::default(),
                team: Arc::default(),
            });
        }
        let mut operator = Self::finish(
            volumes,
            cell_rows,
            method,
            mask.as_deref(),
            mesh.domain().width,
        )?;
        if let Some(ids) = indices {
            operator.restricted = Some(ids.to_vec());
            return Ok(operator);
        }
        if let Some(scales) = &operator.screen_scales {
            operator.periodic = PeriodicScreen::build(
                mesh,
                &operator.rows[0],
                &operator.volumes,
                operator.diagonal[0].map(|d| d * scales[0]),
                method == InductionCorrection3::RectangularResidual,
            );
        }
        Ok(operator)
    }

    pub(super) fn from_rows(
        volumes: Vec<f64>,
        cell_rows: Vec<impl Into<Row<Vec3>>>,
        method: InductionCorrection3,
        width: Vec3,
    ) -> Result<Self> {
        let cell_rows = cell_rows.into_iter().map(Into::into).collect();
        Self::finish(volumes, cell_rows, method, None, width)
    }

    fn finish(
        volumes: Vec<f64>,
        cell_rows: Vec<Row<Vec3>>,
        method: InductionCorrection3,
        keep: Option<&[bool]>,
        width: Vec3,
    ) -> Result<Self> {
        let kept = |j: usize| keep.is_none_or(|mask| mask[j]);
        let mut rows: Vec<Vec<_>> = parallel::map_indexed(cell_rows.len(), CELL_GRAIN, |i| {
            let v = volumes[i];
            let row = cell_rows[i].iter();
            row.map(|(&j, w)| (j, w.map(|x| x / v))).collect()
        });
        parallel::discard(cell_rows);
        let transpose = columns_of(&rows, &kept);
        for (i, row) in rows.iter_mut().enumerate() {
            if !kept(i) {
                *row = Vec::new();
            }
        }
        // Columns list their rows in ascending order, the order of the sum.
        let diagonal = parallel::map_indexed(volumes.len(), CELL_GRAIN, |j| {
            column_size(&transpose[j], &volumes)
        });
        Self::with_screen(volumes, rows, transpose, diagonal, method, width)
    }

    pub(super) fn scales(&self) -> Option<&[f64]> {
        self.screen_scales.as_deref()
    }

    fn mesh_scales(volumes: &[f64], width: Vec3, method: InductionCorrection3) -> Result<Vec<f64>> {
        if method == InductionCorrection3::LongestSideResidual {
            if width.iter().any(|&v| !v.is_finite() || v <= 0.) {
                return Err("invalid periodic lengths for the longest-side curl screen".into());
            }
            let length = width.into_iter().fold(0., f64::max);
            return Ok(volumes
                .iter()
                .map(|&v| (v.cbrt() / length).powi(2))
                .collect());
        }
        // Keep the original operation order on each historical path.
        let total: f64 = volumes.iter().sum();
        if !total.is_finite() || total <= 0. {
            return Err("invalid box volume for mesh-scaled curl screen".into());
        }
        Ok(volumes
            .iter()
            .map(|&volume| (volume / total).cbrt().powi(2))
            .collect())
    }

    /// Check the complete diagonal and add the screen.
    fn with_screen(
        volumes: Vec<f64>,
        rows: Vec<Vec<(usize, Vec3)>>,
        transpose: Vec<Vec<(usize, Vec3)>>,
        diagonal: Vec<Vec3>,
        method: InductionCorrection3,
        width: Vec3,
    ) -> Result<Self> {
        let peak = diagonal.iter().flatten().copied().fold(0., f64::max);
        if diagonal
            .iter()
            .flatten()
            .any(|&d| !d.is_finite() || (d > 0. && d < 1e-14 * peak))
        {
            return Err("screened curl has a nonfinite or poorly scaled column".into());
        }
        let screen_scales = if method.mesh_scaled() {
            // Select the scale before constructing the Fourier plan. Its
            // symbol, the matrix product and the preconditioner must agree.
            let scales = Self::mesh_scales(&volumes, width, method)?;
            if scales
                .iter()
                .zip(&volumes)
                .zip(&diagonal)
                .any(|((&scale, &v), d)| {
                    v <= 0.
                        || !scale.is_finite()
                        || scale <= 0.
                        || d.iter().any(|&v| v > 0. && v * scale == 0.)
                })
            {
                return Err("invalid mesh-scaled curl screen".into());
            }
            Some(scales)
        } else {
            None
        };
        Ok(Self {
            restricted: None,
            pending: None,
            divided: None,
            rows: rows.into(),
            transpose: transpose.into(),
            volumes,
            diagonal,
            screen_scales,
            periodic: None,
            method,
            require_true_residual: false,
            one_pass: Arc::default(),
            team: Arc::default(),
        })
    }
    pub(super) fn storage(&self) -> (bool, usize, usize) {
        (
            self.restricted.is_some(),
            self.rows.iter().map(Vec::len).sum(),
            self.transpose.iter().map(Vec::len).sum(),
        )
    }
    fn complete(&self) -> Result<()> {
        if self.restricted.is_some() || self.divided.is_some() {
            return Err("incomplete matrix requires partitioned actions".into());
        }
        Ok(())
    }
    /// The diagonal screen scales as Cᵀ V C. A relative column check cannot
    /// detect a curl made entirely of cancellation noise. On a regular periodic
    /// 2³ lattice the two opposite faces see the same owners and their exact
    /// contributions cancel. Do not invert roundoff on such a row.
    fn resolves_curl(&self, i: usize) -> bool {
        let h = self.volumes[i].cbrt();
        self.rows[i]
            .iter()
            .any(|(_, g)| g.iter().any(|x| h * x.abs() > 64. * f64::EPSILON))
    }

    fn curl_row(&self, x: &[Vec3], i: usize) -> Vec3 {
        self.rows[i]
            .iter()
            .fold([0.; 3], |s, &(j, g)| add(s, cross(g, x[j])))
    }
    fn curl(&self, x: &[Vec3]) -> Vec<Vec3> {
        parallel::map_indexed(self.rows.len(), CELL_GRAIN, |i| self.curl_row(x, i))
    }
    fn dual_column(&self, weighted: &[Vec3], j: usize) -> Vec3 {
        self.transpose[j]
            .iter()
            .fold([0.; 3], |sum, &(i, gradient)| {
                add(sum, cross(weighted[i], gradient))
            })
    }
    fn dual(&self, x: &[Vec3]) -> Vec<Vec3> {
        let weighted = parallel::map_indexed(self.rows.len(), CELL_GRAIN, |i| {
            x[i].map(|b| self.volumes[i] * b)
        });
        parallel::map_indexed(self.transpose.len(), CELL_GRAIN, |j| {
            self.dual_column(&weighted, j)
        })
    }
    /// Add the screen to the column sums `y` of the normal product.
    fn screened(&self, x: &[Vec3], i: usize, y: Vec3) -> Vec3 {
        self.screened_value(x[i], i, y)
    }
    /// As [`Self::screened`] for the value `x` of cell `i`.
    fn screened_value(&self, x: Vec3, i: usize, y: Vec3) -> Vec3 {
        let scale = self.screen_scales.as_ref().map_or(1., |scales| scales[i]);
        std::array::from_fn(|k| y[k] + (scale * self.diagonal[i][k]) * x[k])
    }
    fn normal_into(&self, x: &[Vec3], weighted: &mut [Vec3], output: &mut [Vec3]) {
        parallel::fill_indexed(weighted, CELL_GRAIN, |i| {
            self.curl_row(x, i).map(|b| self.volumes[i] * b)
        });
        parallel::fill_indexed(output, CELL_GRAIN, |i| {
            self.screened(x, i, self.dual_column(weighted, i))
        });
    }

    /// The increment of the projection. The lattice method shares its solve
    /// among the current peers. Cells that are no cube use the diagonal one.
    pub(super) fn correction(
        &self,
        defect: &[Vec3],
        interval: f64,
    ) -> Result<(Vec<Vec3>, SolveReport)> {
        if self.method == InductionCorrection3::MeshScaledResidualLattice
            && let Some(team) = team::Team::new(self)
        {
            return team.complete_correction(defect, interval);
        }
        Normal::correction(self, defect, interval)
    }

    /// As [`Self::correction`], but starting from earlier projections. Both
    /// parts of the increment are solved to the same absolute residual.
    pub(super) fn correction_from(
        &self,
        defect: &[Vec3],
        interval: f64,
        earlier: &Earlier,
    ) -> Result<(Parts, SolveReport)> {
        match team::Team::new(self) {
            Some(team) => team.complete_parts(defect, interval, earlier),
            None => self.parts(defect, interval, Some((earlier, 0..defect.len()))),
        }
    }

    /// The part of `x` with zero discrete curl, up to `tolerance` times the
    /// curl of `x` in the volume norm, and the iterations it took.
    ///
    /// Conjugate gradients on CᵀVC c = CᵀVC x from c = 0. The matrix has a
    /// null space, but the system is consistent, and each step reduces the
    /// norm of C (x - c).
    pub(super) fn curl_free_part(&self, x: &[Vec3], tolerance: f64) -> Result<(Vec<Vec3>, usize)> {
        const CHECK: usize = 50;
        self.complete()?;
        if x.len() != self.rows.len() {
            return Err("unmatched vector for the curl-free part".into());
        }
        let normal = |x: &[Vec3]| self.dual(&self.curl(x));
        let size = |x: &[Vec3]| -> f64 {
            let sum = self.curl(x).into_iter().zip(&self.volumes);
            sum.map(|(b, v)| v * dot(b, b)).sum::<f64>().sqrt()
        };
        let limit = tolerance * size(x);
        let scaled = |r: &[Vec3]| -> Vec<Vec3> {
            let divide = |(r, d): (&Vec3, &Vec3)| {
                std::array::from_fn(|k| if d[k] == 0. { 0. } else { r[k] / d[k] })
            };
            r.iter().zip(&self.diagonal).map(divide).collect()
        };
        let mut rest = x.to_vec();
        let mut r = normal(x);
        let mut p = scaled(&r);
        let mut rz = inner(&r, &p);
        for k in 0..CHECK * 200_000 {
            if k % CHECK == 0 && size(&rest) <= limit {
                return Ok((rest, k));
            }
            let hp = normal(&p);
            let alpha = rz / inner(&p, &hp);
            if !(alpha.is_finite() && alpha > 0.) {
                break;
            }
            parallel::update_indexed(&mut rest, VECTOR_GRAIN, |i, x| *x = axpy(*x, -alpha, p[i]));
            parallel::update_indexed(&mut r, VECTOR_GRAIN, |i, r| *r = axpy(*r, -alpha, hp[i]));
            let z = scaled(&r);
            let next = inner(&r, &z);
            let ratio = next / rz;
            parallel::update_indexed(&mut p, VECTOR_GRAIN, |i, p| *p = axpy(z[i], ratio, *p));
            rz = next;
        }
        Err("curl-free part did not reach its tolerance".into())
    }

    pub(super) fn uses_fourier(&self) -> bool {
        self.periodic.is_some()
    }
}

/// Diagonal of Cᵀ V C for one column.
fn column_size(column: &[(usize, Vec3)], volumes: &[f64]) -> Vec3 {
    column.iter().fold([0.; 3], |mut sum, (i, g)| {
        for (k, d) in sum.iter_mut().enumerate() {
            *d += volumes[*i] * (g[(k + 1) % 3].powi(2) + g[(k + 2) % 3].powi(2));
        }
        sum
    })
}

/// The entries of every kept column in ascending row order. Rows list their
/// columns in ascending order, so each task finds its own range of columns.
fn columns_of(
    rows: &[Vec<(usize, Vec3)>],
    kept: &(impl Fn(usize) -> bool + Sync),
) -> Vec<Vec<(usize, Vec3)>> {
    debug_assert!(rows.iter().all(|row| row.is_sorted_by(|a, b| a.0 < b.0)));
    let tasks = (4 * parallel::team_size()).clamp(1, rows.len().max(1));
    let width = rows.len().div_ceil(tasks).max(1);
    let blocks = parallel::map_indexed(tasks, NonZeroUsize::MIN, |t| {
        let start = (t * width).min(rows.len());
        let end = (start + width).min(rows.len());
        let part = |i: usize| {
            let row = &rows[i];
            let from = row.partition_point(|e| e.0 < start);
            let to = from + row[from..].partition_point(|e| e.0 < end);
            row[from..to].iter().filter(|e| kept(e.0))
        };
        let mut counts = vec![0; end - start];
        for &(j, _) in (0..rows.len()).flat_map(part) {
            counts[j - start] += 1;
        }
        let mut columns: Vec<_> = counts.into_iter().map(Vec::with_capacity).collect();
        for i in 0..rows.len() {
            for &(j, gradient) in part(i) {
                columns[j - start].push((i, gradient));
            }
        }
        columns
    });
    blocks.into_iter().flatten().collect()
}

impl Normal for ScreenedCurl {
    fn screen(&self) -> &ScreenedCurl {
        self
    }
    fn owners(&self) -> Option<&[usize]> {
        None
    }
    fn product(&self, a: &[Vec3], b: &[Vec3]) -> Result<f64> {
        Ok(inner(a, b))
    }
    fn direct(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        self.complete()?;
        Ok(self.curl(x))
    }
    fn adjoint(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        self.complete()?;
        Ok(self.dual(x))
    }
    fn apply_normal(&self, x: &[Vec3], weighted: &mut [Vec3], out: &mut [Vec3]) -> Result<()> {
        self.complete()?;
        if self.method.one_pass() {
            let blocks = self
                .one_pass
                .get_or_init(|| one_pass::OnePass::new(&self.rows));
            blocks.apply(x, &self.volumes, out, |i, y| self.screened(x, i, y));
            return Ok(());
        }
        self.normal_into(x, weighted, out);
        Ok(())
    }
    fn check(&self, valid: bool) -> Result<bool> {
        Ok(valid)
    }
}

/// The local and rank-partitioned operators use the same recurrence,
/// convergence checks, residual replacement and optional second solve.
pub(super) trait Normal {
    fn screen(&self) -> &ScreenedCurl;
    /// Global cell of each local entry, or `None` if they coincide.
    fn owners(&self) -> Option<&[usize]>;
    fn strict_residual(&self) -> bool {
        self.screen().require_true_residual
    }
    fn global(&self, i: usize) -> usize {
        self.owners().map_or(i, |list| list[i])
    }
    fn product(&self, a: &[Vec3], b: &[Vec3]) -> Result<f64>;
    /// Several products, for processes with one message in place of several.
    fn products<const N: usize>(&self, pairs: [(&[Vec3], &[Vec3]); N]) -> Result<[f64; N]> {
        let mut found = [0.; N];
        for (slot, (a, b)) in found.iter_mut().zip(pairs) {
            *slot = self.product(a, b)?;
        }
        Ok(found)
    }
    fn direct(&self, x: &[Vec3]) -> Result<Vec<Vec3>>;
    fn adjoint(&self, x: &[Vec3]) -> Result<Vec<Vec3>>;
    fn apply_normal(&self, x: &[Vec3], weighted: &mut [Vec3], out: &mut [Vec3]) -> Result<()>;
    /// The normal product in single precision for `x` of about the norm
    /// `size`, the same number for all processes. `false` if there is none.
    fn apply_light(&self, _x: &[Vec3], _size: f64, _out: &mut [Vec3]) -> Result<bool> {
        Ok(false)
    }
    fn check(&self, valid: bool) -> Result<bool>;
    fn residual_norm(
        &self,
        x: &[Vec3],
        b: &[Vec3],
        weighted: &mut [Vec3],
        work: &mut [Vec3],
    ) -> Result<f64> {
        let _residual = parallel::profile::stage("true_residual");
        self.apply_normal(x, weighted, work)?;
        for (value, &rhs) in work.iter_mut().zip(b) {
            *value = sub(rhs, *value);
        }
        Ok(self.product(work, work)?.sqrt())
    }
    /// `size` is about the norm of `x`, and the same for all processes.
    fn precondition_into(&self, x: &[Vec3], _size: f64, output: &mut [Vec3]) -> Result<()> {
        self.scale_into(x, output);
        Ok(())
    }
    /// Divide by the diagonal of the screened normal operator.
    fn scale_into(&self, x: &[Vec3], output: &mut [Vec3]) {
        let (screen, owners) = (self.screen(), self.owners());
        parallel::update_indexed(output, VECTOR_GRAIN, |k, slot| {
            let (i, r) = (owners.map_or(k, |list| list[k]), x[k]);
            let column = screen.diagonal[i];
            let d = screen.screen_scales.as_ref().map_or(column, |scales| {
                column.map(|value| value + scales[i] * value)
            });
            *slot = std::array::from_fn(|k| if d[k] == 0. { 0. } else { r[k] / d[k] });
        });
    }
    fn correction(&self, defect: &[Vec3], interval: f64) -> Result<(Vec<Vec3>, SolveReport)> {
        if self.screen().method == InductionCorrection3::Screened {
            return self.solve(defect, interval, &Start::default());
        }
        let (parts, report) = self.parts(defect, interval, None)?;
        Ok((sum_of(&parts), report))
    }

    /// Both increments of the refined projection on the own cells. With
    /// `earlier`, the solves start from these projections.
    fn parts(
        &self,
        defect: &[Vec3],
        interval: f64,
        earlier: Option<(&Earlier, Range<usize>)>,
    ) -> Result<(Parts, SolveReport)> {
        let start = |part, floor| match &earlier {
            Some((list, own)) => Start {
                earlier: list.own(part, own.clone()),
                floor,
            },
            None => Start::default(),
        };
        let (first, report) = self.solve(defect, interval, &start(0, 0.))?;
        // Both normal solves use the same SPD operator. The second RHS is
        // the physical target remaining after the first curl increment.
        let remaining: Vec<_> = defect
            .iter()
            .zip(self.direct(&first)?)
            .map(|(&error, actual)| sub(error.map(|x| interval * x), actual))
            .collect();
        let floor = SOLVE_TOLERANCE * report.rhs_norm;
        let (second, next) = self.solve(&remaining, 1., &start(1, floor))?;
        Ok((
            [first, second],
            SolveReport {
                iterations: report.iterations + next.iterations,
                rhs_norm: report.rhs_norm.max(next.rhs_norm),
                true_residual: report.true_residual.max(next.true_residual),
            },
        ))
    }

    /// Move `x` from zero to the minimum of the error in the energy norm over
    /// the span of `earlier`, and return the residual there.
    fn start_from(
        &self,
        earlier: &[&[Vec3]],
        b: &[Vec3],
        x: &mut [Vec3],
        weighted: &mut [Vec3],
        work: &mut [Vec3],
    ) -> Result<Vec<Vec3>> {
        let shift = |values: &mut [Vec3], c: f64, by: &[Vec3]| {
            parallel::update_indexed(values, VECTOR_GRAIN, |i, v| *v = axpy(*v, c, by[i]));
        };
        // Conjugate directions and their products with the operator.
        let mut basis: Vec<Parts> = Vec::new();
        for &old in earlier {
            let mut p = old.to_vec();
            self.apply_normal(&p, weighted, work)?;
            let mut hp = work.to_vec();
            let before = self.product(&p, &hp)?;
            // Once more against the rounding of nearly equal solutions.
            for _ in 0..2 {
                for [q, hq] in &basis {
                    let c = self.product(hq, &p)?;
                    shift(&mut p, -c, q);
                    shift(&mut hp, -c, hq);
                }
            }
            let left = self.product(&p, &hp)?;
            if !(left.is_finite() && left > 1e-20 * before) {
                continue;
            }
            let scale = left.sqrt().recip();
            for v in p.iter_mut().chain(&mut hp) {
                *v = v.map(|v| scale * v);
            }
            let c = self.product(&p, b)?;
            shift(x, c, &p);
            basis.push([p, hp]);
        }
        self.residual_norm(x, b, weighted, work)?;
        Ok(work.to_vec())
    }

    fn solve(
        &self,
        defect: &[Vec3],
        interval: f64,
        start: &Start<'_>,
    ) -> Result<(Vec<Vec3>, SolveReport)> {
        let b: Vec<_> = self
            .adjoint(defect)?
            .into_iter()
            .map(|v| v.map(|x| interval * x))
            .collect();
        let norm = self.product(&b, &b)?.sqrt();
        let consistent = b.iter().enumerate().all(|(i, row)| {
            let j = self.global(i);
            // Even a zero adjoint RHS can hide a nonzero request. The input
            // may be a rate or an increment, with no absolute field scale.
            if interval != 0. && defect[i] != [0.; 3] && !self.screen().resolves_curl(j) {
                return false;
            }
            row.iter()
                .zip(self.screen().diagonal[j])
                .all(|(&x, d)| d != 0. || x == 0.)
        });
        if !norm.is_finite() || !self.check(consistent)? {
            return Err("inconsistent screened induction RHS or unresolved curl".into());
        }
        let mut x = vec![[0.; 3]; b.len()];
        if norm <= 1e-30 {
            return Ok((
                x,
                SolveReport {
                    iterations: 0,
                    rhs_norm: norm,
                    true_residual: norm,
                },
            ));
        }
        let mut weighted = vec![[0.; 3]; b.len()];
        let mut hp = vec![[0.; 3]; b.len()];
        if let Some(periodic) = &self.screen().periodic {
            periodic.solve(&b, &mut x);
            // Certify the result against the assembled sparse operator.
            // Geometry and reconstruction roundoff can break convolution symmetry.
            let true_residual = self.residual_norm(&x, &b, &mut weighted, &mut hp)? / norm;
            if true_residual <= SOLVE_TOLERANCE {
                return Ok((
                    x,
                    SolveReport {
                        iterations: 0,
                        rhs_norm: norm,
                        true_residual,
                    },
                ));
            }
            x.fill([0.; 3]);
        }
        // Residuals are relative to `scale`, the norm of the right-hand side
        // unless a larger absolute residual is enough.
        let scale = norm.max(start.floor / SOLVE_TOLERANCE);
        let mut r = if start.earlier.is_empty() {
            b.clone()
        } else {
            self.start_from(&start.earlier, &b, &mut x, &mut weighted, &mut hp)?
        };
        if !start.earlier.is_empty() || scale > norm {
            let true_residual = self.product(&r, &r)?.sqrt() / scale;
            if true_residual <= SOLVE_TOLERANCE {
                return Ok((
                    x,
                    SolveReport {
                        iterations: 0,
                        rhs_norm: norm,
                        true_residual,
                    },
                ));
            }
        }
        let mut p = vec![[0.; 3]; b.len()];
        let mut z = vec![[0.; 3]; b.len()];
        // The norm of the last residual.
        let mut size = if start.earlier.is_empty() {
            norm
        } else {
            self.product(&r, &r)?.sqrt()
        };
        self.precondition_into(&r, size, &mut p)?;
        let mut rz = self.product(&r, &p)?;
        // About the norm of p, and the last residual of the complete product.
        let (mut length, mut measured) = (rz / size, size);
        let mut light = true;
        for iterations in 1..=24 * self.screen().rows.len() {
            light = light && self.apply_light(&p, length, &mut hp)?;
            if !light {
                self.apply_normal(&p, &mut weighted, &mut hp)?;
            }
            let curvature = self.product(&p, &hp)?;
            if !(curvature.is_finite() && curvature > 0. && rz.is_finite() && rz > 0.) {
                return Err("invalid screened induction curvature".into());
            }
            let alpha = rz / curvature;
            parallel::update_indexed(&mut x, VECTOR_GRAIN, |i, x| *x = axpy(*x, alpha, p[i]));
            parallel::update_indexed(&mut r, VECTOR_GRAIN, |i, r| *r = axpy(*r, -alpha, hp[i]));
            self.precondition_into(&r, size, &mut z)?;
            let [square, next] = self.products([(&r, &r), (&r, &z)])?;
            size = square.sqrt();
            let done = size <= SOLVE_TOLERANCE * scale;
            if done || (light && size <= light::FALL * measured) {
                let true_residual = self.residual_norm(&x, &b, &mut weighted, &mut hp)? / scale;
                if !true_residual.is_finite() || (done && !light && true_residual > 1e-9) {
                    return Err("screened induction true residual exceeds tolerance".into());
                }
                let strict = light || self.strict_residual();
                if strict && true_residual > SOLVE_TOLERANCE {
                    // Recursive CG residuals can round below the target
                    // before the recomputed residual does. Restart from b-Hx.
                    r.copy_from_slice(&hp);
                    // Without the expected fall single precision is no help.
                    light = light && true_residual * scale <= 10. * size;
                    size = true_residual * scale;
                    self.precondition_into(&r, size, &mut p)?;
                    rz = self.product(&r, &p)?;
                    (length, measured) = (rz / size, size);
                    continue;
                }
                return Ok((
                    x,
                    SolveReport {
                        iterations,
                        rhs_norm: norm,
                        true_residual,
                    },
                ));
            }
            let ratio = next / rz;
            length = next / size + ratio * length;
            parallel::update_indexed(&mut p, VECTOR_GRAIN, |i, p| *p = axpy(z[i], ratio, *p));
            rz = next;
        }
        Err("screened induction iteration limit".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::parallel::{team_size, with_threads};
    use moving_mesh::three_d::fit::SampleKey3;

    #[test]
    fn mesh_scaled_screen_matches_the_periodic_fourier_defect() {
        let n = 8_usize;
        let h = 1. / n as f64;
        let volume = h.powi(3);
        let cell_count = n.pow(3);
        let volumes = vec![volume; cell_count];
        let coefficient = volume / (2. * h);
        let rows: Vec<_> = (0..cell_count)
            .map(|i| {
                let x = i % n;
                let row = i - x;
                let left = row + (x + n - 1) % n;
                let right = row + (x + 1) % n;
                BTreeMap::from([
                    (left, [-coefficient, 0., 0.]),
                    (right, [coefficient, 0., 0.]),
                ])
            })
            .collect();
        let angle = std::f64::consts::TAU * h;
        let potential: Vec<_> = (0..cell_count)
            .map(|i| [0., (angle * (i % n) as f64).sin(), 0.])
            .collect();
        let measure = |method, scale: f64| {
            let screen =
                ScreenedCurl::from_rows(volumes.clone(), rows.clone(), method, [1.; 3]).unwrap();
            let target = screen.curl(&potential);
            let (increment, solve) = screen.correction(&target, 1.).unwrap();
            assert!(solve.iterations >= 2 && solve.true_residual <= 1e-9);
            let corrected = screen.curl(&increment);
            let remaining: Vec<_> = target
                .iter()
                .zip(&corrected)
                .map(|(&expected, &actual)| sub(expected, actual))
                .collect();
            let fraction = (inner(&remaining, &remaining) / inner(&target, &target)).sqrt();
            let diagonal = volume * scale / (2. * h * h);
            let eigenvalue = volume * (angle.sin() / h).powi(2);
            let predicted = (diagonal / (eigenvalue + diagonal)).powi(2);
            assert!((fraction - predicted).abs() < 1e-10);
            let mean = corrected
                .iter()
                .fold([0.; 3], |sum, &row| axpy(sum, volume, row));
            assert!(dot(mean, mean).sqrt() < 1e-13);
            fraction
        };
        let original = measure(InductionCorrection3::RefineResidual, 1.);
        let scaled = measure(InductionCorrection3::MeshScaledResidual, h * h);
        assert!(scaled < 0.01 * original);
    }

    #[test]
    fn unresolved_curl_rejects_induction_and_preserves_uniform_translation() -> Result<()> {
        use mhd_core::Primitive;

        let domain = Domain3 {
            anchor: [0.; 3],
            width: [2.; 3],
            boundary: Boundary3::Periodic,
        };
        let eos = IdealGas::new(5. / 3.)?;
        let mean_field = [0.125, -0.0625, 0.25];
        let model = Model3 {
            eos,
            mean_field,
            reference_velocity: [0.; 3],
            field_scale: 1.,
        };
        let dt = 1. / 4096.;
        let translation = [0.125, -0.0625, 0.03125];
        for n in [2_usize, 3] {
            let sites: Vec<_> = (0..n.pow(3))
                .map(|i| Generator3 {
                    id: SampleKey3::from_words(1, i as u64, Image3::ZERO).owner,
                    position: [i % n, i / n % n, i / n / n]
                        .map(|j| (j as f64 + 0.5) * 2. / n as f64),
                    winding: Image3::ZERO,
                })
                .collect();
            let start = |motion, flow: Vec3, jump| {
                let mesh = sites.iter().map(|g| (g.id, motion)).collect();
                PeriodicMhd3::new(domain, &sites, mesh, model, |cell| {
                    let mut velocity = flow;
                    if cell.generator.position[0] < 1. {
                        velocity[0] += jump;
                    }
                    let gas = Primitive {
                        velocity,
                        density: 1.,
                        pressure: 1.,
                        magnetic: mean_field,
                    };
                    Ok(CellState3 {
                        conserved: eos.conservative(gas)?.map(|x| x * cell.volume),
                        potential: [0.; 3],
                        phi: 0.,
                    })
                })
            };
            let zero = [0.; 3];
            for (motion, flow) in [
                (zero, zero),
                (translation, zero),
                (translation, translation),
            ] {
                let mut uniform = start(motion, flow, 0.)?;
                uniform.step(dt)?;
                assert!(
                    uniform
                        .field()
                        .iter()
                        .all(|&b| sub(b, mean_field).iter().all(|x| x.abs() < 1e-14))
                );
            }

            let mut perturbed = start(translation, zero, 1e-4)?;
            let defect = &perturbed.staged.defect;
            let peak = defect.iter().flatten().map(|x| x.abs()).fold(0., f64::max);
            assert!(peak > 1e-12, "missing physical induction drive: {peak}");
            let screen = &perturbed.epoch.screen;
            let (idle, _) = screen.correction(defect, 0.)?;
            assert!(idle.iter().all(|&x| x == zero));
            if n == 2 {
                let layout = parallel::layout::LocalLayout(NonZeroUsize::MIN);
                let ids: Vec<_> = (0..sites.len()).collect();
                let owned = Partitioned::new(screen, None, &layout, &[0; 8], &ids, 0)?;
                assert!(owned.correction(defect, dt).is_err());
                drop(owned);
                assert!(screen.correction(&[[f64::EPSILON; 3]; 8], dt).is_err());
                let error = perturbed.step(dt).unwrap_err();
                assert!(error.to_string().contains("unresolved curl"), "{error}");
                assert_eq!(perturbed.time(), 0.);
                assert!(perturbed.cells().iter().all(|s| s.potential == [0.; 3]));
            } else {
                let (increment, report) = screen.correction(defect, dt)?;
                assert!(report.iterations > 0);
                assert!(increment.iter().flatten().any(|&x| x != 0.));
                assert!(
                    increment
                        .iter()
                        .flatten()
                        .all(|x| x.abs() < 64. * dt * peak)
                );
                perturbed.step(dt)?;
            }
        }
        Ok(())
    }

    pub(super) fn shuffled_geometry(n: usize) -> SupportedGeometry3 {
        let cells = n.pow(3);
        let sites: Vec<_> = (0..cells)
            .map(|owner| {
                let slot = (73 * owner + 19) % cells;
                Generator3 {
                    id: SampleKey3::from_words(7, owner as u64, Image3::ZERO).owner,
                    position: [slot % n, slot / n % n, slot / n / n]
                        .map(|x| (x as f64 + 0.5) / n as f64),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        HalfSpaceOracle3::try_supported_product(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap()
        .unwrap()
    }

    fn shuffled_operator(n: usize) -> SharedFaceCurl3 {
        SharedFaceCurl3::from_validated(shuffled_geometry(n).geometry()).unwrap()
    }

    #[test]
    fn peers_build_the_moving_curl_and_matrix_of_one_process() {
        let (n, cells) = (5, 125);
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..cells)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
                position: std::array::from_fn(|k| {
                    let shift = ((37 * i + 11 * k) % 64) as f64 / 320.;
                    ([i / 25, i / 5 % 5, i % 5][k] as f64 + 0.3 + shift) / n as f64
                }),
                winding: Image3::ZERO,
            })
            .collect();
        let support = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        let wave = |x: Vec3| [x[1], x[2], x[0]].map(|v| 0.1 * (std::f64::consts::TAU * v).sin());
        let velocity: BTreeMap<_, _> = sites.iter().map(|s| (s.id, wave(s.position))).collect();
        let a: Vec<_> = sites.iter().map(|s| wave(s.position)).collect();
        let build = || {
            let radius = MagneticReconstruction3::Topological;
            let (stage, _) = MagneticStage::build(&support, &velocity, radius, None, None).unwrap();
            // The lattice method would divide the matrix, see `divided`.
            let screen = stage
                .screen(InductionCorrection3::MeshScaledResidual)
                .unwrap();
            let fits: Vec<_> = (0..cells)
                .map(|i| stage.samples().fit(i).unwrap())
                .collect();
            let rate = stage.rate(&support, &velocity, &a).unwrap();
            // Debug output of binary64 names every value uniquely.
            format!("{fits:?} {:?} {:?} {rate:?}", screen.rows, screen.transpose)
        };
        let alone = build();
        for size in [2, 3] {
            for found in parallel::peers::local::run(size, |_| build()) {
                assert!(found == alone);
            }
        }
    }

    #[test]
    fn sparse_fits_cover_donors_transpose_columns_and_foreign_face_endpoints() -> Result<()> {
        let support = shuffled_geometry(5);
        let g = support.geometry();
        let full = SharedFaceCurl3::from_validated(g)?;
        let build = |ids: &[usize], traces: &[usize]| {
            SharedFaceCurl3::for_cells(full.mesh().clone(), g, &full, ids, traces, None, false)
        };
        let n = g.cells().len();
        for bad in [&[n][..], &[5, 5], &[7, 6]] {
            assert!(build(bad, &[]).is_err());
            assert!(build(&[], bad).is_err());
        }
        let method = InductionCorrection3::Screened;
        let reference = ScreenedCurl::new(&full, method)?;
        let ordinals = (0..n).collect::<Vec<_>>();
        let a = g
            .cells()
            .iter()
            .map(|c| c.generator.position.map(|x| (x * 8.).sin()))
            .collect::<Vec<_>>();
        let expected = full.apply(&a)?;
        let empty = build(&[], &[])?;
        assert_eq!(empty.fit_count(), 0);
        assert!(empty.fit(0).is_err());
        assert!(empty.apply(&[]).is_err());
        assert!(empty.gram_diagonal().is_err());
        assert!(empty.transpose(&[]).is_err());
        let local = build(&[0], &[])?;
        assert_eq!(local.fit_count(), 25);
        let foreign = (0..n).find(|&i| local.local_fit(i).is_none()).unwrap();
        let extended = build(&[0], &[foreign])?;
        assert_eq!(extended.fit_count(), 26);
        assert_eq!(
            extended.fit(foreign)?.fit.coefficients(),
            full.fit(foreign)?.fit.coefficients()
        );
        for ids in [&[0][..], &[5, 31, 47, 98], &[], ordinals.as_slice()] {
            let sparse = build(ids, &[])?;
            assert!(sparse.full_fits().is_err());
            assert!(sparse.apply(&a).is_err());
            assert!(ScreenedCurl::new(&sparse, method).is_err());
            assert!(ScreenedCurl::assemble(&sparse, method, Some(&[2])).is_err());
            let screen = ScreenedCurl::assemble(&sparse, method, Some(ids))?;
            let b = sparse.partial_field(ids, &ordinals, &a)?;
            for (&i, val) in ids.iter().zip(b) {
                assert_eq!(val.map(f64::to_bits), expected[i].map(f64::to_bits));
                assert_eq!(screen.rows[i], reference.rows[i]);
                assert_eq!(screen.transpose[i], reference.transpose[i]);
                assert_eq!(screen.diagonal[i], reference.diagonal[i]);
                assert!(sparse.donor(i));
                for &(j, _) in full.mesh().incidences(i) {
                    let f = &full.mesh().faces()[j];
                    for d in [f.left, f.right.unwrap()] {
                        assert!(sparse.donor(d));
                        for &(face, _) in full.mesh().incidences(d) {
                            let peer = &full.mesh().faces()[face];
                            sparse.fit(peer.left)?;
                            sparse.fit(peer.right.unwrap())?;
                        }
                    }
                }
            }
        }
        Ok(())
    }

    #[test]
    fn moment_faces_match_full_interpolation_columns_and_reject_wrong_routes() -> Result<()> {
        let support = shuffled_geometry(6);
        let g = support.geometry();
        let full = SharedFaceCurl3::from_validated(g)?;
        let n = g.cells().len();
        let ordinals = (0..n).collect::<Vec<_>>();
        let potentials = g
            .cells()
            .iter()
            .map(|c| c.generator.position.map(|x| (x * 4.2).cos()))
            .collect::<Vec<_>>();
        let field = full.apply(&potentials)?;
        let method = InductionCorrection3::Screened;
        let reference = ScreenedCurl::new(&full, method)?;
        let weights = (0..g.faces().len())
            .map(|j| full.face_weights(j))
            .collect::<std::result::Result<Vec<_>, _>>()?;
        for ids in [&[0][..], &[5, 31, 47, 98], &[], ordinals.as_slice()] {
            let incident = g
                .faces()
                .iter()
                .enumerate()
                .filter_map(|(j, f)| {
                    (ids.contains(&(f.left as usize)) || ids.contains(&(f.right.unwrap() as usize)))
                        .then_some(j)
                })
                .collect::<Vec<_>>();
            let build = |route: &[usize]| {
                SharedFaceCurl3::for_cells(
                    full.mesh().clone(),
                    g,
                    &full,
                    ids,
                    &ordinals,
                    Some(route),
                    false,
                )
            };
            let sparse = build(&incident)?;
            // Read the dense interpolation rows as an independent oracle.
            // Supplying every trace above forces all endpoint fits to exist,
            // so an omitted moment cannot hide behind an unavailable fit.
            let mut selected = Vec::new();
            for (j, row) in weights.iter().enumerate() {
                if incident.contains(&j) || ids.iter().any(|i| row.contains_key(i)) {
                    selected.push(j);
                    assert_eq!(&sparse.face_weights(j)?, row);
                } else {
                    assert!(sparse.face_weights(j).is_err());
                }
            }
            assert_eq!(sparse.moment_count(), selected.len());
            assert!(
                (0..selected.len())
                    .map(|k| sparse.moment_face(k))
                    .eq(selected)
            );
            if ids == [0] {
                assert!(sparse.moment_count() > incident.len());
                assert!(sparse.moment_count() < g.faces().len());
                assert!(build(&incident[1..]).is_err());
                let mut wrong = incident.clone();
                wrong.swap(0, 1);
                assert!(build(&wrong).is_err());
                let mut extra = incident.clone();
                extra.push(g.faces().len());
                assert!(build(&extra).is_err());
            }
            let sparse = SharedFaceCurl3::for_cells(
                full.mesh().clone(),
                g,
                &full,
                ids,
                &[],
                Some(&incident),
                false,
            )?;
            let screen = ScreenedCurl::assemble(&sparse, method, Some(ids))?;
            let b = sparse.partial_field(ids, &ordinals, &potentials)?;
            for (&i, val) in ids.iter().zip(b) {
                assert_eq!(val.map(f64::to_bits), field[i].map(f64::to_bits));
                assert_eq!(screen.rows[i], reference.rows[i]);
                assert_eq!(screen.transpose[i], reference.transpose[i]);
                assert_eq!(screen.diagonal[i], reference.diagonal[i]);
            }
        }
        Ok(())
    }

    #[test]
    fn restricted_matrix_matches_complete_entries_and_communication_graphs() -> Result<()> {
        let field = shuffled_operator(5);
        let method = InductionCorrection3::Screened;
        let full = ScreenedCurl::new(&field, method)?;
        let n = full.rows.len();
        let owners: Vec<_> = (0..n).map(|i| (i / 20) % 3).collect();
        let (row, column) = distributed::subscriptions(&field, &owners)?;
        for (plan, entries) in [(row, &full.rows), (column, &full.transpose)] {
            let expected = parallel::halo::HaloPlan::new(
                owners.clone(),
                entries
                    .iter()
                    .zip(&owners)
                    .flat_map(|(v, &rank)| v.iter().map(move |&(i, _)| (i, rank))),
            )?;
            for i in 0..n {
                assert_eq!(plan.receivers(i), expected.receivers(i));
            }
        }
        let mut stored = (0, 0);
        for rank in 0..4 {
            let ids = (0..n).filter(|&i| owners[i] == rank).collect::<Vec<_>>();
            let local = ScreenedCurl::assemble(&field, method, Some(&ids))?;
            assert!(local.correction(&vec![[1.; 3]; n], 1.).is_err());
            // The local operator has no entries for remote outputs. Its
            // two actions must still reproduce every directed subscription,
            // including the fourth rank with no cells.
            for (direct, adjoint, reference) in [
                (&local.rows, &local.transpose, &full.rows),
                (&local.transpose, &local.rows, &full.transpose),
            ] {
                let plan = distributed::peer_plan(&owners, 4, &ids, direct, adjoint)?;
                assert!(plan.valid(rank, 4));
                let global = parallel::halo::HaloPlan::new(
                    owners.clone(),
                    reference
                        .iter()
                        .zip(&owners)
                        .flat_map(|(row, &r)| row.iter().map(move |&(j, _)| (j, r))),
                )?;
                assert!(
                    plan.wanted
                        .iter()
                        .copied()
                        .eq((0..n).filter(|&j| global.wanted(j, rank)))
                );
                for (peer, sent) in plan.send.iter().enumerate() {
                    assert!(
                        sent.iter()
                            .copied()
                            .eq(ids.iter().copied().filter(|&j| global.wanted(j, peer)))
                    );
                }
            }
            let (limited, rows, columns) = local.storage();
            assert!(limited);
            stored.0 += rows;
            stored.1 += columns;
            for (i, &owner) in owners.iter().enumerate() {
                if owner == rank {
                    assert_eq!(
                        full.diagonal[i].map(f64::to_bits),
                        local.diagonal[i].map(f64::to_bits)
                    );
                    for (reference, actual) in [
                        (&full.rows[i], &local.rows[i]),
                        (&full.transpose[i], &local.transpose[i]),
                    ] {
                        assert_eq!(actual.len(), reference.len());
                        for (&(j, a), &(k, b)) in reference.iter().zip(actual) {
                            assert_eq!((j, a.map(f64::to_bits)), (k, b.map(f64::to_bits)));
                        }
                    }
                } else {
                    assert_eq!(local.diagonal[i], [0.; 3]);
                    assert!(local.rows[i].is_empty() && local.transpose[i].is_empty());
                }
            }
        }
        assert_eq!(full.storage(), (false, stored.0, stored.1));
        for ids in [&[1, 0][..], &[0, 0], &[n]] {
            assert!(ScreenedCurl::assemble(&field, method, Some(ids)).is_err());
        }
        let fft = ScreenedCurl::assemble(
            &shuffled_operator(8),
            InductionCorrection3::MeshScaledResidual,
            Some(&[0]),
        )?;
        assert!(fft.uses_fourier() && fft.restricted.is_none());
        Ok(())
    }

    fn shuffled_uniform_screen() -> (ScreenedCurl, Vec<Vec3>) {
        let op = shuffled_operator(8);
        let cells = op.mesh().cells().len();
        let defect = (0..cells)
            .map(|i| std::array::from_fn(|k| ((13 * i * (k + 1) + 37 * k) % 97) as f64 / 64.))
            .collect();
        let screen = ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidual).unwrap();
        assert!(screen.periodic.is_some());
        (screen, defect)
    }

    #[test]
    fn partitioned_screen_preserves_actions_true_residual_and_second_solve() -> Result<()> {
        let layout = parallel::layout::LocalLayout(NonZeroUsize::MIN);
        let (mut screen, defect) = shuffled_uniform_screen();
        let indices: Vec<_> = (0..defect.len()).collect();
        let owners = vec![0; indices.len()];
        assert!(Partitioned::new(&screen, None, &layout, &owners, &indices, 0).is_err());
        screen.periodic = None;
        screen.require_true_residual = true;
        assert!(Partitioned::new(&screen, None, &layout, &owners, &indices[1..], 0).is_err());
        let distributed = Partitioned::new(&screen, None, &layout, &owners, &indices, 0)?;
        let words = |v: &[Vec3]| v.iter().flatten().map(|x| x.to_bits()).collect::<Vec<_>>();
        assert_eq!(
            words(&distributed.direct(&defect)?),
            words(&screen.curl(&defect))
        );
        assert_eq!(
            words(&distributed.adjoint(&defect)?),
            words(&screen.dual(&defect))
        );
        for interval in [0., 1. / 32.] {
            let (expected, check) = screen.correction(&defect, interval)?;
            let (z, r) = distributed.correction(&defect, interval)?;
            assert_eq!(words(&z), words(&expected));
            assert_eq!(r.iterations, check.iterations);
            assert_eq!(r.rhs_norm.to_bits(), check.rhs_norm.to_bits());
            assert_eq!(r.true_residual.to_bits(), check.true_residual.to_bits());
        }
        let mut bad = defect;
        bad[3][2] = f64::NAN;
        assert!(distributed.correction(&bad, 1.).is_err());
        Ok(())
    }

    #[test]
    fn periodic_screen_matches_cg_on_shuffled_owners() {
        let (mut screen, defect) = shuffled_uniform_screen();
        let (direct, direct_report) = screen.correction(&defect, 1. / 32.).unwrap();
        assert_eq!(direct_report.iterations, 0);
        assert!(direct_report.rhs_norm > 1e-30 && direct_report.true_residual <= 1e-11);

        screen.periodic = None;
        let (cg, cg_report) = screen.correction(&defect, 1. / 32.).unwrap();
        assert!(cg_report.iterations > 0);
        let error = direct
            .iter()
            .zip(&cg)
            .map(|(&actual, &expected)| sub(actual, expected))
            .collect::<Vec<_>>();
        assert!(inner(&error, &error).sqrt() <= 1e-9 * inner(&cg, &cg).sqrt());
    }

    #[test]
    fn periodic_screen_rejects_mismatched_sparse_rows() {
        let (mut screen, defect) = shuffled_uniform_screen();
        // Keep the representative Fourier row but change another row of the
        // actual operator. This simulates a stencil that varies by owner.
        Arc::make_mut(&mut screen.rows)[1][0].1[0] += 1.;
        let (fallback, fallback_report) =
            screen.solve(&defect, 1. / 32., &Start::default()).unwrap();
        assert!(fallback_report.iterations > 0);

        screen.periodic = None;
        let (cg, cg_report) = screen.solve(&defect, 1. / 32., &Start::default()).unwrap();
        assert_eq!(fallback_report.iterations, cg_report.iterations);
        assert_eq!(
            fallback_report.true_residual.to_bits(),
            cg_report.true_residual.to_bits()
        );
        for (a, b) in fallback.into_iter().zip(cg) {
            assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
        }
    }

    #[test]
    fn cubic_screened_normal_residual_matches_face_actions() {
        use crate::operators3::MovingCubicFaceCurl3;
        use moving_mesh::three_d::operator_mesh::MetricRadius3;

        let sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(19, i as u64, Image3::ZERO).owner,
                position: [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]),
                winding: Image3::ZERO,
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let velocity =
            BTreeMap::from_iter(sites.iter().map(|g| (g.id, [g.position[1] / 8., 0., 0.])));
        let mesh = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let (stage, _) = MagneticStage::build(
            &mesh,
            &velocity,
            MagneticReconstruction3::PeriodicMetricCubic,
            None,
            None,
        )
        .unwrap();
        let screen = stage.screen(InductionCorrection3::Screened).unwrap();
        let root = CubicCartesianDeparture3::build_cubic(&mesh, &velocity, DepartureSide3::Future)
            .unwrap();
        let motion =
            PrescribedCubicPolygonRates3::from_cartesian_departure(&mesh, &velocity, &root)
                .unwrap();
        let direct = MovingCubicFaceCurl3::assemble_cartesian_departure(
            &mesh,
            &motion,
            &root,
            MetricRadius3::TwoAndAHalfWidths,
        )
        .unwrap();
        let target: Vec<_> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| ((7 * i + 11 * k + 1) % 19) as f64 / 16. - 9. / 16.))
            .collect();
        let dt = 1. / 32.;
        let slots: Vec<_> = (0..sites.len()).collect();
        let subset = [0, 3, 7, 18, 26];
        let reference = stage.field(&mesh, &target).unwrap();
        let local = stage
            .partial_field(&mesh, &subset, &slots, &target)
            .unwrap();
        for (k, i) in subset.into_iter().enumerate() {
            assert_eq!(local[k].map(f64::to_bits), reference[i].map(f64::to_bits));
        }
        let (z, solve) = screen.correction(&target, dt).unwrap();
        let physical: Vec<_> = direct
            .apply(&mesh, &motion, &z)
            .unwrap()
            .field
            .into_iter()
            .zip(&target)
            .zip(mesh.geometry().cells())
            .map(|((actual, &b), c)| axpy(actual, -dt, b).map(|x| c.volume * x))
            .collect();
        let zero = vec![[0.; 3]; sites.len()];
        let mut defect = direct.transpose(&mesh, &motion, &physical, &zero).unwrap();
        let diagonal = direct.gram_diagonal(&mesh, &motion).unwrap();
        for ((r, d), x) in defect.iter_mut().zip(diagonal).zip(z) {
            for k in 0..3 {
                r[k] += d[k] * x[k];
            }
        }
        let independent = inner(&defect, &defect).sqrt() / solve.rhs_norm;
        println!(
            "CUBIC_COUPLED_NORMAL {} {independent:.17e}",
            solve.iterations
        );
        assert!(solve.iterations > 0 && independent <= 1e-9);
    }

    #[test]
    fn screened_curl_parallel_solve_preserves_scatter_and_serial_words() {
        const N: usize = 8;
        let sites: Vec<_> = (0..N.pow(3))
            .map(|i| Generator3 {
                id: SampleKey3::from_words(19, i as u64, Image3::ZERO).owner,
                position: [i / (N * N), (i / N) % N, i % N].map(|q| (q as f64 + 0.5) / N as f64),
                winding: Image3::ZERO,
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mesh = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let op = SharedFaceCurl3::from_validated(mesh.geometry()).unwrap();
        let cached = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
        let input: Vec<Vec3> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| (((37 * i + 13 * k) % 199) as f64 - 97.) / 31.))
            .collect();
        let mut scatter = vec![[0.; 3]; input.len()];
        let mut serial_curl = Vec::new();
        for (i, row) in cached.rows.iter().enumerate() {
            let weighted = input[i].map(|x| cached.volumes[i] * x);
            let mut field = [0.; 3];
            for &(j, g) in row {
                scatter[j] = add(scatter[j], cross(weighted, g));
                field = add(field, cross(g, input[j]));
            }
            serial_curl.push(field);
        }
        let words =
            |values: &[Vec3]| -> Vec<_> { values.iter().flatten().map(|x| x.to_bits()).collect() };
        let (serial_correction, serial_report) = cached.correction(&input, 1. / 32.).unwrap();
        assert!(serial_report.iterations > 0);
        for threads in [1, 2] {
            with_threads(threads, || {
                assert_eq!(team_size(), threads);
                let threaded = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
                assert_eq!(threaded.rows.len(), cached.rows.len());
                for (actual, expected) in threaded.rows.iter().zip(cached.rows.iter()) {
                    assert!(
                        actual
                            .iter()
                            .map(|(i, v)| (i, v.map(f64::to_bits)))
                            .eq(expected.iter().map(|(i, v)| (i, v.map(f64::to_bits))))
                    );
                }
                assert_eq!(threaded.transpose, cached.transpose);
                assert_eq!(words(&threaded.diagonal), words(&cached.diagonal));
                assert_eq!(words(&threaded.dual(&input)), words(&scatter));
                assert_eq!(words(&threaded.curl(&input)), words(&serial_curl));
                let expected: Vec<_> = cached
                    .dual(&serial_curl)
                    .into_iter()
                    .enumerate()
                    .map(|(i, y)| {
                        std::array::from_fn(|k| y[k] + cached.diagonal[i][k] * input[i][k])
                    })
                    .collect();
                let mut weighted = vec![[f64::NAN; 3]; input.len()];
                let mut normal = vec![[f64::NAN; 3]; input.len()];
                threaded.normal_into(&input, &mut weighted, &mut normal);
                assert_eq!(words(&normal), words(&expected));
                let (correction, report) = threaded.correction(&input, 1. / 32.).unwrap();
                assert_eq!(words(&correction), words(&serial_correction));
                assert_eq!(report.iterations, serial_report.iterations);
                assert_eq!(report.rhs_norm.to_bits(), serial_report.rhs_norm.to_bits());
                assert_eq!(
                    report.true_residual.to_bits(),
                    serial_report.true_residual.to_bits()
                );
            })
            .unwrap();
        }
    }

    #[test]
    fn moving_screen_matches_independent_face_actions_and_normal_residual() {
        let sites: Vec<_> = include_str!("../../tests/fixtures/m2c_shared_jitter.bits")
            .lines()
            .enumerate()
            .map(|(i, row)| {
                let x: Vec<_> = row
                    .split_whitespace()
                    .map(|v| f64::from_bits(u64::from_str_radix(v, 16).unwrap()))
                    .collect();
                Generator3 {
                    id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
                    position: x.try_into().unwrap(),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        let g = HalfSpaceOracle3::build_supported_periodic(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )
        .unwrap();
        let op = SharedFaceCurl3::from_validated(g.geometry()).unwrap();
        let cached = ScreenedCurl::new(&op, InductionCorrection3::Screened).unwrap();
        let scaled_screen =
            ScreenedCurl::new(&op, InductionCorrection3::MeshScaledResidual).unwrap();
        assert!(scaled_screen.periodic.is_none());
        let a: Vec<Vec3> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| (((7 * i + 11 * k + 1) % 19) as f64 - 9.) / 16.))
            .collect();
        let direct = op.apply(&a).unwrap();
        let gram = op.gram_diagonal().unwrap();
        let worst = |v: &[Vec3], w: &[Vec3]| {
            v.iter()
                .flatten()
                .zip(w.iter().flatten())
                .map(|(a, b)| (a - b).abs())
                .fold(0., f64::max)
        };
        assert!(worst(&direct, &cached.curl(&a)) < 1e-12);
        assert!(worst(&gram, &cached.diagonal) < 1e-12);
        let dt = 1. / 32.;
        let (z, report) = cached.correction(&a, dt).unwrap();
        let scaled = |b: &[Vec3]| {
            b.iter()
                .zip(&cached.volumes)
                .map(|(v, h)| v.map(|x| x * h))
                .collect::<Vec<_>>()
        };
        let physical: Vec<_> = op
            .apply(&z)
            .unwrap()
            .iter()
            .zip(&a)
            .map(|(&v, &target)| axpy(v, -dt, target))
            .collect();
        let mut residual = op.transpose(&scaled(&physical)).unwrap();
        for ((v, d), x) in residual.iter_mut().zip(gram).zip(z) {
            for k in 0..3 {
                v[k] += d[k] * x[k];
            }
        }
        assert!(inner(&residual, &residual).sqrt() / report.rhs_norm < 1e-9);
        assert!(inner(&physical, &physical).sqrt() > 1e-4 && report.iterations > 0);
        let (zero, sol) = cached.correction(&a, 0.).unwrap();
        assert!(zero.iter().flatten().all(|x| *x == 0.));
        assert_eq!(sol.iterations, 0);

        let refined = ScreenedCurl::new(&op, InductionCorrection3::RefineResidual).unwrap();
        let (z, report_refined) = refined.correction(&a, dt).unwrap();
        let induced = op.apply(&z).unwrap();
        let remaining: Vec<_> = induced
            .iter()
            .zip(&a)
            .map(|(&actual, &target)| axpy(actual, -dt, target))
            .collect();
        let norm = |rows: &[Vec3]| inner(rows, &scaled(rows)).sqrt();
        assert!(norm(&remaining) < norm(&physical));
        assert!(report_refined.iterations > report.iterations);
        assert!(report_refined.true_residual <= 1e-9);
        let mean = induced
            .iter()
            .zip(&cached.volumes)
            .fold([0.; 3], |sum, (&row, &volume)| axpy(sum, volume, row));
        assert!(mean.iter().all(|x| x.abs() < 1e-12));
        let (zero, report_zero) = refined.correction(&a, 0.).unwrap();
        assert!(zero.iter().flatten().all(|&x| x == 0.));
        assert_eq!(report_zero.iterations, 0);
    }
}
