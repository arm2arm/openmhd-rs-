//! Shared cubic Stokes map for smooth motion and one-sided Cartesian departures.
use super::{
    CubicFaceMoments3, cross, row::Row, scatter, shared_face::validate_face_covariance,
    shared_face_motion::basis_rate, sub,
};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, CubicCartesianDeparture3, DepartureSide3, GeometryEpoch3,
        PrescribedCubicPolygonRates3, PrescribedPolygonRates3, SupportedGeometry3, Tensor3, Vec3,
        fit::{CUBIC_TERMS3, FitError3},
        operator_mesh::{MeshFit3, MetricRadius3, MetricSupport3, OperatorMesh3},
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
    departure_side: Option<DepartureSide3>,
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

fn add_owner_trace(
    weights: &mut BTreeMap<usize, [f64; 2]>,
    fit: &MeshFit3,
    basis: [f64; 20],
    derivatives: impl IntoIterator<Item = f64>,
) {
    let baseline = fit.owners[0];
    weights.entry(baseline).or_default()[0] += 0.5;
    for (column, (&owner, rate)) in fit.owners.iter().zip(derivatives).enumerate() {
        if owner == baseline {
            continue;
        }
        let value: f64 = fit
            .fit
            .coefficients()
            .iter()
            .zip(basis)
            .map(|(term, basis)| term[column] * basis)
            .sum();
        for (k, increment) in [0.5 * value, 0.5 * rate].into_iter().enumerate() {
            weights.entry(owner).or_default()[k] += increment;
            weights.entry(baseline).or_default()[k] -= increment;
        }
    }
}

impl MovingCubicFaceCurl3 {
    pub const POLICY: &'static str = "periodic-shared-face-cubic-curl-v1";

    /// Build the cubic trace and its tangent on one supported periodic epoch.
    pub fn assemble(
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        radius: MetricRadius3,
    ) -> Result<Self, FitError3> {
        Self::assemble_side(geometry, motion, radius, None)
    }

    /// Build the one-sided derivative including the faces born in the
    /// adjacent open interval, using their signed oriented moment rates.
    pub fn assemble_cartesian_departure(
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        departure: &CubicCartesianDeparture3,
        radius: MetricRadius3,
    ) -> Result<Self, FitError3> {
        Self::assemble_side(geometry, motion, radius, Some(departure))
    }

