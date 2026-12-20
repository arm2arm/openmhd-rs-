//! Reynolds rates on a globally numbered geometry with local polygon support.
//! The scalar face cut is wider than the polygon cut when a flux producer
//! owns neither endpoint. Only owners integrate the cell incidences.
use super::*;
use crate::three_d::SupportedGeometry3;
use mhd_parallel::{halo::PeerPlan, layout::Layout};

mod slots;
use mhd_parallel::ordinals::OrdinalIndex as Slots;

#[derive(Clone, Debug)]
pub(super) struct Cut {
    global_cells: usize,
    cells: Slots,
    faces: Slots,
    // At exchange, remote rows are appended in increasing global order.
    // The local prefix stays in the exact order used for the peer payload.
    halo: Option<(usize, Slots)>,
}

impl Cut {
    pub(super) fn cell(&self, i: usize) -> Option<usize> {
        self.cells.get(i).or_else(|| {
            let (offset, remote) = self.halo.as_ref()?;
            Some(offset + remote.get(i)?)
        })
    }

    pub(super) fn face(&self, j: usize) -> Option<usize> {
        self.faces.get(j)
    }
}

fn matches_order(ids: &[usize], n: usize) -> bool {
    ids.windows(2).all(|p| p[0] < p[1]) && ids.last().is_none_or(|&i| i < n)
}

impl MotionRates3 {
    /// Actual cell and face rate counts, including any imported cells.
    pub fn stored_rows(&self) -> [usize; 2] {
        [self.cells.len(), self.faces.len()]
    }
    /// Heap bytes dedicated to cell and face ordinal lookups. Excludes
    /// the rate arrays, fixed-size headers, geometry and temporary buffers.
    pub fn ordinal_bytes(&self) -> [usize; 2] {
        self.cut.as_ref().map_or([0; 2], |cut| {
            let remote = cut.halo.as_ref().map_or(0, |(_, rows)| rows.bytes());
            [cut.cells.bytes() + remote, cut.faces.bytes()]
        })
    }
    pub fn is_restricted(&self) -> bool {
        self.cut.is_some()
    }

