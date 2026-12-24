use super::*;
mod physical;
mod rings;

use moving_mesh::three_d::{FaceKey3, Image3, operator_mesh::CellId};

/// Periodic trajectory offsets can have large winding differences.
/// Use three signed bytes only if the entire row is representable.
#[derive(Clone, PartialEq, Eq)]
enum Images {
    Short(Box<[[i8; 3]]>),
    Wide(Box<[Image3]>),
}
impl Images {
    fn new(samples: &[moving_mesh::three_d::fit::StencilSample3]) -> Self {
        if samples
            .iter()
            .all(|s| s.key.image.0.iter().all(|&x| i8::try_from(x).is_ok()))
        {
            Self::Short(
                samples
                    .iter()
                    .map(|s| s.key.image.0.map(|x| x as i8))
                    .collect(),
            )
        } else {
            Self::Wide(samples.iter().map(|s| s.key.image).collect())
        }
    }
    fn len(&self) -> usize {
        match self {
            Self::Short(rows) => rows.len(),
            Self::Wide(rows) => rows.len(),
        }
    }
    fn get(&self, i: usize) -> Option<Image3> {
        match self {
            Self::Short(rows) => rows.get(i).map(|p| Image3(p.map(i64::from))),
            Self::Wide(rows) => rows.get(i).copied(),
        }
    }
}

/// Discrete data needed after the first drift. Derivatives, quadrature,
/// distances, areas and least-squares coefficients belong to one stage
/// only. Real owner ordinals may repeat with different periodic images.
#[derive(Clone, PartialEq, Eq)]
struct Row {
    center: CellId,
    rings: u8,
    owners: Box<[usize]>,
    images: Images,
    // At most 256 samples per fit. Store first-ring sample slots only.
    direct: Box<[u8]>,
    // When present, owners/images contain only the immediate neighbours.
    extent: Option<rings::Extent>,
}

impl Row {
    /// Resolve face keys in the *current* sorted geometry, including the
    /// two orientations of a self-pair. No position, area, face ordinal or
    /// coefficient from a prior epoch is used. The mesh checks completeness.
    fn read_ring(
        &self,
        geometry: &ValidatedGeometry3,
        out: &mut Vec<(usize, bool)>,
    ) -> Result<(), FitError3> {
        let compact = self.extent.is_some();
        let n = if compact {
            self.owners.len()
        } else {
            self.direct.len()
        };
        for slot in 0..n {
            let k = if compact {
                slot
            } else {
                usize::from(self.direct[slot])
            };
            let owner = *self.owners.get(k).ok_or(FitError3::InvalidSample)?;
            let other = geometry
                .cells()
                .get(owner)
                .ok_or(FitError3::MissingNeighbour)?
                .generator
                .id;
            let image = self.images.get(k).ok_or(FitError3::InvalidSample)?;
            let forward = self.center < other || (self.center == other && image > Image3::ZERO);
            let key = FaceKey3::Interior {
                lo: self.center.min(other),
                hi: self.center.max(other),
                hi_image: if forward {
                    image
                } else {
                    image.checked_neg().map_err(|_| FitError3::ImageOverflow)?
                },
            };
            let j = geometry
                .face_ordinal(key)
                .ok_or(FitError3::MissingNeighbour)?;
            out.push((j, forward));
        }
        // Sample keys and canonical face keys order self-pairs differently.
        out.sort_unstable_by_key(|&(j, forward)| (j, !forward));
        Ok(())
    }

    fn matches(&self, fit: &MeshFit3, mesh: &OperatorMesh3) -> bool {
        self.rings == fit.rings
            && self.owners.as_ref() == fit.owners.as_slice()
            && self.images.len() == self.owners.len()
            && self.images.len() == fit.fit.samples().len()
            && self.direct.iter().map(|&k| usize::from(k)).eq(fit
                .fit
                .samples()
                .iter()
                .enumerate()
                .filter_map(|(k, s)| (fit.rings != 0 && s.face_area.is_some()).then_some(k)))
            && fit.fit.samples().iter().zip(&self.owners).enumerate().all(
                |(k, (sample, &owner))| {
                    self.images.get(k) == Some(sample.key.image)
                        && mesh
                            .get_cell(owner)
                            .is_some_and(|c| c.id == sample.key.owner)
                },
            )
    }
}

