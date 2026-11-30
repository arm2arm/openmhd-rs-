//! Prescribed uniform-flow reduction of S6: advance all three centroid
//! potentials and recover their magnetic field with the shared-face curl.
//! No gas variables are stepped. The analytic advective gauge has phi=0.
use super::stage::{CellFits, FacePotential, PotentialJet, gradients, limited};
use super::{Result, add, axpy, sub};
use crate::operators3::SharedFaceCurl3;
use mhd_core::cross;
use moving_mesh::{
    parallel,
    three_d::{
        ValidatedGeometry3, Vec3,
        operator_mesh::{CellId, OperatorMesh3},
        prescribed_motion_rates3,
    },
};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PrescribedFlow3 {
    pub velocity: Vec3,
    pub reference_velocity: Vec3,
    pub mean_field: Vec3,
}

/// Reconstruction used by the kinematic face derivative.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KinematicDonor3 {
    WideQuadratic,
    CompactCurvatureCorrected,
    QuadraticFace,
    CompactUpwindPoint,
    BlendedUpwindPoint,
    LowDissipationPoint,
}

/// Both stages keep centroid point samples in the persistent order of the mesh.
pub struct KinematicStep3 {
    pub predictor: Vec<Vec3>,
    pub potential: Vec<Vec3>,
    pub gauge_increment: Vec3,
}

pub struct KinematicStage3 {
    curl: SharedFaceCurl3,
    faces: Vec<CellFits>,
    donor: KinematicDonor3,
    flow: PrescribedFlow3,
    relative: Vec<Vec3>,
    max_dt: f64,
}

fn finite(v: Vec3) -> bool {
    v.into_iter().all(f64::is_finite)
}

impl KinematicStage3 {
    /// S3–S4 differentiate the actual cells from their generator velocities.
    pub fn from_geometry(
        geometry: &ValidatedGeometry3,
        generator_velocity: &BTreeMap<CellId, Vec3>,
        flow: PrescribedFlow3,
    ) -> Result<Self> {
        let motion = prescribed_motion_rates3(geometry, generator_velocity, [0.; 3])?;
        let mut rates = Vec::with_capacity(geometry.cells().len());
        for (i, cell) in geometry.cells().iter().enumerate() {
            rates.push((
                cell.generator.id,
                motion.cell(geometry.cell_ref(i)?)?.centroid_velocity,
            ));
        }
        Self::from_curl(SharedFaceCurl3::from_validated(geometry)?, &rates, flow)
    }

    /// For externally supplied polygon metrics the motion inputs are the
    /// velocities of the volume centroids in exactly the curl's owner order.
    pub fn from_curl(
        curl: SharedFaceCurl3,
        centroid_velocity: &[(CellId, Vec3)],
        flow: PrescribedFlow3,
    ) -> Result<Self> {
        let mesh = curl.mesh();
        if !finite(flow.velocity)
            || !finite(flow.reference_velocity)
            || !finite(flow.mean_field)
            || !finite(cross(
                sub(flow.velocity, flow.reference_velocity),
                flow.mean_field,
            ))
            || !finite(cross(flow.reference_velocity, flow.mean_field))
        {
            return Err("invalid uniform flow or harmonic source".into());
        }
        if centroid_velocity.len() != mesh.cells().len()
            || mesh
                .cells()
                .iter()
                .zip(centroid_velocity)
                .any(|(c, (id, v))| c.id != *id || !finite(*v))
        {
            return Err("centroid velocities must match the complete ordered owner catalog".into());
        }
        let relative: Vec<_> = centroid_velocity
            .iter()
            .map(|(_, w)| sub(*w, flow.velocity))
            .collect();
        let faces: Vec<_> = parallel::map(mesh.cells().len(), |i| CellFits::build(mesh, i))
            .into_iter()
            .collect::<Result<_>>()?;
        let mut max_dt = f64::INFINITY;
        for (f, &v) in faces.iter().zip(&relative) {
            let dt = 0.3 * f.transport_time(v);
            if !finite(v) || dt.is_nan() || dt <= 0. {
                return Err("invalid face-transport time bound".into());
            }
            max_dt = max_dt.min(dt);
        }
        Ok(Self {
            curl,
            faces,
            donor: KinematicDonor3::WideQuadratic,
            flow,
            relative,
            max_dt,
        })
    }

    pub fn mesh(&self) -> &OperatorMesh3 {
        self.curl.mesh()
    }

    /// Select the donor for both the predictor and the endpoint evaluation.
    pub fn with_donor(mut self, donor: KinematicDonor3) -> Self {
        self.donor = donor;
        self
    }

    /// Infinite for rigid comoving transport. A finite requested step also
    /// has to satisfy the independently recomputed endpoint bound.
    pub fn timestep_limit(&self) -> f64 {
        self.max_dt
    }

    pub fn magnetic(&self, potential: &[Vec3]) -> Result<Vec<Vec3>> {
        let mut b = self.curl.apply(potential)?;
        for value in &mut b {
            *value = add(*value, self.flow.mean_field);
            if !finite(*value) {
                return Err("nonfinite magnetic field".into());
            }
        }
        Ok(b)
    }

