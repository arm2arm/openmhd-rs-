//! Cell subscriptions used by the mixed predictor and by both ends of a
//! Lloyd window. Peer lists stay in global cell order within each message.
use super::*;
use parallel::halo::{HaloRows, RowRoutes};

impl CellPlan {
    /// Add one reviewer or the restart writer to the original recipients.
    /// Keep a separate plan because each smaller footprint is still used.
    pub(super) fn with_receiver(
        &self,
        owners: &[usize],
        receiver: impl Fn(usize) -> usize,
    ) -> Result<Self> {
        match self {
            Self::Global(plan) => {
                if plan.owners() != owners {
                    return Err("unmatched global cell cut".into());
                }
                let needs = (0..owners.len()).flat_map(|i| {
                    plan.receivers(i)
                        .iter()
                        .copied()
                        .chain([receiver(i)])
                        .map(move |r| (i, r))
                });
                Ok(Self::Global(HaloPlan::new(owners.to_vec(), needs)?))
            }
            Self::Local(plan) => {
                let jobs = owners
                    .iter()
                    .enumerate()
                    .map(|(i, &r)| (r, [receiver(i); 2]));
                let mut extra = RowRoutes::new(plan.rank(), plan.send().len(), jobs)?;
                extra.include(plan)?;
                Ok(Self::Local(extra))
            }
        }
    }

    /// The plan must belong to this cut before it can read owner state.
    pub(super) fn check(&self, map: &CellMap, rank: usize, size: usize) -> Result<()> {
        let valid = match self {
            Self::Global(plan) => {
                plan.validate(size)?;
                plan.owners() == map.owner.as_slice()
            }
            Self::Local(plan) => {
                plan.count() == map.owner.len()
                    && plan.local() == map.global.as_slice()
                    && plan.rank() == rank
                    && plan.send().len() == size
                    && plan.recv().len() == size
            }
        };
        if !valid
            || map.slot.global_count() != map.owner.len()
            || !map
                .global
                .iter()
                .enumerate()
                .all(|(s, &i)| map.slot.get(i) == Some(s))
        {
            return Err("wrong synchronized cell subscriptions".into());
        }
        Ok(())
    }

    /// Self delivery belongs to the proof even though it bypasses MPI.
    /// The order across peers is immaterial. Each peer sees increasing IDs.
    pub(super) fn outgoing(&self, global: &[usize], mut emit: impl FnMut(usize, usize)) {
        match self {
            Self::Global(p) => {
                for &i in global {
                    for &dst in p.receivers(i) {
                        emit(i, dst);
                    }
                }
            }
            Self::Local(p) => {
                for (dst, sent) in p.send().iter().enumerate() {
                    let rows = if dst == p.rank() { p.kept() } else { sent };
                    for &i in rows {
                        emit(i, dst);
                    }
                }
            }
        }
    }

    /// Caller supplies a locally owned ordinal.
    pub(super) fn sends(&self, i: usize, dst: usize) -> bool {
        match self {
            Self::Global(p) => p.wanted(i, dst),
            Self::Local(p) => {
                let rows = if dst == p.rank() {
                    p.kept()
                } else {
                    &p.send()[dst]
                };
                rows.binary_search(&i).is_ok()
            }
        }
    }

    pub(super) fn receives(&self, rank: usize, src: usize, i: usize) -> bool {
        match self {
            Self::Global(p) => p.wanted(i, rank),
            Self::Local(p) => {
                let rows = if src == rank {
                    p.kept()
                } else {
                    &p.recv()[src]
                };
                rows.binary_search(&i).is_ok()
            }
        }
    }

    pub(super) fn covers<const N: usize>(&self, rank: usize, rows: &HaloRows<N>) -> bool {
        match self {
            Self::Global(p) => rows
                .keys()
                .copied()
                .eq((0..p.owners().len()).filter(|&i| p.wanted(i, rank))),
            Self::Local(p) => {
                p.rank() == rank
                    && p.kept().len() + p.recv().iter().map(Vec::len).sum::<usize>() == rows.len()
                    && p.kept()
                        .iter()
                        .chain(p.recv().iter().flatten())
                        .all(|i| rows.contains_key(i))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reviewer_then_writer_keeps_exact_peer_receipt_order() -> Result<()> {
        for size in [1usize, 4, 67, 96] {
            let owners: Vec<usize> = (0..35).map(|i| (7 * i + 1) % size).collect();
            let gas = |i: usize| [owners[i], (i + 3) % size, (2 * i + 1) % size];
            let review = |i: usize| if i % 2 == 0 { owners[i] } else { size - 1 };
            let writer = 0;
            let dense = CellPlan::Global(HaloPlan::new(
                owners.clone(),
                (0..owners.len()).flat_map(|i| gas(i).map(|r| (i, r))),
            )?)
            .with_receiver(&owners, review)?
            .with_receiver(&owners, |_| writer)?;
            for rank in 0..size {
                let base = RowRoutes::cell_masks(rank, size, &owners, |word, bits| {
                    for (i, b) in bits.iter_mut().enumerate() {
                        for r in gas(i) {
                            if r / 64 == word {
                                *b |= 1u64 << (r % 64);
                            }
                        }
                    }
                    Ok(())
                })?;
                let local = base.local().to_vec();
                let peer = CellPlan::Local(base)
                    .with_receiver(&owners, review)?
                    .with_receiver(&owners, |_| writer)?;
                let delivery = |plan: &CellPlan| {
                    let mut out = vec![vec![]; size];
                    plan.outgoing(&local, |i, r| out[r].push(i));
                    out
                };
                assert_eq!(delivery(&peer), delivery(&dense));
                let mut rows = HaloRows::<1>::new();
                for (i, &owner) in owners.iter().enumerate() {
                    let expected = gas(i).contains(&rank) || review(i) == rank || rank == writer;
                    assert_eq!(peer.receives(rank, owner, i), expected);
                    if expected {
                        rows.insert(i, [i as f64]);
                    }
                    if rank == owner {
                        for r in 0..size {
                            assert_eq!(peer.sends(i, r), dense.sends(i, r));
                        }
                    }
                }
                assert!(peer.covers(rank, &rows));
                if rows.pop_first().is_some() {
                    rows.insert(owners.len(), [1.]);
                    assert!(!peer.covers(rank, &rows));
                }
            }
        }
        Ok(())
    }
}
