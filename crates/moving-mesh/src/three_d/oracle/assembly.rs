//! Match the two independently clipped exact polygons before retaining a single shared face.
use super::*;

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

/// Consume owners in persistent-ID order. Match polygons within a bounded
/// batch, then publish the validated shared faces in key order.
#[derive(Default)]
pub(super) struct PeriodicAssembly {
    cells: Vec<CellGeometry3>,
    pending: BTreeMap<FaceKey3, RawFace>,
    pending_vertices: usize,
    closed: BTreeMap<FaceKey3, Option<ClosedFace>>,
    tile: Budget,
    quality: GeometryQuality3,
}

type FacePair = (FaceKey3, [RawFace; 2]);

impl PeriodicAssembly {
    fn stage_owner(
        &mut self,
        owner: usize,
        piece: OwnerAssembly,
        pairs: &mut Vec<FacePair>,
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
                    // This slot counts against the same face budget and
                    // rejects a third side even before the pair is checked.
                    self.closed.insert(key, None);
                    pairs.push((key, [other, side]));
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

    pub(super) fn append_batch(
        &mut self,
        first_owner: usize,
        pieces: impl IntoIterator<Item = Result<OwnerAssembly>>,
        sites: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<()> {
        let mut pairs = Vec::new();
        let staged = pieces
            .into_iter()
            .enumerate()
            .try_for_each(|(offset, piece)| {
                self.stage_owner(first_owner + offset, piece?, &mut pairs)
            });
        let check = |(key, rows): FacePair| {
            (
                key,
                ClosedFace::from_owners(key, Vec::from(rows), sites, width, length),
            )
        };
        let commit = |(key, face): (FaceKey3, Result<ClosedFace>)| -> Result<()> {
            self.closed.insert(key, Some(face?));
            Ok(())
        };
        // All staged pairs precede a staging error in serial owner order.
        // Resolve their results in that order before returning the error.
        if crate::parallel::team_size() > 1 {
            let checked: Vec<_> = pairs.into_par_iter().with_min_len(8).map(check).collect();
            checked.into_iter().try_for_each(commit)?;
        } else {
            pairs.into_iter().map(check).try_for_each(commit)?;
        }
        staged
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

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;

    #[test]
    fn a_mismatched_face_precedes_a_later_owner_error_in_each_thread_layout() {
        let check = || {
            let domain = Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            };
            let sites: [Generator3; 8] = std::array::from_fn(|i| Generator3 {
                id: CellId::new(EntityId::new(4, i as u64)),
                position: [i >> 2, (i >> 1) & 1, i & 1].map(|j| 0.25 + 0.5 * j as f64),
                winding: Image3::ZERO,
            });
            let width = domain.width.map(D::from_f64);
            let clip = OwnerClipping {
                generators: &sites,
                domain,
                width: &width,
                length: 1.,
                motion_bounds: false,
                bins: None,
                supported: false,
            };
            let mut pieces: Vec<_> = (0..sites.len())
                .map(|owner| {
                    let mut piece = OwnerAssembly::default();
                    clip.append_owner(owner, &mut piece).unwrap();
                    piece
                })
                .collect();
            let (&key, sides) = pieces[0]
                .raw
                .iter_mut()
                .find(|(key, _)| matches!(key, FaceKey3::Interior { lo, hi, .. } if lo != hi))
                .unwrap();
            sides[0].points.clear();
            let parts = pieces.into_iter().map(Ok).chain(std::iter::once(Err(
                GeometryError3::ResourceLimit("later owner"),
            )));
            let error = PeriodicAssembly::default().append_batch(0, parts, &sites, &width, 1.);
            assert!(matches!(error, Err(GeometryError3::FaceMismatch { key: bad }) if bad == key));
        };
        for threads in [1, 2] {
            crate::parallel::with_threads(threads, check).unwrap();
        }
    }
}
