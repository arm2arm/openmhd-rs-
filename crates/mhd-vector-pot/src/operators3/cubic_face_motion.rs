//! Shared cubic Stokes map and its derivative for smooth periodic motion.
use super::{
    CubicFaceMoments3, cross, scatter, shared_face::validate_face_covariance,
    shared_face_motion::basis_rate, sub,
};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, GeometryEpoch3, PrescribedCubicPolygonRates3, SupportedGeometry3, Tensor3, Vec3,
        fit::{CUBIC_TERMS3, FitError3},
        operator_mesh::{MetricRadius3, MetricSupport3, OperatorMesh3},
    },
};
use std::collections::BTreeMap;
use std::num::NonZeroUsize;

struct FaceRow {
    left: usize,
    right: usize,
    surface: Vec3,
    surface_rate: Vec3,
    // Both restored intercepts and all repeated images are coalesced by owner.
    weights: Vec<(usize, [f64; 2])>,
}

pub struct CubicCurlEvaluation3 {
    /// Volume-average magnetic fluctuation on each real owner.
    pub field: Vec<Vec3>,
    /// Geometry derivative of field with all real sample values held fixed.
    pub fixed_sample_rate: Vec<Vec3>,
}

pub struct MovingCubicFaceCurl3 {
    epoch: GeometryEpoch3,
    trajectory: [u8; 32],
    // Cell volume and its logarithmic derivative, in the sample order.
    cells: Vec<(f64, f64)>,
    faces: Vec<FaceRow>,
}

fn cubic_basis_rate(
    moment: &CubicFaceMoments3,
    delta: Vec3,
    velocity: Vec3,
    covariance_rate: &Tensor3,
    third_rate: [f64; 10],
) -> [f64; 20] {
    let c = &moment.covariance;
    let mut rate = [0.; 20];
    rate[..10].copy_from_slice(&basis_rate(delta, velocity, covariance_rate));
    for (out, ([i, j, k], dm)) in rate[10..]
        .iter_mut()
        .zip(CUBIC_TERMS3.into_iter().zip(third_rate))
    {
        let [x, y, z] = [delta[i], delta[j], delta[k]];
        let [dx, dy, dz] = [velocity[i], velocity[j], velocity[k]];
        *out = dx * y * z
            + x * dy * z
            + x * y * dz
            + dx * c[j][k]
            + x * covariance_rate[j][k]
            + dy * c[i][k]
            + y * covariance_rate[i][k]
            + dz * c[i][j]
            + z * covariance_rate[i][j]
            + dm;
    }
    rate
}

