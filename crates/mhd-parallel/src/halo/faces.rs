//! The Peano–Hilbert cut can split a cell's faces between different
//! producers. Keep only the producer and endpoint jobs that touch this
//! rank. The ordered signature still covers every face, even on idle ranks.
use sha2::{Digest, Sha256};

#[derive(Debug)]
pub struct RowRoutes {
    rank: usize,
    count: usize,
    stamp: [u8; 32],
    local: Vec<usize>,
    keep: Vec<usize>,
    send: Vec<Vec<usize>>,
    recv: Vec<Vec<usize>>,
}

impl RowRoutes {
    /// Each row gives the flux rank and the two cell ranks. Two endpoints
    /// on the same rank subscribe once, including a periodic self-image.
    pub fn new(
        rank: usize,
        size: usize,
        rows: impl IntoIterator<Item = (usize, [usize; 2])>,
    ) -> Result<Self, String> {
        Self::route(
            rank,
            size,
            false,
            rows.into_iter().map(|(owner, dst)| ([owner; 2], dst)),
        )
    }

    /// The left owner supplies a moving face's history. A distinct old
    /// right owner that remains subscribed already holds the exact row.
    /// Keep a producer entry even for a face with no new recipients, so
    /// its ledger is still checked. All ranks sign both cuts in order.
    pub fn handoff(
        rank: usize,
        size: usize,
        rows: impl IntoIterator<Item = ([usize; 2], [usize; 2])>,
    ) -> Result<Self, String> {
        Self::route(rank, size, true, rows)
    }

    fn route(
        rank: usize,
        size: usize,
        handoff: bool,
        rows: impl IntoIterator<Item = ([usize; 2], [usize; 2])>,
    ) -> Result<Self, String> {
        if rank >= size {
            return Err("invalid face routing rank".into());
        }
        let mut routes = Self {
            rank,
            count: 0,
            stamp: [0; 32],
            local: Vec::new(),
            keep: Vec::new(),
            send: vec![Vec::new(); size],
            recv: vec![Vec::new(); size],
        };
        let mut sum = Sha256::new();
        if handoff {
            sum.update(b"moving-history-handoff-v1");
        } else {
            sum.update(b"moving-face-routes-v1");
        }
        sum.update((size as u64).to_le_bytes());
        for (j, ([owner, other], [left, right])) in rows.into_iter().enumerate() {
            if owner >= size || other >= size || left >= size || right >= size {
                return Err("face producer or cell rank outside communicator".into());
            }
            routes.count += 1;
            sum.update((owner as u64).to_le_bytes());
            if handoff {
                sum.update((other as u64).to_le_bytes());
            }
            sum.update((left as u64).to_le_bytes());
            sum.update((right as u64).to_le_bytes());
            if rank == owner {
                routes.local.push(j);
                if rank == left || rank == right {
                    routes.keep.push(j);
                }
                if left != rank && left != other {
                    routes.send[left].push(j);
                }
                if right != rank && right != left && right != other {
                    routes.send[right].push(j);
                }
            } else if rank != other && (rank == left || rank == right) {
                routes.recv[owner].push(j);
            }
        }
        routes.stamp = sum.finalize().into();
        Ok(routes)
    }

    /// One bit per receiver. Fill a single word of every row at a time,
    /// visiting the rows in canonical order. A receiver can independently
    /// derive the same incoming order as its sender. Agreement covers all
    /// owners and all words, including those unrelated to the local rank.
    pub fn cell_masks(
        rank: usize,
        size: usize,
        owners: &[usize],
        mut fill: impl FnMut(usize, &mut [u64]) -> Result<(), String>,
    ) -> Result<Self, String> {
        let [routes] = Self::cell_mask_channels::<1>(rank, size, owners, |word, rows| {
            fill(word, rows.as_flattened_mut())
        })?;
        Ok(routes)
    }

