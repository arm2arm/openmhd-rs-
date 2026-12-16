use super::*;

use moving_mesh::three_d::{Image3, operator_mesh::CellId};

/// Discrete data needed after the first drift. Derivatives, quadrature,
/// distances, areas and least-squares coefficients belong to one stage
/// only. Real owner ordinals may repeat with different periodic images.
#[derive(Clone, PartialEq, Eq)]
struct Row {
    center: CellId,
    rings: u8,
    owners: Box<[usize]>,
    images: Box<[Image3]>,
}

impl Row {
    fn matches(&self, fit: &MeshFit3, mesh: &OperatorMesh3) -> bool {
        self.rings == fit.rings
            && self.owners.as_ref() == fit.owners.as_slice()
            && self.images.len() == self.owners.len()
            && self.images.len() == fit.fit.samples().len()
            && fit
                .fit
                .samples()
                .iter()
                .zip(&self.owners)
                .zip(&self.images)
                .all(|((sample, &owner), &image)| {
                    sample.key.image == image
                        && mesh
                            .cells()
                            .get(owner)
                            .is_some_and(|c| c.id == sample.key.owner)
                })
    }
}

/// One table per mixed window, shared by every subsequent restricted fit.
pub(crate) struct StencilKeys3 {
    rows: Box<[Row]>,
}

impl StencilKeys3 {
    pub(crate) fn matches(&self, next: &SharedFaceCurl3, smooth: bool) -> bool {
        if self.rows.len() != next.mesh.cells().len() {
            return false;
        }
        if let Some(cut) = &next.cut {
            // Only topological fits admit a restricted cut.
            return !smooth
                && (std::ptr::eq(self, cut.parent.as_ref()) || self.rows == cut.parent.rows);
        }
        self.rows.len() == next.fits.len()
            && self
                .rows
                .iter()
                .zip(next.fits.iter())
                .zip(next.mesh.cells())
                .all(|((row, fit), cell)| {
                    row.center == cell.id
                        && if smooth {
                            row.rings == 0 && fit.rings == 0
                        } else {
                            row.matches(fit, &next.mesh)
                        }
                })
    }
}

impl SharedFaceCurl3 {
    pub(crate) fn stencil_keys(&self) -> Result<Arc<StencilKeys3>, FitError3> {
        let fits = self.full_fits()?;
        if fits.len() != self.mesh.cells().len() {
            return Err(FitError3::InvalidSample);
        }
        let rows = fits
            .iter()
            .zip(self.mesh.cells())
            .map(|(fit, cell)| {
                let row = Row {
                    center: cell.id,
                    rings: fit.rings,
                    owners: fit.owners.as_slice().into(),
                    images: fit.fit.samples().iter().map(|s| s.key.image).collect(),
                };
                if !row.matches(fit, &self.mesh) {
                    return Err(FitError3::InvalidSample);
                }
                Ok(row)
            })
            .collect::<Result<_, _>>()?;
        Ok(Arc::new(StencilKeys3 { rows }))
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
    owner_columns: bool,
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
        let n = mesh.cells().len();
        let bad =
            |v: &[usize]| v.windows(2).any(|p| p[0] >= p[1]) || v.last().is_some_and(|&i| i >= n);
        if bad(ids)
            || bad(traces)
            || (owner_columns && incident.is_none())
            || parent.rows.len() != n
            || parent.rows.iter().any(|f| f.rings == 0)
            || mesh.domain().boundary != Boundary3::Periodic
            || geometry.faces().len() != mesh.faces().len()
            || !mesh
                .cells()
                .iter()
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
            for f in mesh.faces() {
                let r = f.right.ok_or(FitError3::UnsupportedBoundary)?;
                if selected[f.left] || selected[r] {
                    plus[f.left] = true;
                    plus[r] = true;
                }
            }
            Ok(plus)
        };
        // Raw transport uses both face donors. Their smooth limiter
        // also reads the slopes of each donor's own neighbours.
        let donors = expand(&owned)?;
        let slopes = expand(&donors)?;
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
            for (j, f) in mesh.faces().iter().enumerate() {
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
            if selected.len() < mesh.faces().len() {
                moment_faces = Some(selected.into_boxed_slice());
            }
        }
        let count = moment_faces
            .as_ref()
            .map_or(mesh.faces().len(), |v| v.len());
        let mut covariances = Vec::with_capacity(count);
        for slot in 0..count {
            let j = moment_faces.as_ref().map_or(slot, |v| v[slot]);
            let cov = geometry.faces()[j]
                .covariance()
                .map_err(|_| FitError3::InvalidSample)?;
            validate_face_covariance(&cov, &mesh.faces()[j])?;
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
            let fresh = mesh.fit(i, FitOrder3::Quadratic)?;
            if !parent.rows[i].matches(&fresh, &mesh) {
                return Err(FitError3::InvalidSample);
            }
            Ok(fresh)
        })
        .into_iter()
        .collect::<Result<_, _>>()?;
        Ok(Self {
            mesh,
            covariances,
            fits,
            cut: Some(Box::new(Cut {
                parent: Arc::clone(parent),
                slots,
                donors,
                slopes,
                targets: ids.to_vec(),
                moment_faces,
                owner_columns,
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

    /// A smooth-limited donor also reads its face neighbours' slopes.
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
        Ok(&self.fits)
    }

    pub(crate) fn owners(&self, i: usize) -> &[usize] {
        match &self.cut {
            Some(cut) => &cut.parent.rows[i].owners,
            None => &self.fits[i].owners,
        }
    }

    pub(crate) fn same_stencils(&self, next: &Self, smooth_cutoff: bool) -> bool {
        if let Some(cut) = &self.cut {
            return cut.parent.matches(next, smooth_cutoff);
        }
        if let Some(cut) = &next.cut {
            return cut.parent.matches(self, smooth_cutoff);
        }
        let a = self.fits.as_ref();
        let b = next.fits.as_ref();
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
        self.fits.get(match &self.cut {
            Some(cut) => *cut.slots.get(i)?,
            None => i,
        })
    }

    pub(crate) fn fit(&self, i: usize) -> Result<&MeshFit3, FitError3> {
        self.local_fit(i).ok_or(FitError3::InvalidSample)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::three_d::{Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3};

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
        row.images[0].0[0] += 1;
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
        let fits = Arc::downgrade(&op.fits);
        assert!(keys.matches(&op, false));
        assert!(cut(&part).is_err());
        assert_eq!(part.owners(0), op.owners(0));
        assert!(op.same_stencils(&part, false));
        // Change just the parent ring choice, then just the real-owner
        // mapping. Neither defect may be masked by a successful new fit.
        let original = op.fits[0].rings;
        Arc::make_mut(&mut op.fits)[0].rings = original + 1;
        assert!(cut(&op).is_err());
        let target = &mut Arc::make_mut(&mut op.fits)[0];
        target.rings = original;
        target.owners[0] = (target.owners[0] + 1) % sites.len();
        assert!(cut(&op).is_err());
        assert_ne!(op.owners(0), part.owners(0));
        drop(op);
        assert!(fits.upgrade().is_none());
        assert!(keys.matches(&part, false));
        Ok(())
    }
}