    pub(in crate::three_d) fn for_owned(
        s: &SupportedGeometry3,
        w: &BTreeMap<CellId, Vec3>,
        ids: &[usize],
        assigned: &[usize],
    ) -> Result<Self, GeometryError3> {
        let g = s.geometry();
        let incident = s
            .support_ordinals()
            .ok_or(GeometryError3::InvalidLocalIndex)?;
        let n = g.cells().len();
        let m = g.face_count();
        if g.domain().boundary != Boundary3::Periodic
            || n > u32::MAX as usize
            || m > u32::MAX as usize
            || !matches_order(ids, n)
            || !matches_order(incident, m)
            || !matches_order(assigned, m)
        {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        let trajectory_digest = trajectory(g, w, [0.; 3])
            .map_err(|_| GeometryError3::InvalidTopology("prescribed polygon velocities"))?;
        let ordinals = slots::union(incident, assigned);
        let cut = Cut {
            global_cells: n,
            cells: Slots::new(ids, n).ok_or(GeometryError3::InvalidLocalIndex)?,
            faces: Slots::new(&ordinals, m).ok_or(GeometryError3::InvalidLocalIndex)?,
            halo: None,
        };
        // Require exact incidence coverage even if an extra assignment
        // happens to supply the missing incident face.
        let mut seen = vec![false; ordinals.len()];
        for &i in ids {
            for inc in g.cells()[i].checked_incidences()? {
                let row = cut
                    .face(inc.face as usize)
                    .ok_or(GeometryError3::InvalidLocalIndex)?;
                seen[row] = true;
            }
        }
        if !ordinals
            .iter()
            .zip(seen)
            .filter_map(|(j, used)| used.then_some(j))
            .eq(incident)
        {
            return Err(GeometryError3::InvalidLocalIndex);
        }
        let faces = crate::parallel::map(ordinals.len(), |k| {
            let j = ordinals[k];
            let f = g.local_face(j)?;
            let l = &g.cells()[f.left as usize];
            let r = &g.cells()[f.right.ok_or(GeometryError3::InvalidDomain)? as usize];
            // Use precisely the same lifted negative incidence as the dense
            // kernel, including when both incidences belong to the same cell.
            let shift = if r.incidences.is_empty() {
                crate::three_d::oracle::right_shift(
                    l.generator,
                    r.generator,
                    f.right_wrapped_image,
                    g.domain().width,
                )?
            } else {
                r.checked_incidences()?
                    .iter()
                    .find(|inc| inc.sign < 0 && inc.face as usize == j)
                    .ok_or(GeometryError3::InvalidLocalIndex)?
                    .chart_translation
            };
            face_rate(
                f,
                scale(shift, -1.),
                Some((w[&l.generator.id], w[&r.generator.id])),
                [0.; 3],
            )
            .map_err(|_| GeometryError3::Unrepresentable("face motion rate"))
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
        let cells = crate::parallel::map(ids.len(), |k| {
            cell_rate_with(&g.cells()[ids[k]], |j| {
                let f = g
                    .local_face(j)
                    .map_err(|_| MotionRateError3::Unrepresentable("missing geometry"))?;
                cut.face(j)
                    .and_then(|row| faces.get(row))
                    .copied()
                    .map(|rate| (f.centroid_offset, rate))
                    .ok_or(MotionRateError3::Unrepresentable("missing incident face"))
            })
        })
        .into_iter()
        .collect::<Result<_, _>>()
        .map_err(|_| GeometryError3::Unrepresentable("cell motion rate"))?;
        Ok(Self {
            epoch: g.epoch(),
            trajectory_digest,
            faces,
            cells,
            cut: Some(cut),
        })
    }

    pub(in crate::three_d) fn exchange_cells(
        &mut self,
        plan: PeerPlan<'_>,
        layout: &impl Layout,
    ) -> Result<[usize; 2], String> {
        let rank = layout.rank();
        let size = layout.ranks().get();
        let valid = plan.valid(rank, size)
            && (size == 1 || layout.peer_halos())
            && self.cut.as_ref().is_some_and(|cut| {
                cut.halo.is_none()
                    && cut.global_cells == plan.owners.len()
                    && (0..plan.owners.len())
                        .filter(|&i| plan.owners[i] == rank)
                        .map(|i| cut.cells.get(i))
                        .eq((0..self.cells.len()).map(Some))
            });
        // The geometry and the ordered owner catalogue are checked by the
        // column exchange. Require the same velocity words even on idle ranks.
        layout.agree(&[&self.trajectory_digest[..], &[u8::from(valid)]].concat())?;
        if !valid {
            return Err("invalid or reused cell motion cut".into());
        }
        let cut = self.cut.as_mut().ok_or("missing motion cut")?;
        if size == 1 {
            cut.halo = Some((
                self.cells.len(),
                Slots::new(&[], cut.global_cells).expect("empty motion cut"),
            ));
            return Ok([0; 2]);
        }
        let sent = plan
            .send
            .iter()
            .enumerate()
            .filter(|(r, _)| *r != rank)
            .map(|(_, ids)| ids.len())
            .sum();
        let wanted = plan.wanted.clone();
        let network = layout.repeat_peer_halo::<4>("motion-cells", plan)?;
        let payload: Vec<_> = self
            .cells
            .iter()
            .map(|rate| {
                let [x, y, z] = rate.centroid_velocity;
                [rate.volume_rate, x, y, z]
            })
            .collect();
        let incoming = network.apply(&payload)?;
        let valid = incoming.len() == wanted.len()
            && wanted.iter().zip(&incoming).all(|(&i, row)| {
                row.iter().all(|v| v.is_finite())
                    && cut
                        .cells
                        .get(i)
                        .is_none_or(|slot| payload[slot].map(f64::to_bits) == row.map(f64::to_bits))
            });
        layout.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("invalid cell motion halo".into());
        }
        let local = self.cells.len();
        let mut remote = Vec::new();
        for (i, [volume_rate, x, y, z]) in wanted.into_iter().zip(incoming) {
            if cut.cells.get(i).is_none() {
                remote.push(i);
                self.cells.push(CellMotionRate3 {
                    volume_rate,
                    centroid_velocity: [x, y, z],
                });
            }
        }
        cut.halo = Some((
            local,
            Slots::new(&remote, cut.global_cells)
                .expect("ordered subset of validated motion requests"),
        ));
        Ok([sent, self.cells.len() - local])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::three_d::{Domain3, Generator3, HalfSpaceOracle3, Image3, PrescribedPolygonRates3};
    use galaxy_types::EntityId;
    use mhd_parallel::halo::RepeatedRows;
    use std::num::NonZeroUsize;

    type TestResult = Result<(), Box<dyn std::error::Error + Send + Sync>>;
    struct Replay(usize, Vec<[f64; 4]>);

    impl Layout for Replay {
        fn rank(&self) -> usize {
            self.0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::new(3).unwrap()
        }
        fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
        {
            (0..owners.len()).map(compute).collect()
        }
        fn peer_halos(&self) -> bool {
            true
        }
        fn repeat_peer_halo<const N: usize>(
            &self,
            stage: &'static str,
            plan: PeerPlan<'_>,
        ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
            assert_eq!(N, 4);
            assert_eq!(stage, "motion-cells");
            assert!(plan.valid(self.rank(), 3));
            Ok(Box::new(self))
        }
    }
    impl<const N: usize> RepeatedRows<N> for &Replay {
        fn apply(&self, local: &[[f64; N]]) -> Result<Vec<[f64; N]>, String> {
            assert_eq!(local.len(), if self.0 == 2 { 0 } else { 4 });
            Ok(self
                .1
                .iter()
                .map(|row| std::array::from_fn(|i| row[i]))
                .collect())
        }
    }

    fn fixture(rank: usize) -> Result<(SupportedGeometry3, BTreeMap<CellId, Vec3>), String> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let sites: Vec<_> = (0..8u64)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(999, (1 << 61) + i)),
                winding: Image3([0, -1, 1]),
                position: std::array::from_fn(|k| 0.25 + 0.5 * ((i >> k) & 1) as f64),
            })
            .collect();
        let w = sites
            .iter()
            .map(|s| (s.id, [0.25, -0.5, s.position[2]]))
            .collect();
        let (s, _) = HalfSpaceOracle3::build_incident_supported_periodic(
            domain,
            &sites,
            &OWNERS,
            &Replay(rank, vec![]),
            None,
        )?;
        Ok((s, w))
    }
    const OWNERS: [usize; 8] = [0, 0, 0, 0, 1, 1, 1, 1];

    #[test]
    fn mixed_motion_retains_only_incident_and_assigned_faces() -> TestResult {
        let stale = fixture(0)?.0.geometry().cell_ref(0)?;
        for rank in [0, 1, 2] {
            let (s, w) = fixture(rank)?;
            let g = s.geometry();
            let dense = prescribed_motion_rates3(g, &w, [0.; 3])?;
            let ids: Vec<_> = (0..8).filter(|&i| OWNERS[i] == rank).collect();
            let incident = s.support_ordinals().unwrap();
            let extra = (0..g.faces().len())
                .find(|j| !incident.contains(j))
                .unwrap();
            let partial = PrescribedPolygonRates3::build_owned(&s, &w, &ids, &[extra])?;
            let rates = partial.cells_and_faces();
            assert_eq!(rates.stored_rows(), [ids.len(), incident.len() + 1]);
            let [cells, faces] = rates.ordinal_bytes();
            assert!(cells <= 4 * ids.len() && faces <= 4 * (incident.len() + 1));
            assert_eq!(rates.trajectory_digest(), dense.trajectory_digest());
            assert!(rates.cell(stale).is_err());
            for i in 0..8 {
                let h = g.cell_ref(i)?;
                if ids.contains(&i) {
                    assert_eq!(rates.cell(h)?, dense.cell(h)?);
                } else {
                    assert!(rates.cell(h).is_err());
                }
            }
            for j in 0..g.faces().len() {
                let h = g.face_ref(j)?;
                if incident.contains(&j) || j == extra {
                    assert_eq!(rates.face(h)?, dense.face(h)?);
                } else {
                    assert!(rates.face(h).is_err());
                }
                assert_eq!(partial.face(h).is_ok(), incident.contains(&j));
            }
            assert!(partial.with_periodic_translation(&s, [0.; 3]).is_err());
            assert!(MotionRates3::for_owned(&s, &w, &ids, &[extra, extra]).is_err());
            assert!(MotionRates3::for_owned(&s, &w, &[1, 0], &[]).is_err());
            assert!(MotionRates3::for_owned(&s, &w, &[7], &[]).is_err());
        }
        Ok(())
    }

    #[test]
    fn mixed_motion_halo_validates_before_installing_rows() -> TestResult {
        let (s, w) = fixture(0)?;
        let g = s.geometry();
        let dense = prescribed_motion_rates3(g, &w, [0.; 3])?;
        let mut rates = MotionRates3::for_owned(&s, &w, &[0, 1, 2, 3], &[])?;
        let plan = || PeerPlan {
            owners: &OWNERS,
            wanted: vec![0, 4],
            send: vec![vec![0], vec![3], vec![]],
        };
        let row = |i| {
            let rate = dense.cell(g.cell_ref(i).unwrap()).unwrap();
            let [x, y, z] = rate.centroid_velocity;
            [rate.volume_rate, x, y, z]
        };
        let mut wrong = plan();
        wrong.owners = &[0; 8];
        assert!(rates.exchange_cells(wrong, &Replay(0, vec![])).is_err());
        for rows in [
            vec![row(0)],
            vec![row(0), [f64::NAN; 4]],
            vec![[1.; 4], row(4)],
        ] {
            assert!(rates.exchange_cells(plan(), &Replay(0, rows)).is_err());
            assert!(rates.cell(g.cell_ref(4)?).is_err());
        }
        let layout = Replay(0, vec![row(0), row(4)]);
        assert_eq!(rates.exchange_cells(plan(), &layout)?, [1, 1]);
        for i in 0..=4 {
            assert_eq!(rates.cell(g.cell_ref(i)?)?, dense.cell(g.cell_ref(i)?)?);
        }
        assert!(rates.ordinal_bytes()[0] <= 4 * 5);
        assert!(rates.cell(g.cell_ref(5)?).is_err());
        assert!(rates.exchange_cells(plan(), &layout).is_err());
        Ok(())
    }
}
