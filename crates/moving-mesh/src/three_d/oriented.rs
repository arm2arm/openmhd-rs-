//! Views of one canonical face in each incident generator's local coordinates.
use super::moments::{add, scale};
use super::{
    CellRef3, FaceIncidence3, FaceRef3, GeometryError3, SharedFace3, ValidatedGeometry3, Vec3,
};

/// One owner's incidence. Both owners borrow the same canonical face and area.
#[derive(Clone, Copy)]
pub struct OrientedFace3<'a> {
    pub handle: FaceRef3,
    pub shared: &'a SharedFace3,
    pub incidence: &'a FaceIncidence3,
}

impl OrientedFace3<'_> {
    pub fn outward_normal(self) -> Vec3 {
        scale(self.shared.normal, f64::from(self.incidence.sign))
    }

    pub fn centroid_offset(self) -> Vec3 {
        add(
            self.shared.centroid_offset,
            self.incidence.chart_translation,
        )
    }

    /// Counterclockwise viewed from outside this owner. Keep the canonical fan
    /// pivot on both sides so that corresponding triangles have opposite winding.
    pub fn vertices(&self) -> impl ExactSizeIterator<Item = Vec3> + '_ {
        let polygon = &self.shared.polygon;
        (0..polygon.len()).map(move |i| {
            let j = if self.incidence.sign < 0 && i != 0 {
                polygon.len() - i
            } else {
                i
            };
            add(polygon[j], self.incidence.chart_translation)
        })
    }

    /// Checked volume of the tetrahedron from the owner to this fan triangle.
    /// The zero-based triangle index follows `vertices()`, including its
    /// reversed order on the other side. The two generators have the same
    /// perpendicular distance to their bisector.
    pub fn retained_tetrahedron_volume(&self, triangle: usize) -> Option<f64> {
        let areas = &self.shared.local_fan()?.triangle_areas;
        let area = if self.incidence.sign < 0 {
            areas.iter().rev().nth(triangle)
        } else {
            areas.get(triangle)
        }?;
        Some(area * self.shared.plane_distance / 3.)
    }
}

impl ValidatedGeometry3 {
    /// An interior face appears once for each side, including both incidences
    /// of a periodic self-face. Physical wall faces have one outward incidence.
    pub fn oriented_faces(
        &self,
        owner: CellRef3,
    ) -> Result<impl ExactSizeIterator<Item = OrientedFace3<'_>>, GeometryError3> {
        let incidences = self.cell(owner)?.checked_incidences()?;
        // Never expose a partial volume fan as a valid surface integral.
        for incidence in incidences {
            self.local_face(incidence.face as usize)?
                .checked_polygon()?;
        }
        Ok(incidences.iter().map(move |incidence| OrientedFace3 {
            handle: FaceRef3 {
                epoch: self.epoch(),
                index: incidence.face,
            },
            shared: self
                .local_face(incidence.face as usize)
                .expect("checked incidence"),
            incidence,
        }))
    }
}
