//! Cell ordinals for an intermediate moving-mesh gas reconstruction.
//! Transfers are deduplicated. Numerical incidences and fits are not.
use super::*;
use parallel::halo::{FaceRoutes, HaloPlan, RowRoutes};
use parallel::ordinals::OrdinalIndex;
use std::ops::Index;
mod reopen;
pub(in super::super) use reopen::ReopenRoutes;

/// Exact target lists for the closing and reopening magnetic rates.
/// The owner limiter needs first-ring raw gradients. Limiting remote
/// donors locally also needs their neighbours. Cleaning gradients are
/// used only on owned cells. All three lists are in global order.
pub(in super::super) struct Inputs {
    pub owned: Vec<usize>,
    pub donors: Vec<usize>,
    pub slopes: Vec<usize>,
    pub scalar_slots: Vec<usize>,
}

pub(super) enum FaceDelivery {
    Global(Vec<usize>),
    Local(Arc<FaceRoutes>),
}

pub(in super::super) struct Stencil {
    pub(super) delivery: FaceDelivery,
    /// At a mixed close only the owner can commit its ordered gas rows.
    pub closing_key: Option<[u8; 32]>,
    /// Gas state, in increasing global ordinal, including all ghost rows.
    pub gas: Vec<usize>,
    slots: OrdinalIndex,
    /// Only endpoints of locally assigned solves need face reconstructions.
    traces: Vec<usize>,
    trace_slots: OrdinalIndex,
    /// Compact on the potential halo path, otherwise indexed globally.
    pub potential_slots: Option<Vec<usize>>,
    pub inputs: Option<Inputs>,
    pub a: Vec<Vec3>,
    pub phi: Vec<[f64; 1]>,
}

pub(super) fn index(n: usize, ids: &[usize]) -> Vec<usize> {
    let mut slot = vec![usize::MAX; n];
    for (s, &i) in ids.iter().enumerate() {
        slot[i] = s;
    }
    slot
}

impl Stencil {
    pub fn build(
        epoch: &Epoch,
        owners: &[usize],
        layout: &dyn routing::Transport,
    ) -> Result<(Self, HaloPlan)> {
        Self::plan(
            epoch,
            owners,
            layout,
            layout.local_rank(),
            layout.local_face_routes(),
        )
    }

    #[cfg(test)]
    pub fn for_rank(
        epoch: &Epoch,
        owners: &[usize],
        layout: &(impl parallel::layout::Exchange + ?Sized),
        rank: usize,
    ) -> Result<(Self, HaloPlan)> {
        Self::plan(epoch, owners, layout, rank, false)
    }

    fn plan(
        epoch: &Epoch,
        owners: &[usize],
        layout: &(impl parallel::layout::Exchange + ?Sized),
        rank: usize,
        local_faces: bool,
    ) -> Result<(Self, HaloPlan)> {
        let mesh = epoch.magnetic.samples().mesh();
        let n = mesh.cells().len();
        if n != owners.len() {
            return Err("predictor catalogue size mismatch".into());
        }
        let producers = distributed::face_owners(mesh, layout.rank_count(), layout.rank_curve())?;
        let mut endpoints = vec![Vec::<usize>::new(); n];
        let mut needs = Vec::new();
        let rows = mesh
            .face_endpoints()
            .zip(producers)
            .enumerate()
            .map(|(j, (f, producer))| {
                let l = f.left;
                let r = f.right.expect("validated periodic face");
                endpoints[l].push(producer);
                endpoints[r].push(producer);
                // The moving area and volume corrections use both adjacent states.
                needs.extend([(l, owners[r]), (r, owners[l])]);
                if let Some(lines) = &epoch.lines {
                    needs.extend(lines.stencil(j).iter().map(|&i| (i, producer)));
                }
                (producer, [owners[l], owners[r]])
            });
        let delivery = if local_faces {
            FaceDelivery::Local(Arc::new(FaceRoutes::new(
                rank,
                layout.rank_count().get(),
                rows,
            )?))
        } else {
            FaceDelivery::Global(rows.map(|(owner, _)| owner).collect())
        };
        let mut traces = Vec::new();
        for (i, peers) in endpoints.iter_mut().enumerate() {
            needs.push((i, owners[i]));
            peers.sort_unstable();
            peers.dedup();
            if peers.binary_search(&rank).is_ok() {
                traces.push(i);
            }
            let mut rows = vec![i];
            if epoch.face_fits.is_some() {
                // A cell-average fit uses this same owner list, removing
                // only the central sample. Cell i is already included.
                rows.extend(epoch.magnetic.samples().routing_owners(i));
            }
            rows.sort_unstable();
            rows.dedup();
            for &r in peers.iter() {
                needs.extend(rows.iter().map(|&k| (k, r)));
            }
        }
        // Every endpoint producer needs the first ring for the linear
        // gas fit, shock ratios and limiter fallback. Stream both sides
        // from the already checked periodic faces so a remote cell needs
        // no local adjacency. Only the transfer plan merges repeated images.
        let first_ring = mesh.face_endpoints().flat_map(|f| {
            let (l, r) = (f.left, f.right.expect("checked periodic endpoint"));
            endpoints[l]
                .iter()
                .map(move |&rank| (r, rank))
                .chain(endpoints[r].iter().map(move |&rank| (l, rank)))
        });
        let plan = HaloPlan::new(owners.to_vec(), needs.into_iter().chain(first_ring))?;
        let gas: Vec<_> = (0..n).filter(|&i| plan.wanted(i, rank)).collect();
        Ok((Self::with_rows(n, delivery, gas, traces)?, plan))
    }

