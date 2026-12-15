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
                let (ledger, indices, state) = work.local_exchange(
                    epoch,
                    owners,
                    rank,
                    layout,
                    team,
                    LloydSchedule3::InOrder,
                )?;
                let mut support = LocalSupport3::default();
                let (cells, faces) = agree(
                    layout,
                    on_team(team, || {
                        mesh(state.finish_local(&indices, work.length, Some(&mut support)))
                    }),
                )?;
                let (_, mut cost) = agree(layout, ledger.finish(domain))?;
                cost.local_cells = cells.len();
                cost.incident_faces = faces.len();
                Ok((
                    LocalSupportedGeometry3 {
                        domain,
                        product: false,
                        generation: *epoch,
                        site_count: sites.len(),
                        indices,
                        cells,
                        faces,
                        support,
                    },
                    cost,
                ))
            },
        )?;
        match result {
            Prepared::Irregular(local) => Ok(local),
            Prepared::Product(regular) => Ok(*regular),
        }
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
