//! Instantaneous Reynolds rates on a smooth branch of an accepted Voronoi geometry.
use super::moments::{Sum, add, dot, norm, scale, sub};
use super::{
    Boundary3, CellRef3, FaceRef3, GeometryEpoch3, GeometryError3, Near3, SharedFace3,
    ValidatedGeometry3, Vec3,
};
mod local;
mod owned;
use galaxy_types::CellId;
pub use local::{LocalMotionPlan3, LocalMotionRates3};
use mhd_parallel::peers;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FaceMotionRate3 {
    /// Canonical outward normal speed at the face's area centroid.
    pub normal_speed: f64,
    /// Tangential gradient of the affine normal speed (inverse time).
    pub normal_speed_gradient: Vec3,
    /// Integral of normal speed, positive outward from the canonical left owner.
    pub volume_flux: f64,
    /// Integral of (x - face_centroid) times normal speed over this face.
    pub central_moment_flux: Vec3,
}

impl FaceMotionRate3 {
    /// A face away from the own cells of a peer.
    const UNKNOWN: Self = Self {
        normal_speed: f64::NAN,
        normal_speed_gradient: [f64::NAN; 3],
        volume_flux: f64::NAN,
        central_moment_flux: [f64::NAN; 3],
    };
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CellMotionRate3 {
    pub volume_rate: f64,
    /// Physical derivative of the geometric centroid in a continuous chart.
    pub centroid_velocity: Vec3,
}

/// One geometry epoch and one prescribed velocity field. Lookups require handles
/// from that geometry, including when a rebuild retained exactly the same IDs.
#[derive(Clone, Debug)]
pub struct MotionRates3 {
    epoch: GeometryEpoch3,
    trajectory_digest: [u8; 32],
    faces: Vec<FaceMotionRate3>,
    cells: Vec<CellMotionRate3>,
    cut: Option<owned::Cut>,
}

impl MotionRates3 {
    pub fn epoch(&self) -> GeometryEpoch3 {
        self.epoch
    }

    /// Identity of the prescribed generator and wall velocity words in persistent-ID order.
    pub fn trajectory_digest(&self) -> [u8; 32] {
        self.trajectory_digest
    }

    pub fn face(&self, face: FaceRef3) -> Result<&FaceMotionRate3, GeometryError3> {
        if face.epoch() != self.epoch {
            return Err(GeometryError3::EpochMismatch);
        }
        let i = face.index() as usize;
        let slot = match &self.cut {
            Some(cut) => cut.face(i).ok_or(GeometryError3::InvalidLocalIndex)?,
            None => i,
        };
        self.faces
            .get(slot)
            .ok_or(GeometryError3::InvalidLocalIndex)
    }

    pub fn cell(&self, cell: CellRef3) -> Result<&CellMotionRate3, GeometryError3> {
        if cell.epoch() != self.epoch {
            return Err(GeometryError3::EpochMismatch);
        }
        let i = cell.index() as usize;
        let slot = match &self.cut {
            Some(cut) => cut.cell(i).ok_or(GeometryError3::InvalidLocalIndex)?,
            None => i,
        };
        self.cells
            .get(slot)
            .ok_or(GeometryError3::InvalidLocalIndex)
    }