    fn with_rows(
        n: usize,
        delivery: FaceDelivery,
        gas: Vec<usize>,
        traces: Vec<usize>,
    ) -> Result<Self> {
        Ok(Self {
            delivery,
            closing_key: None,
            slots: OrdinalIndex::new(&gas, n).ok_or("unordered gas halo")?,
            gas,
            trace_slots: OrdinalIndex::new(&traces, n).ok_or("unordered gas traces")?,
            traces,
            potential_slots: None,
            inputs: None,
            a: Vec::new(),
            phi: Vec::new(),
        })
    }

    pub fn index_storage(&self) -> [usize; 4] {
        [
            self.gas.len(),
            self.traces.len(),
            self.slots.bytes(),
            self.trace_slots.bytes(),
        ]
    }

    /// Build the direct mixed-tick gas requests in receiver words. The
    /// ordered mean-field review only needs per-block hit counts. Give
    /// it the word before discarding every nonlocal delivery.
    pub fn mixed(
        epoch: &Epoch,
        owners: &[usize],
        layout: &dyn routing::Transport,
        census: impl FnMut(usize, &[u64]),
    ) -> Result<(Self, RowRoutes)> {
        Self::peer_for_rank(epoch, owners, layout, layout.local_rank(), census)
    }

    /// The accepted parent can sign the next receiver's opening rows
    /// before the new transaction or its local transport exists.
    pub fn peer_for_rank(
        epoch: &Epoch,
        owners: &[usize],
        layout: &(impl parallel::layout::Exchange + ?Sized),
        rank: usize,
        mut census: impl FnMut(usize, &[u64]),
    ) -> Result<(Self, RowRoutes)> {
        let mesh = epoch.magnetic.samples().mesh();
        let n = mesh.cells().len();
        let size = layout.rank_count().get();
        if n != owners.len() {
            return Err("predictor catalogue size mismatch".into());
        }
        let mut delivery = None;
        let mut traces = Vec::new();
        let mut gas = Vec::new();
        // The curve partition is immutable for this stencil only. Replay
        // the cursor array for preceding receiver words and consume the
        // original on the last one. A single word needs no cursor copy.
        let mut start = Some(distributed::face_owners(
            mesh,
            layout.rank_count(),
            layout.rank_curve(),
        )?);
        let last_word = (size - 1) / 64;
        let mut endpoints = vec![0u64; n];
        let plan =
            RowRoutes::cell_masks(rank, size, owners, |word, masks| {
                endpoints.fill(0);
                let bit = |r: usize| if r / 64 == word { 1u64 << (r % 64) } else { 0 };
                let producers = if word == last_word {
                    start.take()
                } else {
                    start.clone()
                }
                .ok_or("repeated final gas receiver word")?;
                let pairs = mesh.face_endpoints().zip(producers).enumerate().map(
                    |(j, (face, producer))| {
                        let l = face.left;
                        let r = face.right.expect("validated periodic face");
                        let jobs = bit(producer);
                        endpoints[l] |= jobs;
                        endpoints[r] |= jobs;
                        masks[l] |= bit(owners[r]);
                        masks[r] |= bit(owners[l]);
                        if let Some(lines) = &epoch.lines {
                            for &i in lines.stencil(j) {
                                masks[i] |= jobs;
                            }
                        }
                        (producer, [owners[l], owners[r]])
                    },
                );
                if word == 0 {
                    delivery = Some(FaceDelivery::Local(Arc::new(FaceRoutes::new(
                        rank, size, pairs,
                    )?)));
                } else {
                    // Consume each remaining receiver word with the same
                    // deterministic cut, without retaining new face lists.
                    pairs.for_each(drop);
                }
                for (i, &jobs) in endpoints.iter().enumerate() {
                    masks[i] |= jobs | bit(owners[i]);
                    if jobs & bit(rank) != 0 {
                        traces.push(i);
                    }
                    if jobs != 0 && epoch.face_fits.is_some() {
                        for k in epoch.magnetic.samples().routing_owners(i) {
                            masks[k] |= jobs;
                        }
                    }
                }
                for f in mesh.face_endpoints() {
                    let r = f.right.expect("checked periodic endpoint");
                    masks[r] |= endpoints[f.left];
                    masks[f.left] |= endpoints[r];
                }
                if rank / 64 == word {
                    gas.extend((0..n).filter(|&i| masks[i] & bit(rank) != 0));
                }
                census(word, masks);
                Ok(())
            })?;
        let delivery = delivery.ok_or("missing first gas receiver word")?;
        Ok((Self::with_rows(n, delivery, gas, traces)?, plan))
    }

