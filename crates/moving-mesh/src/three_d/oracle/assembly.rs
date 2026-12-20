//! Match the two independently clipped exact polygons before retaining a single shared face.
use super::*;

pub(super) fn chart_translation(displacement: [D; 3]) -> Result<Vec3> {
    Point {
        numerator: displacement.map(|v| v.neg()),
        denominator: D::one(),
    }
    .scaled_f64(&D::one())
}

pub(super) struct ClosedFace {
    pub(super) face: SharedFace3,
    pub(super) right_translation: Vec3,
    pub(super) support: FaceSupport3,
}

impl ClosedFace {
    pub(super) fn from_owners(
        key: FaceKey3,
        rows: Vec<RawFace>,
        generators: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<Self> {
        Self::from_lookup(key, rows, |i| generators.get(i).copied(), width, length)
    }

    fn from_lookup(
        key: FaceKey3,
        mut rows: Vec<RawFace>,
        site: impl Fn(usize) -> Option<Generator3>,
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
                let low = site(left.owner).ok_or_else(fail)?;
                let high = site(right.owner).ok_or_else(fail)?;
                if low.id != lo
                    || high.id != hi
                    || left.plane.neighbour != Some(right.owner)
                    || right.plane.neighbour != Some(left.owner)
                    || right.plane.wrapped_image != left.plane.wrapped_image.checked_neg()?
                {
                    return Err(fail());
                }
                let displacement = separation(low, high, left.plane.wrapped_image, width)?;
                paired(left, right, &displacement, length)?;
                let translation = chart_translation(displacement)?;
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
                detail: Some(SharedFace3::details(
                    integral.covariance,
                    integral.local_fan,
                )),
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
        self.publish_to(
            |owner, row| cells[owner].incidences.push(row),
            faces,
            catalog,
        )
    }

    pub(super) fn publish_to(
        self,
        mut insert: impl FnMut(usize, FaceIncidence3),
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
        insert(
            self.face.left as usize,
            FaceIncidence3 {
                face: index,
                sign: 1,
                neighbour,
                chart_translation: [0.0; 3],
            },
        );
        if let Some(owner) = self.face.right {
            let FaceKey3::Interior { lo, hi_image, .. } = key else {
                return Err(GeometryError3::FaceMismatch { key });
            };
            insert(
                owner as usize,
                FaceIncidence3 {
                    face: index,
                    sign: -1,
                    neighbour: Some((lo, hi_image.checked_neg()?)),
                    chart_translation: self.right_translation,
                },
            );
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
    closed: BTreeMap<FaceKey3, ClosedFace>,
    tile: Budget,
    quality: GeometryQuality3,
}

impl PeriodicAssembly {
    pub(super) fn append(
        &mut self,
        owner: usize,
        piece: OwnerAssembly,
        sites: &[Generator3],
        width: &[D; 3],
        length: f64,
    ) -> Result<()> {
        self.append_with_sites(owner, piece, Some(sites), width, length)
    }

    pub(super) fn append_with_sites(
        &mut self,
        owner: usize,
        piece: OwnerAssembly,
        sites: Option<&[Generator3]>,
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
        // A complete ordered replay already has both generators when
        // a pair closes. Sparse assemblies still use their input index.
        if sites.is_none() && (self.cells.len() != owner || piece.cells.len() != 1) {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        self.cells.extend(piece.cells);
        let site = |i: usize| match sites {
            Some(s) => s.get(i).copied(),
            None => self.cells.get(i).map(|c| c.generator),
        };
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
                    let face =
                        ClosedFace::from_lookup(key, vec![other, side], site, width, length)?;
                    self.closed.insert(key, face);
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

    /// All incidences are in global face-key order, including for a
    /// local high-ID cell whose low-ID neighbour lives on another rank.
    /// Incidences index this rank's ordered faces. Endpoint and supporting
    /// plane indices continue to refer to the global generator order.
    pub(super) fn finish_local(
        mut self,
        indices: &[usize],
        length: f64,
        mut support: Option<&mut LocalSupport3>,
    ) -> Result<(Vec<CellGeometry3>, Vec<SharedFace3>)> {
        if let Some((&key, _)) = self.pending.first_key_value() {
            return Err(GeometryError3::FaceMismatch { key });
        }
        if self.cells.len() != indices.len() {
            return Err(GeometryError3::InvalidTopology("local Lloyd cell count"));
        }
        let mut faces = Vec::with_capacity(self.closed.len());
        for face in self.closed.into_values() {
            if let Some(output) = support.as_mut() {
                output.translations.push(face.right_translation);
            }
            face.publish_to(
                |owner, row| {
                    if let Ok(i) = indices.binary_search(&owner) {
                        self.cells[i].incidences.push(row)
                    }
                },
                &mut faces,
                support.as_mut().map(|s| &mut s.planes),
            )?;
        }
        validate_shared(&mut self.cells, &faces, length, &mut self.quality)?;
        if let Some(output) = support {
            output.shared_closure = [
                self.quality.maximum_normal_closure,
                self.quality.maximum_affine_closure,
                self.quality.maximum_centroid_closure,
            ];
        }
        Ok((self.cells, faces))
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
        for face in self.closed.into_values() {
            face.publish(&mut self.cells, &mut faces, support.as_deref_mut())?;
        }
        publish_geometry(domain, self.cells, faces, length, self.quality)
    }
}