    /// Evaluate the stored-gauge potential tendency on this geometry.
    /// The harmonic gauge offset is accounted for separately by the timestep.
    pub fn potential_rate(&self, potential: &[Vec3]) -> Result<Vec<Vec3>> {
        let n = self.mesh().cells().len();
        if potential.len() != n || potential.iter().any(|&v| !finite(v)) {
            return Err("invalid centroid potential".into());
        }
        let source = cross(
            sub(self.flow.velocity, self.flow.reference_velocity),
            self.flow.mean_field,
        );
        if self.relative.iter().all(|v| *v == [0.; 3]) {
            return Ok(vec![source; n]);
        }
        let transport = match self.donor {
            KinematicDonor3::WideQuadratic | KinematicDonor3::CompactCurvatureCorrected => {
                self.linear_transport(potential)?
            }
            KinematicDonor3::QuadraticFace => {
                self.quadratic_transport(potential, FacePotential::Quadratic)?
            }
            KinematicDonor3::CompactUpwindPoint => self.quadratic_transport(
                potential,
                FacePotential::CompactPoint {
                    downstream_weight: 0.,
                },
            )?,
            KinematicDonor3::BlendedUpwindPoint => self.quadratic_transport(
                potential,
                FacePotential::CompactPoint {
                    downstream_weight: 7. / 16.,
                },
            )?,
            KinematicDonor3::LowDissipationPoint => self.quadratic_transport(
                potential,
                FacePotential::CompactPoint {
                    downstream_weight: 31. / 64.,
                },
            )?,
        };
        transport
            .into_iter()
            .map(|t| {
                let r = add(t, source);
                if !finite(r) {
                    return Err("nonfinite kinematic transport".into());
                }
                Ok(r)
            })
            .collect()
    }

    fn linear_transport(&self, potential: &[Vec3]) -> Result<Vec<Vec3>> {
        let mesh = self.mesh();
        let n = mesh.cells().len();
        let grad = parallel::map(n, |i| {
            let fit = &self.curl.fits[i];
            if self.donor == KinematicDonor3::CompactCurvatureCorrected {
                self.faces[i].compact_donor_slopes(fit, potential)
            } else {
                gradients(fit, potential)
            }
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let slopes = parallel::map(n, |i| limited(mesh, i, potential, &grad, true));
        parallel::map(n, |i| {
            self.faces[i].potential_transport(mesh, i, self.relative[i], potential, &slopes)
        })
        .into_iter()
        .collect()
    }

    fn quadratic_transport(
        &self,
        potential: &[Vec3],
        sampling: FacePotential,
    ) -> Result<Vec<Vec3>> {
        let mesh = self.mesh();
        let n = mesh.cells().len();
        let fits = parallel::map(n, |i| {
            let fit = &self.curl.fits[i];
            match sampling {
                FacePotential::Quadratic => PotentialJet::fit(fit, potential),
                FacePotential::CompactPoint { .. } => {
                    self.faces[i].compact_donor_jet(fit, potential)
                }
            }
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let jets = parallel::map(n, |i| {
            PotentialJet::limited(mesh, i, potential, &fits, sampling)
        });
        parallel::map(n, |i| {
            self.faces[i].quadratic_potential_transport(
                mesh,
                i,
                self.relative[i],
                potential,
                &jets,
                sampling,
            )
        })
        .into_iter()
        .collect()
    }

    /// Advance on the supplied beginning and end geometries of one interval.
    /// The caller can use the same map in a translating chart when all
    /// relative polygon metrics and centroid velocities are identical.
    pub fn heun_step(&self, end: &Self, potential: &[Vec3], dt: f64) -> Result<KinematicStep3> {
        if !dt.is_finite() || dt <= 0. || dt > self.max_dt.min(end.max_dt) {
            return Err("step exceeds the kinematic transport bound".into());
        }
        if self.donor != end.donor
            || self.flow != end.flow
            || self.mesh().domain() != end.mesh().domain()
            || !self
                .mesh()
                .cells()
                .iter()
                .map(|c| c.id)
                .eq(end.mesh().cells().iter().map(|c| c.id))
        {
            return Err("incompatible kinematic endpoint or owner catalog".into());
        }
        let old = self.potential_rate(potential)?;
        let predictor: Vec<_> = potential
            .iter()
            .zip(&old)
            .map(|(&a, &r)| axpy(a, dt, r))
            .collect();
        let predicted = end.potential_rate(&predictor)?;
        let result: Vec<_> = potential
            .iter()
            .zip(old.iter().zip(&predicted))
            .map(|(&a, (&l, &r))| axpy(a, dt, add(l, r).map(|v| 0.5 * v)))
            .collect();
        let gauge_increment =
            cross(self.flow.reference_velocity, self.flow.mean_field).map(|v| dt * v);
        if result.iter().any(|&v| !finite(v)) || !finite(gauge_increment) {
            return Err("nonfinite kinematic endpoint".into());
        }
        Ok(KinematicStep3 {
            predictor,
            potential: result,
            gauge_increment,
        })
    }
}
