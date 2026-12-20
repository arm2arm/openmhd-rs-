//! The Peano–Hilbert cut can split a cell's faces between different
//! producers. Keep only the producer and endpoint jobs that touch this
//! rank. The ordered signature still covers every face, even on idle ranks.
use sha2::{Digest, Sha256};

#[derive(Debug)]
pub struct FaceRoutes {
    rank: usize,
    faces: usize,
    stamp: [u8; 32],
    local: Vec<usize>,
    keep: Vec<usize>,
    send: Vec<Vec<usize>>,
    recv: Vec<Vec<usize>>,
}

impl FaceRoutes {
    /// Each row gives the flux rank and the two cell ranks. Two endpoints
    /// on the same rank subscribe once, including a periodic self-image.
    pub fn new(
        rank: usize,
        size: usize,
        rows: impl IntoIterator<Item = (usize, [usize; 2])>,
    ) -> Result<Self, String> {
        if rank >= size {
            return Err("invalid face routing rank".into());
        }
        let mut routes = Self {
            rank,
            faces: 0,
            stamp: [0; 32],
            local: Vec::new(),
            keep: Vec::new(),
            send: vec![Vec::new(); size],
            recv: vec![Vec::new(); size],
        };
        let mut sum = Sha256::new();
        sum.update(b"moving-face-routes-v1");
        sum.update((size as u64).to_le_bytes());
        for (j, (owner, [left, right])) in rows.into_iter().enumerate() {
            if owner >= size || left >= size || right >= size {
                return Err("face producer or cell rank outside communicator".into());
            }
            routes.faces += 1;
            for r in [owner, left, right] {
                sum.update((r as u64).to_le_bytes());
            }
            if rank == owner {
                routes.local.push(j);
                if rank == left || rank == right {
                    routes.keep.push(j);
                }
                if left != rank {
                    routes.send[left].push(j);
                }
                if right != rank && right != left {
                    routes.send[right].push(j);
                }
            } else if rank == left || rank == right {
                routes.recv[owner].push(j);
            }
        }
        routes.stamp = sum.finalize().into();
        Ok(routes)
    }

    pub fn rank(&self) -> usize {
        self.rank
    }
    pub fn count(&self) -> usize {
        self.faces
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::halo::HaloPlan;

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
