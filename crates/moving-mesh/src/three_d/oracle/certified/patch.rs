//! An owned view of a periodic supported tessellation, distinct from a
//! complete geometry epoch. A rank may own zero cells.
use super::*;
use mhd_parallel::layout::Layout;

/// Incident faces are in canonical face-key order. An owned cell's
/// incidence indexes this rank's faces. Both endpoints and each
/// supporting plane use ordinals in the original global generator slice.
/// Keep the generator slice and cut fixed for the lifetime of a view.
pub struct LocalSupportedGeometry3 {
    pub(in super::super) domain: Domain3,
    pub(in super::super) product: bool,
    pub(in super::super) indices: Vec<usize>,
    pub(in crate::three_d) cells: Vec<CellGeometry3>,
    pub(in super::super) faces: Vec<SharedFace3>,
    pub(in crate::three_d) support: LocalSupport3,
    pub(in crate::three_d) generation: [u8; 32],
    pub(in crate::three_d) site_count: usize,
}

impl LocalSupportedGeometry3 {
    pub fn domain(&self) -> Domain3 {
        self.domain
    }
    pub fn is_cartesian_product(&self) -> bool {
        self.product
    }
    /// Global ordinal and local geometry in permanent-ID order.
    pub fn owned_cells(&self) -> impl ExactSizeIterator<Item = (usize, &CellGeometry3)> {
        self.indices.iter().copied().zip(&self.cells)
    }
    pub fn faces(&self) -> &[SharedFace3] {
        &self.faces
    }
    /// Supporting planes of each vertex of one incident polygon.
    pub fn vertex_supports(&self, face: usize) -> Result<&[Vec<VertexPlane3>]> {
        self.support
            .planes
            .get(face)
            .map(|s| s.planes.as_slice())
            .ok_or(GeometryError3::InvalidLocalIndex)
    }
}

impl HalfSpaceOracle3 {
    /// Build supported geometry for owned cells and every incident face.
    /// Irregular clips use the same direct route and ordered closure
    /// checks as Lloyd, retaining derivative supports on both ranks.
    /// The site list, search index and ordered budget checks are global.
    /// Products construct the incident polygons directly from grid addresses.
    pub fn build_local_supported_periodic<L: Layout>(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &L,
        team: Option<&RankTeam>,
    ) -> Wire<(LocalSupportedGeometry3, LloydCensus3)> {
        let rank = layout.rank();
        agree(
            layout,
            if rank < layout.ranks().get() {
                Ok(())
            } else {
                Err("invalid geometry rank".into())
            },
        )?;
        let result = Self::with_product(
            domain,
            sites,
            owners,
            layout,
            LOCAL_SUPPORT,
            |epoch| Self::try_local_product(domain, sites, owners, rank, epoch),
            |work, epoch| {
                work.local_supported(epoch, owners, rank, layout, team)?
                    .ok_or("unexpected full-catalogue retry".into())
            },
        )?;
        match result {
            Prepared::Irregular(local) => Ok(local),
            Prepared::Product(regular) => Ok(*regular),
        }
    }

    /// Build owned periodic cells and paired incident faces using only
    /// local coordinates, an ID/owner directory, and a fresh epoch key.
    /// Both inputs must be sorted by persistent ID. All ranks participate,
    /// including ranks without generators. The final count is the number
    /// of real sites held for clipping on this rank, including imports.
    ///
    /// Uses the indexed half-space path even for products. The global
    /// per-tile budgets and closure checks still apply. The census counts
    /// certificate traffic separately from coordinate discovery.
    pub fn build_distributed_supported_periodic<L: Layout>(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[Generator3],
        layout: &L,
        team: Option<&RankTeam>,
    ) -> Wire<(LocalSupportedGeometry3, LloydCensus3, usize)> {
        let (cloud, generation) = Self::distributed_index(domain, epoch, directory, local, layout)?;
        let owners: Vec<_> = directory.iter().map(|&(_, r)| r).collect();
        let work = cloud.clipping(true);
        let (geometry, cost) = work
            .local_supported(&generation, &owners, layout.rank(), layout, team)?
            .ok_or("unexpected wide halo retry")?;
        Ok((geometry, cost, work.generators.len()))
    }

