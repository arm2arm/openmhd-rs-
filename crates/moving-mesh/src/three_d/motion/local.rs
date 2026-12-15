//! Canonical face and cell Reynolds rates from a patch and its peer velocities.
use super::super::LocalSupportedGeometry3;
use super::*;
use mhd_parallel::{
    RankTeam,
    halo::{PeerPlan, RepeatedRows},
    layout::{Exchange, Layout},
};
use std::collections::BTreeSet;

/// Borrow one immutable mesh and communicator. Rebuild after a cut or mesh change.
/// Endpoint slots refer only to owned and subscribed velocity rows.
pub struct LocalMotionPlan3<'a> {
    patch: &'a LocalSupportedGeometry3,
    layout: &'a dyn Exchange,
    route: Option<Box<dyn RepeatedRows<3> + 'a>>,
    endpoints: Vec<[usize; 2]>,
    required: usize,
}

/// Each row remains paired with the object whose ordering produced it.
pub struct LocalMotionRates3<'a> {
    pub(in crate::three_d) trajectory: [u8; 32],
    pub(in crate::three_d) patch: &'a LocalSupportedGeometry3,
    faces: Vec<FaceMotionRate3>,
    cells: Vec<CellMotionRate3>,
}

impl LocalMotionRates3<'_> {
    pub fn faces(&self) -> impl ExactSizeIterator<Item = (&SharedFace3, &FaceMotionRate3)> {
        self.patch.faces().iter().zip(&self.faces)
    }
    pub fn cells(&self) -> impl ExactSizeIterator<Item = (usize, &CellMotionRate3)> {
        self.patch.owned_cells().map(|(i, _)| i).zip(&self.cells)
    }
}

fn collective<T>(layout: &dyn Exchange, value: Result<T, String>) -> Result<T, String> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

impl LocalSupportedGeometry3 {
    /// The caller validates the cut and supplies every incident pair.
    /// Include self slots, deduplicate periodic images and order by ordinal.
    pub(in crate::three_d) fn subscriptions<'a>(
        ordinals: impl Iterator<Item = usize>,
        owners: &'a [usize],
        layout: &impl Layout,
        pairs: impl Iterator<Item = [usize; 2]>,
    ) -> PeerPlan<'a> {
        let rank = layout.rank();
        let mut wanted = BTreeSet::new();
        let mut send = vec![BTreeSet::new(); layout.ranks().get()];
        for i in ordinals {
            wanted.insert(i);
            send[rank].insert(i);
        }
        for [l, r] in pairs {
            wanted.extend([l, r]);
            if owners[l] == rank {
                send[owners[r]].insert(l);
            }
            if owners[r] == rank {
                send[owners[l]].insert(r);
            }
        }
        PeerPlan {
            owners,
            wanted: wanted.into_iter().collect(),
            send: send.into_iter().map(|s| s.into_iter().collect()).collect(),
        }
    }

    /// Subscribe once to the other endpoints of owned faces. Repeated images
    /// and edges to the same rank do not duplicate a generator velocity.
    pub fn motion_plan<'a, L: Layout>(
        &'a self,
        owners: &[usize],
        layout: &'a L,
    ) -> Result<LocalMotionPlan3<'a>, String> {
        let rank = layout.rank();
        let size = layout.ranks().get();
        layout.agree(&self.generation)?;
        let valid = rank < size
            && (size == 1 || layout.peer_halos())
            && owners.len() == self.site_count
            && owners.iter().all(|&r| r < size)
            && self
                .owned_cells()
                .map(|(i, _)| i)
                .eq((0..owners.len()).filter(|&i| owners[i] == rank));
        collective(
            layout,
            if valid {
                Ok(())
            } else {
                Err("stale motion cut or unavailable peer exchange".into())
            },
        )?;
        let mut endpoints: Vec<_> = self
            .faces()
            .iter()
            .map(|f| {
                [
                    f.left as usize,
                    f.right.expect("validated periodic face") as usize,
                ]
            })
            .collect();
        let plan = Self::subscriptions(
            self.owned_cells().map(|(i, _)| i),
            owners,
            layout,
            endpoints.iter().copied(),
        );
        let required = plan.wanted.len();
        for row in &mut endpoints {
            for id in row {
                *id = plan.wanted.binary_search(id).expect("subscribed endpoint");
            }
        }
        let route = if size == 1 {
            None
        } else {
            Some(layout.repeat_peer_halo::<3>("local-motion-velocities", plan)?)
        };
        Ok(LocalMotionPlan3 {
            patch: self,
            layout,
            route,
            endpoints,
            required,
        })
    }
}

impl<'a> LocalMotionPlan3<'a> {
    /// Unique remote endpoint rows for one application on this rank.
    pub fn imported(&self) -> usize {
        self.required - self.patch.owned_cells().len()
    }

    /// Collective. Input is exactly this rank's persistent IDs. Communication
    /// finishes on the calling thread before evaluating any Rayon kernel.
    pub fn apply(
        &self,
        local: &BTreeMap<CellId, Vec3>,
        team: Option<&RankTeam>,
    ) -> Result<LocalMotionRates3<'a>, String> {
        let patch = self.patch;
        let valid = patch
            .owned_cells()
            .map(|(_, c)| &c.generator.id)
            .eq(local.keys())
            && local.values().flatten().all(|v| v.is_finite());
        collective(
            self.layout,
            if valid {
                Ok(())
            } else {
                Err("invalid local motion velocities".into())
            },
        )?;
        // Equality at both endpoints is checked on every producer. The
        // sweep also checks the cut, ordinals and permanent IDs.
        let mut velocity = mhd_io::Encoder::new();
        for v in local.values() {
            velocity.floats(v);
        }
        let trajectory = mhd_io::digest(&[&velocity.finish()]);
        let values: Vec<_> = local.values().copied().collect();
        let rows = match &self.route {
            Some(route) => route.apply(&values)?,
            None => values,
        };
        let endpoints = &self.endpoints;
        let required = self.required;
        let run = || -> Result<_, String> {
            if rows.len() != required || !rows.iter().flatten().all(|v| v.is_finite()) {
                return Err("invalid motion halo".into());
            }
            let faces = crate::parallel::map(patch.faces().len(), |i| {
                let [left, right] = endpoints[i];
                let separation = scale(patch.support.translations[i], -1.);
                face_rate(
                    &patch.faces()[i],
                    separation,
                    Some((rows[left], rows[right])),
                    [0.; 3],
                )
            })
            .into_iter()
            .collect::<Result<Vec<_>, _>>()
            .map_err(|e| e.to_string())?;
            let cells = crate::parallel::map(patch.cells.len(), |i| {
                cell_rate(&patch.cells[i], patch.faces(), &faces)
            })
            .into_iter()
            .collect::<Result<Vec<_>, _>>()
            .map_err(|e| e.to_string())?;
            Ok(LocalMotionRates3 {
                trajectory,
                patch,
                faces,
                cells,
            })
        };
        collective(
            self.layout,
            match team {
                Some(t) => t.install(run),
                None => run(),
            },
        )
    }
}
