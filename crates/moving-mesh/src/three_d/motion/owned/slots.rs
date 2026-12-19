//! A motion row is addressed by its position in a sorted subset of
//! global ordinals. Never reserve a slot for every remote cell or face.
use std::mem::size_of_val;

#[derive(Clone, Debug)]
pub(super) enum Slots {
    Full(usize),
    Sparse(Box<[u32]>),
    // (rows in all earlier blocks, live bits in this block)
    Ranked(Box<[(u32, u32)]>),
}

impl Slots {
    /// The caller validates strict ordering and the global u32 bound.
    pub(super) fn new(ids: &[usize], n: usize) -> Self {
        debug_assert!(super::matches_order(ids, n) && n <= u32::MAX as usize);
        if ids.len() == n {
            return Self::Full(n);
        }
        let count = n.div_ceil(32);
        if ids.len() <= 2 * count {
            return Self::Sparse(ids.iter().map(|&i| i as u32).collect());
        }
        let mut blocks = vec![(0u32, 0u32); count].into_boxed_slice();
        for &i in ids {
            blocks[i / 32].1 |= 1 << (i % 32);
        }
        let mut rows = 0;
        for (start, bits) in &mut blocks {
            *start = rows;
            rows += bits.count_ones();
        }
        Self::Ranked(blocks)
    }

    #[inline]
    pub(super) fn get(&self, i: usize) -> Option<usize> {
        match self {
            Self::Full(n) => (i < *n).then_some(i),
            Self::Sparse(ids) => ids.binary_search(&u32::try_from(i).ok()?).ok(),
            Self::Ranked(blocks) => {
                let &(start, bits) = blocks.get(i / 32)?;
                let bit = 1u32 << (i % 32);
                (bits & bit != 0).then(|| (start + (bits & (bit - 1)).count_ones()) as usize)
            }
        }
    }

    pub(super) fn bytes(&self) -> usize {
        match self {
            Self::Full(_) => 0,
            Self::Sparse(v) => size_of_val(v.as_ref()),
            Self::Ranked(v) => size_of_val(v.as_ref()),
        }
    }
}

/// Both inputs are sorted and unique. Retain one row when the same
/// face is both an incident face and a locally assigned flux job.
pub(super) fn union(mut a: &[usize], mut b: &[usize]) -> Vec<usize> {
    let mut ids = Vec::with_capacity(a.len() + b.len());
    while let ([x, left @ ..], [y, right @ ..]) = (a, b) {
        ids.push(*x.min(y));
        if x <= y {
            a = left;
        }
        if y <= x {
            b = right;
        }
    }
    ids.extend_from_slice(a);
    ids.extend_from_slice(b);
    ids
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn local_storage_and_rank_at_every_block_boundary() {
        for n in [0usize, 1, 31, 32, 33, 63, 64, 65, 509, 1024] {
            for stride in [1, 2, 7, 16, 17, 1031] {
                for skip in [0, 1, 31, 32, n] {
                    let ids: Vec<_> = (skip..n).step_by(stride).collect();
                    let index = Slots::new(&ids, n);
                    assert!(index.bytes() <= (4 * ids.len()).min(8 * n.div_ceil(32)));
                    for i in 0..n + 32 {
                        assert_eq!(index.get(i), ids.binary_search(&i).ok());
                    }
                    assert_eq!(index.get(usize::MAX), None);
                }
            }
        }
    }

    #[test]
    fn sparse_ordinals_do_not_allocate_the_global_range() {
        let n = u32::MAX as usize;
        let index = Slots::new(&[1, 32, n - 1], n);
        assert_eq!(index.bytes(), 12);
        assert_eq!(index.get(n - 1), Some(2));
        assert_eq!(index.get(n), None);
        assert_eq!(Slots::new(&[], n).bytes(), 0);
    }

    #[test]
    fn incident_and_producer_union_is_canonical() {
        assert_eq!(union(&[1, 5, 6], &[0, 1, 4, 6, 8]), [0, 1, 4, 5, 6, 8]);
        assert_eq!(union(&[], &[1, 2]), [1, 2]);
        assert_eq!(union(&[7], &[]), [7]);
        assert!(union(&[], &[]).is_empty());
    }
}