    /// Build independent receiver lists in one traversal of each
    /// communicator word. Channel c has exactly the same identity and
    /// peer ordering as a call to cell_masks with column c alone.
    pub fn cell_mask_channels<const C: usize>(
        rank: usize,
        size: usize,
        owners: &[usize],
        mut fill: impl FnMut(usize, &mut [[u64; C]]) -> Result<(), String>,
    ) -> Result<[Self; C], String> {
        if C == 0 {
            return Err("no cell sample channels".into());
        }
        if rank >= size || owners.iter().any(|&r| r >= size) {
            return Err("invalid cell sample rank".into());
        }
        let mut routes: [Self; C] = std::array::from_fn(|_| Self {
            rank,
            count: owners.len(),
            stamp: [0; 32],
            local: Vec::new(),
            keep: Vec::new(),
            send: vec![Vec::new(); size],
            recv: vec![Vec::new(); size],
        });
        let mut sum = Sha256::new();
        sum.update(b"moving-cell-receivers-v1");
        sum.update((size as u64).to_le_bytes());
        sum.update((owners.len() as u64).to_le_bytes());
        for (i, &owner) in owners.iter().enumerate() {
            sum.update((owner as u64).to_le_bytes());
            if owner == rank {
                for route in &mut routes {
                    route.local.push(i);
                }
            }
        }
        let mut sums: [_; C] = std::array::from_fn(|_| sum.clone());
        let mut masks = vec![[0u64; C]; owners.len()];
        for word in 0..size.div_ceil(64) {
            masks.fill([0; C]);
            fill(word, &mut masks)?;
            let width = (size - word * 64).min(64);
            for (i, (&owner, channels)) in owners.iter().zip(&masks).enumerate() {
                for ((route, sum), &mask) in routes.iter_mut().zip(&mut sums).zip(channels) {
                    if width < 64 && mask >> width != 0 {
                        return Err("cell sample subscriber outside communicator".into());
                    }
                    sum.update(mask.to_le_bytes());
                    if owner == rank {
                        let mut bits = mask;
                        while bits != 0 {
                            let dst = word * 64 + bits.trailing_zeros() as usize;
                            bits &= bits - 1;
                            if dst == rank {
                                route.keep.push(i);
                            } else {
                                route.send[dst].push(i);
                            }
                        }
                    } else if word == rank / 64 && mask & (1u64 << (rank % 64)) != 0 {
                        route.recv[owner].push(i);
                    }
                }
            }
        }
        for (route, sum) in routes.iter_mut().zip(sums) {
            route.stamp = sum.finalize().into();
        }
        Ok(routes)
    }

    /// Union of two cell deliveries with the same owner assignment. Every
    /// producer checks its own rows. The caller must agree on success before
    /// using the combined plan. The pair of signatures commits to both inputs.
    pub fn include(&mut self, extra: &Self) -> Result<(), String> {
        if self.rank != extra.rank
            || self.count != extra.count
            || self.send.len() != extra.send.len()
            || self.local != extra.local
        {
            return Err("unmatched cell owners in row union".into());
        }

        include_ordered(&mut self.keep, &extra.keep);
        for (dst, src) in self
            .send
            .iter_mut()
            .zip(&extra.send)
            .chain(self.recv.iter_mut().zip(&extra.recv))
        {
            include_ordered(dst, src);
        }
        let mut sum = Sha256::new();
        sum.update(b"moving-receiver-union-v1");
        sum.update(self.stamp);
        sum.update(extra.stamp);
        self.stamp = sum.finalize().into();
        Ok(())
    }

    pub fn rank(&self) -> usize {
        self.rank
    }
    pub fn count(&self) -> usize {
        self.count
    }
    pub fn signature(&self) -> &[u8; 32] {
        &self.stamp
    }
    pub fn local(&self) -> &[usize] {
        &self.local
    }
    pub fn kept(&self) -> &[usize] {
        &self.keep
    }
    pub fn send(&self) -> &[Vec<usize>] {
        &self.send
    }
    pub fn recv(&self) -> &[Vec<usize>] {
        &self.recv
    }

