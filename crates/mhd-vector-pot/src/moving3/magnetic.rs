//! Bind the selected magnetic field and its geometry rate to one time side.
use super::*;
use crate::operators3::{MovingCubicFaceCurl3, MovingSharedFaceCurl3};
use moving_mesh::parallel::peers::{self, noted};
use moving_mesh::three_d::operator_mesh::MetricRadius3;

enum Curl {
    Quadratic(MovingSharedFaceCurl3),
    // Keyed derivatives are always local. With owner-held input stencils,
    // a synchronized Lloyd close can also omit unrelated static fits.
    Synchronized(MovingSharedFaceCurl3),
    Cubic {
        op: MovingCubicFaceCurl3,
        samples: Arc<SharedFaceCurl3>,
    },
}

pub(super) struct MagneticStage {
    curl: Curl,
    pub(super) rates: PrescribedPolygonRates3,
}

/// Some peer could not compute the motion of its own polygons. All peers get
/// this error, and only a mesh with all polygons can tell why.
#[derive(Debug)]
pub(super) struct DividedPolygons;

impl std::fmt::Display for DividedPolygons {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("a peer has no motion of its own polygons")
    }
}

impl std::error::Error for DividedPolygons {}

/// The verdict of all peers if each one saw only its own faces.
pub(super) fn agreed(divided: bool, good: bool) -> bool {
    if divided { peers::agree(good) } else { good }
}

/// The motion of all polygons, or of the own ones if peers divided them.
fn polygon_rates(
    support: &SupportedGeometry3,
    velocity: &BTreeMap<CellId, Vec3>,
) -> Result<std::result::Result<PrescribedPolygonRates3, GeometryError3>> {
    let rates = noted("face motion", || {
        PrescribedPolygonRates3::build(support, velocity)
    });
    let divided = support.own_faces().is_some();
    if divided && !agreed(divided, rates.is_ok()) {
        return Err(Box::new(DividedPolygons));
    }
    Ok(rates)
}

impl MagneticStage {
    /// A full topological opening on the same supported mesh. Recompute
    /// every polygon velocity and every coefficient of the curl derivative.
    pub(super) fn refresh_full(
        &self,
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
    ) -> Result<Self> {
        let Curl::Quadratic(op) = &self.curl else {
            return Err("unsupported fixed-support magnetic refresh".into());
        };
        let rates = polygon_rates(support, velocity)??;
        let curl = Curl::Quadratic(op.redifferentiate(support, &rates)?);
        Ok(Self { curl, rates })
    }

    pub(super) fn local(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        ids: &[usize],
        field: SharedFaceCurl3,
    ) -> Result<Self> {
        let rates = if support.support_ordinals().is_some() {
            PrescribedPolygonRates3::build_incident(support, velocity)?
        } else {
            PrescribedPolygonRates3::build(support, velocity)?
        };
        Self::from_local_rates(support, ids, Arc::new(field), rates)
    }

    pub(super) fn from_local_rates(
        support: &SupportedGeometry3,
        ids: &[usize],
        field: Arc<SharedFaceCurl3>,
        rates: PrescribedPolygonRates3,
    ) -> Result<Self> {
        let op = MovingSharedFaceCurl3::assemble_local(support, &rates, ids, field)?;
        Ok(Self {
            curl: Curl::Quadratic(op),
            rates,
        })
    }

    pub(super) fn close_on_owners(
        support: &SupportedGeometry3,
        ids: &[usize],
        field: Arc<SharedFaceCurl3>,
        rates: PrescribedPolygonRates3,
    ) -> Result<Self> {
        if !field.owner_columns() || support.support_ordinals().is_none() {
            return Err("synchronized curl requires incident supports and owner columns".into());
        }
        let op = MovingSharedFaceCurl3::assemble_local(support, &rates, ids, field)?;
        Ok(Self {
            curl: Curl::Synchronized(op),
            rates,
        })
    }

    pub(super) fn synchronized(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        ids: &[usize],
    ) -> Result<Self> {
        let rates = match support.support_ordinals() {
            Some(_) => PrescribedPolygonRates3::build_incident(support, velocity)?,
            None => PrescribedPolygonRates3::build_for_cells(support, velocity, ids)?,
        };
        let op = MovingSharedFaceCurl3::assemble_for(support, &rates, None, None, Some(ids))?;
        Ok(Self {
            curl: Curl::Synchronized(op),
            rates,
        })
    }

