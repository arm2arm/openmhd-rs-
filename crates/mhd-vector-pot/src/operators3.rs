//! Unlimited point curl. Array indices are [field component][coordinate].
mod cubic_face;
pub use cubic_face::{CubicFaceMoments3, periodic_metric_cubic_curl};
mod cubic_face_motion;
pub use cubic_face_motion::{CubicCurlEvaluation3, MovingCubicFaceCurl3};
mod cubic_face_curl;
pub use cubic_face_curl::{CUBIC_SAMPLES, CubicFaceCurl3};
mod edge_flux;
pub use edge_flux::periodic_cubic_face_fluxes;
mod flux;
pub use flux::conservative_rates_on;
mod motion;
mod quintic;
mod row;
pub use quintic::{QuinticCurl3, periodic_quintic_curl};
mod scatter;
mod shared_face;
mod shared_face_motion;
pub use motion::MovingPointCurl3;
use moving_mesh::three_d::{
    Tensor3, ValidatedGeometry3, Vec3,
    fit::{FitError3, FitOrder3, PointFit3, ScalarJet3},
};
pub(crate) use row::Row;
pub use shared_face::SharedFaceCurl3;
pub(crate) use shared_face::StencilKeys3;
pub use shared_face_motion::MovingSharedFaceCurl3;
pub(crate) use shared_face_motion::{read_row, write_row};

pub fn curl(j: Tensor3) -> Vec3 {
    [j[2][1] - j[1][2], j[0][2] - j[2][0], j[1][0] - j[0][1]]
}
pub fn trace(j: Tensor3) -> f64 {
    j[0][0] + j[1][1] + j[2][2]
}

#[derive(Debug, Clone, Copy)]
pub struct MagneticJet3 {
    pub potential: [ScalarJet3; 3],
    pub field: Vec3,
    pub div_a: f64,
    pub same_fit_jacobian: Option<Tensor3>,
}
/// Observations are ordered by fit.samples(); an image looks up the same
/// periodic owner's potential. Manufactured lifted scalar fields may instead
/// supply a different value for each image.
pub fn recover(fit: &PointFit3, values: &[Vec3], mean: Vec3) -> Result<MagneticJet3, FitError3> {
    if !mean.into_iter().all(f64::is_finite) {
        return Err(FitError3::NonFinite);
    }
    let apply = |k: usize| fit.apply(&values.iter().map(|v| v[k]).collect::<Vec<_>>());
    let potential = [apply(0)?, apply(1)?, apply(2)?];
    let j = potential.map(|s| s.gradient);
    let c = curl(j);
    let field = std::array::from_fn(|i| mean[i] + c[i]);
    let same_fit_jacobian = match potential.map(|p| p.hessian) {
        [Some(a), Some(b), Some(c)] => Some(std::array::from_fn(|k| {
            std::array::from_fn(|i| [c[1][i] - b[2][i], a[2][i] - c[0][i], b[0][i] - a[1][i]][k])
        })),
        _ => None,
    };
    let div_a = trace(j);
    if !field
        .into_iter()
        .chain([div_a])
        .chain(same_fit_jacobian.into_iter().flatten().flatten())
        .all(f64::is_finite)
    {
        return Err(FitError3::NonFinite);
    }
    Ok(MagneticJet3 {
        potential,
        field,
        div_a,
        same_fit_jacobian,
    })
}

