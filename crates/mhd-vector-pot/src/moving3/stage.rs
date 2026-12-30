//! Spatial reconstruction and the two reevaluated right-hand sides (S1–S10).
pub(super) mod distributed;
mod divided;
pub(super) mod linear;
mod owner_slopes;
pub(super) mod routing;
pub(super) mod stencil;
#[cfg(test)]
pub(super) mod tube;
mod wave;
use super::*;
use crate::auxiliary3::{SmoothVelocity3, VelocitySample3};
use mhd_core::{FaceCompletion, Primitive, cross, riemann_with_pressure_blend};
use moving_mesh::parallel::{self, peers};
use moving_mesh::three_d::fit::{
    CellAverageFit3, CellAveragePolynomial3, FitOrder3, PointFit3, SampleKey3, StencilSample3,
};
use moving_mesh::three_d::operator_mesh::{MeshFit3, OperatorMesh3};
use std::{ops::Range, sync::OnceLock};

const STAGE_BATCH: NonZeroUsize = NonZeroUsize::new(4096).unwrap();
const STAGE_GRAIN: NonZeroUsize = NonZeroUsize::new(32).unwrap();

struct FaceRateSample {
    electromotive: Vec3,
    magnetic: Vec3,
    max_speed: f64,
}

struct CellAverageFaceFit {
    fit: CellAverageFit3,
    owners: Vec<usize>,
}

type AverageFitted = std::result::Result<Box<CellAverageFaceFit>, String>;

pub(super) struct CellAverageFaceFits {
    fits: Vec<CellAverageFaceFit>,
    trace_ids: Option<Vec<usize>>,
    covariances: Vec<Tensor3>,
    compact: bool,
    /// Among peers, the fits this process has used.
    on_demand: Option<(Arc<SharedFaceCurl3>, Vec<OnceLock<AverageFitted>>)>,
    reconstruction: FaceReconstruction3,
}

struct CompactFaceTrace {
    polynomial: CellAveragePolynomial3<8>,
    wide_minus_compact: [[f64; 8]; 3],
}

enum CellAverageFaceTraces {
    Independent(Vec<CellAveragePolynomial3<8>>),
    WideCenter(Vec<CompactFaceTrace>),
}

/// Apply the same difference of face means to both compact traces.
fn with_wide_center(
    compact: [[f64; 8]; 2],
    offsets: [Vec3; 2],
    gradient_differences: [&[[f64; 8]; 3]; 2],
) -> [[f64; 8]; 2] {
    let change: [f64; 8] = std::array::from_fn(|k| {
        let [left, right] =
            std::array::from_fn(|i| dot(offsets[i], gradient_differences[i].map(|row| row[k])));
        0.5 * left + 0.5 * right
    });
    compact.map(|state| std::array::from_fn(|k| state[k] + change[k]))
}

impl CellAverageFaceTraces {
    fn pair(
        &self,
        [left, right]: [usize; 2],
        offsets: [Vec3; 2],
        covariance: Tensor3,
    ) -> Result<[[f64; 8]; 2]> {
        match self {
            Self::Independent(poly) => Ok([
                poly[left].average(offsets[0], covariance)?,
                poly[right].average(offsets[1], covariance)?,
            ]),
            Self::WideCenter(trace) => Ok(with_wide_center(
                [
                    trace[left].polynomial.average(offsets[0], covariance)?,
                    trace[right].polynomial.average(offsets[1], covariance)?,
                ],
                offsets,
                [
                    &trace[left].wide_minus_compact,
                    &trace[right].wide_minus_compact,
                ],
            )),
        }
    }
}

impl CellAverageFaceFit {
    fn build(stencils: &SharedFaceCurl3, covariance: &[Tensor3], i: usize) -> Result<Self> {
        let stencil = stencils.fit(i)?;
        let (owners, rows): (Vec<_>, Vec<_>) = stencil
            .owners
            .iter()
            .copied()
            .zip(stencil.fit.samples())
            // The metric fit includes the central row. Periodic self
            // images have nonzero displacement and remain in the fit.
            .filter(|&(owner, row)| owner != i || row.displacement != [0.; 3])
            .map(|(owner, row)| (owner, (row.displacement, covariance[owner])))
            .unzip();
        let cell = stencils.mesh().cell_at(i);
        let fit = CellAverageFit3::build(cell.volume, covariance[i], &rows).map_err(|error| {
            format!("cell {} average reconstruction: {error}", cell.id.entity())
        })?;
        Ok(Self { fit, owners })
    }
}

impl CellAverageFaceFits {
    pub(super) fn build(
        g: &ValidatedGeometry3,
        stencils: &Arc<SharedFaceCurl3>,
        reconstruction: FaceReconstruction3,
        trace_ids: Option<Vec<usize>>,
    ) -> Result<Self> {
        let covariance: Vec<_> = g
            .cells()
            .iter()
            .map(|cell| {
                cell.central_second_moment()
                    .map(|moment| moment.map(|row| row.map(|v| v / cell.volume)))
            })
            .collect::<std::result::Result<_, _>>()?;
        if trace_ids.as_ref().is_some_and(|ids| {
            ids.windows(2).any(|p| p[0] >= p[1])
                || ids.last().is_some_and(|&i| i >= g.cells().len())
        }) {
            return Err("invalid assembly trace order".into());
        }
        let on_demand = (trace_ids.is_none() && stencils.on_demand()).then(|| {
            let cells = (0..g.cells().len()).map(|_| OnceLock::new());
            (Arc::clone(stencils), cells.collect())
        });
        let count = trace_ids.as_ref().map_or(g.cells().len(), Vec::len);
        let count = if on_demand.is_some() { 0 } else { count };
        let fits = parallel::map(count, |k| -> Result<_> {
            let i = trace_ids.as_ref().map_or(k, |ids| ids[k]);
            CellAverageFaceFit::build(stencils, &covariance, i)
        })
        .into_iter()
        .collect::<Result<_>>()?;
        let compact = matches!(
            reconstruction,
            FaceReconstruction3::CompactCellAverages
                | FaceReconstruction3::CompactCellAveragesHlld
                | FaceReconstruction3::ProductHlld
                | FaceReconstruction3::CartesianAdaptiveHlld
                | FaceReconstruction3::CartesianColdHlld
                | FaceReconstruction3::CartesianResolvedHlld
                | FaceReconstruction3::CartesianGuideHlld
                | FaceReconstruction3::CartesianSlipHlld
                | FaceReconstruction3::CartesianCenteredHlld
                | FaceReconstruction3::CartesianDriftHlld
                | FaceReconstruction3::BlendedCellAverages
                | FaceReconstruction3::WideCenterCompactJump
        );
        Ok(Self {
            fits,
            trace_ids,
            covariances: covariance,
            compact,
            on_demand,
            reconstruction,
        })
    }

    pub(super) fn len(&self) -> usize {
        let cells = self.on_demand.as_ref().map(|(_, cells)| cells.len());
        cells.unwrap_or(self.fits.len())
    }

    /// The fit of cell `i`, the entry `k` of the traces.
    fn fit(&self, i: usize, k: usize) -> Result<&CellAverageFaceFit> {
        if let Some((op, cells)) = &self.on_demand {
            let fitted = cells[i].get_or_init(|| {
                let fit = CellAverageFaceFit::build(op, &self.covariances, i);
                fit.map(Box::new).map_err(|e| e.to_string())
            });
            return fitted.as_deref().map_err(|e| e.clone().into());
        }
        Ok(&self.fits[if self.trace_ids.is_some() { k } else { i }])
    }

    /// The traces of the cells `only`, or of all in the stencil.
    fn reconstruct(
        &self,
        owner_fits: &LinearFits,
        averages: &stencil::Rows<'_, [f64; 8]>,
        only: Option<&[usize]>,
    ) -> Result<CellAverageFaceTraces> {
        let count = only.map_or_else(
            || stencil::trace_count(averages.1, owner_fits.len()),
            <[usize]>::len,
        );
        let trace_id = |k| only.map_or_else(|| stencil::trace_id(averages.1, k), |ids| ids[k]);
        if self
            .trace_ids
            .as_ref()
            .is_some_and(|ids| !ids.iter().copied().eq((0..count).map(trace_id)))
        {
            return Err("gas fit does not match local face endpoints".into());
        }
        let wide_polynomial = |i: usize, k: usize| {
            let wide = self.fit(i, k)?;
            let values = wide.owners.iter().map(|&j| averages[j]).collect::<Vec<_>>();
            Ok::<_, Box<dyn std::error::Error + Send + Sync>>(
                wide.fit.reconstruct(averages[i], &values)?,
            )
        };
        let refit_samples = |linear: &MeshFit3, covariance: &[Tensor3]| {
            linear
                .owners
                .iter()
                .map(|&j| (averages[j], covariance[j]))
                .collect::<Vec<_>>()
        };
        if self.reconstruction == FaceReconstruction3::WideCenterCompactJump {
            let covariance = &self.covariances;
            let traces = parallel::map(count, |k| -> Result<_> {
                let i = trace_id(k);
                let mut polynomial = wide_polynomial(i, k)?;
                let linear = &owner_fits.fit(i)?.linear;
                let samples = refit_samples(linear, covariance);
                let wide_minus_compact =
                    polynomial.refit_gradient_with_difference(&linear.fit, &samples)?;
                Ok(CompactFaceTrace {
                    polynomial,
                    wide_minus_compact,
                })
            })
            .into_iter()
            .collect::<Result<_>>()?;
            return Ok(CellAverageFaceTraces::WideCenter(traces));
        }
        let independent = parallel::map(count, |k| -> Result<_> {
            let i = trace_id(k);
            let mut poly = wide_polynomial(i, k)?;
            if self.compact {
                let linear = &owner_fits.fit(i)?.linear;
                let samples = refit_samples(linear, &self.covariances);
                if self.reconstruction == FaceReconstruction3::BlendedCellAverages {
                    poly.average_refitted_gradient(&linear.fit, &samples)?;
                } else {
                    poly.refit_gradient(&linear.fit, &samples)?;
                }
            }
            Ok(poly)
        })
        .into_iter()
        .collect::<Result<_>>()?;
        Ok(CellAverageFaceTraces::Independent(independent))
    }
}

pub(super) struct CellFits {
    linear: MeshFit3,
    faces: PointFit3,
    /// Face index and incidence orientation in the sample order of the scalar fit.
    samples: Vec<(usize, bool)>,
}

struct FaceDonor {
    owner: usize,
    peer: usize,
    offset: Vec3,
    peer_offset: Vec3,
    chord: Vec3,
}

fn side(mesh: &OperatorMesh3, i: usize, j: usize, forward: bool) -> (usize, Vec3, Vec3) {
    let f = &mesh.face_at(j);
    let right = f.right.expect("periodic operator");
    let (dl, dr) = (
        sub(f.centroid, mesh.cell_at(f.left).centroid),
        sub(f.centroid, mesh.lifted(right, f.right_image)),
    );
    if forward {
        debug_assert_eq!(i, f.left);
        (right, dl, dr)
    } else {
        debug_assert_eq!(i, right);
        (f.left, dr, dl)
    }
}