/// One table per mixed window, shared by every subsequent restricted fit.
pub(crate) struct StencilKeys3 {
    rows: Box<[Row]>,
}

impl StencilKeys3 {
    /// Resolve a checked first ring on the new epoch, never a face ordinal
    /// from the prior one. Topological keys carry the trajectory image.
    pub(crate) fn read_ring(
        &self,
        geometry: &ValidatedGeometry3,
        i: usize,
        out: &mut Vec<(usize, bool)>,
    ) -> Result<(), FitError3> {
        let row = self.rows.get(i).ok_or(FitError3::MissingNeighbour)?;
        if geometry.cells().get(i).map(|c| c.generator.id) != Some(row.center) {
            return Err(FitError3::InvalidSample);
        }
        row.read_ring(geometry, out)
    }

    /// Stored sample ordinals, image bytes and direct-slot bytes. With
    /// first-ring keys all stored neighbours are direct and need no slots.
    pub(crate) fn key_storage(&self) -> [usize; 3] {
        let mut totals = [0; 3];
        for row in &self.rows {
            totals[0] += row.images.len();
            totals[1] += match &row.images {
                Images::Short(v) => std::mem::size_of_val(v.as_ref()),
                Images::Wide(v) => std::mem::size_of_val(v.as_ref()),
            };
            totals[2] += row.direct.len();
        }
        totals
    }
    pub(crate) fn matches(&self, next: &SharedFaceCurl3, smooth: bool) -> bool {
        if self.rows.len() != next.mesh.cell_count() {
            return false;
        }
        if let Some(cut) = &next.cut {
            // Only topological fits admit a restricted cut.
            return !smooth
                && (std::ptr::eq(self, cut.parent.as_ref()) || self.rows == cut.parent.rows);
        }
        let Ok(fits) = next.full_fits() else {
            return false;
        };
        self.rows.len() == fits.len()
            && self
                .rows
                .iter()
                .zip(fits)
                .zip(next.mesh.cell_metrics())
                .enumerate()
                .all(|(i, ((row, fit), cell))| {
                    row.center == cell.id
                        && if smooth {
                            row.rings == 0 && fit.rings == 0
                        } else {
                            self.matches_fit(i, fit, &next.mesh)
                        }
                })
    }
}

impl SharedFaceCurl3 {
    pub(crate) fn stencil_keys(&self) -> Result<Arc<StencilKeys3>, FitError3> {
        self.window_keys(false)
    }

    pub(crate) fn window_keys(&self, first_ring: bool) -> Result<Arc<StencilKeys3>, FitError3> {
        let fits = self.full_fits()?;
        if fits.len() != self.mesh.cell_count() {
            return Err(FitError3::InvalidSample);
        }
        let rows = fits
            .iter()
            .zip(self.mesh.cell_metrics())
            .enumerate()
            .map(|(i, (fit, cell))| {
                let mut row = Row {
                    extent: None,
                    center: cell.id,
                    rings: fit.rings,
                    owners: fit.owners.as_slice().into(),
                    images: Images::new(fit.fit.samples()),
                    direct: fit
                        .fit
                        .samples()
                        .iter()
                        .enumerate()
                        .filter(|(_, s)| fit.rings != 0 && s.face_area.is_some())
                        .map(|(k, _)| u8::try_from(k).map_err(|_| FitError3::SampleLimit))
                        .collect::<Result<_, _>>()?,
                };
                if !row.matches(fit, &self.mesh) {
                    return Err(FitError3::InvalidSample);
                }
                if first_ring {
                    row.restrict(i)?;
                }
                Ok(row)
            })
            .collect::<Result<_, _>>()?;
        let keys = StencilKeys3 { rows };
        if first_ring && !keys.matches(self, false) {
            return Err(FitError3::InvalidSample);
        }
        Ok(Arc::new(keys))
    }
}