    pub(super) fn wave_row(
        &self,
        support: &SupportedGeometry3,
        i: usize,
    ) -> Result<&crate::operators3::Row<Vec3>> {
        let Curl::Quadratic(op) = &self.curl else {
            return Err("wave requires a quadratic moving curl".into());
        };
        Ok(op.motion_row(support, &self.rates, i)?)
    }

    pub(super) fn synchronized_rows(&self) -> Option<&MovingSharedFaceCurl3> {
        match &self.curl {
            Curl::Synchronized(op) => Some(op),
            _ => None,
        }
    }

    pub(super) fn build(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        method: MagneticReconstruction3,
        translation: Option<Vec3>,
        targets: Option<&[usize]>,
    ) -> Result<(Self, Option<Self>)> {
        let radius = match method {
            MagneticReconstruction3::PeriodicMetricCubic => {
                return Self::build_cubic(support, velocity, MetricRadius3::TwoAndAHalfWidths);
            }
            MagneticReconstruction3::PeriodicMetricCubicWide => {
                return Self::build_cubic(support, velocity, MetricRadius3::FourWidths);
            }
            MagneticReconstruction3::Topological => None,
            MagneticReconstruction3::PeriodicMetric => Some(MetricRadius3::FourWidths),
            MagneticReconstruction3::PeriodicMetricCompact => {
                Some(MetricRadius3::TwoAndAHalfWidths)
            }
        };
        match polygon_rates(support, velocity)? {
            Ok(rates) => {
                let rates = match translation {
                    Some(shift) => rates.with_periodic_translation(support, shift)?,
                    None => rates,
                };
                let op =
                    MovingSharedFaceCurl3::assemble_for(support, &rates, radius, None, targets)?;
                Ok((
                    Self {
                        curl: Curl::Quadratic(op),
                        rates,
                    },
                    None,
                ))
            }
            Err(GeometryError3::InvalidTopology("non-simple moving periodic vertex"))
                if radius.is_some() =>
            {
                let tangent = |side| -> Result<_> {
                    let departure = if support.is_cartesian_product() {
                        CartesianDeparture3::build(support, velocity, side)?
                    } else {
                        CartesianDeparture3::build_polygonal(support, velocity, side)?
                    };
                    let rates = PrescribedPolygonRates3::from_cartesian_departure(
                        support, velocity, &departure,
                    )?;
                    let (rates, departure) = match translation {
                        Some(shift) => (
                            rates.with_periodic_translation(support, shift)?,
                            departure.with_periodic_translation(support, shift)?,
                        ),
                        None => (rates, departure),
                    };
                    let op = MovingSharedFaceCurl3::assemble_for(
                        support,
                        &rates,
                        radius,
                        Some(&departure),
                        targets,
                    )?;
                    Ok(Self {
                        curl: Curl::Quadratic(op),
                        rates,
                    })
                };
                Ok((
                    tangent(DepartureSide3::Future)?,
                    Some(tangent(DepartureSide3::Past)?),
                ))
            }
            Err(error) => Err(error.into()),
        }
    }

    fn build_cubic(
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        radius: MetricRadius3,
    ) -> Result<(Self, Option<Self>)> {
        // The raw potential, gauge and gas fits keep their metric quadratic sampling.
        let samples = Arc::new(SharedFaceCurl3::from_validated_metric(support.geometry())?);
        let stage = |op, rates: PrescribedCubicPolygonRates3| Self {
            curl: Curl::Cubic {
                op,
                samples: Arc::clone(&samples),
            },
            rates: rates.into_polygon(),
        };
        match PrescribedCubicPolygonRates3::build(support, velocity) {
            Ok(rates) => {
                let op = MovingCubicFaceCurl3::assemble(support, &rates, radius)?;
                Ok((stage(op, rates), None))
            }
            Err(GeometryError3::InvalidTopology("non-simple moving periodic vertex"))
                if support.is_cartesian_product() =>
            {
                let tangent = |side| -> Result<_> {
                    let departure = CubicCartesianDeparture3::build_cubic(support, velocity, side)?;
                    let rates = PrescribedCubicPolygonRates3::from_cartesian_departure(
                        support, velocity, &departure,
                    )?;
                    let op = MovingCubicFaceCurl3::assemble_cartesian_departure(
                        support, &rates, &departure, radius,
                    )?;
                    Ok(stage(op, rates))
                };
                Ok((
                    tangent(DepartureSide3::Future)?,
                    Some(tangent(DepartureSide3::Past)?),
                ))
            }
            Err(error) => Err(error.into()),
        }
    }

