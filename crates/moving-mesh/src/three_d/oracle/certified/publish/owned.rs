//! Remap the independently checked owner fans into the global face order.
//! Only the cell owner keeps its rows. The compact operator mesh can still
//! derive the full graph from the ordered first moments.
use super::*;

fn same_cell(a: &CellGeometry3, b: &CellGeometry3) -> bool {
    a.generator.id == b.generator.id
        && a.generator.winding == b.generator.winding
        && a.generator.position.map(f64::to_bits) == b.generator.position.map(f64::to_bits)
        && a.volume.to_bits() == b.volume.to_bits()
        && a.centroid_offset.map(f64::to_bits) == b.centroid_offset.map(f64::to_bits)
        && a.bounding_radius.to_bits() == b.bounding_radius.to_bits()
        && a.surface_area.to_bits() == b.surface_area.to_bits()
        && a.minimum_generator_face_distance.to_bits()
            == b.minimum_generator_face_distance.to_bits()
}

/// Require the exact global ordinals for this cut, including an empty rank.
pub(super) fn same_owners(indices: &[usize], cut: SupportCut<'_>) -> bool {
    indices.iter().copied().eq(cut
        .owners
        .iter()
        .enumerate()
        .filter_map(|(i, &r)| (r == cut.rank).then_some(i)))
}

pub(super) fn adopt<const MODE: u8>(
    cells: &mut [CellGeometry3],
    patch: &mut LocalSupportedGeometry3,
    incident: &[usize],
    faces: Option<&[SharedFace3]>,
) -> Wire<Option<[usize; 2]>> {
    let mut omitted = 0;
    if !owner_fans(MODE)
        || (MODE == LOCAL_MOMENTS && cells.iter().any(|c| c.central_second_moment.is_some()))
        || patch.indices.len() != patch.cells.len()
        || patch.indices.windows(2).any(|p| p[0] >= p[1])
        || incident.len() != patch.faces.len()
        || incident.windows(2).any(|p| p[0] >= p[1])
    {
        return Err("invalid owner incidence inventory".into());
    }
    for (&i, measured) in patch.indices.iter().zip(&mut patch.cells) {
        let target = cells.get_mut(i).ok_or("missing published cell")?;
        if !same_cell(target, measured) || measured.checked_incidences().is_err() {
            return Err("published cell differs from local closure".into());
        }
        let moment = mesh(measured.central_second_moment())?;
        if moment.iter().flatten().any(|v| !v.is_finite()) {
            return Err("nonfinite local second moment".into());
        }
        if MODE == LOCAL_MOMENTS {
            // The producer kept the original checked integral. The rest of
            // the wire row, including its ordinal, is still compared above.
            omitted += incident::tensor_bytes(&moment);
            target.central_second_moment = measured.central_second_moment.take();
        } else if mesh(target.central_second_moment())?.map(|row| row.map(f64::to_bits))
            != moment.map(|row| row.map(f64::to_bits))
        {
            return Err("published second moment differs from local closure".into());
        }
        // finish_local validated the complete fan in local key order. Both
        // signs of a periodic self-pair refer to a single global face.
        for side in &mut measured.incidences {
            let j = *incident
                .get(side.face as usize)
                .ok_or("missing incident face")?;
            let face = match faces {
                Some(full) => full.get(j),
                // Publication compared the complete surface, including both
                // endpoints, before binding this incident slot to j.
                None => patch.faces.get(side.face as usize),
            }
            .ok_or("invalid global incidence")?;
            let owner = match side.sign {
                1 => Some(face.left),
                -1 => face.right,
                _ => None,
            };
            if owner.map(|o| o as usize) != Some(i) {
                return Err("invalid incidence orientation".into());
            }
            side.face = u32::try_from(j).map_err(|_| "drift face overflow")?;
        }
        target.incidences = std::mem::take(&mut measured.incidences);
    }
    Ok((MODE == LOCAL_MOMENTS).then_some([patch.indices.len(), omitted]))
}

#[cfg(test)]
mod distributed;

#[cfg(test)]
mod tests {
    use super::super::super::tests::fixture;
    use super::*;
    use mhd_parallel::layout::LocalLayout;
    use std::num::NonZeroUsize;