    /// Try the owner search radius first. Inspect the active ordinal list
    /// of each incoming clip before decoding it. If any rank lacks an
    /// active site, discard the entire trial and collectively rebuild with
    /// the conservative two-neighbour halo. All other errors are fatal.
    ///
    /// The count describes real sites in the accepted build. The final
    /// flag reports a wider retry. The census describes the accepted
    /// certificates only. Count transport over the complete call when
    /// measuring the search and any discarded trial.
    pub fn build_narrow_supported_periodic<L: Layout>(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[Generator3],
        layout: &L,
        team: Option<&RankTeam>,
    ) -> Wire<(LocalSupportedGeometry3, LloydCensus3, usize, bool)> {
        {
            let (cloud, generation) = Self::narrow_index(domain, epoch, directory, local, layout)?;
            let owners: Vec<_> = directory.iter().map(|&(_, r)| r).collect();
            let work = cloud.clipping(true);
            if let Some((geometry, cost)) =
                work.local_supported(&generation, &owners, layout.rank(), layout, team)?
            {
                return Ok((geometry, cost, work.generators.len(), false));
            }
        }
        let retry = digest(&[b"wide-periodic-retry-v1", &epoch]);
        let (geometry, cost, stored) = Self::build_distributed_supported_periodic(
            domain, retry, directory, local, layout, team,
        )?;
        Ok((geometry, cost, stored, true))
    }
}

pub(super) struct Paired {
    pub(super) review: Option<[usize; 6]>,
    pub(super) patch: LocalSupportedGeometry3,
    pub(super) cost: LloydCensus3,
    pub(super) charges: Vec<publish::Charge>,
}

