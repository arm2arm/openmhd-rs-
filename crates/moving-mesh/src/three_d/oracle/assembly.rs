//! Match the two independently clipped exact polygons before retaining a single shared face.
use super::*;

const MATCHES_PER_BATCH: usize = 32;

pub(super) struct ClosedFace {
    face: SharedFace3,
    right_translation: Vec3,
    support: FaceSupport3,
}

impl ClosedFace {
    pub(super) fn from_owners(
        key: FaceKey3,
        mut rows: Vec<RawFace>,
        generators: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<Self> {
        let fail = || GeometryError3::FaceMismatch { key };
        rows.sort_by_key(|r| -r.plane.sign);
        let left = rows.first().ok_or_else(fail)?;
        let (right_owner, right_translation) = match key {
            FaceKey3::Boundary { .. } => {
                if rows.len() != 1 || left.plane.sign != 1 || left.plane.neighbour.is_some() {
                    return Err(fail());
                }
                (None, [0.0; 3])
            }
            FaceKey3::Interior { lo, hi, .. } => {
                if rows.len() != 2 || left.plane.sign != 1 || rows[1].plane.sign != -1 {
                    return Err(fail());
                }
                let right = &rows[1];
                if generators[left.owner].id != lo
                    || generators[right.owner].id != hi
                    || left.plane.neighbour != Some(right.owner)
                    || right.plane.neighbour != Some(left.owner)
                    || right.plane.wrapped_image != left.plane.wrapped_image.checked_neg()?
                {
                    return Err(fail());
                }
                let displacement = separation(
                    generators[left.owner],
                    generators[right.owner],
                    left.plane.wrapped_image,
                    width,
                )?;
                paired(left, right, &displacement, length)?;
                let translation = Point {
                    numerator: displacement.map(|v| v.neg()),
                    denominator: D::one(),
                }
                .scaled_f64(&D::one())?;
                (Some(right.owner as u32), translation)
            }
        };
        let left = rows.swap_remove(0);
        let integral = left.integral;
        Ok(Self {
            face: SharedFace3 {
                key,
                left: left.owner as u32,
                right: right_owner,
                right_wrapped_image: left.plane.wrapped_image,
                area: integral.area,
                normal: integral.normal,
                centroid_offset: integral.centroid,
                plane_distance: integral.distance,
                polygon: integral.polygon,
                covariance: integral.covariance,
                local_fan: integral.local_fan,
            },
            right_translation,
            support: FaceSupport3 {
                planes: left.support,
            },
        })
    }

    pub(super) fn publish(
        self,
        cells: &mut [CellGeometry3],
        faces: &mut Vec<SharedFace3>,
        catalog: Option<&mut Vec<FaceSupport3>>,
    ) -> Result<()> {
        let index =
            u32::try_from(faces.len()).map_err(|_| GeometryError3::ResourceLimit("face index"))?;
        let key = self.face.key;
        let neighbour = match key {
            FaceKey3::Interior { hi, hi_image, .. } => Some((hi, hi_image)),
            _ => None,
        };
        cells[self.face.left as usize]
            .incidences
            .push(FaceIncidence3 {
                face: index,
                sign: 1,
                neighbour,
                chart_translation: [0.0; 3],
            });
        if let Some(owner) = self.face.right {
            let FaceKey3::Interior { lo, hi_image, .. } = key else {
                return Err(GeometryError3::FaceMismatch { key });
            };
            cells[owner as usize].incidences.push(FaceIncidence3 {
                face: index,
                sign: -1,
                neighbour: Some((lo, hi_image.checked_neg()?)),
                chart_translation: self.right_translation,
            });
        }
        if let Some(output) = catalog {
            output.push(self.support);
        }
        faces.push(self.face);
        Ok(())
    }
}

/// Consume owners in persistent-ID order. The first side retains its exact
/// polygon only until the opposite owner checks it in the same periodic chart.
#[derive(Default)]
pub(super) struct PeriodicAssembly {
    cells: Vec<CellGeometry3>,
    pending: BTreeMap<FaceKey3, RawFace>,
    pending_vertices: usize,
    closed: BTreeMap<FaceKey3, Option<ClosedFace>>,
    matched: Vec<(FaceKey3, [RawFace; 2])>,
    tile: Budget,
    quality: GeometryQuality3,
}

impl PeriodicAssembly {
    pub(super) fn append(
        &mut self,
        owner: usize,
        piece: Result<OwnerAssembly>,
        sites: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<()> {
        let staged = piece.and_then(|piece| self.stage_owner(owner, piece, sites, width, length));
        if let Err(error) = staged {
            // Complete earlier pairs before returning a later failure.
            self.complete_pairs(sites, width, length)?;
            return Err(error);
        }
        Ok(())
    }

    fn stage_owner(
        &mut self,
        owner: usize,
        piece: OwnerAssembly,
        sites: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<()> {
        // The fixed all-pairs work limit applies to each 512-owner tile.
        if owner % HalfSpaceOracle3::MAX_GENERATORS == 0 {
            self.tile = Budget::default();
        }
        if !self.tile.can_append(&piece.budget) {
            return Err(GeometryError3::ResourceLimit(
                "indexed tile predicate operations",
            ));
        }
        let q = &mut self.quality;
        for (total, extra) in [
            (&mut q.predicate_operations, piece.budget.predicates),
            (&mut q.certified_contact_planes, piece.budget.contacts),
            (&mut q.clipping_planes, piece.budget.planes),
        ] {
            *total = total
                .checked_add(extra)
                .ok_or(GeometryError3::ResourceLimit("indexed work counter"))?;
        }
        self.tile.append(piece.budget);
        q.maximum_normal_closure = q
            .maximum_normal_closure
            .max(piece.quality.maximum_normal_closure);
        q.maximum_affine_closure = q
            .maximum_affine_closure
            .max(piece.quality.maximum_affine_closure);
        q.maximum_centroid_closure = q
            .maximum_centroid_closure
            .max(piece.quality.maximum_centroid_closure);
        self.cells.extend(piece.cells);
        let parallel = crate::parallel::team_size() > 1;
        for (key, sides) in piece.raw {
            for side in sides {
                if self.closed.contains_key(&key) {
                    return Err(GeometryError3::FaceMismatch { key });
                }
                if let Some(other) = self.pending.remove(&key) {
                    self.pending_vertices -= other.points.len();
                    if self.closed.len() >= 4_194_304 {
                        return Err(GeometryError3::ResourceLimit("indexed shared faces"));
                    }
                    if parallel {
                        self.closed.insert(key, None);
                        self.matched.push((key, [other, side]));
                        if self.matched.len() == MATCHES_PER_BATCH {
                            self.complete_pairs(sites, width, length)?;
                        }
                    } else {
                        let face =
                            ClosedFace::from_owners(key, vec![other, side], sites, width, length)?;
                        self.closed.insert(key, Some(face));
                    }
                } else {
                    self.pending_vertices += side.points.len();
                    if self.pending_vertices > 16 * MAX_RAW_VERTICES {
                        return Err(GeometryError3::ResourceLimit("indexed unmatched vertices"));
                    }
                    self.pending.insert(key, side);
                }
            }
        }
        Ok(())
    }

    /// Exact validation is independent between matched faces. Commit the
    /// results in the same order in which the second owner matched each face.
    pub(super) fn complete_pairs(
        &mut self,
        sites: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<()> {
        if self.matched.is_empty() {
            return Ok(());
        }
        let matched = std::mem::replace(&mut self.matched, Vec::with_capacity(MATCHES_PER_BATCH));
        let validated = crate::parallel::map_owned(matched, |(key, sides)| {
            ClosedFace::from_owners(key, Vec::from(sides), sites, width, length)
                .map(|face| (key, face))
        });
        for checked in validated {
            let (key, face) = checked?;
            let entry = self
                .closed
                .get_mut(&key)
                .ok_or(GeometryError3::FaceMismatch { key })?;
            *entry = Some(face);
        }
        Ok(())
    }

    pub(super) fn finish(
        mut self,
        domain: Domain3,
        length: f64,
        mut support: Option<&mut Vec<FaceSupport3>>,
    ) -> Result<ValidatedGeometry3> {
        if let Some((&key, _)) = self.pending.first_key_value() {
            return Err(GeometryError3::FaceMismatch { key });
        }
        let mut faces = Vec::with_capacity(self.closed.len());
        if let Some(output) = &mut support {
            output.reserve(self.closed.len());
        }
        for (key, face) in self.closed {
            face.ok_or(GeometryError3::FaceMismatch { key })?.publish(
                &mut self.cells,
                &mut faces,
                support.as_deref_mut(),
            )?;
        }
        publish_geometry(domain, self.cells, faces, length, self.quality)
    }
}