    /// Heap capacity in bytes, including the two vectors of peer headers.
    /// No solver states, temporary payloads or allocator bookkeeping.
    pub fn storage(&self) -> usize {
        let headers = (self.send.capacity() + self.recv.capacity()) * size_of::<Vec<usize>>();
        let ordinals = self.local.capacity()
            + self.keep.capacity()
            + self
                .send
                .iter()
                .chain(&self.recv)
                .map(Vec::capacity)
                .sum::<usize>();
        headers + ordinals * size_of::<usize>()
    }
}

/// Both peer lists are strictly increasing. Count the new rows first so
/// that adding gas shadows already covered by the potential footprint
/// needs no writes or new capacity. Otherwise merge backwards in place.
fn include_ordered(dst: &mut Vec<usize>, src: &[usize]) {
    if src.is_empty() {
        return;
    }
    let mut existing = dst.iter().copied().peekable();
    let mut missing = 0;
    for &v in src {
        while existing.next_if(|&old| old < v).is_some() {}
        if existing.next_if_eq(&v).is_none() {
            missing += 1;
        }
    }
    if missing == 0 {
        return;
    }
    let mut left = dst.len();
    let mut end = left + missing;
    dst.reserve_exact(missing);
    dst.resize(end, 0);
    for &v in src.iter().rev() {
        while left > 0 && dst[left - 1] > v {
            left -= 1;
            end -= 1;
            dst[end] = dst[left];
        }
        if left > 0 && dst[left - 1] == v {
            left -= 1;
        }
        end -= 1;
        dst[end] = v;
    }
    debug_assert_eq!(left, end);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::halo::{FaceRoutes, HaloPlan};

    #[test]
    fn union_handles_all_interleavings_and_never_reserves_for_duplicates() {
        let keys = |bits: usize| {
            (0..7)
                .filter(|&i| bits & (1usize << i) != 0)
                .collect::<Vec<usize>>()
        };
        for a in 0..128 {
            for b in 0..128 {
                let mut dst = keys(a);
                let before = dst.capacity();
                include_ordered(&mut dst, &keys(b));
                assert_eq!(dst, keys(a | b));
                assert!(dst.capacity() <= before.max(dst.len()));
                let capacity = dst.capacity();
                let address = dst.as_ptr();
                include_ordered(&mut dst, &keys(b));
                assert_eq!((dst.as_ptr(), dst.capacity()), (address, capacity));
                assert_eq!(dst, keys(a | b));
            }
        }
    }

    #[test]
    fn overlapping_sample_plans_transfer_each_row_once() {
        let delivery = |r, owners: &[usize], bits: [u64; 4]| {
            RowRoutes::cell_masks(r, 3, owners, |_, out| {
                out.copy_from_slice(&bits);
                Ok(())
            })
            .unwrap()
        };
        let owners = [0, 1, 1, 0];
        let mut signature = None;
        for r in 0..3 {
            let mut left = delivery(r, &owners, [3, 1, 0, 2]);
            let right = delivery(r, &owners, [2, 3, 1, 3]);
            let expected = delivery(r, &owners, [3, 3, 1, 3]);
            left.include(&right).unwrap();
            assert_eq!(left.local(), expected.local());
            assert_eq!(left.kept(), expected.kept());
            assert_eq!(left.recv(), expected.recv());
            assert_eq!(left.send(), expected.send());
            assert_eq!(
                *signature.get_or_insert(*left.signature()),
                *left.signature()
            );
        }
        let mut local = delivery(0, &owners, [3, 1, 0, 2]);
        assert!(
            local
                .include(&delivery(0, &[1, 1, 1, 0], [3, 1, 0, 2]))
                .is_err()
        );
    }

    #[test]
    fn paired_masks_keep_independent_order_and_signatures_on_96_ranks() {
        let owners = [64, 0, 1, 1, 95, 63];
        let masks = |i: usize, word| {
            let bits = |r: usize| if r / 64 == word { 1u64 << (r % 64) } else { 0 };
            [
                bits(owners[i]) | bits(0) | bits(63) | bits(91),
                bits(owners[i]) | bits(64) | bits(95),
            ]
        };
        for rank in 0..96 {
            let mut visits = Vec::new();
            let pair = RowRoutes::cell_mask_channels(rank, 96, &owners, |word, rows| {
                visits.push(word);
                for (i, dst) in rows.iter_mut().enumerate() {
                    assert_eq!(*dst, [0; 2]);
                    *dst = masks(i, word);
                }
                Ok(())
            })
            .unwrap();
            assert_eq!(visits, [0, 1]);
            assert_ne!(pair[0].signature(), pair[1].signature());
            for (c, actual) in pair.iter().enumerate() {
                let single = RowRoutes::cell_masks(rank, 96, &owners, |word, rows| {
                    for (i, dst) in rows.iter_mut().enumerate() {
                        *dst = masks(i, word)[c];
                    }
                    Ok(())
                })
                .unwrap();
                assert_eq!(actual.local(), single.local());
                assert_eq!(actual.kept(), single.kept());
                assert_eq!(actual.send(), single.send());
                assert_eq!(actual.recv(), single.recv());
                assert_eq!(actual.signature(), single.signature());
            }
        }
        for c in 0..2 {
            assert!(
                RowRoutes::cell_mask_channels::<2>(0, 96, &owners, |word, rows| {
                    if word == 1 {
                        rows[0][c] = 1u64 << 32;
                    }
                    Ok(())
                })
                .is_err()
            );
        }
        assert!(RowRoutes::cell_mask_channels::<0>(0, 1, &[], |_, _| Ok(())).is_err());
    }

    #[test]
    fn sample_words_match_dense_routes_including_idle_ranks_and_a_partial_word() {
        let owners = [64, 0, 1, 1, 64, 63];
        let needs = [
            (0, 0),
            (0, 63),
            (0, 64),
            (0, 65),
            (0, 65),
            (2, 0),
            (2, 1),
            (3, 0),
            (4, 63),
            (5, 64),
        ];
        let dense = HaloPlan::new(owners.to_vec(), needs).unwrap();
        let routes = |rank, extra| {
            RowRoutes::cell_masks(rank, 67, &owners, |word, rows| {
                assert!(rows.iter().all(|&bits| bits == 0));
                for (i, r) in needs {
                    if r / 64 == word {
                        rows[i] |= 1u64 << (r % 64);
                    }
                }
                if extra && word == 1 {
                    rows[5] |= 2;
                }
                Ok(())
            })
            .unwrap()
        };
        let plans: Vec<_> = (0..67).map(|r| routes(r, false)).collect();
        for (rank, p) in plans.iter().enumerate() {
            assert_eq!(p.signature(), plans[0].signature());
            let actual: Vec<_> = (0..owners.len()).filter(|&i| owners[i] == rank).collect();
            assert_eq!(p.local(), actual);
            let mut here = p.kept().to_vec();
            for (r, other) in plans.iter().enumerate() {
                assert_eq!(other.send()[rank], p.recv()[r]);
                here.extend_from_slice(&p.recv()[r]);
            }
            here.sort_unstable();
            let wanted: Vec<_> = (0..owners.len())
                .filter(|&i| dense.wanted(i, rank))
                .collect();
            assert_eq!(here, wanted);
        }
        assert!(plans[66].local().is_empty() && plans[66].kept().is_empty());
        assert_ne!(routes(66, true).signature(), plans[66].signature());
        assert!(
            RowRoutes::cell_masks(0, 65, &owners, |word, bits| {
                if word == 1 {
                    bits[1] = 2;
                }
                Ok(())
            })
            .is_err()
        );
        assert!(RowRoutes::cell_masks(0, 64, &owners, |_, _| Ok(())).is_err());
        assert!(RowRoutes::cell_masks(0, 0, &[], |_, _| Ok(())).is_err());
    }

    #[test]
    fn matches_global_routes_for_all_producers_and_both_endpoints() {
        for size in 1..=5 {
            let mut rows = Vec::new();
            for producer in 0..size {
                for l in 0..size {
                    for r in 0..size {
                        rows.push((producer, [l, r]));
                    }
                }
            }
            let dense = HaloPlan::new(
                rows.iter().map(|r| r.0).collect(),
                rows.iter()
                    .enumerate()
                    .flat_map(|(i, (_, [l, r]))| [(i, *l), (i, *r)]),
            )
            .unwrap();
            let plans: Vec<_> = (0..size)
                .map(|r| FaceRoutes::new(r, size, rows.iter().copied()).unwrap())
                .collect();
            for (r, p) in plans.iter().enumerate() {
                assert_eq!(p.rank(), r);
                assert_eq!(p.count(), rows.len());
                assert_eq!(p.signature(), plans[0].signature());
                let assigned: Vec<_> = (0..rows.len())
                    .filter(|&j| dense.owners()[j] == r)
                    .collect();
                assert_eq!(p.local(), assigned);
                let mut wanted = p.kept().to_vec();
                for (other, q) in plans.iter().enumerate() {
                    assert_eq!(p.recv()[other], q.send()[r]);
                    wanted.extend(&p.recv()[other]);
                }
                wanted.sort_unstable();
                assert_eq!(
                    wanted,
                    (0..rows.len())
                        .filter(|&j| dense.wanted(j, r))
                        .collect::<Vec<_>>()
                );
            }
        }
    }

    #[test]
    fn handoff_matches_dense_history_for_every_change_of_endpoint_owners() {
        let size = 5;
        let mut cuts = Vec::new();
        // One idle rank, all possible two-sided changes among the rest.
        for a in 0..size - 1 {
            for b in 0..size - 1 {
                for c in 0..size - 1 {
                    for d in 0..size - 1 {
                        cuts.push(([a, b], [c, d]));
                    }
                }
            }
        }
        let dense = HaloPlan::new(
            cuts.iter().map(|row| row.0[0]).collect(),
            cuts.iter()
                .enumerate()
                .flat_map(|(i, &([src, right], dst))| {
                    dst.into_iter()
                        .filter(move |&r| r != right || r == src)
                        .map(move |r| (i, r))
                }),
        )
        .unwrap();
        let routes: Vec<_> = (0..size)
            .map(|r| RowRoutes::handoff(r, size, cuts.iter().copied()).unwrap())
            .collect();
        for (r, p) in routes.iter().enumerate() {
            assert_eq!(p.signature(), routes[0].signature());
            assert_eq!(p.count(), cuts.len());
            assert!(
                p.local()
                    .iter()
                    .copied()
                    .eq((0..cuts.len()).filter(|&j| dense.owners()[j] == r))
            );
            let mut rows = p.kept().to_vec();
            for (s, q) in routes.iter().enumerate() {
                assert_eq!(p.recv()[s], q.send()[r]);
                rows.extend_from_slice(&p.recv()[s]);
            }
            rows.sort_unstable();
            assert!(
                rows.into_iter()
                    .eq((0..cuts.len()).filter(|&j| dense.wanted(j, r)))
            );
        }
        let idle = &routes[size - 1];
        assert_eq!(idle.storage(), 2 * size * size_of::<Vec<usize>>());
        cuts[0].0[1] = 1;
        let altered = RowRoutes::handoff(size - 1, size, cuts).unwrap();
        assert_ne!(idle.signature(), altered.signature());
        assert!(RowRoutes::handoff(0, 3, [([0, 3], [1, 1])]).is_err());
    }

    #[test]
    fn remote_rows_affect_identity_without_consuming_local_slots() {
        let a = FaceRoutes::new(3, 4, [(0, [1, 2]), (0, [2, 1])]).unwrap();
        let other = FaceRoutes::new(3, 4, [(0, [2, 1]), (0, [1, 2])]).unwrap();
        assert_ne!(a.signature(), other.signature());
        let many = FaceRoutes::new(3, 4, std::iter::repeat_n((0, [1, 2]), 4096)).unwrap();
        assert_eq!(a.storage(), many.storage());
        assert_eq!(many.storage(), 8 * size_of::<Vec<usize>>());
        assert!(many.local().is_empty() && many.kept().is_empty());
        assert!(FaceRoutes::new(0, 0, []).is_err());
        assert!(FaceRoutes::new(0, 2, [(2, [0, 1])]).is_err());
        assert!(FaceRoutes::new(0, 2, [(0, [1, 2])]).is_err());
    }
}