impl CellFits {
    /// Recover the face-neighbour slope after subtracting the curvature of
    /// the wider potential fit. Each ring gathers its own owner/image rows.
    pub(super) fn compact_donor_slopes(&self, wide: &MeshFit3, a: &[Vec3]) -> Result<[Vec3; 3]> {
        let mut slopes = [[0.; 3]; 3];
        for (k, slope) in slopes.iter_mut().enumerate() {
            let sample = |fit: &MeshFit3| fit.owners.iter().map(|&j| a[j][k]).collect::<Vec<_>>();
            let hessian = wide
                .fit
                .apply(&sample(wide))?
                .hessian
                .ok_or("compact donor requires a quadratic curvature fit")?;
            *slope =
                crate::operators3::compact_slope(&self.linear.fit, &sample(&self.linear), hessian)?;
        }
        Ok(slopes)
    }

    pub(super) fn compact_donor_jet(&self, wide: &MeshFit3, a: &[Vec3]) -> Result<PotentialJet> {
        let mut jet = PotentialJet::fit(wide, a)?;
        for (k, (gradient, hessian)) in jet.gradient.iter_mut().zip(jet.hessian).enumerate() {
            let samples: Vec<_> = self.linear.owners.iter().map(|&j| a[j][k]).collect();
            *gradient = crate::operators3::compact_slope(&self.linear.fit, &samples, hessian)?;
        }
        Ok(jet)
    }

    pub(super) fn build(mesh: &OperatorMesh3, i: usize) -> Result<Self> {
        let mut samples = Vec::new();
        for &(j, forward) in mesh.incidences(i) {
            let f = &mesh.face_at(j);
            let (peer, displacement, _) = side(mesh, i, j, forward);
            let image = if forward {
                f.right_image
            } else {
                f.right_image.checked_neg()?
            };
            samples.push((
                StencilSample3 {
                    key: SampleKey3 {
                        owner: mesh.cell_at(peer).id,
                        image,
                    },
                    displacement,
                    face_area: Some(f.area),
                },
                (j, forward),
            ));
        }
        samples.sort_by_key(|(s, _)| s.key);
        let (rows, samples) = samples.into_iter().unzip();
        Ok(Self {
            linear: mesh.fit(i, FitOrder3::Linear)?,
            faces: PointFit3::build(FitOrder3::Linear, mesh.cell_at(i).volume, rows)?,
            samples,
        })
    }
    /// S6 evaluates one donor in the face chart. Both the prescribed-flow and
    /// gas-coupled paths use the same face order, limiter and derivative.
    pub(super) fn potential_transport(
        &self,
        mesh: &OperatorMesh3,
        i: usize,
        relative: Vec3,
        a: &(impl std::ops::Index<usize, Output = Vec3> + ?Sized),
        a_lim: &(impl std::ops::Index<usize, Output = [Vec3; 3]> + ?Sized),
    ) -> Result<Vec3> {
        self.fit_face_transport(mesh, i, relative, |donor, _| {
            std::array::from_fn(|k| {
                (a[donor.owner][k] + dot(a_lim[donor.owner][k], donor.offset)) - a[i][k]
            })
        })
    }

    pub(super) fn directional_potential_transport(
        &self,
        mesh: &OperatorMesh3,
        i: usize,
        relative: Vec3,
        a: &(impl std::ops::Index<usize, Output = Vec3> + ?Sized),
        limited: &(impl std::ops::Index<usize, Output = [Vec3; 3]> + ?Sized),
    ) -> Result<Vec3> {
        let weights = self.directional_weights(relative);
        let mut transport = [0.; 3];
        for (&(j, forward), w) in self.samples.iter().zip(weights) {
            let (other, d, d_other) = side(mesh, i, j, forward);
            let (owner, offset) = if w < 0. { (i, d) } else { (other, d_other) };
            for (k, rate) in transport.iter_mut().enumerate() {
                let trace = (a[owner][k] - a[i][k]) + dot(limited[owner][k], offset);
                *rate += w * trace;
            }
        }
        if transport.iter().any(|x| !x.is_finite()) {
            return Err("nonfinite directional potential transport".into());
        }
        Ok(transport)
    }

    pub(super) fn linear_donor_observations(
        &self,
        mesh: &OperatorMesh3,
        geometry: &ValidatedGeometry3,
        i: usize,
        relative: Vec3,
        a: &[Vec3],
        limited: &[[Vec3; 3]],
    ) -> Vec<PotentialDonorObservation3> {
        self.samples
            .iter()
            .zip(self.directional_weights(relative))
            .map(|(&(j, forward), w)| {
                let (other, d, d_other) = side(mesh, i, j, forward);
                PotentialDonorObservation3 {
                    owner: mesh.cell_at(i).id,
                    face: geometry.face_key_at(j),
                    forward,
                    centroid_contraction: dot(relative, d),
                    rate_weight: w,
                    neighbour_minus_owner: std::array::from_fn(|k| {
                        (a[other][k] - a[i][k])
                            + (dot(limited[other][k], d_other) - dot(limited[i][k], d))
                    }),
                }
            })
            .collect()
    }

    /// Evaluate a quadratic donor at the face centroid and remove the
    /// receiver's Taylor curvature before the linear face fit.
    pub(super) fn quadratic_potential_transport(
        &self,
        mesh: &OperatorMesh3,
        i: usize,
        relative: Vec3,
        a: &[Vec3],
        jets: &[PotentialJet],
        sampling: FacePotential,
    ) -> Result<Vec3> {
        let downstream_weight = match sampling {
            FacePotential::Quadratic => 0.,
            FacePotential::CompactPoint { downstream_weight } => downstream_weight,
        };
        self.fit_face_transport(mesh, i, relative, |donor, receiver_offset| {
            std::array::from_fn(|k| {
                let jump = a[donor.peer][k] - a[donor.owner][k];
                let up = &jets[donor.owner];
                let upwind = (a[donor.owner][k] - a[i][k])
                    + sampling.increment(up, k, donor.offset, donor.chord, jump);
                let face = if downstream_weight > 0. {
                    let down = &jets[donor.peer];
                    let downstream = (a[donor.peer][k] - a[i][k])
                        + sampling.increment(
                            down,
                            k,
                            donor.peer_offset,
                            donor.chord.map(|v| -v),
                            -jump,
                        );
                    // The profile supplies the smooth weight. Either limiter can
                    // shift the sample back toward upwind.
                    let weight = downstream_weight * up.jump_scale[k].min(down.jump_scale[k]);
                    upwind + weight * (downstream - upwind)
                } else {
                    upwind
                };
                face - sampling.receiver_curvature(&jets[i], k, receiver_offset, donor.chord)
            })
        })
    }

    fn fit_face_transport(
        &self,
        mesh: &OperatorMesh3,
        i: usize,
        relative: Vec3,
        sample: impl Fn(FaceDonor, Vec3) -> Vec3,
    ) -> Result<Vec3> {
        let mut values = Vec::with_capacity(self.samples.len());
        for &(j, forward) in &self.samples {
            let (other, dx, dx_other) = side(mesh, i, j, forward);
            let donor = if dot(relative, dx) < 0. {
                FaceDonor {
                    owner: i,
                    peer: other,
                    offset: dx,
                    peer_offset: dx_other,
                    chord: sub(dx, dx_other),
                }
            } else {
                FaceDonor {
                    owner: other,
                    peer: i,
                    offset: dx_other,
                    peer_offset: dx,
                    chord: sub(dx_other, dx),
                }
            };
            values.push(sample(donor, dx));
        }
        let mut transport = [0.; 3];
        for (k, rate) in transport.iter_mut().enumerate() {
            let samples: Vec<_> = values.iter().map(|row| row[k]).collect();
            *rate = dot(relative, self.faces.apply(&samples)?.gradient);
        }
        Ok(transport)
    }

    fn directional_weights(&self, relative: Vec3) -> Vec<f64> {
        let coeff = self.faces.coefficients();
        let mut weights: Vec<_> = (0..self.samples.len())
            .map(|j| dot(relative, [coeff[1][j], coeff[2][j], coeff[3][j]]))
            .collect();
        // The fit acts on sample differences from row zero. Use its actual
        // rate coefficient after multiplying out those differences.
        weights[0] = -weights[1..].iter().sum::<f64>();
        weights
    }

    pub(super) fn transport_time(&self, relative: Vec3) -> f64 {
        let weights = self.directional_weights(relative);
        1. / (weights[0].abs() + weights[1..].iter().map(|v| v.abs()).sum::<f64>())
    }
}

#[derive(Clone, Copy)]
pub(super) struct PotentialJet {
    gradient: [Vec3; 3],
    hessian: [Tensor3; 3],
    jump_scale: Vec3,
}

#[derive(Clone, Copy)]
pub(super) enum FacePotential {
    Quadratic,
    CompactPoint { downstream_weight: f64 },
}

impl FacePotential {
    pub(super) const LOW_DISSIPATION_POINT: Self = Self::CompactPoint {
        downstream_weight: 31. / 64.,
    };

    fn increment(self, jet: &PotentialJet, k: usize, offset: Vec3, chord: Vec3, jump: f64) -> f64 {
        let point = jet.increment(k, offset);
        match self {
            Self::Quadratic => point,
            Self::CompactPoint { .. } => {
                // Replace midpoint Taylor curvature with a compact directional
                // correction from the two centroid values and the donor slope.
                let remainder = jet.jump_scale[k] * jump - dot(jet.gradient[k], chord);
                point - 0.25 * jet.curvature(k, chord) + remainder / 6.
            }
        }
    }

    fn receiver_curvature(self, jet: &PotentialJet, k: usize, offset: Vec3, chord: Vec3) -> f64 {
        let point = jet.curvature(k, offset);
        match self {
            Self::Quadratic => point,
            Self::CompactPoint { .. } => point - jet.curvature(k, chord) / 12.,
        }
    }
}

impl PotentialJet {
    pub(super) fn fit(fit: &MeshFit3, values: &[Vec3]) -> Result<Self> {
        let mut result = Self {
            gradient: [[0.; 3]; 3],
            hessian: [[[0.; 3]; 3]; 3],
            jump_scale: [1.; 3],
        };
        for (k, (gradient, hessian)) in result
            .gradient
            .iter_mut()
            .zip(result.hessian.iter_mut())
            .enumerate()
        {
            let samples: Vec<_> = fit.owners.iter().map(|&j| values[j][k]).collect();
            let jet = fit.fit.apply(&samples)?;
            *gradient = jet.gradient;
            *hessian = jet
                .hessian
                .ok_or("quadratic face transport requires curvature")?;
        }
        Ok(result)
    }

    fn curvature(&self, k: usize, d: Vec3) -> f64 {
        0.5 * dot(d, self.hessian[k].map(|row| dot(row, d)))
    }

    fn increment(&self, k: usize, d: Vec3) -> f64 {
        dot(self.gradient[k], d) + self.curvature(k, d)
    }