impl OwnerClipping<'_> {
    fn local_supported(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
    ) -> Wire<Option<(LocalSupportedGeometry3, LloydCensus3)>> {
        Ok(self
            .paired(epoch, owners, rank, layout, team, false)?
            .map(|p| (p.patch, p.cost)))
    }

    pub(super) fn paired(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        review: bool,
    ) -> Wire<Option<Paired>> {
        let domain = self.domain;
        let mode = if review {
            local::Schedule::Review
        } else {
            local::Schedule::All(LloydSchedule3::InOrder)
        };
        let Some((mut ledger, mut indices, state)) =
            self.local_exchange(epoch, owners, rank, layout, team, mode)?
        else {
            return Ok(None);
        };
        let mut support = LocalSupport3::default();
        let (cells, mut faces) = agree(
            layout,
            on_team(team, || {
                mesh(state.finish_local(&indices, self.length, Some(&mut support)))
            }),
        )?;
        let charges = std::mem::take(&mut ledger.charges);
        let review = ledger.review;
        let (_, mut cost) = agree(layout, ledger.finish(domain))?;
        // Publish the same global endpoint and support ordinals as
        // the complete-catalogue API. Local face references do not move.
        if let Some(order) = self.order() {
            for i in &mut indices {
                *i = order.global[*i];
            }
            for face in &mut faces {
                face.left = order.global[face.left as usize] as u32;
                face.right = face.right.map(|i| order.global[i as usize] as u32);
            }
            for face in &mut support.planes {
                for p in face.planes.iter_mut().flatten() {
                    p.neighbour = order.global[p.neighbour as usize] as u32;
                }
            }
        }
        cost.local_cells = cells.len();
        cost.incident_faces = faces.len();
        Ok(Some(Paired {
            review,
            charges,
            patch: LocalSupportedGeometry3 {
                domain,
                product: false,
                generation: *epoch,
                site_count: owners.len(),
                indices,
                cells,
                faces,
                support,
            },
            cost,
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::fixture;
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    fn compare(
        local: &LocalSupportedGeometry3,
        reference: &SupportedGeometry3,
        owners: &[usize],
        rank: usize,
    ) {
        let full = reference.geometry();
        assert_eq!(local.domain(), full.domain());
        assert_eq!(
            local.is_cartesian_product(),
            reference.is_cartesian_product()
        );
        assert_eq!(
            local.owned_cells().map(|(i, _)| i).collect::<Vec<_>>(),
            (0..owners.len())
                .filter(|&i| owners[i] == rank)
                .collect::<Vec<_>>()
        );
        let mut selected = BTreeMap::new();
        for (i, face) in full.faces().iter().enumerate() {
            if owners[face.left as usize] == rank || owners[face.right.unwrap() as usize] == rank {
                let j = selected.len();
                selected.insert(i as u32, j as u32);
                assert_eq!(format!("{:?}", local.faces()[j]), format!("{face:?}"));
                assert_eq!(
                    local.vertex_supports(j).unwrap(),
                    reference
                        .vertex_supports(full.face_ref(i).unwrap())
                        .unwrap()
                );
            }
        }
        assert_eq!(local.faces().len(), selected.len());
        assert!(local.vertex_supports(selected.len()).is_err());
        for (i, cell) in local.owned_cells() {
            let mut expected = full.cells()[i].clone();
            for row in &mut expected.incidences {
                row.face = selected[&row.face];
            }
            assert_eq!(format!("{cell:?}"), format!("{expected:?}"));
        }
    }

    #[test]
    fn distributed_clips_preserve_nonsimple_supports_and_windings() -> Wire<()> {
        let (domain, sites) = fixture();
        let directory: Vec<_> = sites.iter().map(|g| (g.id, 0)).collect();
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let full = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let (local, cost, stored) = HalfSpaceOracle3::build_distributed_supported_periodic(
            domain,
            [17; 32],
            &directory,
            &sites,
            &layout,
            Some(&team),
        )?;
        compare(&local, &full, &[0; 8], 0);
        let (trial, _, resident, retried) = HalfSpaceOracle3::build_narrow_supported_periodic(
            domain,
            [40; 32],
            &directory,
            &sites,
            &layout,
            Some(&team),
        )?;
        assert!(!retried);
        assert_eq!(resident, stored);
        compare(&trial, &full, &[0; 8], 0);
        assert_eq!((stored, cost.global_cells, cost.local_cells), (8, 8, 8));
        assert_eq!(cost.global_faces, full.geometry().faces().len());
        assert_eq!(cost.imported, 0);
        assert!(
            HalfSpaceOracle3::build_distributed_supported_periodic(
                domain,
                [18; 32],
                &directory,
                &sites[1..],
                &layout,
                None
            )
            .is_err()
        );
        Ok(())
    }

    #[test]
    fn distributed_certificate_maps_global_slots_and_rejects_missing_bisectors() -> Wire<()> {
        let (domain, sites) = fixture();
        let directory: Vec<_> = sites.iter().map(|g| (g.id, 0)).collect();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let (mut cloud, key) =
            HalfSpaceOracle3::distributed_index(domain, [31; 32], &directory, &sites, &layout)?;
        let work = cloud.clipping(true);
        let original = work.certificate(0, &key)?;
        // Emulate a sparse catalogue with global ordinals interleaved
        // among omitted rows. The compact slot of the owner is still zero.
        let order = cloud.order_mut();
        order.total = 16;
        order.global = (1..16).step_by(2).collect();
        let work = cloud.clipping(true);
        let packet = work.certificate(1, &key)?;
        let (piece, _) = work.decode_certificate(1, &key, &packet)?;
        assert_eq!(piece.cells[0].generator, sites[0]);
        assert!(work.certificate(0, &key).is_err());
        assert!(work.decode_certificate(0, &key, &original).is_err());
        assert!(work.decode_certificate(1, &[55; 32], &packet).is_err());
        // Remove one actual active neighbour without shifting the owner.
        let peer = piece
            .raw
            .values()
            .flatten()
            .filter_map(|s| s.plane.neighbour)
            .find(|&j| j != 0)
            .unwrap();
        cloud.order_mut().global[peer] -= 1;
        assert!(
            cloud
                .clipping(true)
                .decode_certificate(1, &key, &packet)
                .is_err()
        );
        Ok(())
    }

    #[test]
    fn supported_patch_preserves_nonsimple_vertices_and_winding() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let owners = [0; 8];
        let reference = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let (local, cost) = HalfSpaceOracle3::build_local_supported_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        compare(&local, &reference, &owners, 0);
        assert!(
            local
                .support
                .planes
                .iter()
                .flat_map(|s| &s.planes)
                .any(|p| p.len() > 3)
        );
        assert_eq!(cost.local_cells, 8);
        assert_eq!(cost.global_faces, cost.incident_faces);
        assert!(cost.moment_bytes > 0);
        assert_eq!((cost.received, cost.imported), (0, 0));
        assert!(
            HalfSpaceOracle3::build_local_supported_periodic(
                domain,
                &sites,
                &owners[..7],
                &layout,
                None
            )
            .is_err()
        );
        assert!(
            HalfSpaceOracle3::build_local_supported_periodic(
                domain, &sites, &[1; 8], &layout, None
            )
            .is_err()
        );
        Ok(())
    }

    #[test]
    fn product_patch_reindexes_incident_self_pairs_and_idle_ranks() -> Wire<()> {
        let (domain, mut sites) = fixture();
        sites.truncate(4);
        for (i, site) in sites.iter_mut().enumerate() {
            site.position[0] = 0.125 + (i % 2) as f64 * 0.5;
            site.winding = Image3::ZERO;
        }
        let owners = [0, 1, 1, 0];
        let reference = mesh(HalfSpaceOracle3::try_supported_product(domain, &sites))?.unwrap();
        for rank in 0..3 {
            let (patch, cost) = mesh(HalfSpaceOracle3::try_local_product(
                domain, &sites, &owners, rank, &[0; 32],
            ))?
            .unwrap();
            compare(&patch, &reference, &owners, rank);
            assert_eq!(cost.local_cells, if rank == 2 { 0 } else { 2 });
            assert_eq!(cost.moment_bytes, 0);
            assert_eq!(cost.incident_faces, patch.faces().len());
        }
        Ok(())
    }

    #[test]
    fn product_patch_handles_permuted_unequal_gaps_and_wrapping() -> Wire<()> {
        let (domain, mut sites) = fixture();
        for (i, site) in sites.iter_mut().enumerate() {
            let code = (3 * i + 5) % 8;
            site.position = [
                [0.03, 0.84][code % 2],
                [0.42, 0.735][(code / 2) % 2],
                [0.22, 0.58][code / 4],
            ];
        }
        let reference = mesh(HalfSpaceOracle3::try_supported_product(domain, &sites))?.unwrap();
        for owners in [
            [0, 0, 1, 1, 1, 2, 2, 0],
            [1, 1, 1, 1, 1, 1, 1, 1],
            [2, 1, 2, 1, 0, 0, 2, 1],
        ] {
            for rank in 0..3 {
                let (patch, cost) = mesh(HalfSpaceOracle3::try_local_product(
                    domain, &sites, &owners, rank, &[0; 32],
                ))?
                .unwrap();
                compare(&patch, &reference, &owners, rank);
                assert_eq!(cost.global_faces, 24);
            }
        }
        Ok(())
    }

    #[test]
    fn local_motion_reuses_curve_and_rejects_mismatched_velocity_ids() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let owners = [0; 8];
        let (patch, _) = HalfSpaceOracle3::build_local_supported_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        let reference = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let full = reference.geometry();
        assert!(patch.motion_plan(&owners[..7], &layout).is_err());
        let plan = patch.motion_plan(&owners, &layout)?;
        assert_eq!(plan.imported(), 0);
        let mut velocities: BTreeMap<_, _> = sites
            .iter()
            .enumerate()
            .map(|(i, s)| (s.id, [i as f64 / 64., 0.125, -0.0625]))
            .collect();
        let saved = velocities.remove(&sites[0].id).unwrap();
        assert!(plan.apply(&velocities, None).is_err());
        velocities.insert(sites[0].id, [f64::INFINITY; 3]);
        assert!(plan.apply(&velocities, None).is_err());
        velocities.insert(sites[0].id, saved);
        for drift in [0., 1.] {
            for v in velocities.values_mut() {
                v[1] += drift;
            }
            let local = plan.apply(&velocities, Some(&team))?;
            let rates =
                prescribed_motion_rates3(full, &velocities, [0.; 3]).map_err(|e| e.to_string())?;
            assert_eq!(local.faces().len(), full.faces().len());
            for (i, (face, actual)) in local.faces().enumerate() {
                let expected = rates.face(full.face_ref(i).unwrap()).unwrap();
                assert_eq!(face.key, full.faces()[i].key);
                assert_eq!(format!("{actual:?}"), format!("{expected:?}"));
            }
            assert_eq!(local.cells().len(), sites.len());
            for (i, actual) in local.cells() {
                let expected = rates.cell(full.cell_ref(i).unwrap()).unwrap();
                assert_eq!(format!("{actual:?}"), format!("{expected:?}"));
            }
        }
        Ok(())
    }
}