    pub(super) fn sample_work(&self) -> Option<[usize; 6]> {
        match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => op.sample_work(),
            Curl::Cubic { .. } => None,
        }
    }

    pub(super) fn samples(&self) -> &SharedFaceCurl3 {
        self.shared_samples()
    }

    pub(super) fn shared_samples(&self) -> &Arc<SharedFaceCurl3> {
        match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => op.shared_field(),
            Curl::Cubic { samples, .. } => samples,
        }
    }

    pub(super) fn has_smooth_sample_cutoff(&self) -> bool {
        // The cubic profile constructs its raw fits only on the fixed metric
        // radius. A leaving row has zero extension for (1 - |d/hR|²)^4.
        // Every represented stage still builds and conditions its own fit.
        matches!(&self.curl, Curl::Cubic { .. })
    }

    pub(super) fn field(&self, support: &SupportedGeometry3, a: &[Vec3]) -> Result<Vec<Vec3>> {
        let _curl = moving_mesh::parallel::profile::stage("curl");
        Ok(match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => op.field().apply(a)?,
            Curl::Cubic { op, .. } => op.apply_field(support, &self.rates, a)?,
        })
    }

    pub(super) fn partial_field(
        &self,
        support: &SupportedGeometry3,
        ids: &[usize],
        slots: &[usize],
        rows: &[Vec3],
    ) -> Result<Vec<Vec3>> {
        Ok(match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => {
                op.field().partial_field(ids, slots, rows)?
            }
            Curl::Cubic { op, .. } => op.partial_field(support, &self.rates, ids, slots, rows)?,
        })
    }

    pub(super) fn rate(
        &self,
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        a: &[Vec3],
    ) -> Result<Vec<Vec3>> {
        let _curl = moving_mesh::parallel::profile::stage("curl_rate");
        Ok(match &self.curl {
            Curl::Quadratic(op) => op.apply(support, &self.rates, a)?,
            // A standalone diagnostic or serial continuation must be able
            // to apply this parent to a different input without MPI.
            Curl::Synchronized(_) => {
                if support.geometry().epoch() != self.rates.epoch() {
                    return Err(GeometryError3::EpochMismatch.into());
                }
                let dense = PrescribedPolygonRates3::build(support, velocity)?;
                if dense.cells_and_faces().trajectory_digest()
                    != self.rates.cells_and_faces().trajectory_digest()
                {
                    return Err("synchronized polygon trajectory mismatch".into());
                }
                MovingSharedFaceCurl3::assemble(support, &dense)?.apply(support, &dense, a)?
            }
            Curl::Cubic { op, .. } => op.apply_rate(support, &self.rates, a)?,
        })
    }

    pub(super) fn restricted_rows(&self) -> Option<usize> {
        match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => op.restricted_rows(),
            Curl::Cubic { .. } => None,
        }
    }

    pub(super) fn local_rate(
        &self,
        support: &SupportedGeometry3,
        velocity: &BTreeMap<CellId, Vec3>,
        a: &[Vec3],
        slots: Option<&[usize]>,
        ids: &[usize],
    ) -> Result<Vec<Vec3>> {
        if let Curl::Quadratic(op) = &self.curl
            && op.restricted_rows().is_some()
        {
            return Ok(op.apply_for(support, &self.rates, a, slots, ids)?);
        }
        if slots.is_some() {
            return Err("compact prediction requires a local curl derivative".into());
        }
        let dense = self.rate(support, velocity, a)?;
        Ok(ids.iter().map(|&i| dense[i]).collect())
    }

    pub(super) fn screen(&self, method: InductionCorrection3) -> Result<ScreenedCurl> {
        match &self.curl {
            Curl::Quadratic(op) | Curl::Synchronized(op) => ScreenedCurl::new(op.field(), method),
            Curl::Cubic { op, samples } => {
                let volumes = samples.mesh().cells().iter().map(|c| c.volume).collect();
                ScreenedCurl::from_rows(
                    volumes,
                    op.static_rows(),
                    method,
                    samples.mesh().domain().width,
                )
            }
        }
    }
}