pub(super) struct Cut {
    parent: Arc<StencilKeys3>,
    slots: Vec<usize>,
    donors: Vec<bool>,
    slopes: Vec<bool>,
    targets: Vec<usize>,
    // Canonical ordinals for the retained surface moments. The limiter
    // needs extra fits but never integrates those neighbours' faces.
    moment_faces: Option<Box<[usize]>>,
    physical: std::sync::OnceLock<Result<physical::Plan, FitError3>>,
    owner_columns: bool,
    owner_slopes: bool,
}

impl SharedFaceCurl3 {
    #[cfg(test)]
    pub(crate) fn for_cells(
        mesh: OperatorMesh3,
        geometry: &ValidatedGeometry3,
        parent: &Self,
        ids: &[usize],
        traces: &[usize],
        incident: Option<&[usize]>,
        owner_columns: bool,
    ) -> Result<Self, FitError3> {
        Self::for_stencils(
            mesh,
            geometry,
            &parent.stencil_keys()?,
            ids,
            traces,
            incident,
            owner_columns,
        )
    }

    pub(crate) fn for_stencils(
        mesh: OperatorMesh3,
        geometry: &ValidatedGeometry3,
        parent: &Arc<StencilKeys3>,
        ids: &[usize],
        traces: &[usize],
        incident: Option<&[usize]>,
        owner_columns: bool,
    ) -> Result<Self, FitError3> {
        Self::for_limiter(
            mesh,
            geometry,
            parent,
            ids,
            traces,
            incident,
            owner_columns,
            false,
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub(crate) fn for_limiter(
        mesh: OperatorMesh3,
        geometry: &ValidatedGeometry3,
        parent: &Arc<StencilKeys3>,
        ids: &[usize],
        traces: &[usize],
        incident: Option<&[usize]>,
        owner_columns: bool,
        owner_slopes: bool,
    ) -> Result<Self, FitError3> {
        let n = mesh.cell_count();
        let bad =
            |v: &[usize]| v.windows(2).any(|p| p[0] >= p[1]) || v.last().is_some_and(|&i| i >= n);
        if bad(ids)
            || bad(traces)
            || (owner_columns && incident.is_none())
            || (owner_slopes && !owner_columns)
            || parent.rows.len() != n
            || parent
                .rows
                .iter()
                .any(|f| f.rings == 0 || (!owner_columns && f.extent.is_some()))
            || mesh.domain().boundary != Boundary3::Periodic
            || geometry.face_count() != mesh.face_count()
            || !mesh
                .cell_metrics()
                .zip(parent.rows.iter())
                .all(|(a, b)| a.id == b.center)
        {
            return Err(FitError3::InvalidSample);
        }
        let mut owned = vec![false; n];
        for &i in ids {
            owned[i] = true;
        }
        let expand = |selected: &[bool]| -> Result<_, FitError3> {
            let mut plus = selected.to_vec();
            for f in mesh.face_endpoints() {
                let r = f.right.ok_or(FitError3::UnsupportedBoundary)?;
                if selected[f.left] || selected[r] {
                    plus[f.left] = true;
                    plus[r] = true;
                }
            }
            Ok(plus)
        };
        // Limiting only the owned cells needs raw gradients on the
        // first ring. Recomputing a remote limiter needs a second ring.
        let donors = expand(&owned)?;
        let slopes = if owner_slopes {
            donors.clone()
        } else {
            expand(&donors)?
        };
        let mut keep = slopes.clone();
        for &i in traces {
            keep[i] = true;
        }
        // A transpose column can be used even if neither endpoint is local.
        let columns: Vec<_> = parent
            .rows
            .iter()
            .map(|fit| !owner_columns && fit.owners.iter().any(|&j| owned[j]))
            .collect();
        for (slot, &column) in keep.iter_mut().zip(&columns) {
            *slot |= column;
        }
        let mut moment_faces = None;
        if let Some(incident) = incident {
            // Validate the independently routed faces, including cancelling
            // self images. Off-rank transpose contributions need the same
            // covariance as a direct row but no vertex supports or rates.
            let mut expected = incident.iter().copied();
            let mut selected = Vec::new();
            for (j, f) in mesh.face_endpoints().enumerate() {
                let r = f.right.ok_or(FitError3::UnsupportedBoundary)?;
                let direct = owned[f.left] || owned[r];
                if direct && expected.next() != Some(j) {
                    return Err(FitError3::InvalidSample);
                }
                if direct || (r != f.left && (columns[f.left] || columns[r])) {
                    selected.push(j);
                }
            }
            if expected.next().is_some() {
                return Err(FitError3::InvalidSample);
            }
            if selected.len() < mesh.face_count() {
                moment_faces = Some(selected.into_boxed_slice());
            }
        }
        let count = moment_faces.as_ref().map_or(mesh.face_count(), |v| v.len());
        let mut covariances = Vec::with_capacity(count);
        for slot in 0..count {
            let j = moment_faces.as_ref().map_or(slot, |v| v[slot]);
            let cov = geometry
                .local_face(j)
                .map_err(|_| FitError3::InvalidSample)?
                .covariance()
                .map_err(|_| FitError3::InvalidSample)?;
            validate_face_covariance(&cov, &mesh.face_at(j))?;
            covariances.push(cov);
        }
        let mut slots = vec![usize::MAX; n];
        let mut selected = Vec::new();
        for (i, present) in keep.into_iter().enumerate() {
            if present {
                slots[i] = selected.len();
                selected.push(i);
            }
        }
        let fits = parallel::map_indexed(selected.len(), std::num::NonZeroUsize::MIN, |s| {
            let i = selected[s];
            let fresh = if mesh.restricted_setup() {
                mesh.fit_with_rings(i, FitOrder3::Quadratic, |from, scratch| {
                    parent.read_ring(geometry, from, scratch)
                })?
            } else {
                mesh.fit(i, FitOrder3::Quadratic)?
            };
            if !parent.matches_fit(i, &fresh, &mesh) {
                return Err(FitError3::InvalidSample);
            }
            Ok(fresh)
        })
        .into_iter()
        .collect::<Result<_, _>>()?;
        Ok(Self {
            mesh,
            covariances,
            fits: Fits::Complete(fits),
            cut: Some(Box::new(Cut {
                parent: Arc::clone(parent),
                slots,
                donors,
                slopes,
                targets: ids.to_vec(),
                moment_faces,
                physical: std::sync::OnceLock::new(),
                owner_columns,
                owner_slopes,
            })),
        })
    }

    /// Only a synchronized operator on the accepted cut can carry its
    /// original periodic sample identities into a new Lloyd window. Every
    /// rank rebuilt and validated all its owned fits in for_stencils.
    pub(crate) fn closing_keys(&self, ids: &[usize]) -> Result<Arc<StencilKeys3>, FitError3> {
        let cut = self.cut.as_ref().ok_or(FitError3::InvalidSample)?;
        if !cut.owner_columns
            || cut.targets != ids
            || ids.iter().any(|&i| self.local_fit(i).is_none())
        {
            return Err(FitError3::InvalidSample);
        }
        Ok(Arc::clone(&cut.parent))
    }

    pub(crate) fn owner_columns(&self) -> bool {
        self.cut.as_ref().is_some_and(|cut| cut.owner_columns)
    }

    pub(crate) fn moment_count(&self) -> usize {
        self.covariances.len()
    }

    fn moment_faces(&self) -> Option<&[usize]> {
        self.cut.as_ref()?.moment_faces.as_deref()
    }

    pub(crate) fn moment_face(&self, slot: usize) -> usize {
        self.moment_faces().map_or(slot, |v| v[slot])
    }

    pub(super) fn covariance(&self, j: usize) -> Result<&Tensor3, FitError3> {
        let slot = match self.moment_faces() {
            Some(faces) => faces
                .binary_search(&j)
                .map_err(|_| FitError3::InvalidSample)?,
            None => j,
        };
        self.covariances.get(slot).ok_or(FitError3::InvalidSample)
    }

    pub(crate) fn fit_count(&self) -> usize {
        self.fits.len()
    }

    pub(crate) fn targets(&self) -> Option<&[usize]> {
        self.cut.as_ref().map(|cut| cut.targets.as_slice())
    }

    pub(crate) fn donor(&self, i: usize) -> bool {
        self.cut.as_ref().is_none_or(|cut| cut.donors[i])
    }

    pub(crate) fn owner_slopes(&self) -> bool {
        self.cut.as_ref().is_some_and(|cut| cut.owner_slopes)
    }

    /// Raw gradients needed to limit either local cells or all donors.
    pub(crate) fn needs_slope(&self, i: usize) -> bool {
        self.cut.as_ref().is_none_or(|cut| cut.slopes[i])
    }

    /// The quadratic and transpose searches are complete. Limiting needs
    /// the first ring of each magnetic donor and each assigned gas trace.
    /// The wider slope mask was frozen independently before the fit.
    pub(crate) fn retain_transport_incidences(
        &mut self,
        traces: &[usize],
    ) -> Result<(), FitError3> {
        let cut = self
            .cut
            .as_ref()
            .filter(|cut| cut.owner_columns)
            .ok_or(FitError3::InvalidSample)?;
        let mut keep = cut.donors.clone();
        if traces.windows(2).any(|p| p[0] >= p[1])
            || traces.iter().any(|&i| self.local_fit(i).is_none())
        {
            return Err(FitError3::InvalidSample);
        }
        for &i in traces {
            keep[i] = true;
        }
        self.mesh.retain_incidences(&keep)
    }

    pub(crate) fn full_fits(&self) -> Result<&[MeshFit3], FitError3> {
        if self.cut.is_some() {
            return Err(FitError3::InvalidSample);
        }
        self.fits.all(&self.mesh)
    }

    pub(crate) fn same_stencils(&self, next: &Self, smooth_cutoff: bool) -> bool {
        if let Some(cut) = &self.cut {
            return cut.parent.matches(next, smooth_cutoff);
        }
        if let Some(cut) = &next.cut {
            return cut.parent.matches(self, smooth_cutoff);
        }
        let (Ok(a), Ok(b)) = (self.full_fits(), next.full_fits()) else {
            return false;
        };
        if smooth_cutoff {
            return a.len() == b.len() && a.iter().chain(b).all(|fit| fit.rings == 0);
        }
        std::ptr::eq(a, b)
            || (a.len() == b.len()
                && a.iter().zip(b).all(|(a, b)| {
                    a.rings == b.rings
                        && a.fit.samples().iter().map(|s| s.key).eq(b
                            .fit
                            .samples()
                            .iter()
                            .map(|s| s.key))
                }))
    }

    pub(crate) fn local_fit(&self, i: usize) -> Option<&MeshFit3> {
        self.fit(i).ok()
    }

    pub(crate) fn fit(&self, i: usize) -> Result<&MeshFit3, FitError3> {
        let slot = match &self.cut {
            Some(cut) => *cut.slots.get(i).ok_or(FitError3::InvalidSample)?,
            None => i,
        };
        self.fits.get(&self.mesh, slot)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3};

    #[test]
    fn image_storage_preserves_wide_winding_differences() {
        use moving_mesh::three_d::fit::StencilSample3;
        let samples =
            [[0, -128, 127], [128, 1, -129], [i64::MAX, i64::MIN, 0]].map(|image| StencilSample3 {
                key: SampleKey3::from_words(79, 1, Image3(image)),
                displacement: [0.; 3],
                face_area: None,
            });
        for n in 1..=samples.len() {
            let packed = Images::new(&samples[..n]);
            assert_eq!(matches!(packed, Images::Short(_)), n == 1);
            for (i, s) in samples[..n].iter().enumerate() {
                assert_eq!(packed.get(i), Some(s.key.image));
            }
            assert_eq!(packed.get(n), None);
        }
    }

    #[test]
    fn sparse_quadratic_rings_match_dense_after_a_periodic_wrap() -> Result<(), FitError3> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.25, 1.5, 1.],
            boundary: Boundary3::Periodic,
        };
        for n in [1, 2, 4] {
            let mut sites = (0..n * n * n)
                .map(|i| {
                    let p = [i % n, (i / n) % n, i / (n * n)];
                    Generator3 {
                        id: SampleKey3::from_words(91, i, Image3::ZERO).owner,
                        position: std::array::from_fn(|k| {
                            (p[k] as f64 + 0.5) * domain.width[k] / n as f64
                        }),
                        winding: Image3::ZERO,
                    }
                })
                .collect::<Vec<_>>();
            let prev = HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap();
            let full = SharedFaceCurl3::from_validated(prev.geometry())?;
            let mut parent = full.stencil_keys()?;
            let mut graph = full.window_keys(true)?;
            assert_eq!(graph.key_storage(), [6 * sites.len(), 18 * sites.len(), 0]);
            for site in &mut sites {
                for (k, &w) in domain.width.iter().enumerate() {
                    site.position[k] += 0.5 * w;
                    if site.position[k] >= w {
                        site.position[k] -= w;
                        site.winding.0[k] += 1;
                    }
                }
            }
            let next =
                Arc::new(HalfSpaceOracle3::build_supported_periodic(domain, &sites).unwrap());
            let g = next.geometry();
            let dense = SharedFaceCurl3::from_validated(g)?;
            let build = |keys: &StencilKeys3| {
                OperatorMesh3::from_supported_rings(&next, &vec![false; sites.len()], |i, out| {
                    keys.read_ring(g, i, out)
                })
            };
            let mesh = build(&graph)?;
            let read = |i: usize, keys: &StencilKeys3| {
                mesh.fit_with_rings(i, FitOrder3::Quadratic, |from, out| {
                    keys.rows[from].read_ring(g, out)
                })
            };
            for (i, row) in parent.rows.iter().enumerate() {
                let mut sides = Vec::new();
                row.read_ring(g, &mut sides)?;
                assert_eq!(sides, dense.mesh.incidences(i));
                let fresh = read(i, &parent)?;
                let expected = dense.fit(i)?;
                assert!(row.matches(&fresh, &mesh));
                let recovered = read(i, &graph)?;
                assert!(graph.matches_fit(i, &recovered, &mesh));
                assert_eq!(recovered.owners, expected.owners);
                assert_eq!(recovered.fit.coefficients(), expected.fit.coefficients());
                assert_eq!(fresh.owners, expected.owners);
                assert_eq!(fresh.fit.coefficients(), expected.fit.coefficients());
                let bits = |f: &MeshFit3| {
                    f.fit
                        .samples()
                        .iter()
                        .map(|s| {
                            (
                                s.key,
                                s.displacement.map(f64::to_bits),
                                s.face_area.map(f64::to_bits),
                            )
                        })
                        .collect::<Vec<_>>()
                };
                assert_eq!(bits(&fresh), bits(expected));
            }
            assert!(graph.matches(&dense, false));
            let converted = parent.first_ring()?;
            assert!(converted.matches(&dense, false));
            assert_eq!(converted.key_storage(), graph.key_storage());
            assert!(Arc::ptr_eq(&converted, &converted.first_ring()?));
            // An error in an indirect image must not disappear on conversion.
            let mut corrupted = full.stencil_keys()?;
            let row = &mut Arc::get_mut(&mut corrupted).unwrap().rows[0];
            let j = (0..row.owners.len())
                .find(|&k| !row.direct.contains(&(k as u8)))
                .unwrap();
            let Images::Short(images) = &mut row.images else {
                panic!("short offsets expected")
            };
            images[j][0] += 1;
            assert!(corrupted.first_ring().is_err());
            let bad = &mut Arc::get_mut(&mut graph).unwrap().rows[0];
            bad.rings = 3;
            assert!(!graph.matches(&dense, false));
            let row = &mut Arc::get_mut(&mut parent).unwrap().rows[0];
            row.direct[1] = row.direct[0];
            assert!(!row.matches(dense.fit(0)?, &mesh));
            assert!(read(0, &parent).is_err());
            let mut stale = full.stencil_keys()?;
            let row = &mut Arc::get_mut(&mut stale).unwrap().rows[0];
            let Images::Short(images) = &mut row.images else {
                panic!("expected short fixture windings")
            };
            images[usize::from(row.direct[0])][1] += 8;
            assert!(read(0, &stale).is_err());
            assert!(build(&stale).is_err());
            let mut missing = full.window_keys(true)?;
            let row = &mut Arc::get_mut(&mut missing).unwrap().rows[0];
            row.owners = row.owners[1..].into();
            assert!(build(&missing).is_err());
            assert_eq!(
                mesh.incidence_storage(),
                [0, 0, 0, std::mem::size_of::<(usize, bool)>(), 0]
            );
        }
        Ok(())
    }

    #[test]
    fn only_a_matching_complete_parent_can_supply_stencil_keys() -> Result<(), FitError3> {
        let sites = (0..64)
            .map(|i| Generator3 {
                id: SampleKey3::from_words(9, i, Image3::ZERO).owner,
                position: [i % 4, (i / 4) % 4, i / 16].map(|j| (j as f64 + 0.5) / 4.),
                winding: Image3::ZERO,
            })
            .collect::<Vec<_>>();
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let product = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .unwrap();
        let mut op = SharedFaceCurl3::from_validated(product.geometry())?;
        let cut = |parent: &SharedFaceCurl3| {
            SharedFaceCurl3::for_cells(
                parent.mesh.clone(),
                product.geometry(),
                parent,
                &[0],
                &[],
                None,
                false,
            )
        };
        let part = cut(&op)?;
        let mut keys = op.stencil_keys()?;
        assert!(keys.matches(&part, false) && keys.matches(&op, false));
        // A sparse row cannot identify a periodic donor by ordinal alone.
        let row = &mut Arc::get_mut(&mut keys).unwrap().rows[0];
        let Images::Short(images) = &mut row.images else {
            panic!("expected short fixture windings")
        };
        images[0][0] += 1;
        assert!(!keys.matches(&op, false));
        assert!(
            SharedFaceCurl3::for_stencils(
                op.mesh.clone(),
                product.geometry(),
                &keys,
                &[0],
                &[],
                None,
                false
            )
            .is_err()
        );
        let keys = part.cut.as_ref().unwrap().parent.clone();
        let fits = Arc::downgrade(op.fits.complete());
        assert!(keys.matches(&op, false));
        assert!(cut(&part).is_err());
        assert!(part.routing_owners(0).eq(op.routing_owners(0)));
        assert!(op.same_stencils(&part, false));
        // Change just the parent ring choice, then just the real-owner
        // mapping. Neither defect may be masked by a successful new fit.
        let original = op.fits.complete()[0].rings;
        Arc::make_mut(op.fits.complete())[0].rings = original + 1;
        assert!(cut(&op).is_err());
        let target = &mut Arc::make_mut(op.fits.complete())[0];
        target.rings = original;
        target.owners[0] = (target.owners[0] + 1) % sites.len();
        assert!(cut(&op).is_err());
        assert!(op.routing_owners(0).ne(part.routing_owners(0)));
        drop(op);
        assert!(fits.upgrade().is_none());
        assert!(keys.matches(&part, false));
        Ok(())
    }
}
