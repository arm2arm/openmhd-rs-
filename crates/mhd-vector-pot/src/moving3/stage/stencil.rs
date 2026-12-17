//! Cell ordinals for an intermediate moving-mesh gas reconstruction.
//! Transfers are deduplicated. Numerical incidences and fits are not.
use super::*;
use parallel::halo::HaloPlan;
use std::ops::Index;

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

pub(in super::super) struct Stencil {
    pub producers: Vec<usize>,
    /// At a mixed close only the owner can commit its ordered gas rows.
    pub closing_key: Option<[u8; 32]>,
    /// Gas state, in increasing global ordinal, including all ghost rows.
    pub gas: Vec<usize>,
    slots: Vec<usize>,
    /// Only endpoints of locally assigned solves need face reconstructions.
    traces: Vec<usize>,
    trace_slots: Vec<usize>,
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
        Self::for_rank(epoch, owners, layout, layout.local_rank())
    }

    pub fn for_rank(
        epoch: &Epoch,
        owners: &[usize],
        layout: &(impl parallel::layout::Exchange + ?Sized),
        rank: usize,
    ) -> Result<(Self, HaloPlan)> {
        let mesh = epoch.magnetic.samples().mesh();
        let n = mesh.cells().len();
        if n != owners.len() {
            return Err("predictor catalogue size mismatch".into());
        }
        let producers = distributed::owners(mesh, layout)?;
        let mut endpoints = vec![Vec::<usize>::new(); n];
        let mut needs = Vec::new();
        for (j, f) in mesh.face_endpoints().enumerate() {
            let l = f.left;
            let r = f.right.ok_or("incomplete periodic prediction face")?;
            let producer = producers[j];
            endpoints[l].push(producer);
            endpoints[r].push(producer);
            // The moving area and volume corrections use both adjacent states.
            needs.extend([(l, owners[r]), (r, owners[l])]);
            if let Some(lines) = &epoch.lines {
                needs.extend(lines.stencil(j).iter().map(|&i| (i, producer)));
            }
        }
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
        Ok((
            Self {
                producers,
                closing_key: None,
                slots: index(n, &gas),
                gas,
                trace_slots: index(n, &traces),
                traces,
                potential_slots: None,
                inputs: None,
                a: Vec::new(),
                phi: Vec::new(),
            },
            plan,
        ))
    }

    pub fn potential_slot(&self, i: usize) -> usize {
        self.potential_slots.as_ref().map_or(i, |s| s[i])
    }

    pub fn scalar_slot(&self, i: usize) -> usize {
        self.inputs
            .as_ref()
            .map_or_else(|| self.potential_slot(i), |s| s.scalar_slots[i])
    }

    pub fn cell_count(&self) -> usize {
        self.slots.len()
    }
    pub fn input_counts(&self) -> Option<[usize; 7]> {
        self.inputs.as_ref().map(|s| {
            [
                self.slots.len(),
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
        self.slots[i]
    }
}

pub(in super::super) fn slot(stencil: Option<&Stencil>, i: usize) -> usize {
    stencil.map_or(i, |s| s.slot(i))
}

pub(super) fn global(stencil: Option<&Stencil>, k: usize) -> usize {
    stencil.map_or(k, |s| s.gas[k])
}

pub(super) fn trace_slot(stencil: Option<&Stencil>, i: usize) -> usize {
    stencil.map_or(i, |s| s.trace_slots[i])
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