impl MovingCubicFaceCurl3 {
    /// Build the cubic trace and its tangent on one supported periodic epoch.
    pub fn assemble(
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        radius: MetricRadius3,
    ) -> Result<Self, FitError3> {
        let g = geometry.geometry();
        let polygon = motion.polygon();
        let rates = polygon.cells_and_faces();
        if polygon.epoch() != g.epoch() {
            return Err(FitError3::MotionMismatch);
        }
        let mesh = OperatorMesh3::from_validated(g)?;
        if mesh.domain().boundary != Boundary3::Periodic {
            return Err(FitError3::UnsupportedBoundary);
        }
        let cell_motion = (0..mesh.cells().len())
            .map(|i| {
                let handle = g.cell_ref(i).map_err(|_| FitError3::InvalidSample)?;
                rates
                    .cell(handle)
                    .copied()
                    .map_err(|_| FitError3::MotionMismatch)
            })
            .collect::<Result<Vec<_>, _>>()?;
        let cells: Vec<_> = mesh
            .cells()
            .iter()
            .zip(&cell_motion)
            .map(|(c, rate)| (c.volume, rate.volume_rate / c.volume))
            .collect();
        if cells.iter().any(|(_, dilation)| !dilation.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        let support = MetricSupport3::with_radius(&mesh, radius)?;
        let fits = parallel::map(cells.len(), |i| support.fit_cubic(i))
            .into_iter()
            .collect::<Result<Vec<_>, _>>()?;
        let relative = parallel::map(cells.len(), |i| {
            fits[i]
                .owners
                .iter()
                .map(|&j| {
                    sub(
                        cell_motion[j].centroid_velocity,
                        cell_motion[i].centroid_velocity,
                    )
                })
                .collect::<Vec<_>>()
        });
        let faces = parallel::map(mesh.faces().len(), |j| -> Result<_, FitError3> {
            let f = &mesh.faces()[j];
            let right = f.right.ok_or(FitError3::UnsupportedBoundary)?;
            if f.left == right {
                return Ok(None);
            }
            let handle = g.face_ref(j).map_err(|_| FitError3::InvalidSample)?;
            let fm = polygon
                .face(handle)
                .map_err(|_| FitError3::MotionMismatch)?;
            let cm = motion.face(handle).map_err(|_| FitError3::MotionMismatch)?;
            let moments = CubicFaceMoments3 {
                covariance: g.faces()[j].covariance,
                third: cm.third,
            };
            validate_face_covariance(&moments.covariance, f)?;
            moments.validate_third(f.normal)?;
            let mut weights = BTreeMap::<usize, [f64; 2]>::new();
            for (i, center) in [
                (f.left, mesh.cells()[f.left].centroid),
                (right, mesh.lifted(right, f.right_image)),
            ] {
                let fit = &fits[i];
                let d = sub(f.centroid, center);
                let b = moments.basis(d);
                let db = cubic_basis_rate(
                    &moments,
                    d,
                    sub(fm.centroid_velocity, cell_motion[i].centroid_velocity),
                    &fm.covariance_rate,
                    cm.third_rate,
                );
                let dw = fit
                    .fit
                    .cubic_evaluation_weight_rate(&relative[i], cells[i].1, b, db)?;
                let baseline = fit.owners[0];
                weights.entry(baseline).or_default()[0] += 0.5;
                for (column, (&owner, rate)) in fit.owners.iter().zip(dw).enumerate() {
                    if owner == baseline {
                        continue;
                    }
                    let value: f64 = fit
                        .fit
                        .coefficients()
                        .iter()
                        .zip(b)
                        .map(|(term, basis)| term[column] * basis)
                        .sum();
                    for (k, increment) in [0.5 * value, 0.5 * rate].into_iter().enumerate() {
                        weights.entry(owner).or_default()[k] += increment;
                        weights.entry(baseline).or_default()[k] -= increment;
                    }
                }
            }
            if weights.values().flatten().any(|x| !x.is_finite()) {
                return Err(FitError3::NonFinite);
            }
            Ok(Some(FaceRow {
                left: f.left,
                right,
                surface: f.normal.map(|n| n * f.area),
                surface_rate: fm.area_vector_rate,
                weights: weights.into_iter().collect(),
            }))
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?
        .into_iter()
        .flatten()
        .collect();
        Ok(Self {
            epoch: g.epoch(),
            trajectory: rates.trajectory_digest(),
            cells,
            faces,
        })
    }

    fn check(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        input: &[Vec3],
    ) -> Result<(), FitError3> {
        let m = motion.polygon();
        if geometry.geometry().epoch() != self.epoch
            || m.epoch() != self.epoch
            || m.cells_and_faces().trajectory_digest() != self.trajectory
        {
            return Err(FitError3::MotionMismatch);
        }
        if input.len() != self.cells.len() || input.iter().flatten().any(|v| !v.is_finite()) {
            return Err(FitError3::InvalidSample);
        }
        Ok(())
    }

    pub fn apply(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        samples: &[Vec3],
    ) -> Result<CubicCurlEvaluation3, FitError3> {
        self.check(geometry, motion, samples)?;
        let mut field = vec![[0.; 3]; self.cells.len()];
        let mut rate = vec![[0.; 3]; self.cells.len()];
        let batch = NonZeroUsize::new(parallel::team_size().saturating_mul(4)).unwrap();
        parallel::visit_ordered(
            self.faces.len(),
            batch,
            NonZeroUsize::MIN,
            |i| {
                let f = &self.faces[i];
                let [mut a, mut da] = [[0.; 3]; 2];
                for &(j, [w, dw]) in &f.weights {
                    for (k, x) in samples[j].into_iter().enumerate() {
                        a[k] += w * x;
                        da[k] += dw * x;
                    }
                }
                let flux = cross(f.surface, a);
                let tangent = cross(f.surface_rate, a);
                let shift = cross(f.surface, da);
                let tangent: Vec3 = std::array::from_fn(|k| tangent[k] + shift[k]);
                (flux, tangent)
            },
            |i, (flux, tangent)| {
                let f = &self.faces[i];
                for (k, (b, db)) in flux.into_iter().zip(tangent).enumerate() {
                    field[f.left][k] += b;
                    field[f.right][k] -= b;
                    rate[f.left][k] += db;
                    rate[f.right][k] -= db;
                }
                Ok::<_, FitError3>(())
            },
        )?;
        for ((fluctuation, tangent), &(volume, dilation)) in
            field.iter_mut().zip(&mut rate).zip(&self.cells)
        {
            for (b, db) in fluctuation.iter_mut().zip(tangent) {
                *b /= volume;
                *db = *db / volume - dilation * *b;
            }
        }
        if field.iter().chain(&rate).flatten().any(|x| !x.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(CubicCurlEvaluation3 {
            field,
            fixed_sample_rate: rate,
        })
    }

    /// Euclidean transpose of the pair (C, Cdot), acting on one dual per output.
    pub fn transpose(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        field_dual: &[Vec3],
        rate_dual: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check(geometry, motion, field_dual)?;
        self.check(geometry, motion, rate_dual)?;
        let adjusted = |i: usize| {
            let (volume, dilation) = self.cells[i];
            std::array::from_fn(|k| (field_dual[i][k] - dilation * rate_dual[i][k]) / volume)
        };
        let scaled_rate = |i: usize| rate_dual[i].map(|v| v / self.cells[i].0);
        scatter::local(self.cells.len(), self.faces.len(), |i| {
            let f = &self.faces[i];
            let b = sub(adjusted(f.left), adjusted(f.right));
            let db = sub(scaled_rate(f.left), scaled_rate(f.right));
            let value = cross(b, f.surface);
            let extra = cross(db, f.surface_rate);
            let derivative = cross(db, f.surface);
            Ok(f.weights
                .iter()
                .map(|&(owner, [w, dw])| {
                    let contribution =
                        std::array::from_fn(|k| w * (value[k] + extra[k]) + dw * derivative[k]);
                    (owner, contribution)
                })
                .collect())
        })
    }
}