    pub fn potential_slot(&self, i: usize) -> usize {
        self.potential_slots.as_ref().map_or(i, |s| s[i])
    }

    pub fn scalar_slot(&self, i: usize) -> usize {
        self.inputs
            .as_ref()
            .map_or_else(|| self.potential_slot(i), |s| s.scalar_slots[i])
    }

    #[cfg(test)]
    pub fn trace_ids(&self) -> &[usize] {
        &self.traces
    }
    pub fn cell_count(&self) -> usize {
        self.slots.global_count()
    }
    pub fn input_counts(&self) -> Option<[usize; 7]> {
        self.inputs.as_ref().map(|s| {
            [
                self.slots.global_count(),
                s.owned.len(),
                self.gas.len(),
                self.a.len(),
                self.phi.len(),
                s.slopes.len(),
                s.donors.len(),
            ]
        })
    }

    pub fn slot(&self, i: usize) -> usize {
        self.slots.get(i).unwrap_or(usize::MAX)
    }
}

pub(in super::super) fn slot(stencil: Option<&Stencil>, i: usize) -> usize {
    stencil.map_or(i, |s| s.slot(i))
}

pub(super) fn global(stencil: Option<&Stencil>, k: usize) -> usize {
    stencil.map_or(k, |s| s.gas[k])
}

pub(super) fn trace_slot(stencil: Option<&Stencil>, i: usize) -> usize {
    stencil.map_or(i, |s| s.trace_slots.get(i).unwrap_or(usize::MAX))
}
pub(super) fn trace_id(stencil: Option<&Stencil>, k: usize) -> usize {
    stencil.map_or(k, |s| s.traces[k])
}
pub(super) fn trace_count(stencil: Option<&Stencil>, n: usize) -> usize {
    stencil.map_or(n, |s| s.traces.len())
}

pub(super) struct MagneticRows<'a, T>(pub &'a [T], pub Option<&'a [usize]>);

impl<T> Index<usize> for MagneticRows<'_, T> {
    type Output = T;
    fn index(&self, i: usize) -> &T {
        &self.0[self.1.map_or(i, |slots| slots[i])]
    }
}

pub(super) struct Rows<'a, T>(pub &'a [T], pub Option<&'a Stencil>);
impl<T> Index<usize> for Rows<'_, T> {
    type Output = T;
    fn index(&self, i: usize) -> &T {
        &self.0[slot(self.1, i)]
    }
}