use moving_mesh::three_d::operator_mesh::{MeshFit3, OperatorFace3, OperatorMesh3};
use std::collections::BTreeMap;
fn dot(a: Vec3, b: Vec3) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}
fn cross(a: Vec3, b: Vec3) -> Vec3 {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn sub(a: Vec3, b: Vec3) -> Vec3 {
    std::array::from_fn(|i| a[i] - b[i])
}

/// Remove the quadratic Taylor term from each point sample before fitting
/// the compact slope. Displacements and Hessian use the same centroid chart.
pub(crate) fn compact_slope(
    linear: &PointFit3,
    values: &[f64],
    hessian: Tensor3,
) -> Result<Vec3, FitError3> {
    use moving_mesh::three_d::fit::FitOrder3;
    if linear.order != FitOrder3::Linear || values.len() != linear.samples().len() {
        return Err(FitError3::InvalidSample);
    }
    let adjusted: Vec<_> = linear
        .samples()
        .iter()
        .zip(values)
        .map(|(sample, value)| {
            let d = sample.displacement;
            value - 0.5 * dot(d, hessian.map(|h| dot(h, d)))
        })
        .collect();
    Ok(linear.apply(&adjusted)?.gradient)
}

/// Recover the curl of the three curvature-corrected compact slopes.
pub fn curvature_corrected_field(
    linear: &PointFit3,
    values: &[Vec3],
    quadratic: &MagneticJet3,
    mean: Vec3,
) -> Result<Vec3, FitError3> {
    let mut jacobian = [[0.; 3]; 3];
    for (k, row) in jacobian.iter_mut().enumerate() {
        let hessian = quadratic.potential[k]
            .hessian
            .ok_or(FitError3::InvalidSample)?;
        let component: Vec<_> = values.iter().map(|value| value[k]).collect();
        *row = compact_slope(linear, &component, hessian)?;
    }
    let fluctuation = curl(jacobian);
    let field: Vec3 = std::array::from_fn(|k| mean[k] + fluctuation[k]);
    if !field.into_iter().all(f64::is_finite) {
        return Err(FitError3::NonFinite);
    }
    Ok(field)
}

/// Both displacements point from the respective cell centroid to the same
/// physical face centroid, with the right owner lifted into the left chart.
pub fn skew_face_value(
    left: Vec3,
    right: Vec3,
    jl: Tensor3,
    jr: Tensor3,
    dl: Vec3,
    dr: Vec3,
) -> Vec3 {
    let shift = std::array::from_fn(|a| 0.5 * (dl[a] + dr[a]));
    std::array::from_fn(|k| {
        0.5 * (left[k] + right[k]) + 0.5 * (dot(jl[k], shift) + dot(jr[k], shift))
    })
}

fn field_gradient(fit: &MeshFit3, field: &[Vec3]) -> Result<Tensor3, FitError3> {
    use moving_mesh::three_d::fit::FitOrder3;
    if fit.fit.order != FitOrder3::Linear || fit.owners.iter().any(|&j| j >= field.len()) {
        return Err(FitError3::InvalidSample);
    }
    sample_gradient(fit, field)
}
fn sample_gradient(
    fit: &MeshFit3,
    field: &(impl std::ops::Index<usize, Output = Vec3> + ?Sized),
) -> Result<Tensor3, FitError3> {
    let mut rows = [[0.; 3]; 3];
    for (k, row) in rows.iter_mut().enumerate() {
        let values: Vec<_> = fit.owners.iter().map(|&j| field[j][k]).collect();
        *row = fit.fit.apply(&values)?.gradient;
    }
    Ok(rows)
}

/// A separate smooth-field diagnostic. Preserve the arithmetic and limited
/// face operators as measured references.
pub fn skew_face_divergence(
    mesh: &OperatorMesh3,
    b: &[Vec3],
    linear: &[MeshFit3],
) -> Result<Vec<f64>, FitError3> {
    let n = mesh.cells().len();
    if b.len() != n || linear.len() != n || b.iter().flatten().any(|x| !x.is_finite()) {
        return Err(FitError3::InvalidSample);
    }
    let gradients = moving_mesh::parallel::map(n, |i| field_gradient(&linear[i], b))
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
    let mut fluxes = vec![0.; n];
    for face in mesh.faces() {
        let l = face.left;
        let r = face.right.ok_or(FitError3::UnsupportedBoundary)?;
        let dl = sub(face.centroid, mesh.cells()[l].centroid);
        let dr = sub(face.centroid, mesh.lifted(r, face.right_image));
        let value = skew_face_value(b[l], b[r], gradients[l], gradients[r], dl, dr);
        let flux = face.area * dot(face.normal, value);
        fluxes[l] += flux;
        fluxes[r] -= flux;
    }
    for (flux, cell) in fluxes.iter_mut().zip(mesh.cells()) {
        *flux /= cell.volume;
        if !flux.is_finite() {
            return Err(FitError3::NonFinite);
        }
    }
    Ok(fluxes)
}

/// Baseline-restored curl rows with repeated periodic owners coalesced.
pub struct DiscreteCurl3 {
    rows: Vec<CurlRow>,
}
type CurlRow = (usize, BTreeMap<usize, Vec3>);

fn coalesce(
    owners: &[usize],
    weights: impl ExactSizeIterator<Item = Vec3>,
    count: usize,
) -> Result<CurlRow, FitError3> {
    let first = *owners.first().ok_or(FitError3::InvalidSample)?;
    if owners.len() != weights.len() || owners.iter().any(|&i| i >= count) {
        return Err(FitError3::InvalidSample);
    }
    let mut entries = BTreeMap::new();
    for (&owner, gradient) in owners.iter().zip(weights) {
        if owner != first {
            let weight = entries.entry(owner).or_insert([0.; 3]);
            for (x, v) in weight.iter_mut().zip(gradient) {
                *x += v;
            }
        }
    }
    Ok((first, entries))
}

impl DiscreteCurl3 {
    pub fn assemble(fits: &[MeshFit3]) -> Result<Self, FitError3> {
        let mut rows = Vec::with_capacity(fits.len());
        for f in fits {
            let weights = (0..f.fit.samples().len())
                .map(|j| std::array::from_fn(|k| f.fit.coefficients()[1 + k][j]));
            rows.push(coalesce(&f.owners, weights, fits.len())?);
        }
        Ok(Self { rows })
    }
    pub fn apply(&self, a: &[Vec3]) -> Result<Vec<Vec3>, FitError3> {
        if a.len() != self.rows.len() || a.iter().flatten().any(|x| !x.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        let result = moving_mesh::parallel::map(self.rows.len(), |i| {
            let (base, row) = &self.rows[i];
            let mut b = [0.; 3];
            for (&j, &w) in row {
                for (x, d) in b.iter_mut().zip(cross(w, sub(a[j], a[*base]))) {
                    *x += d;
                }
            }
            b
        });
        if result.iter().flatten().any(|x| !x.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(result)
    }
    /// Diagonal of CᵀVC per real owner and vector component, including the
    /// combined baseline coefficient. Works for the static or tangent map.
    pub fn gram_diagonal(&self, volumes: &[f64]) -> Result<Vec<Vec3>, FitError3> {
        if volumes.len() != self.rows.len() || volumes.iter().any(|v| !v.is_finite() || *v <= 0.) {
            return Err(FitError3::InvalidVolume);
        }
        let mut out = vec![[0.; 3]; volumes.len()];
        for ((base, row), &v) in self.rows.iter().zip(volumes) {
            let mut baseline = [0.; 3];
            let mut add = |j: usize, g: Vec3| {
                for (k, x) in out[j].iter_mut().enumerate() {
                    *x += v * (g[(k + 1) % 3].powi(2) + g[(k + 2) % 3].powi(2));
                }
            };
            for (&j, &gradient) in row {
                for (a, b) in baseline.iter_mut().zip(gradient) {
                    *a -= b;
                }
                add(j, gradient);
            }
            add(*base, baseline);
        }
        if out.iter().flatten().any(|v| !v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(out)
    }
    /// Euclidean transpose. Physical volume weights belong to the caller.
    pub fn transpose(&self, b: &[Vec3]) -> Result<Vec<Vec3>, FitError3> {
        if b.len() != self.rows.len() || b.iter().flatten().any(|x| !x.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        let mut a = vec![[0.; 3]; b.len()];
        for ((base, row), &v) in self.rows.iter().zip(b) {
            for (&j, &w) in row {
                for (k, d) in cross(v, w).into_iter().enumerate() {
                    a[j][k] += d;
                    a[*base][k] -= d;
                }
            }
        }
        if a.iter().flatten().any(|x| !x.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(a)
    }
}

pub struct IndependentDivergence3 {
    pub cell_ls: Vec<f64>,
    pub face_mean: Vec<f64>,
    pub face_limited: Vec<f64>,
}
/// Compute trace of the separate linear B fit and two finite-volume divergences.
/// The limiter uses each component's neighbour extrema and one coefficient per cell.
pub fn independent_divergence(
    mesh: &OperatorMesh3,
    b: &[Vec3],
    linear: &[MeshFit3],
) -> Result<IndependentDivergence3, FitError3> {
    let n = mesh.cells().len();
    if linear.len() != n {
        return Err(FitError3::InvalidSample);
    }
    let rows = divergence_rows(mesh, b, |i| Some(&linear[i]), 0..n)?;
    Ok(IndependentDivergence3::from_rows(rows))
}

/// As [`independent_divergence`] of several fields on one mesh with its linear
/// fits. Peers with near faces compute their own cells and share the results.
pub fn independent_divergences(
    g: &ValidatedGeometry3,
    fields: &[&[Vec3]],
) -> Result<Vec<IndependentDivergence3>, FitError3> {
    use moving_mesh::parallel::peers;
    let near = g.near();
    let compute = || -> Result<Vec<Vec<[f64; 3]>>, FitError3> {
        let mesh = OperatorMesh3::from_validated(g)?;
        let n = mesh.cell_count();
        let fits = moving_mesh::parallel::map(n, |i| {
            let present = near.is_none_or(|near| near.cells()[i]);
            present.then(|| mesh.fit(i, FitOrder3::Linear)).transpose()
        });
        let fits = fits.into_iter().collect::<Result<Vec<_>, _>>()?;
        let own = near.map_or(0..n, |near| near.own());
        let of = |b: &&[Vec3]| divergence_rows(&mesh, b, |i| fits[i].as_ref(), own.clone());
        fields.iter().map(of).collect()
    };
    let rows = compute();
    if near.is_none() {
        return Ok(rows?
            .into_iter()
            .map(IndependentDivergence3::from_rows)
            .collect());
    }
    let peers = peers::current().ok_or(FitError3::InvalidSample)?;
    let error = rows.as_ref().err().copied();
    let mut own = rows.ok().map(Vec::into_iter);
    let shared = fields.iter().map(|_| {
        peers::share_rows(
            &*peers,
            g.cells().len(),
            own.as_mut().and_then(Iterator::next),
            |row: &[f64; 3], out| out.extend(row),
            |words| words.floats(),
        )
    });
    // Every exchange has to happen, also after an error.
    let shared: Vec<_> = shared.collect();
    let of = |rows: Option<_>| rows.map(IndependentDivergence3::from_rows);
    let failed = error.unwrap_or(FitError3::NonFinite);
    shared.into_iter().map(|r| of(r).ok_or(failed)).collect()
}

/// The three divergences of the cells in `own`. The sums of a cell follow the
/// order of its faces.
fn divergence_rows<'a>(
    mesh: &OperatorMesh3,
    b: &[Vec3],
    linear: impl Fn(usize) -> Option<&'a MeshFit3> + Sync,
    own: std::ops::Range<usize>,
) -> Result<Vec<[f64; 3]>, FitError3> {
    let n = mesh.cells().len();
    if b.len() != n || b.iter().flatten().any(|x| !x.is_finite()) {
        return Err(FitError3::InvalidSample);
    }
    let gradients = moving_mesh::parallel::map(n, |i| -> Result<_, FitError3> {
        let Some(fit) = linear(i) else {
            return Ok((f64::NAN, [[f64::NAN; 3]; 3]));
        };
        if fit.fit.order != moving_mesh::three_d::fit::FitOrder3::Linear
            || fit.owners.iter().any(|&j| j >= b.len())
        {
            return Err(FitError3::InvalidSample);
        }
        divergence_gradient(mesh, i, fit, b)
    })
    .into_iter()
    .collect::<Result<Vec<_>, _>>()?;
    divergence_sums(mesh, b, |i| gradients[i], own)
}

pub(crate) fn divergence_gradient(
    mesh: &OperatorMesh3,
    i: usize,
    fit: &MeshFit3,
    b: &(impl std::ops::Index<usize, Output = Vec3> + ?Sized),
) -> Result<(f64, Tensor3), FitError3> {
    let mut low = b[i];
    let mut high = b[i];
    let grad = sample_gradient(fit, b)?;
    let mut alpha = [1.0_f64; 3];
    for k in 0..3 {
        for &j in &fit.owners {
            let q = b[j][k];
            low[k] = low[k].min(q);
            high[k] = high[k].max(q);
        }
    }
    for &(fi, forward) in mesh.incidences(i) {
        let f = &mesh.faces()[fi];
        let center = if forward {
            mesh.cells()[i].centroid
        } else {
            mesh.lifted(i, f.right_image)
        };
        let dx = sub(f.centroid, center);
        for k in 0..3 {
            let v = dot(grad[k], dx);
            if v > 0. {
                alpha[k] = alpha[k].min((high[k] - b[i][k]) / v);
            } else if v < 0. {
                alpha[k] = alpha[k].min((low[k] - b[i][k]) / v);
            }
        }
    }
    let limited = std::array::from_fn::<_, 3, _>(|k| grad[k].map(|x| x * alpha[k]));
    Ok((trace(grad), limited))
}

pub(crate) fn divergence_sums(
    mesh: &OperatorMesh3,
    b: &(impl std::ops::Index<usize, Output = Vec3> + Sync + ?Sized),
    gradients: impl Fn(usize) -> (f64, Tensor3) + Sync,
    own: std::ops::Range<usize>,
) -> Result<Vec<Vec3>, FitError3> {
    // Outward from the left cell of the face.
    let flux = |f: &OperatorFace3| -> Result<[f64; 2], FitError3> {
        let l = f.left;
        let r = f.right.ok_or(FitError3::UnsupportedBoundary)?;
        let dl = sub(f.centroid, mesh.cells()[l].centroid);
        let dr = sub(f.centroid, mesh.lifted(r, f.right_image));
        let midpoint = std::array::from_fn(|k| 0.5 * (b[l][k] + b[r][k]));
        let at_face = std::array::from_fn(|k| {
            midpoint[k] + 0.5 * (dot(gradients(l).1[k], dl) + dot(gradients(r).1[k], dr))
        });
        Ok([midpoint, at_face].map(|b| f.area * dot(f.normal, b)))
    };
    moving_mesh::parallel::map(own.len(), |k| {
        let i = own.start + k;
        let mut sums = [0.; 2];
        for &(j, forward) in mesh.incidences(i) {
            for (sum, x) in sums.iter_mut().zip(flux(&mesh.faces()[j])?) {
                if forward {
                    *sum += x;
                } else {
                    *sum -= x;
                }
            }
        }
        let [mean, limited] = sums.map(|x| x / mesh.cells()[i].volume);
        if !mean.is_finite() || !limited.is_finite() {
            return Err(FitError3::NonFinite);
        }
        Ok([gradients(i).0, mean, limited])
    })
    .into_iter()
    .collect()
}

impl IndependentDivergence3 {
    pub(crate) fn from_rows(rows: Vec<[f64; 3]>) -> Self {
        let column = |k: usize| rows.iter().map(|row| row[k]).collect();
        Self {
            cell_ls: column(0),
            face_mean: column(1),
            face_limited: column(2),
        }
    }
}