    fn assemble_side(
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
        radius: MetricRadius3,
        departure: Option<&CubicCartesianDeparture3>,
    ) -> Result<Self, FitError3> {
        let g = geometry.geometry();
        let polygon = motion.polygon();
        let rates = polygon.cells_and_faces();
        let side = departure.map(CubicCartesianDeparture3::side);
        if polygon.epoch() != g.epoch()
            || polygon.departure_side() != side
            || departure.is_some_and(|d| {
                d.motion().epoch() != g.epoch()
                    || d.motion().trajectory_digest() != rates.trajectory_digest()
            })
        {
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
        let mut faces = parallel::map(mesh.faces().len(), |j| -> Result<_, FitError3> {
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
                covariance: g.faces()[j]
                    .covariance()
                    .map_err(|_| FitError3::InvalidSample)?,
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
                add_owner_trace(&mut weights, fit, b, dw);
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
        .collect::<Vec<_>>();
        if let Some(departure) = departure {
            for birth in departure
                .faces()
                .values()
                .filter(|f| !f.positive_at_epoch && f.left != f.right)
            {
                let surface_rate = birth.rates[0];
                // At a zero-area birth all oriented rate moments are parallel.
                // Choose their largest component to normalize without a squared norm.
                let axis = (0..3)
                    .max_by(|&i, &j| surface_rate[i].abs().total_cmp(&surface_rate[j].abs()))
                    .unwrap();
                if surface_rate[axis] == 0. {
                    return Err(FitError3::InvalidSample);
                }
                let left = g.cells()[birth.left].centroid_offset;
                let right = std::array::from_fn(|k| {
                    birth.generator_displacement[k] + g.cells()[birth.right].centroid_offset[k]
                });
                let mut weights = BTreeMap::new();
                for (i, center) in [(birth.left, left), (birth.right, right)] {
                    let basis = birth
                        .translated_basis_rates(center)
                        .map(|moment| moment[axis] / surface_rate[axis]);
                    add_owner_trace(&mut weights, &fits[i], basis, std::iter::repeat(0.));
                }
                if weights.values().flatten().any(|w| !w.is_finite()) {
                    return Err(FitError3::NonFinite);
                }
                faces.push(FaceRow {
                    left: birth.left,
                    right: birth.right,
                    surface: [0.; 3],
                    surface_rate,
                    weights: weights.into_iter().collect(),
                });
            }
        }
        Ok(Self {
            epoch: g.epoch(),
            trajectory: rates.trajectory_digest(),
            departure_side: side,
            cells,
            faces,
        })
    }

    fn check_motion(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
    ) -> Result<(), FitError3> {
        if geometry.geometry().epoch() != self.epoch
            || motion.epoch() != self.epoch
            || motion.cells_and_faces().trajectory_digest() != self.trajectory
            || motion.departure_side() != self.departure_side
        {
            return Err(FitError3::MotionMismatch);
        }
        Ok(())
    }

    fn check(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        input: &[Vec3],
    ) -> Result<(), FitError3> {
        self.check_motion(geometry, motion)?;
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
        self.evaluate::<true>(geometry, motion.polygon(), samples)
    }

    /// Follow the face order and the interpolation arithmetic of
    /// evaluate::<false>, restricted to locally requested cells.
    pub(crate) fn partial_field(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        ids: &[usize],
        slots: &[usize],
        rows: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check_motion(geometry, motion)?;
        let mut local = vec![None; self.cells.len()];
        for (k, &i) in ids.iter().enumerate() {
            local[i] = Some(k);
        }
        let mut field = vec![[0.; 3]; ids.len()];
        for f in &self.faces {
            if local[f.left].is_none() && local[f.right].is_none() {
                continue;
            }
            let mut flux = [0.; 3];
            if f.surface != [0.; 3] {
                let mut a = [0.; 3];
                for &(j, [w, _]) in &f.weights {
                    let sample = rows.get(slots[j]).ok_or(FitError3::InvalidSample)?;
                    for (v, &x) in a.iter_mut().zip(sample) {
                        *v += w * x;
                    }
                }
                flux = cross(f.surface, a);
            }
            for (k, x) in flux.into_iter().enumerate() {
                if let Some(i) = local[f.left] {
                    field[i][k] += x;
                }
                if let Some(i) = local[f.right] {
                    field[i][k] -= x;
                }
            }
        }
        for (v, &i) in field.iter_mut().zip(ids) {
            *v = v.map(|x| x / self.cells[i].0);
        }
        if field.iter().flatten().all(|v| v.is_finite()) {
            Ok(field)
        } else {
            Err(FitError3::NonFinite)
        }
    }
    pub(crate) fn apply_field(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        samples: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        Ok(self.evaluate::<false>(geometry, motion, samples)?.field)
    }

    pub(crate) fn apply_rate(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        samples: &[Vec3],
    ) -> Result<Vec<Vec3>, FitError3> {
        Ok(self
            .evaluate::<true>(geometry, motion, samples)?
            .fixed_sample_rate)
    }

    fn evaluate<const RATE: bool>(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedPolygonRates3,
        samples: &[Vec3],
    ) -> Result<CubicCurlEvaluation3, FitError3> {
        self.check(geometry, motion, samples)?;
        let mut field = vec![[0.; 3]; self.cells.len()];
        let mut rate = if RATE {
            vec![[0.; 3]; self.cells.len()]
        } else {
            Vec::new()
        };
        let batch = NonZeroUsize::new(parallel::team_size().saturating_mul(4)).unwrap();
        parallel::visit_ordered(
            self.faces.len(),
            batch,
            NonZeroUsize::MIN,
            |i| {
                let f = &self.faces[i];
                if !RATE && f.surface == [0.; 3] {
                    return ([0.; 3], [0.; 3]);
                }
                let [mut a, mut da] = [[0.; 3]; 2];
                for &(j, [w, dw]) in &f.weights {
                    for (k, x) in samples[j].into_iter().enumerate() {
                        a[k] += w * x;
                        if RATE {
                            da[k] += dw * x;
                        }
                    }
                }
                let flux = cross(f.surface, a);
                let tangent = if RATE {
                    let tangent = cross(f.surface_rate, a);
                    let shift = cross(f.surface, da);
                    std::array::from_fn(|k| tangent[k] + shift[k])
                } else {
                    [0.; 3]
                };
                (flux, tangent)
            },
            |i, (flux, tangent)| {
                let f = &self.faces[i];
                for (k, (b, db)) in flux.into_iter().zip(tangent).enumerate() {
                    field[f.left][k] += b;
                    field[f.right][k] -= b;
                    if RATE {
                        rate[f.left][k] += db;
                        rate[f.right][k] -= db;
                    }
                }
                Ok::<_, FitError3>(())
            },
        )?;
        for (i, (fluctuation, &(volume, dilation))) in field.iter_mut().zip(&self.cells).enumerate()
        {
            for (k, b) in fluctuation.iter_mut().enumerate() {
                *b /= volume;
                if RATE {
                    let db = &mut rate[i][k];
                    *db = *db / volume - dilation * *b;
                }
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

    fn static_incidences(&self) -> Vec<Vec<(usize, f64)>> {
        let mut incidences = vec![Vec::new(); self.cells.len()];
        for (j, f) in self.faces.iter().enumerate() {
            if f.surface != [0.; 3] {
                incidences[f.left].push((j, 1.));
                incidences[f.right].push((j, -1.));
            }
        }
        incidences
    }

    fn static_row(&self, incidents: &[(usize, f64)]) -> BTreeMap<usize, Vec3> {
        let mut blocks = BTreeMap::<usize, Vec3>::new();
        for &(j, sign) in incidents {
            let f = &self.faces[j];
            for &(owner, [w, _]) in &f.weights {
                for (g, n) in blocks.entry(owner).or_default().iter_mut().zip(f.surface) {
                    *g += sign * n * w;
                }
            }
        }
        blocks
    }

    /// Unnormalized real-owner rows with all incident face terms coalesced.
    pub(crate) fn static_rows(&self) -> Vec<Row<Vec3>> {
        let incidences = self.static_incidences();
        parallel::map(self.cells.len(), |i| self.static_row(&incidences[i]).into())
    }

    /// Diagonal of the volume-weighted static Gram operator C^T V C.
    pub fn gram_diagonal(
        &self,
        geometry: &SupportedGeometry3,
        motion: &PrescribedCubicPolygonRates3,
    ) -> Result<Vec<Vec3>, FitError3> {
        self.check_motion(geometry, motion.polygon())?;
        let incidences = self.static_incidences();
        scatter::local(self.cells.len(), self.cells.len(), |i| {
            let volume = self.cells[i].0;
            Ok(self
                .static_row(&incidences[i])
                .into_iter()
                .map(|(owner, g)| {
                    let diagonal = std::array::from_fn(|k| {
                        (g[(k + 1) % 3].powi(2) + g[(k + 2) % 3].powi(2)) / volume
                    });
                    (owner, diagonal)
                })
                .collect())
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
        self.check(geometry, motion.polygon(), field_dual)?;
        self.check(geometry, motion.polygon(), rate_dual)?;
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