    pub(crate) fn with_periodic_translation(
        mut self,
        geometry: &ValidatedGeometry3,
        translation: Vec3,
    ) -> Result<Self, GeometryError3> {
        if self.epoch != geometry.epoch() {
            return Err(GeometryError3::EpochMismatch);
        }
        if self.cut.is_some() {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        if geometry.domain().boundary != Boundary3::Periodic {
            return Err(GeometryError3::InvalidDomain);
        }
        if !translation.into_iter().all(f64::is_finite) {
            return Err(GeometryError3::Unrepresentable(
                "periodic motion translation",
            ));
        }
        if translation == [0.; 3] {
            return Ok(self);
        }
        for (rate, face) in self.faces.iter_mut().zip(geometry.faces()) {
            rate.normal_speed += dot(translation, face.normal);
            rate.volume_flux = rate.normal_speed * face.area;
            if !rate.normal_speed.is_finite() || !rate.volume_flux.is_finite() {
                return Err(GeometryError3::Unrepresentable("translated normal speed"));
            }
        }
        for rate in &mut self.cells {
            // A uniform translation contributes zero to the closed surface
            // volume derivative and translates each physical centroid.
            rate.centroid_velocity = add(rate.centroid_velocity, translation);
            if !rate.centroid_velocity.into_iter().all(f64::is_finite) {
                return Err(GeometryError3::Unrepresentable(
                    "translated centroid velocity",
                ));
            }
        }
        let mut trajectory = mhd_io::Encoder::new();
        trajectory.string("m2c-periodic-translation-velocity-v1");
        trajectory.bytes(&self.trajectory_digest);
        trajectory.floats(&translation);
        self.trajectory_digest = mhd_io::digest(&[&trajectory.finish()]);
        Ok(self)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MotionRateError3 {
    VelocityCatalogMismatch,
    NonFiniteVelocity(CellId),
    NonFiniteWallVelocity,
    Unrepresentable(&'static str),
}

impl std::fmt::Display for MotionRateError3 {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::VelocityCatalogMismatch => f.write_str("velocity and geometry cell IDs differ"),
            Self::NonFiniteVelocity(id) => write!(f, "nonfinite velocity for {}", id.entity()),
            Self::NonFiniteWallVelocity => f.write_str("nonfinite translating-wall velocity"),
            Self::Unrepresentable(q) => write!(f, "unrepresentable {q}"),
        }
    }
}

impl std::error::Error for MotionRateError3 {}

pub(super) fn face_rate(
    face: &SharedFace3,
    separation: Vec3,
    pair: Option<(Vec3, Vec3)>,
    wall_velocity: Vec3,
) -> Result<FaceMotionRate3, MotionRateError3> {
    let normal = face.normal;
    let (normal_speed, gradient) = if let Some((left, right)) = pair {
        let half_distance = 0.5 * norm(separation);
        let half_difference = sub(scale(left, 0.5), scale(right, 0.5));
        let slope = half_difference.map(|x| x / half_distance);
        let average = add(scale(left, 0.5), scale(right, 0.5));
        let skew = sub(face.centroid_offset, scale(separation, 0.5));
        (
            dot(average, normal) + dot(slope, skew),
            sub(slope, scale(normal, dot(slope, normal))),
        )
    } else {
        (dot(wall_velocity, normal), [0.0; 3])
    };
    let volume_flux = face.area * normal_speed;
    let central_moment_flux = face
        .covariance()
        .map_err(|_| MotionRateError3::Unrepresentable("missing surface covariance"))?
        .map(|row| face.area * dot(row, gradient));
    if ![normal_speed, volume_flux]
        .into_iter()
        .chain(gradient)
        .chain(central_moment_flux)
        .all(f64::is_finite)
    {
        return Err(MotionRateError3::Unrepresentable("face motion rate"));
    }
    Ok(FaceMotionRate3 {
        normal_speed,
        normal_speed_gradient: gradient,
        volume_flux,
        central_moment_flux,
    })
}

fn trajectory(
    geometry: &ValidatedGeometry3,
    velocities: &BTreeMap<CellId, Vec3>,
    wall_velocity: Vec3,
) -> Result<[u8; 32], MotionRateError3> {
    if !geometry
        .cells()
        .iter()
        .map(|c| &c.generator.id)
        .eq(velocities.keys())
    {
        return Err(MotionRateError3::VelocityCatalogMismatch);
    }
    if !wall_velocity.into_iter().all(f64::is_finite) {
        return Err(MotionRateError3::NonFiniteWallVelocity);
    }
    let mut trajectory = mhd_io::Encoder::new();
    trajectory.string("m2c-prescribed-linear-velocity-v1");
    trajectory.floats(&wall_velocity);
    trajectory.usize(velocities.len());
    for (&id, velocity) in velocities {
        if !velocity.iter().copied().all(f64::is_finite) {
            return Err(MotionRateError3::NonFiniteVelocity(id));
        }
        trajectory.u64(id.entity().namespace());
        trajectory.u64(id.entity().counter());
        trajectory.floats(velocity);
    }
    Ok(mhd_io::digest(&[&trajectory.finish()]))
}

/// Evaluate S3–S4 at this geometry. Velocities must cover every real generator.
/// The wall argument is the shared velocity of a translating cuboid; use zero
/// for stationary walls. A periodic domain has no physical wall contributions.
pub fn prescribed_motion_rates3(
    geometry: &ValidatedGeometry3,
    velocities: &BTreeMap<CellId, Vec3>,
    wall_velocity: Vec3,
) -> Result<MotionRates3, MotionRateError3> {
    let trajectory_digest = trajectory(geometry, velocities, wall_velocity)?;
    let velocities: Vec<_> = velocities.values().copied().collect();
    // The oracle already retained this lifted difference from the exact image
    // geometry, including the full box span on a periodic self-face.
    let mut separations = vec![[0.0; 3]; geometry.faces().len()];
    let near = geometry.near().map(Near3::cells);
    let present = |&(i, _): &(usize, _)| near.is_none_or(|near| near[i]);
    for (_, cell) in geometry.cells().iter().enumerate().filter(present) {
        for inc in cell
            .checked_incidences()
            .map_err(|_| MotionRateError3::Unrepresentable("missing cell incidences"))?
        {
            if inc.sign < 0 {
                separations[inc.face as usize] = scale(inc.chart_translation, -1.0);
            }
        }
    }
    let own = geometry.near().map(Near3::own);
    let is_own = |i: u32| own.as_ref().is_none_or(|own| own.contains(&(i as usize)));
    let faces = crate::parallel::map(geometry.faces().len(), |i| {
        let face = &geometry.faces()[i];
        if !is_own(face.left) && !face.right.is_some_and(is_own) {
            return Ok(FaceMotionRate3::UNKNOWN);
        }
        face_rate(
            &geometry.faces()[i],
            separations[i],
            geometry.faces()[i].right.map(|r| {
                (
                    velocities[geometry.faces()[i].left as usize],
                    velocities[r as usize],
                )
            }),
            wall_velocity,
        )
    })
    .into_iter()
    .collect::<Result<Vec<_>, _>>();
    let rate = |i: usize, faces: &[FaceMotionRate3]| {
        cell_rate(&geometry.cells()[i], geometry.faces(), faces)
    };
    let count = geometry.cells().len();
    let (faces, cells) = match own {
        None => {
            let faces = faces?;
            let cells = crate::parallel::map(count, |i| rate(i, &faces));
            (faces, cells.into_iter().collect::<Result<Vec<_>, _>>()?)
        }
        Some(own) => {
            // Each peer has the faces of its own cells. An error of one
            // peer is an error of all.
            let failed = MotionRateError3::Unrepresentable("cell motion of a peer");
            let peers = peers::current().ok_or(failed)?;
            let mine = faces.as_ref().ok().and_then(|faces| {
                let cells = crate::parallel::map(own.len(), |k| rate(own.start + k, faces));
                cells.into_iter().collect::<Result<Vec<_>, _>>().ok()
            });
            let write = |c: &CellMotionRate3, out: &mut Vec<f64>| {
                out.push(c.volume_rate);
                out.extend(c.centroid_velocity);
            };
            let cells = peers::share_rows(&*peers, count, mine, write, |words| {
                Some(CellMotionRate3 {
                    volume_rate: words.float()?,
                    centroid_velocity: words.floats()?,
                })
            });
            (faces?, cells.ok_or(failed)?)
        }
    };
    Ok(MotionRates3 {
        epoch: geometry.epoch(),
        trajectory_digest,
        cut: None,
        faces,
        cells,
    })
}

fn cell_rate(
    cell: &super::CellGeometry3,
    geometry: &[SharedFace3],
    faces: &[FaceMotionRate3],
) -> Result<CellMotionRate3, MotionRateError3> {
    cell_rate_with(cell, |i| Ok((geometry[i].centroid_offset, faces[i])))
}

fn cell_rate_with(
    cell: &super::CellGeometry3,
    lookup: impl Fn(usize) -> Result<(Vec3, FaceMotionRate3), MotionRateError3>,
) -> Result<CellMotionRate3, MotionRateError3> {
    let mut volume = Sum::default();
    let mut moment = [Sum::default(); 3];
    for inc in &cell.incidences {
        let i = inc.face as usize;
        let (offset, rate) = lookup(i)?;
        let local_face = add(offset, inc.chart_translation);
        let arm = sub(local_face, cell.centroid_offset);
        let sign = f64::from(inc.sign);
        volume.add(sign * rate.volume_flux);
        for (k, sum) in moment.iter_mut().enumerate() {
            sum.add(sign * (arm[k] * rate.volume_flux + rate.central_moment_flux[k]));
        }
    }
    let volume_rate = volume.get();
    let centroid_velocity = moment.map(|s| s.get() / cell.volume);
    if !volume_rate.is_finite() || !centroid_velocity.into_iter().all(f64::is_finite) {
        return Err(MotionRateError3::Unrepresentable("cell motion rate"));
    }
    Ok(CellMotionRate3 {
        volume_rate,
        centroid_velocity,
    })
}