    pub(super) fn limited(
        mesh: &OperatorMesh3,
        i: usize,
        values: &[Vec3],
        jets: &[Self],
        sampling: FacePotential,
    ) -> Self {
        let mut result = jets[i];
        let scale = limiter_scale(
            mesh,
            i,
            values,
            |owner, k| jets[owner].gradient[k],
            true,
            None,
            |peer, k, d, chord| {
                sampling.increment(&jets[i], k, d, chord, values[peer][k] - values[i][k])
            },
        );
        for (k, theta) in scale.into_iter().enumerate() {
            result.gradient[k] = result.gradient[k].map(|v| v * theta);
            result.hessian[k] = result.hessian[k].map(|row| row.map(|v| v * theta));
        }
        result.jump_scale = scale;
        result
    }

    pub(super) fn limited_face_jets(
        mesh: &OperatorMesh3,
        faces: &[CellFits],
        wide: &[MeshFit3],
        potential: &[Vec3],
        sampling: FacePotential,
    ) -> Result<Vec<Self>> {
        let fits = parallel::map(potential.len(), |i| match sampling {
            FacePotential::Quadratic => Self::fit(&wide[i], potential),
            FacePotential::CompactPoint { .. } => faces[i].compact_donor_jet(&wide[i], potential),
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        Ok(parallel::map(potential.len(), |i| {
            Self::limited(mesh, i, potential, &fits, sampling)
        }))
    }
}

#[derive(Clone, Copy)]
pub(super) struct RawPotentialRate3 {
    pub guide_cleaning: Vec3,
    pub electromotive: Vec3,
    pub distortion: Vec3,
    pub relative_velocity: Vec3,
    pub transport: Vec3,
}

impl RawPotentialRate3 {
    pub(super) fn combine(self, transport: Vec3) -> Vec3 {
        std::array::from_fn(|k| {
            self.guide_cleaning[k] + (self.electromotive[k] - self.distortion[k] + transport[k])
        })
    }
}

fn pack(q: Primitive) -> [f64; 8] {
    let [x, y, z] = q.velocity;
    let [bx, by, bz] = q.magnetic;
    [q.density, x, y, z, q.pressure, bx, by, bz]
}
fn primitive([density, x, y, z, pressure, bx, by, bz]: [f64; 8]) -> Primitive {
    Primitive {
        density,
        velocity: [x, y, z],
        pressure,
        magnetic: [bx, by, bz],
    }
}
pub(super) fn gradients<const N: usize>(
    fit: &MeshFit3,
    values: &(impl std::ops::Index<usize, Output = [f64; N]> + ?Sized),
) -> Result<[Vec3; N]> {
    let mut rows = [[0.; 3]; N];
    for (k, row) in rows.iter_mut().enumerate() {
        *row = fit
            .fit
            .apply(&fit.owners.iter().map(|&j| values[j][k]).collect::<Vec<_>>())?
            .gradient;
    }
    Ok(rows)
}
pub(super) fn limited<const N: usize>(
    mesh: &OperatorMesh3,
    i: usize,
    values: &[[f64; N]],
    grad: &[[Vec3; N]],
    smooth: bool,
) -> [Vec3; N] {
    limited_on_faces(mesh, i, values, grad, smooth, None)
}

pub(super) fn limited_on_faces<const N: usize>(
    mesh: &OperatorMesh3,
    i: usize,
    values: &(impl std::ops::Index<usize, Output = [f64; N]> + ?Sized),
    grad: &(impl std::ops::Index<usize, Output = [Vec3; N]> + ?Sized),
    smooth: bool,
    resolved: Option<&[bool]>,
) -> [Vec3; N] {
    let scale = limiter_scale(
        mesh,
        i,
        values,
        |owner, k| grad[owner][k],
        smooth,
        resolved,
        |_, k, d, _| dot(grad[i][k], d),
    );
    std::array::from_fn(|k| grad[i][k].map(|v| v * scale[k]))
}

/// The non-smooth gas limiter uses only the owner's raw slope and the
/// neighboring cell values. A high-order face only needs this calculation
/// when it blends towards a linear trace or rejects a reconstructed state.
fn fallback_slope<const N: usize>(
    mesh: &OperatorMesh3,
    owner: usize,
    fit: &MeshFit3,
    values: &(impl std::ops::Index<usize, Output = [f64; N]> + ?Sized),
    resolved: Option<&[bool]>,
) -> Result<[Vec3; N]> {
    let gradient = gradients(fit, values)?;
    let scale = limiter_scale(
        mesh,
        owner,
        values,
        |_, k| gradient[k],
        false,
        resolved,
        |_, k, d, _| dot(gradient[k], d),
    );
    Ok(std::array::from_fn(|k| gradient[k].map(|v| v * scale[k])))
}

fn limiter_scale<const N: usize>(
    mesh: &OperatorMesh3,
    i: usize,
    values: &(impl std::ops::Index<usize, Output = [f64; N]> + ?Sized),
    gradient: impl Fn(usize, usize) -> Vec3,
    smooth: bool,
    resolved: Option<&[bool]>,
    extrapolate: impl Fn(usize, usize, Vec3, Vec3) -> f64,
) -> [f64; N] {
    let mut low = [0.0_f64; N];
    let mut high = low;
    let mut concave = low;
    let mut convex = low;
    for &(face, forward) in mesh.incidences(i) {
        if resolved.is_some_and(|faces| !faces[face]) {
            continue;
        }
        let (peer, d, other) = side(mesh, i, face, forward);
        let offset = sub(d, other);
        for k in 0..N {
            let jump = values[peer][k] - values[i][k];
            low[k] = low[k].min(jump);
            high[k] = high[k].max(jump);
            if smooth {
                let a = jump - dot(gradient(i, k), offset);
                let b = dot(gradient(peer, k), offset) - jump;
                concave[k] = concave[k].max((-a).min(-b));
                convex[k] = convex[k].max(a.min(b));
            }
        }
    }
    let mut scale = [1.0_f64; N];
    for &(face, forward) in mesh.incidences(i) {
        if resolved.is_some_and(|faces| !faces[face]) {
            continue;
        }
        let (peer, d, other) = side(mesh, i, face, forward);
        let chord = sub(d, other);
        for (k, ratio) in scale.iter_mut().enumerate() {
            let extrap = extrapolate(peer, k, d, chord);
            if extrap > 0. {
                *ratio = ratio.min((high[k] + concave[k]) / extrap);
            }
            if extrap < 0. {
                *ratio = ratio.min((low[k] - convex[k]) / extrap);
            }
        }
    }
    scale
}

fn is_resolved_face(area: f64, smaller_cell_volume: f64) -> bool {
    let h = smaller_cell_volume.cbrt();
    area > 64. * f64::EPSILON * h * h
}

pub(super) fn resolved_gas_faces(mesh: &OperatorMesh3) -> Vec<bool> {
    (0..mesh.face_count())
        .map(|j| {
            let face = mesh.face_at(j);
            let left = mesh.cell_at(face.left).volume;
            let right = mesh.cell_at(face.right.expect("periodic operator")).volume;
            is_resolved_face(face.area, left.min(right))
        })
        .collect()
}

#[derive(Clone)]
pub(super) struct Closure {
    pub b: Vec<Vec3>,
    pub gas: Vec<Primitive>,
    pub auxiliary: SmoothVelocity3,
    pub bulk: Vec3,
}
impl Epoch {
    pub(super) fn magnetic_field(
        &self,
        mean: Vec3,
        potentials: impl Iterator<Item = Vec3>,
    ) -> Result<Vec<Vec3>> {
        Ok(self
            .magnetic
            .field(&self.support, &potentials.collect::<Vec<_>>())?
            .into_iter()
            .map(|curl| add(curl, mean))
            .collect())
    }

    pub(super) fn close(
        &self,
        model: &Model3,
        state: &[CellState3],
        origin: Vec3,
    ) -> Result<Closure> {
        let b = self.magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;
        self.close_with_field(model, state, origin, b)
    }

    pub(super) fn check_mean(&self, model: &Model3, b: &[Vec3]) -> Result<()> {
        let mesh = self.magnetic.samples().mesh();
        let total: f64 = mesh.cell_metrics().fold(0., |sum, c| sum + c.volume);
        let weighted = mesh
            .cell_metrics()
            .zip(b)
            .fold([0.; 3], |sum, (c, &field)| axpy(sum, c.volume, field));
        Self::check_mean_sum(model, total, weighted)
    }

    pub(super) fn check_mean_sum(model: &Model3, total: f64, weighted: Vec3) -> Result<()> {
        let mean = weighted.map(|x| x / total);
        if mean
            .into_iter()
            .zip(model.mean_field)
            .any(|(v, h)| !v.is_finite() || (v - h).abs() > 1e-9 * model.field_scale)
        {
            return Err("configured periodic mean exceeded".into());
        }
        Ok(())
    }

    pub(super) fn close_with_field(
        &self,
        model: &Model3,
        state: &[CellState3],
        origin: Vec3,
        b: Vec<Vec3>,
    ) -> Result<Closure> {
        let mesh = self.magnetic.samples().mesh();
        let mut gas = Vec::with_capacity(b.len());
        let mut samples = Vec::with_capacity(b.len());
        let mut bulk = [0.; 3];
        let mut total = 0.;
        for ((s, c), &field) in state.iter().zip(mesh.cell_metrics()).zip(&b) {
            let q = model
                .eos
                .recover(s.conserved.map(|x| x / c.volume), field)?;
            if !s.phi.is_finite() {
                return Err("nonfinite cleaning field".into());
            }
            bulk = axpy(bulk, c.volume, q.velocity);
            total += c.volume;
            samples.push(VelocitySample3 {
                id: c.id,
                position: c.centroid,
                volume: c.volume,
                velocity: q.velocity,
            });
            gas.push(q);
        }
        self.check_mean(model, &b)?;
        let auxiliary = SmoothVelocity3::deposit(mesh.domain().width, origin, &samples, 4)?;
        Ok(Closure {
            b,
            gas,
            auxiliary,
            bulk: bulk.map(|x| x / total),
        })
    }
}

/// For a uniform generator velocity every face has the same arithmetic
/// mean and all relative generator speeds vanish. Check the owners in
/// order before bypassing keyed lookups. A different order is harmless
/// and uses the general path.
fn uniform_generator_mean(
    owners: impl ExactSizeIterator<Item = CellId>,
    velocity: &BTreeMap<CellId, Vec3>,
) -> Option<Vec3> {
    let v = *velocity.values().next()?;
    if owners.len() != velocity.len()
        || !v.iter().all(|x| x.is_finite())
        || !owners
            .zip(velocity)
            .all(|(id, (&key, w))| key == id && w.map(f64::to_bits) == v.map(f64::to_bits))
    {
        return None;
    }
    Some(axpy([0.; 3], 0.5, add(v, v)))
}

impl StageGeometry<'_> {
    pub(super) fn rates(
        &self,
        state: &[CellState3],
        closed: &Closure,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        induction_transport: InductionTransport3,
        entropy: Option<(&[f64], crate::dual_energy::DualEnergy)>,
    ) -> Result<Rates> {
        self.rates_observing::<true>(
            state,
            closed,
            model,
            velocity,
            induction_transport,
            entropy,
            |_, _| {},
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn rates_observing<const KEYED: bool>(
        &self,
        state: &[CellState3],
        closed: &Closure,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        induction_transport: InductionTransport3,
        dual_energy: Option<(&[f64], crate::dual_energy::DualEnergy)>,
        observe: impl FnMut(RawPotentialRate3, Vec3),
    ) -> Result<Rates> {
        self.rates_scheduled::<KEYED>(
            state,
            closed,
            model,
            velocity,
            induction_transport,
            dual_energy,
            None,
            None,
            None,
            None,
            observe,
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn rates_scheduled<const KEYED: bool>(
        &self,
        state: &[CellState3],
        closed: &Closure,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        induction_transport: InductionTransport3,
        dual_energy: Option<(&[f64], crate::dual_energy::DualEnergy)>,
        ranks: Option<&dyn parallel::layout::Exchange>,
        active_faces: Option<&[usize]>,
        route: Option<routing::Route<'_>>,
        after_flux: Option<&mut Instant>,
        observe: impl FnMut(RawPotentialRate3, Vec3),
    ) -> Result<Rates> {
        self.rates_recording::<KEYED, false>(
            state,
            closed,
            model,
            velocity,
            induction_transport,
            dual_energy,
            ranks,
            active_faces,
            route,
            after_flux,
            observe,
            &[],
        )
    }

    // Replay the identical reconstruction for momentum attribution. Only that
    // specialization stores samples, one per face even on a Rayon team.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn rates_recording<const KEYED: bool, const RECORD: bool>(
        &self,
        state: &[CellState3],
        closed: &Closure,
        model: &Model3,
        velocity: &BTreeMap<CellId, Vec3>,
        induction_transport: InductionTransport3,
        dual_energy: Option<(&[f64], crate::dual_energy::DualEnergy)>,
        ranks: Option<&dyn parallel::layout::Exchange>,
        active_faces: Option<&[usize]>,
        route: Option<routing::Route<'_>>,
        after_flux: Option<&mut Instant>,
        mut observe: impl FnMut(RawPotentialRate3, Vec3),
        records: &[OnceLock<(mhd_core::MomentumSplit, f64)>],
    ) -> Result<Rates> {
        let g = self.epoch.support.geometry();
        let motion = self.magnetic.rates.cells_and_faces();
        let op = self.magnetic.samples();
        let mesh = op.mesh();
        let n = mesh.cell_count();
        let subset = route.and_then(|r| r.stencil);
        let inputs = subset.and_then(|s| s.inputs.as_ref());
        let owner_close = KEYED
            && route.is_some_and(|r| r.lloyd_close && r.writer_cells.is_some())
            && subset.is_some_and(|s| {
                s.closing_key.is_some() && s.potential_slots.is_some() == inputs.is_some()
            })
            && self.magnetic.synchronized_rows().is_some();
        if subset.is_some()
            && ((KEYED && !owner_close) || dual_energy.is_some() || active_faces.is_some())
        {
            return Err("unsupported sparse prediction".into());
        }
        if self.epoch.fits.restricted()
            && !owner_close
            && (subset.is_none() || route.is_none_or(|r| r.screen.is_none()))
        {
            return Err("local linear fits require a partitioned stage".into());
        }
        let q_data: Vec<_> = closed.gas.iter().copied().map(pack).collect();
        let q = stencil::Rows(&q_data, subset);
        let average_data: Vec<[f64; 8]> = state
            .iter()
            .enumerate()
            .map(|(k, cell)| {
                let i = stencil::global(subset, k);
                let c = mesh.cell_at(i);
                std::array::from_fn(|m| {
                    if m < 5 {
                        cell.conserved[m] / c.volume
                    } else {
                        closed.b[k][m - 5]
                    }
                })
            })
            .collect();
        let averages = stencil::Rows(&average_data, subset);
        // Peers divide the cells and faces of a complete stage.
        let divided = op.on_demand()
            && ranks.is_none()
            && route.is_none()
            && active_faces.is_none()
            && !self.epoch.fits.restricted();
        // The own cells and the cells with rows if the peers keep near faces.
        let near = g.near();
        if near.is_some() && (!divided || self.epoch.face_fits.is_none()) {
            return Err("near faces require the divided stage of cell averages".into());
        }
        let has_rows = |i: usize| near.is_none_or(|near| near.cells()[i]);
        let is_counted = |left: usize| near.is_none_or(|near| near.own().contains(&left));
        let traces_of = |only: Option<&[usize]>| {
            let fits = self.epoch.face_fits.as_ref();
            fits.map(|fits| fits.reconstruct(&self.epoch.fits, &averages, only))
                .transpose()
        };
        let face_traces = if divided { Ok(None) } else { traces_of(None) };
        // The fit can fail on just one producer. Agree before any rank
        // enters the face exchange. All other magnetic fits remain common.
        if let Some(route) = route.filter(|_| subset.is_some()) {
            route
                .transport
                .agree_bytes(&[u8::from(face_traces.is_ok())])?;
        }
        let face_traces = face_traces?;
        let (dense_a, dense_phi);
        let (a, phi) = if let Some(s) = subset {
            (&s.a, &s.phi)
        } else {
            dense_a = state.iter().map(|s| s.potential).collect::<Vec<_>>();
            dense_phi = state.iter().map(|s| [s.phi]).collect::<Vec<_>>();
            (&dense_a, &dense_phi)
        };
        let slots = subset.and_then(|s| s.potential_slots.as_deref());
        let av = stencil::MagneticRows(a, slots);
        let scalar =
            stencil::MagneticRows(phi, inputs.map(|s| s.scalar_slots.as_slice()).or(slots));
        let limiter_faces = self.epoch.gas_limiter_faces.as_deref();
        let q_lim = if subset.is_some()
            || ((divided || self.epoch.lines.is_some()) && self.epoch.face_fits.is_some())
        {
            None
        } else {
            let q_grad: Vec<_> =
                parallel::map(n, |i| gradients(&self.epoch.fits.fit(i)?.linear, &q))
                    .into_iter()
                    .collect::<Result<_>>()?;
            Some(parallel::map(n, |i| {
                limited_on_faces(mesh, i, &q, &q_grad, false, limiter_faces)
            }))
        };
        let (a_grad, phi_grad) = if let Some(cut) = inputs {
            let r = route.ok_or("missing magnetic input route")?;
            let slopes = (|| -> Result<(Vec<_>, Vec<_>)> {
                let targets = r.writer_cells.or_else(|| r.screen.map(|s| s.indices));
                if targets != Some(cut.owned.as_slice())
                    || slots.is_none()
                    || induction_transport == InductionTransport3::LowDissipationPoint
                {
                    return Err("unmatched compact magnetic targets".into());
                }
                let a = parallel::map(cut.slopes.len(), |k| gradients(op.fit(cut.slopes[k])?, &av))
                    .into_iter()
                    .collect::<Result<Vec<_>>>()?;
                let phi = parallel::map(cut.owned.len(), |k| {
                    gradients(op.fit(cut.owned[k])?, &scalar).map(|v| v[0])
                })
                .into_iter()
                .collect::<Result<Vec<_>>>()?;
                Ok((a, phi))
            })();
            r.transport.agree_bytes(&[u8::from(slopes.is_ok())])?;
            slopes?
        } else if let Some(ids) = op.targets() {
            let r = route.ok_or("local fits require routed rates")?;
            let slopes = (|| -> Result<(Vec<_>, Vec<_>)> {
                if r.screen.is_none_or(|s| ids != s.indices)
                    || induction_transport == InductionTransport3::LowDissipationPoint
                {
                    return Err("unmatched quadratic rates".into());
                }
                let rows = parallel::map(n, |i| -> Result<_> {
                    // A trace or transpose fit alone never needs a magnetic slope.
                    let required = op.needs_slope(i);
                    if let Some(fit) = op.local_fit(i).filter(|_| slots.is_none() || required) {
                        return Ok((gradients(fit, &av)?, gradients(fit, &scalar)?[0]));
                    }
                    if required {
                        return Err("missing quadratic limiter neighbour".into());
                    }
                    Ok(([[0.; 3]; 3], [0.; 3]))
                })
                .into_iter()
                .collect::<Result<Vec<_>>>()?;
                Ok(rows.into_iter().unzip())
            })();
            r.transport.agree_bytes(&[u8::from(slopes.is_ok())])?;
            slopes?
        } else if divided {
            divided::map_shared(
                near.is_some(),
                n,
                |i| -> Result<_> {
                    let fit = op.fit(i)?;
                    Ok((gradients(fit, a)?, gradients(fit, phi)?[0]))
                },
                |(a, phi), out| {
                    out.extend(a.as_flattened());
                    out.extend(phi);
                },
                |words| {
                    Some((
                        [words.floats()?, words.floats()?, words.floats()?],
                        words.floats()?,
                    ))
                },
            )?
            .into_iter()
            .unzip()
        } else {
            let fits = op.full_fits()?;
            let a_grad: Vec<_> = parallel::map(n, |i| gradients(&fits[i], a))
                .into_iter()
                .collect::<Result<_>>()?;
            let phi_grad: Vec<_> = parallel::map(n, |i| gradients(&fits[i], phi).map(|v| v[0]))
                .into_iter()
                .collect::<Result<_>>()?;
            (a_grad, phi_grad)
        };
        let slope_slots = inputs.map(|s| stencil::index(n, &s.slopes));
        let phi_slots = inputs.map(|s| stencil::index(n, &s.owned));
        let owner_donors = op
            .owner_slopes()
            .then(|| (0..n).filter(|&i| op.donor(i)).collect::<Vec<_>>());
        let donor_slots = owner_donors
            .as_deref()
            .or_else(|| inputs.map(|s| s.donors.as_slice()))
            .map(|ids| stencil::index(n, ids));
        let a_grad = stencil::MagneticRows(&a_grad, slope_slots.as_deref());
        let phi_grad = stencil::MagneticRows(&phi_grad, phi_slots.as_deref());
        // Dual energy: the entropy function A = (∫ρA dV)/m of each cell and its
        // gradient, limited like the gas primitives on the same faces.
        let entropy = dual_energy.map(|(s, _)| s);
        let entropy_function = entropy
            .map(|s| -> Result<_> {
                if s.len() != n {
                    return Err("one entropy per cell is required".into());
                }
                let values: Vec<[f64; 1]> = mesh
                    .cell_metrics()
                    .zip(s)
                    .zip(&closed.gas)
                    .map(|((c, &s), g)| [s / (c.volume * g.density)])
                    .collect();
                if !values.iter().all(|a| a[0].is_finite() && a[0] > 0.) {
                    return Err("entropy function must be finite and positive".into());
                }
                let gradient = |i| gradients(&self.epoch.fits.fit(i)?.linear, &values);
                let grad: Vec<_> = if divided {
                    let write = |row: &[Vec3; 1], out: &mut Vec<f64>| out.extend(row[0]);
                    divided::map_shared(near.is_some(), n, gradient, write, |words| {
                        Some([words.floats()?])
                    })?
                } else {
                    parallel::map(n, gradient)
                        .into_iter()
                        .collect::<Result<_>>()?
                };
                let lim = parallel::map(n, |i| {
                    if !has_rows(i) {
                        return [[0.; 3]; 1];
                    }
                    limited_on_faces(mesh, i, &values, &grad, false, limiter_faces)
                });
                Ok((values, lim))
            })
            .transpose()?;
        let gamma = model.eos.gamma();
        let shock_mach = dual_energy.map_or(f64::INFINITY, |(_, p)| p.shock_mach);
        enum Donor {
            Linear(Vec<[Vec3; 3]>),
            CompactPoint(Vec<PotentialJet>),
        }
        let mut limited_slopes = None;
        let donor = match induction_transport {
            InductionTransport3::LinearUpwind | InductionTransport3::DirectionalUpwind => {
                let resolved = self.epoch.potential_limiter_faces();
                let limit = |i| limited_on_faces(mesh, i, &av, &a_grad, true, resolved);
                if let Some(ids) = owner_donors.as_deref() {
                    let (rows, counts) = owner_slopes::exchange(
                        op,
                        route.ok_or("owner limiter requires routed rates")?,
                        motion.trajectory_digest(),
                        ids,
                        donor_slots.as_deref().ok_or("missing donor slots")?,
                        limit,
                    )?;
                    limited_slopes = Some(counts);
                    Donor::Linear(rows)
                } else {
                    Donor::Linear(parallel::map(inputs.map_or(n, |s| s.donors.len()), |k| {
                        let i = inputs.map_or(k, |s| s.donors[k]);
                        if op.donor(i) && has_rows(i) {
                            limit(i)
                        } else {
                            [[0.; 3]; 3]
                        }
                    }))
                }
            }
            InductionTransport3::LowDissipationPoint => {
                Donor::CompactPoint(PotentialJet::limited_face_jets(
                    mesh,
                    self.epoch.fits.full()?,
                    op.full_fits()?,
                    a,
                    FacePotential::LOW_DISSIPATION_POINT,
                )?)
            }
        };
        let mut ratios = vec![1.0_f64; n];
        // A unit ratio removes only the pressure blending term. Keep the
        // signal-weighted face completion, upwinding and HLL admissibility fallback.
        let full_hlld = self.epoch.face_fits.as_ref().is_some_and(|fits| {
            fits.reconstruction == FaceReconstruction3::CompactCellAveragesHlld
        });
        if !full_hlld {
            for (face, f) in mesh.face_endpoints().enumerate() {
                if limiter_faces.is_some_and(|faces| !faces[face]) {
                    continue;
                }
                let l = f.left;
                let r = f.right.unwrap();
                if let Some(s) = subset
                    && stencil::trace_slot(Some(s), l) == usize::MAX
                    && stencil::trace_slot(Some(s), r) == usize::MAX
                {
                    continue;
                }
                let ratio = q[l][4].min(q[r][4]) / q[l][4].max(q[r][4]);
                ratios[l] = ratios[l].min(ratio);
                ratios[r] = ratios[r].min(ratio);
            }
        }
        let cold_control = self.epoch.face_fits.as_ref().is_some_and(|fits| {
            matches!(
                fits.reconstruction,
                FaceReconstruction3::CartesianColdHlld
                    | FaceReconstruction3::CartesianResolvedHlld
                    | FaceReconstruction3::CartesianGuideHlld
                    | FaceReconstruction3::CartesianSlipHlld
                    | FaceReconstruction3::CartesianCenteredHlld
                    | FaceReconstruction3::CartesianDriftHlld
            )
        });
        let guide_squared = if self.epoch.face_fits.as_ref().is_some_and(|fits| {
            matches!(
                fits.reconstruction,
                FaceReconstruction3::CartesianGuideHlld
                    | FaceReconstruction3::CartesianSlipHlld
                    | FaceReconstruction3::CartesianCenteredHlld
                    | FaceReconstruction3::CartesianDriftHlld
            )
        }) {
            dot(model.mean_field, model.mean_field)
        } else {
            0.
        };
        let resolve_slip = self.epoch.face_fits.as_ref().is_some_and(|fits| {
            matches!(
                fits.reconstruction,
                FaceReconstruction3::CartesianSlipHlld
                    | FaceReconstruction3::CartesianCenteredHlld
                    | FaceReconstruction3::CartesianDriftHlld
            )
        });
        let centered =
            self.epoch.face_fits.as_ref().is_some_and(|fits| {
                fits.reconstruction == FaceReconstruction3::CartesianCenteredHlld
            });
        let drift = self
            .epoch
            .face_fits
            .as_ref()
            .is_some_and(|fits| fits.reconstruction == FaceReconstruction3::CartesianDriftHlld);
        let common_velocity =
            uniform_generator_mean(mesh.cell_metrics().map(|cell| cell.id), velocity);
        // A non-keyed midpoint is never published. In strictly
        // unmagnetized total-energy gas, induction and its projection
        // vanish identically. Passive faces then supply only their CFL
        // speed. Guard the whole state, not just the two adjacent cells.
        let active = active_faces
            .map(|indices| -> Result<Vec<bool>> {
                if KEYED
                    || ranks.is_some()
                    || dual_energy.is_some()
                    || drift
                    || model.mean_field != [0.; 3]
                    || state.iter().any(|c| c.phi != 0. || c.potential != [0.; 3])
                    || closed.b.iter().any(|&b| b != [0.; 3])
                {
                    return Err("invalid sparse hydro midpoint".into());
                }
                let mut mask = vec![false; mesh.face_count()];
                for &j in indices {
                    let use_face = mask
                        .get_mut(j)
                        .ok_or("face index outside sparse midpoint")?;
                    if *use_face {
                        return Err("duplicate sparse midpoint face".into());
                    }
                    *use_face = true;
                }
                Ok(mask)
            })
            .transpose()?;
        let solve_with = |face_traces: &Option<CellAverageFaceTraces>,
                          trace_slots: Option<&[usize]>,
                          j: usize|
         -> Result<_> {
            let f = &mesh.face_at(j);
            let l = f.left;
            let (r, dl, dr) = side(mesh, l, j, true);
            let linear = |i: usize, d: Vec3| -> Result<Primitive> {
                if limiter_faces.is_some_and(|faces| !faces[j]) {
                    return Ok(primitive(q[i]));
                }
                let slope = match &q_lim {
                    Some(limited) => limited[i],
                    None => {
                        fallback_slope(mesh, i, &self.epoch.fits.fit(i)?.linear, &q, limiter_faces)?
                    }
                };
                Ok(primitive(std::array::from_fn(|k| {
                    q[i][k] + dot(slope[k], d)
                })))
            };
            let wn = motion.face(g.face_ref(j)?)?.normal_speed;
            let slip = if resolve_slip {
                cartesian::slip_weight(
                    dot(model.reference_velocity, f.normal),
                    wn,
                    gamma,
                    q[l],
                    q[r],
                )
            } else {
                0.
            };
            let ratio = ratios[l].min(ratios[r]);
            let (trace_weight, hlld_weight) = if self.epoch.lines.is_some() {
                cartesian::shock_weights(ratio)
            } else {
                (1., ratio.powi(3))
            };
            let (left, right, fallback) = if let Some(traces) = face_traces {
                let pair = traces.pair(
                    [l, r].map(|i| match trace_slots {
                        Some(slots) => slots[i],
                        None => stencil::trace_slot(subset, i),
                    }),
                    [dl, dr],
                    g.local_face(j)?.covariance()?,
                )?;
                let [left, right] = match &self.epoch.lines {
                    Some(lines) => {
                        let center = if centered {
                            cartesian::center_fraction(slip, ratio)
                        } else {
                            0.
                        };
                        lines.traces(j, &q, &averages, pair, slip, center)
                    }
                    None => pair,
                };
                let recover = |[rho, x, y, z, energy, bx, by, bz]: [f64; 8]| {
                    model.eos.recover([rho, x, y, z, energy], [bx, by, bz])
                };
                match (recover(left), recover(right)) {
                    (Ok(left), Ok(right)) if trace_weight == 1. => {
                        #[cfg(test)]
                        let [left, right] = match &self.tube {
                            Some(replay) => replay.replace(j, [left, right], pair, f.normal),
                            None => [left, right],
                        };
                        (left, right, 0)
                    }
                    (Ok(left), Ok(right)) if trace_weight > 0. => {
                        let blend = |base, high| {
                            let (a, b) = (pack(base), pack(high));
                            primitive(std::array::from_fn(|k| a[k] + trace_weight * (b[k] - a[k])))
                        };
                        (blend(linear(l, dl)?, left), blend(linear(r, dr)?, right), 1)
                    }
                    _ => (linear(l, dl)?, linear(r, dr)?, 1),
                }
            } else {
                (linear(l, dl)?, linear(r, dr)?, 0)
            };
            let cold = if cold_control {
                cartesian::cold_weight(q[l], q[r], ratio, model.eos.gamma())
            } else {
                0.
            };
            let flatten = |high, cell: [f64; 8]| {
                if cold == 0. {
                    return high;
                }
                let trace = pack(high);
                primitive(std::array::from_fn(|k| {
                    (1. - cold) * trace[k] + cold * cell[k]
                }))
            };
            let (left, right) = (flatten(left, q[l]), flatten(right, q[r]));
            let hlld_weight = (1. - cold) * hlld_weight;
            let w = common_velocity.unwrap_or_else(|| {
                axpy(
                    [0.; 3],
                    0.5,
                    add(velocity[&mesh.cell_at(l).id], velocity[&mesh.cell_at(r).id]),
                )
            });
            let w = match self.epoch.translation {
                Some(translation) => add(w, translation),
                None => w,
            };
            let face_velocity = axpy(w, wn - dot(w, f.normal), f.normal);
            if active.as_ref().is_some_and(|mask| !mask[j]) {
                if left.magnetic != [0.; 3] || right.magnetic != [0.; 3] {
                    return Err("unexpected magnetic trace on a hydro face".into());
                }
                let max_speed = mhd_core::riemann_signal_speed(
                    model.eos,
                    left,
                    right,
                    f.normal,
                    face_velocity,
                )?;
                let sample = FaceRateSample {
                    electromotive: [0.; 3],
                    magnetic: [0.; 3],
                    max_speed,
                };
                return Ok(([0.; 8], [0.; 3], sample, fallback, None, false));
            }
            let delta = if drift {
                cartesian::drift_speed(
                    dot(model.reference_velocity, f.normal) - wn,
                    gamma,
                    [q[l], q[r]],
                    ratio,
                    cold,
                )
            } else {
                0.
            };
            #[cfg(test)]
            if self.tube.is_some() {
                tube::check(
                    [trace_weight, hlld_weight, cold, guide_squared, delta],
                    fallback,
                )?;
            }
            let mut flux = if delta != 0. {
                cartesian::drift_flux(
                    model.eos,
                    [left, right],
                    f.normal,
                    face_velocity,
                    delta,
                    hlld_weight,
                )?
            } else if RECORD {
                let (flux, split) = mhd_core::riemann_with_momentum_split(
                    model.eos,
                    left,
                    right,
                    f.normal,
                    face_velocity,
                    FaceCompletion::SignalWeighted,
                    hlld_weight,
                )?;
                records
                    .get(j)
                    .ok_or("missing momentum slot")?
                    .set((split, hlld_weight))
                    .map_err(|_| "duplicate momentum solve")?;
                flux
            } else {
                riemann_with_pressure_blend(
                    model.eos,
                    left,
                    right,
                    f.normal,
                    face_velocity,
                    FaceCompletion::SignalWeighted,
                    hlld_weight,
                )?
            };
            let donor_weight =
                cartesian::guide_weight(guide_squared, gamma, [q[l][4], q[r][4]], ratio, cold);
            if donor_weight > 0. {
                let low = riemann_with_pressure_blend(
                    model.eos,
                    primitive(q[l]),
                    primitive(q[r]),
                    f.normal,
                    face_velocity,
                    FaceCompletion::SignalWeighted,
                    0.,
                )?;
                // Combine every quantity used below on the same oriented face.
                // Keep the larger speed bound for the timestep estimate.
                fn mix<const N: usize>(a: [f64; N], b: [f64; N], w: f64) -> [f64; N] {
                    std::array::from_fn(|k| a[k] + w * (b[k] - a[k]))
                }
                flux.fluid = mix(flux.fluid, low.fluid, donor_weight);
                flux.induction = mix(flux.induction, low.induction, donor_weight);
                flux.magnetic = mix(flux.magnetic, low.magnetic, donor_weight);
                flux.electromotive = mix(flux.electromotive, low.electromotive, donor_weight);
                flux.max_speed = flux.max_speed.max(low.max_speed);
            }
            let target = axpy(
                flux.induction,
                dot(f.normal, flux.magnetic),
                model.reference_velocity,
            )
            .map(|x| f.area * x);
            let entry = std::array::from_fn(|k| {
                if k < 5 {
                    f.area * flux.fluid[k]
                } else {
                    target[k - 5]
                }
            });
            let sample = FaceRateSample {
                electromotive: flux.electromotive,
                magnetic: flux.magnetic,
                max_speed: flux.max_speed,
            };
            // Entropy flux: mass flux times the upwind face value of A, and the
            // compressive-face shock detector on the two cell states.
            let dual = entropy_function.as_ref().map(|(a, lim)| {
                let trace = |i: usize, d: Vec3| {
                    if limiter_faces.is_some_and(|faces| !faces[j]) {
                        a[i][0]
                    } else {
                        a[i][0] + dot(lim[i][0], d)
                    }
                };
                let mass = flux.fluid[0];
                let face_entropy = crate::dual_energy::upwind(mass, trace(l, dl), trace(r, dr));
                let cell = |i: usize| crate::dual_energy::ShockState {
                    density: q[i][0],
                    velocity: [q[i][1], q[i][2], q[i][3]],
                    pressure: q[i][4],
                };
                let side =
                    crate::dual_energy::shock_side(gamma, shock_mach, cell(l), cell(r), f.normal);
                (f.area * mass * face_entropy, side)
            });
            Ok((entry, target, sample, fallback, dual, donor_weight > 0.))
        };
        let flux = parallel::profile::stage("face_flux");
        let solve_face = |j: usize| solve_with(&face_traces, None, j);
        // Face rows in face order; the maps are built once after the commit.
        let incident = route.map(|r| r.incident);
        let capacity = incident.map_or(mesh.face_count(), |x| x.ordinals.len());
        let mut face_rows = Vec::with_capacity(capacity);
        let mut entropy_rows = Vec::with_capacity(entropy.map_or(0, |_| mesh.face_count()));
        let mut solutions = Vec::with_capacity(capacity);
        let mut db = vec![[0.; 3]; n];
        let mut face_reconstruction_fallbacks = 0;
        let mut riemann_solves = 0;
        let mut dual = entropy.map(|_| DualRates {
            entropy_flux: BTreeMap::new(),
            entropy_averages: BTreeMap::new(),
            entropy_rows: Vec::new(),
            entropy_average_rows: Vec::new(),
            shocked: vec![false; n],
            pre_shock: vec![false; n],
            shock_faces: 0,
            face_shock_sides: Vec::with_capacity(mesh.face_count()),
        });
        // One shared flux per canonical face. Scatter the two incidences in
        // their original order to preserve each cell's floating-point sum.
        let scatter = |j: usize, result: Result<distributed::Solution>| -> Result<()> {
            let (entry, target, sample, fallback, face_dual, donor) = result?;
            let f = mesh.endpoints_at(j);
            let counted = is_counted(f.left);
            if counted && active.as_ref().is_none_or(|mask| mask[j]) {
                riemann_solves += 1 + usize::from(donor);
            }
            let l = f.left;
            let r = f.right.expect("periodic operator");
            if l != r {
                db[l] = sub(db[l], target);
                db[r] = add(db[r], target);
            }
            if let (Some(rates), Some((flux, side))) = (dual.as_mut(), face_dual) {
                entropy_rows.push([flux]);
                rates.face_shock_sides.push(side);
                if let Some(right_high) = side {
                    let (high, low) = if right_high { (r, l) } else { (l, r) };
                    rates.shocked[high] = true;
                    rates.pre_shock[low] = true;
                    rates.shock_faces += usize::from(counted);
                }
            }
            face_rows.push(entry);
            solutions.push(sample);
            if counted {
                face_reconstruction_fallbacks += fallback;
            }
            Ok(())
        };
        let mut local_counts = Vec::new();
        if let Some(route) = route {
            if entropy.is_some() || active.is_some() || ranks.is_none() {
                return Err("unsupported routed MHD stage".into());
            }
            local_counts = route.visit(mesh, solve_face, scatter)?;
        } else if let Some(layout) = ranks {
            distributed::visit(mesh, layout, solve_face, scatter)?;
        } else if near.is_some() {
            // Each process solves for the faces of its own cells. Two of them
            // solve for a face between their cells and get the same rates.
            let own: Vec<_> = (0..mesh.face_count())
                .filter(|&j| g.is_own_face(j))
                .collect();
            let solve = || -> Result<Vec<_>> {
                let (ids, slots) = divided::endpoints(mesh, own.iter().copied());
                let traces = traces_of(Some(&ids))?;
                parallel::map_indexed(own.len(), STAGE_GRAIN, |k| {
                    solve_with(&traces, Some(&slots), own[k])
                })
                .into_iter()
                .collect()
            };
            let mut scatter = scatter;
            let solved = solve().and_then(|rows| {
                let mut rows = own.iter().zip(rows).peekable();
                (0..mesh.face_count()).try_for_each(|j| {
                    let row = rows.next_if(|(k, _)| **k == j).map(|(_, row)| row);
                    let other = || divided::unknown_solution(entropy.is_some());
                    scatter(j, Ok(row.unwrap_or_else(other)))
                })
            });
            let mut counts = [
                riemann_solves,
                face_reconstruction_fallbacks,
                dual.as_ref().map_or(0, |rates| rates.shock_faces),
            ];
            let (mut high, mut low) = (Vec::new(), Vec::new());
            let marks: [&mut [bool]; 2] = match dual.as_mut() {
                Some(rates) => [&mut rates.shocked, &mut rates.pre_shock],
                None => [&mut high, &mut low],
            };
            let joined = divided::join_faces(solved.is_ok(), &mut counts, marks);
            solved?;
            joined?;
            [riemann_solves, face_reconstruction_fallbacks, _] = counts;
            if let Some(rates) = dual.as_mut() {
                rates.shock_faces = counts[2];
            }
        } else if divided {
            let solve = |own: Range<usize>| -> Result<Vec<_>> {
                let (ids, slots) = divided::endpoints(mesh, own.clone());
                let traces = traces_of(Some(&ids))?;
                parallel::map_indexed(own.len(), STAGE_GRAIN, |k| {
                    solve_with(&traces, Some(&slots), own.start + k)
                })
                .into_iter()
                .collect()
            };
            let rows = peers::try_ranges_shared(
                mesh.face_count(),
                solve,
                divided::write_solution,
                divided::read_solution,
            )?;
            let mut scatter = scatter;
            for (j, row) in rows.into_iter().enumerate() {
                scatter(j, Ok(row))?;
            }
        } else {
            parallel::visit_ordered(
                mesh.face_count(),
                STAGE_BATCH,
                STAGE_GRAIN,
                solve_face,
                scatter,
            )?;
        }
        drop(flux);
        if parallel::profile::active() {
            parallel::profile::metric("tmp.face_samples", parallel::profile::capacity(&solutions));
            parallel::profile::metric("tmp.full.db", parallel::profile::capacity(&db));
        }
        if let Some(stamp) = after_flux {
            *stamp = Instant::now();
        }
        let mut entropies = entropy_rows.iter().enumerate();
        let finite = entropies.all(|(j, x)| x[0].is_finite() || !g.is_own_face(j));
        if !magnetic::agreed(entropy.is_some() && near.is_some(), finite) {
            return Err("nonfinite entropy flux".into());
        }
        // The keyed face and cell maps are built while the cell rates are evaluated.
        let entropy_average_rows: Vec<[f64; 1]> = entropy.map_or_else(Vec::new, |s| {
            mesh.cell_metrics()
                .zip(s)
                .map(|(c, &s)| [s / c.volume])
                .collect()
        });
        // Rank-local callbacks use only the incidences delivered by the halo.
        // Keep all MPI calls outside overlap and its Rayon team.
        let solution = |j: usize| -> Result<&FaceRateSample> {
            let slot = match incident {
                Some(set) => set.slot(j).ok_or("missing incident MHD sample")?,
                None => j,
            };
            Ok(&solutions[slot])
        };
        let cell_rate = |i: usize| -> Result<_> {
            let c = mesh.cell_at(i);
            let kinematics = motion.cell(g.cell_ref(i)?)?;
            let u = closed.auxiliary.sample(c.centroid)?;
            let relative = sub(kinematics.centroid_velocity, u.value);
            let fit = self.epoch.fits.fit(i)?;
            let transport = match &donor {
                Donor::Linear(limited)
                    if induction_transport == InductionTransport3::DirectionalUpwind =>
                {
                    fit.directional_potential_transport(
                        mesh,
                        i,
                        relative,
                        &av,
                        &stencil::MagneticRows(limited, donor_slots.as_deref()),
                    )?
                }
                Donor::Linear(limited) => fit.potential_transport(
                    mesh,
                    i,
                    relative,
                    &av,
                    &stencil::MagneticRows(limited, donor_slots.as_deref()),
                )?,
                Donor::CompactPoint(jets) => fit.quadratic_potential_transport(
                    mesh,
                    i,
                    relative,
                    a,
                    jets,
                    FacePotential::LOW_DISSIPATION_POINT,
                )?,
            };
            let mut emf = [0.; 3];
            let mut area = 0.;
            for &(j, _) in &fit.samples {
                let f = &mesh.face_at(j);
                let sol = solution(j)?;
                emf = axpy(
                    emf,
                    f.area,
                    sub(sol.electromotive, cross(u.value, sol.magnetic)),
                );
                area += f.area;
            }
            let mean_source = cross(sub(u.value, model.reference_velocity), model.mean_field);
            let rate = RawPotentialRate3 {
                guide_cleaning: add(phi_grad[i], mean_source),
                electromotive: emf.map(|x| x / area),
                distortion: std::array::from_fn(|k| {
                    (0..3).map(|j| u.jacobian[j][k] * av[i][j]).sum()
                }),
                relative_velocity: relative,
                transport,
            };
            let cs2 = model.eos.gamma() * q[i][4] / q[i][0];
            let radius = (3. * c.volume / (4. * std::f64::consts::PI)).cbrt();
            let cleaning = crate::gauge::Cleaning::default().bounds(cs2.sqrt(), radius)?;
            let wave_sum: f64 = fit
                .samples
                .iter()
                .try_fold(0., |sum, &(j, _)| -> Result<_> {
                    Ok(sum + mesh.face_at(j).area * solution(j)?.max_speed)
                })?;
            let mut bound = cleaning
                .hyperbolic
                .min(cleaning.diffusive)
                .min(c.volume / wave_sum);
            bound = bound.min(fit.transport_time(relative));
            for k in 0..3 {
                bound = bound.min(1. / u.jacobian.iter().map(|row| row[k].abs()).sum::<f64>());
            }
            // For a common velocity this term is +infinity on every face.
            if common_velocity.is_none() {
                for &(j, forward) in &fit.samples {
                    let (peer, _, _) = side(mesh, i, j, forward);
                    let dw = sub(velocity[&c.id], velocity[&mesh.cell_at(peer).id]);
                    bound = bound.min(radius / dot(dw, dw).sqrt());
                }
            }
            let div_a: f64 = (0..3).map(|k| a_grad[i][k][k]).sum();
            let cleaning_rate =
                crate::gauge::Cleaning::default().rate(scalar[i][0], div_a, cs2.sqrt(), radius)?;
            let physical = std::array::from_fn(|k| {
                (db[i][k] - kinematics.volume_rate * closed.b[stencil::slot(subset, i)][k])
                    / c.volume
            });
            Ok((rate, cleaning_rate, physical, 0.3 * bound))
        };

        // A projected midpoint has only owner-sized raw vectors. Preserve
        // the reference physical curl order before solving on the sparse
        // row and transpose stencils. The keyed parent is still complete.
        if let Some((r, system)) = route.and_then(|r| r.screen.map(|system| (r, system))) {
            if KEYED || subset.is_none() || dual.is_some() {
                return Err("unsupported partitioned projection stage".into());
            }
            let (rows, timestep_limit) = r.partial(system.indices, &local_counts, cell_rate)?;
            let raw_curl = system.physical(self, &rows.raw)?;
            let geom_rate =
                self.magnetic
                    .local_rate(&self.epoch.support, velocity, a, slots, system.indices);
            system.check(geom_rate.is_ok())?;
            let defect = geom_rate?
                .into_iter()
                .enumerate()
                .map(|(k, rate)| sub(sub(rows.target[k], rate), raw_curl[k]))
                .collect();
            return Ok(Rates {
                limited_slopes,
                closing: None,
                timestep_limit,
                cell_timestep_limits: rows.limits,
                riemann_solves: rows.counts.solves,
                raw: rows.raw,
                chi: rows.chi,
                defect,
                face_flux: BTreeMap::new(),
                averages: BTreeMap::new(),
                epoch: g.epoch(),
                face_rows,
                average_rows: average_data,
                face_reconstruction_fallbacks: rows.counts.fallback,
                dual: None,
            });
        }
        // In the keyed owner path the producer computes target - dC/dt A.
        // Preserve the original subtraction order. Only that vector enters
        // the existing rate exchange, never a table of derivative coefficients.
        let sync = if KEYED && route.is_some() {
            self.magnetic.synchronized_rows()
        } else {
            None
        };
        // A synchronized Lloyd window still uses keyed cell derivatives,
        // but the incident fluxes go only to the native witness writer.
        let publish = KEYED && !route.is_some_and(|r| r.lloyd_close);
        let mut collected = None;
        let mut closing = None;
        let owner_defect = owner_close && op.targets().is_some();
        if let Some(route) = route {
            let generation = sync.map(|_| {
                let mut w = mhd_io::Encoder::new();
                w.bytes(&motion.trajectory_digest());
                if route.writer_cells.is_some() {
                    w.usize(route.transport.rank_count().get());
                    for &owner in route.cells {
                        w.usize(owner);
                    }
                }
                w.floats(&g.domain().anchor);
                w.floats(&g.domain().width);
                if let Some(key) = subset.and_then(|s| s.closing_key) {
                    if inputs.is_some() {
                        // Producer hashes already bind every A and phi in cell order.
                        if owner_defect {
                            w.bytes(b"owner-close-defect-v1");
                        } else {
                            w.bytes(b"owner-close-inputs-v1");
                        }
                        w.bytes(&key);
                        for cell in g.cells() {
                            w.floats(&cell.generator.position);
                        }
                    } else {
                        w.bytes(b"owner-gas-close-v1");
                        w.bytes(&key);
                        for (i, cell) in g.cells().iter().enumerate() {
                            w.floats(&cell.generator.position);
                            w.floats(&av[i]);
                            w.float(scalar[i][0]);
                        }
                    }
                } else {
                    for (cell, state) in g.cells().iter().zip(state) {
                        w.floats(&cell.generator.position);
                        w.floats(&state.potential);
                        w.floats(&state.conserved);
                        w.float(state.phi);
                    }
                }
                mhd_io::digest(&[&w.finish()])
            });
            let evaluate = |i| -> Result<_> {
                let (raw, chi, mut target, bound) = cell_rate(i)?;
                if let Some(op) = sync {
                    target = sub(
                        target,
                        op.apply_owned_row(&self.epoch.support, &self.magnetic.rates, a, slots, i)?,
                    );
                }
                Ok((raw, chi, target, bound))
            };
            let rows = if route.writer_cells.is_some() {
                let key = generation.ok_or("writer rates require synchronized derivatives")?;
                route
                    .on_writer(
                        key,
                        &local_counts,
                        evaluate,
                        owner_defect.then_some(self.epoch),
                    )
                    .map(|(rows, summary)| {
                        closing = Some(summary);
                        rows
                    })
            } else {
                route.collect::<KEYED>(mesh, &face_rows, generation, &local_counts, evaluate)
            };
            if sync.is_some() {
                // A single bad recipient must reject before any peer commits.
                route.transport.agree_bytes(&[u8::from(rows.is_ok())])?;
            }
            let mut rows = rows?;
            if publish {
                face_rows = std::mem::take(&mut rows.published);
            }
            riemann_solves = rows.counts.solves;
            face_reconstruction_fallbacks = rows.counts.fallback;
            collected = Some(rows);
        }
        let (maps, cells) = parallel::overlap(
            || {
                if !publish {
                    return (BTreeMap::new(), BTreeMap::new(), None, BTreeMap::new());
                }
                // Without the faces whose rates only other processes have.
                fn keyed<const N: usize>(
                    g: &ValidatedGeometry3,
                    rows: &[[f64; N]],
                ) -> BTreeMap<FaceKey3, [f64; N]> {
                    let own = |&(j, _): &(usize, _)| g.is_own_face(j);
                    let rows = g.face_keys().zip(rows.iter().copied()).enumerate();
                    rows.filter(own).map(|(_, row)| row).collect()
                }
                let face_flux = keyed(g, &face_rows);
                let entropy_flux = keyed(g, &entropy_rows);
                let cells = |rows: &[[f64; 1]]| -> BTreeMap<_, _> {
                    mesh.cell_metrics()
                        .map(|c| c.id)
                        .zip(rows.iter().copied())
                        .collect()
                };
                let entropy_averages = entropy.map(|_| cells(&entropy_average_rows));
                let averages: BTreeMap<_, _> = mesh
                    .cell_metrics()
                    .map(|cell| cell.id)
                    .zip(average_data.iter().copied())
                    .collect();
                (face_flux, entropy_flux, entropy_averages, averages)
            },
            || -> Result<_> {
                let geom_rate = if sync.is_some() {
                    None
                } else {
                    Some(self.magnetic.rate(&self.epoch.support, velocity, a)?)
                };
                let (raw, chi, target, timestep_limit, cell_timestep_limits) = if let Some(rows) =
                    collected
                {
                    let bound = closing.as_ref().map_or_else(
                        || rows.limits.iter().copied().fold(f64::INFINITY, f64::min),
                        |summary| summary.bounds[0],
                    );
                    (rows.raw, rows.chi, rows.target, bound, rows.limits)
                } else {
                    let mut raw = Vec::with_capacity(n);
                    let mut chi = Vec::with_capacity(n);
                    let mut target = Vec::with_capacity(n);
                    let mut cell_timestep_limits = Vec::with_capacity(n);
                    let mut timestep_limit = f64::INFINITY;
                    let mut collect = |_, result: Result<divided::CellRate>| -> Result<()> {
                        let (rate, cleaning_rate, physical, bound) = result?;
                        timestep_limit = timestep_limit.min(bound);
                        cell_timestep_limits.push(bound);
                        chi.push(cleaning_rate);
                        raw.push(rate.combine(rate.transport));
                        target.push(physical);
                        observe(rate, physical);
                        Ok(())
                    };
                    if divided {
                        let (write, read) = (divided::write_rate, divided::read_rate);
                        for row in divided::map_shared(near.is_some(), n, cell_rate, write, read)? {
                            collect(0, Ok(row))?;
                        }
                    } else {
                        parallel::visit_ordered(n, STAGE_BATCH, STAGE_GRAIN, cell_rate, collect)?;
                    }
                    (raw, chi, target, timestep_limit, cell_timestep_limits)
                };
                if owner_defect {
                    // The owners computed complete defects in the target slots.
                    return Ok((raw, chi, target, timestep_limit, cell_timestep_limits));
                }
                if closing.is_some() && raw.is_empty() {
                    return Ok((raw, chi, Vec::new(), timestep_limit, cell_timestep_limits));
                }
                let raw_curl = self.magnetic.field(&self.epoch.support, &raw)?;
                let defect: Vec<_> = (0..n)
                    .map(|i| {
                        let source = geom_rate
                            .as_ref()
                            .map_or(target[i], |r| sub(target[i], r[i]));
                        sub(source, raw_curl[i])
                    })
                    .collect();
                Ok((raw, chi, defect, timestep_limit, cell_timestep_limits))
            },
        );
        let averages_rows = average_data;
        let (face_flux, entropy_flux, entropy_averages, averages) = maps;
        let (raw, chi, defect, timestep_limit, cell_timestep_limits) = cells?;
        if let Some(rates) = dual.as_mut() {
            rates.entropy_flux = entropy_flux;
            rates.entropy_averages = entropy_averages.unwrap_or_default();
            rates.entropy_rows = entropy_rows;
            rates.entropy_average_rows = entropy_average_rows;
        }
        if !timestep_limit.is_finite() || timestep_limit <= 0. {
            return Err("invalid MHD timestep limit".into());
        }
        Ok(Rates {
            limited_slopes,
            closing,
            timestep_limit,
            cell_timestep_limits,
            riemann_solves,
            raw,
            chi,
            defect,
            face_flux,
            averages,
            epoch: g.epoch(),
            face_rows,
            average_rows: averages_rows,
            face_reconstruction_fallbacks,
            dual,
        })
    }
}

#[cfg(test)]
mod compact_donor_tests {
    use super::*;

    #[test]
    fn assigned_face_fits_reproduce_polynomials_across_periodic_images() -> Result<()> {
        let sites = super::super::tests::cubic_jitter_sites();
        let geometry = HalfSpaceOracle3::build_supported_periodic(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
        )?;
        let g = geometry.geometry();
        let field = Arc::new(SharedFaceCurl3::from_validated(g)?);
        let build = |ids| {
            CellAverageFaceFits::build(g, &field, FaceReconstruction3::CompactCellAverages, ids)
        };
        let full = build(None)?;
        let sample = |i: usize| [(i as f64 * 0.19).sin()];
        let evaluate = |fit: &CellAverageFaceFit, i: usize| {
            let samples = fit.owners.iter().copied().map(sample).collect::<Vec<_>>();
            fit.fit
                .reconstruct(sample(i), &samples)
                .unwrap()
                .average([0.03, -0.01, 0.07], [[0.; 3]; 3])
                .unwrap()[0]
                .to_bits()
        };
        let mut coverage = vec![false; sites.len()];
        for rank in 0..5 {
            let ids = FacePartition {
                rank,
                size: NonZeroUsize::new(5).unwrap(),
                curve: parallel::partition::Curve::PeanoHilbert,
            }
            .endpoints(field.mesh())?;
            let cut = build(Some(ids.clone()))?;
            assert_eq!(cut.len(), ids.len());
            for (&i, entry) in ids.iter().zip(&cut.fits) {
                coverage[i] = true;
                assert_eq!(entry.owners, full.fits[i].owners);
                assert_eq!(evaluate(entry, i), evaluate(&full.fits[i], i));
            }
        }
        assert!(coverage.into_iter().all(|yes| yes));
        assert_eq!(build(Some(Vec::new()))?.len(), 0);
        assert!(build(Some(vec![2, 2])).is_err());
        Ok(())
    }

    #[test]
    fn uniform_motion_requires_matching_owners_and_exact_velocities() {
        use moving_mesh::parallel::partition::EntityId;
        let ids = [1, 2, 3].map(|i| CellId::new(EntityId::new(1, i)));
        let v = [0.5, -0.25, 0.125];
        let mut velocity: BTreeMap<_, _> = ids.iter().map(|&id| (id, v)).collect();
        assert_eq!(uniform_generator_mean(ids.into_iter(), &velocity), Some(v));
        assert_eq!(
            uniform_generator_mean(ids.into_iter().rev(), &velocity),
            None
        );
        assert_eq!(
            uniform_generator_mean(ids[1..].iter().copied(), &velocity),
            None
        );
        velocity.insert(ids[1], [0.5, -0.25, 0.125 + f64::EPSILON]);
        assert_eq!(uniform_generator_mean(ids.into_iter(), &velocity), None);
        velocity.values_mut().for_each(|w| *w = [0.; 3]);
        assert_eq!(
            uniform_generator_mean(ids.into_iter(), &velocity),
            Some([0.; 3])
        );
        velocity.insert(ids[2], [0., -0., 0.]);
        assert_eq!(uniform_generator_mean(ids.into_iter(), &velocity), None);
    }

    #[test]
    fn fallback_slope_reproduces_the_full_gas_limiter_bitwise() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = super::super::tests::cubic_jitter_sites();
        let g = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        let mesh = OperatorMesh3::from_validated(g.geometry()).unwrap();
        let values: Vec<[f64; 8]> = (0..sites.len())
            .map(|i| std::array::from_fn(|k| ((i * (k + 1)) % 17) as f64 - 8.))
            .collect();
        let fits: Vec<_> = (0..sites.len())
            .map(|i| mesh.fit(i, FitOrder3::Linear).unwrap())
            .collect();
        let slopes: Vec<_> = fits
            .iter()
            .map(|fit| gradients(fit, &values).unwrap())
            .collect();
        let mask: Vec<_> = (0..mesh.face_count()).map(|j| j % 4 != 0).collect();
        for resolved in [None, Some(mask.as_slice())] {
            for (i, fit) in fits.iter().enumerate() {
                let full = limited_on_faces(&mesh, i, &values, &slopes, false, resolved);
                let fallback = fallback_slope(&mesh, i, fit, &values, resolved).unwrap();
                assert_eq!(
                    full.map(|v| v.map(f64::to_bits)),
                    fallback.map(|v| v.map(f64::to_bits))
                );
            }
        }
    }

    #[test]
    fn roundoff_area_policy_excludes_only_selected_limiter_constraints() {
        let at_unit_volume = 64. * f64::EPSILON;
        assert!(!is_resolved_face(at_unit_volume, 1.));
        assert!(is_resolved_face(at_unit_volume, 0.125));
        assert!(!is_resolved_face(0.125 * at_unit_volume, 0.125));
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = super::super::tests::cubic_jitter_sites();
        let g = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        let mesh = OperatorMesh3::from_validated(g.geometry()).unwrap();
        let values = vec![[1.]; sites.len()];
        let gradient = [[1., 0.4, -0.23]];
        let grads = vec![gradient; sites.len()];
        let resolved = resolved_gas_faces(&mesh);
        assert_eq!(resolved.len(), mesh.face_count());
        assert!(resolved.iter().all(|face| *face));
        let ordinary = limited(&mesh, 0, &values, &grads, false);
        assert_eq!(ordinary, [[0.; 3]]);
        assert_eq!(
            limited_on_faces(&mesh, 0, &values, &grads, false, Some(&resolved)),
            ordinary
        );
        let muted = vec![false; mesh.face_count()];
        assert_eq!(
            limited_on_faces(&mesh, 0, &values, &grads, false, Some(&muted)),
            gradient
        );
    }

    #[test]
    fn directional_upwind_is_continuous_at_the_geometric_donor_switch() {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites = super::super::tests::cubic_jitter_sites();
        let g = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
        let mesh = OperatorMesh3::from_validated(g.geometry()).unwrap();
        let eps = 2.0_f64.powi(-30);
        let (i, fit, toward_owner, toward_peer) = (0..sites.len())
            .find_map(|i| {
                let fit = CellFits::build(&mesh, i).unwrap();
                let (j, forward) = fit.samples[0];
                let (other, offset, _) = side(&mesh, i, j, forward);
                if other == i {
                    return None;
                }
                let coefficient = std::array::from_fn(|k| {
                    -fit.faces.coefficients()[k + 1][1..].iter().sum::<f64>()
                });
                let tangential = axpy(
                    coefficient,
                    -dot(offset, coefficient) / dot(offset, offset),
                    offset,
                );
                let toward_owner = axpy(tangential, -eps, offset);
                let toward_peer = axpy(tangential, eps, offset);
                let isolated = fit.samples[1..].iter().all(|&(j, forward)| {
                    let (_, d, _) = side(&mesh, i, j, forward);
                    (dot(toward_owner, d) < 0.) == (dot(toward_peer, d) < 0.)
                });
                (isolated
                    && dot(toward_owner, offset) < 0.
                    && dot(toward_peer, offset) > 0.
                    && fit.directional_weights(tangential)[0] > 1e-3)
                    .then_some((i, fit, toward_owner, toward_peer))
            })
            .expect("a geometric switch of the reference sample on the unstructured fixture");
        let (j, forward) = fit.samples[0];
        let (other, d, _) = side(&mesh, i, j, forward);
        let mut a = vec![[0.; 3]; sites.len()];
        a[other] = [1., -2., 4.];
        let limited = vec![[[0.; 3]; 3]; sites.len()];
        let measure = |direction| {
            (
                fit.potential_transport(&mesh, i, direction, &a, &limited)
                    .unwrap(),
                fit.directional_potential_transport(&mesh, i, direction, &a, &limited)
                    .unwrap(),
            )
        };
        let lo = measure(toward_owner);
        let hi = measure(toward_peer);
        let scale = fit.directional_weights(axpy(toward_owner, eps, d))[0];
        let expected = a[other].map(|x| scale * x);
        let old_jump = sub(hi.0, lo.0);
        let error = sub(old_jump, expected);
        let continuous_jump = sub(hi.1, lo.1);
        assert!(dot(old_jump, old_jump).sqrt() > 1e-3);
        assert!(dot(error, error).sqrt() < 1e-6);
        assert!(dot(continuous_jump, continuous_jump).sqrt() < 1e-6);
        let constant = vec![[2., -3., 6.]; sites.len()];
        assert_eq!(
            fit.directional_potential_transport(&mesh, i, toward_peer, &constant, &limited)
                .unwrap(),
            [0.; 3]
        );
        println!(
            "DIRECTIONAL_UPWIND_SWITCH {scale:.17e} {:.17e} {:.17e}",
            dot(old_jump, old_jump).sqrt(),
            dot(continuous_jump, continuous_jump).sqrt()
        );
    }

    #[test]
    fn wide_center_keeps_the_compact_jump_in_either_face_orientation() {
        let compact = [[3.; 8], [5.; 8]];
        let offsets = [[0.25, 0.125, 0.], [-0.5, 0.25, 0.]];
        let left = [[4.; 8], [8.; 8], [0.; 8]];
        let right = [[2.; 8], [0.; 8], [0.; 8]];
        let traces = with_wide_center(compact, offsets, [&left, &right]);
        assert_eq!(traces, [[3.5; 8], [5.5; 8]]);
        assert_eq!(
            with_wide_center(
                [compact[1], compact[0]],
                [offsets[1], offsets[0]],
                [&right, &left]
            ),
            [traces[1], traces[0]]
        );
        assert_eq!(
            with_wide_center(compact, offsets, [&[[0.; 8]; 3]; 2]),
            compact
        );
    }

    #[test]
    fn one_ring_recovers_all_quadratic_slopes_on_an_asymmetric_product() {
        let planes = [0.0625, 0.21875, 0.46875, 0.59375, 0.90625];
        let sites: Vec<_> = (0..125)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(0, i as u64, Image3::ZERO).owner,
                position: [i % 5, i / 5 % 5, i / 25].map(|j| planes[j]),
                winding: Image3::ZERO,
            })
            .collect();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let oracle = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let mesh = OperatorMesh3::from_validated(oracle.geometry()).unwrap();
        let owner = 62;
        let center = mesh.cell_at(owner).centroid;
        let values: Vec<_> = mesh
            .cell_metrics()
            .map(|c| {
                let [x, y, z] = sub(c.centroid, center);
                [
                    2. + x + 2. * y - 3. * z + 4. * x * x + x * y,
                    -1. - 2. * x + y + z + 3. * y * y - x * z,
                    0.5 + 3. * x - y + z + 2. * z * z + y * z,
                ]
            })
            .collect();
        let cell = CellFits::build(&mesh, owner).unwrap();
        let wide = mesh.fit(owner, FitOrder3::Quadratic).unwrap();
        let corrected = cell.compact_donor_slopes(&wide, &values).unwrap();
        let raw = gradients(&cell.linear, &values).unwrap();
        let exact = [[1., 2., -3.], [-2., 1., 1.], [3., -1., 1.]];
        let error = |g: [Vec3; 3]| {
            g.into_iter()
                .flatten()
                .zip(exact.into_iter().flatten())
                .map(|(a, b)| (a - b).abs())
                .fold(0.0_f64, f64::max)
        };
        assert!(error(raw) > 1e-3);
        assert!(error(corrected) < 1e-12);
    }
}