    #[test]
    fn owner_fans_preserve_closure_and_periodic_self_pairs() -> Wire<()> {
        let (mut domain, mut sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        domain.width = [1.25, 1.5, 1.];
        for n in [8, 1] {
            sites.truncate(n);
            let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
            let path = GeneratorPath3::new(start.geometry());
            let v = sites
                .iter()
                .enumerate()
                .map(|(i, g)| (g.id, [2.73 + i as f64 * 0.0013, -1.915, 0.892]))
                .collect();
            let owners = vec![0; n];
            let flux = |g: &ValidatedGeometry3| Ok(vec![0; g.faces().len()]);
            let (full, cost, before) = HalfSpaceOracle3::build_grouped_drift_periodic(
                &path, &v, 1., &owners, &layout, None, &flux,
            )?;
            let (local, checked, after) = HalfSpaceOracle3::build_owner_incidence_drift_periodic(
                &path, &v, 1., &owners, &layout, None, &flux,
            )?;
            let (a, b) = (full.geometry(), local.geometry());
            assert_eq!(format!("{:?}", a.cells()), format!("{:?}", b.cells()));
            assert_eq!(format!("{:?}", a.quality()), format!("{:?}", b.quality()));
            assert_eq!(cost, checked);
            assert_eq!(after.published_bytes, before.published_bytes + n * 16);
            assert_eq!(after.incidence_storage[0], n);
            assert_eq!(after.incidence_storage[1], 2 * b.faces().len());
            assert_eq!(before.incidence_storage, after.incidence_storage);
            let mut remote = b.clone();
            remote.cells[0].incidences.clear();
            assert!(remote.cells[0].checked_incidences().is_err());
            assert!(remote.oriented_faces(mesh(remote.cell_ref(0))?).is_err());
            assert!(crate::three_d::prescribed_motion_rates3(&remote, &v, [0.; 3]).is_err());
        }
        Ok(())
    }

    #[test]
    fn owner_cell_moments_reject_partial_rows_damage_and_wrong_cuts() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let owners = [0; 8];
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let mut patch = cloud
            .clipping(true)
            .paired(&[42; 32], &owners, 0, &layout, None, false)?
            .unwrap()
            .patch;
        let cut = SupportCut {
            rank: 0,
            owners: &owners,
        };
        assert!(same_owners(&patch.indices, cut));
        assert!(!same_owners(&patch.indices[1..], cut));
        assert!(!same_owners(&patch.indices, SupportCut { rank: 1, ..cut }));
        assert!(same_owners(&[], SupportCut { rank: 1, ..cut }));
        let faces = patch.faces.clone();
        let order: Vec<_> = (0..faces.len()).collect();
        let mut cells = patch.cells.clone();
        assert!(adopt::<LOCAL_MOMENTS>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        let x = &mut cells[0].central_second_moment.as_mut().unwrap()[0][0];
        *x = f64::from_bits(x.to_bits() ^ 1);
        assert!(adopt::<OWNED>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        for cell in &mut cells {
            cell.central_second_moment = None;
        }
        let mut original = patch.cells[0].central_second_moment.take().unwrap();
        assert!(adopt::<LOCAL_MOMENTS>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        original[0][0] = f64::NAN;
        patch.cells[0].central_second_moment = Some(original);
        assert!(adopt::<LOCAL_MOMENTS>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        Ok(())
    }

    #[test]
    fn owner_cell_moments_account_for_asymmetric_and_signed_zero_words() {
        for (value, expected) in [(0., 49), (-0., 73), (1_f64, 73)] {
            let mut tensor = [[0.; 3]; 3];
            tensor[0][1] = value;
            let mut encoded = Encoder::new();
            incident::write_tensor(&mut encoded, &tensor);
            assert_eq!(encoded.finish().len(), expected);
            assert_eq!(incident::tensor_bytes(&tensor), expected);
        }
        assert_ne!(tag(OWNED), tag(LOCAL_MOMENTS));
    }

    #[test]
    fn fan_adoption_rejects_bad_ordinals_orientation_and_cell_measures() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let owners = [0; 8];
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let mut patch = cloud
            .clipping(true)
            .paired(&[41; 32], &owners, 0, &layout, None, false)?
            .unwrap()
            .patch;
        let mut cells = patch.cells.clone();
        let faces = patch.faces.clone();
        let mut order: Vec<_> = (0..faces.len()).collect();
        let first = &mut cells[0];
        let area = first.surface_area;
        first.surface_area = f64::from_bits(area.to_bits() ^ 1);
        assert!(adopt::<OWNED>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        cells[0].surface_area = area;
        order.swap(0, 1);
        assert!(adopt::<OWNED>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        order.swap(0, 1);
        patch.cells[0].incidences[0].sign = 0;
        assert!(adopt::<OWNED>(&mut cells, &mut patch, &order, Some(&faces)).is_err());
        Ok(())
    }
}
