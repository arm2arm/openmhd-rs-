//! Inverse lookup for an ordered subset of a shared cell or face catalogue.
use std::mem::size_of_val;

#[derive(Clone, Debug)]
enum Slots {
    Full,
    Sparse(Box<[u32]>),
    Wide(Box<[usize]>),
    // (rows in all earlier blocks, live bits in this block)
    Ranked(Box<[(u32, u32)]>),
}

impl Slots {
    fn new(ids: &[usize], n: usize) -> Self {
        if ids.len() == n {
            return Self::Full;
        }
        if n > u32::MAX as usize {
            return Self::Wide(ids.into());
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
    fn get(&self, i: usize) -> Option<usize> {
        match self {
            Self::Full => Some(i),
            Self::Wide(ids) => ids.binary_search(&i).ok(),
            Self::Sparse(ids) => ids.binary_search(&u32::try_from(i).ok()?).ok(),
            Self::Ranked(blocks) => {
                let &(start, bits) = blocks.get(i / 32)?;
                let bit = 1u32 << (i % 32);
                (bits & bit != 0).then(|| (start + (bits & (bit - 1)).count_ones()) as usize)
            }
        }
    }

    fn bytes(&self) -> usize {
        match self {
            Self::Full => 0,
            Self::Wide(v) => size_of_val(v.as_ref()),
            Self::Sparse(v) => size_of_val(v.as_ref()),
            Self::Ranked(v) => size_of_val(v.as_ref()),
        }
    }
}

/// Position of a global ordinal in a strictly increasing list.
/// Full and empty cuts have no heap allocation. Otherwise choose a
/// sorted list or a bitset with per-block ranks by their byte counts.
#[derive(Clone, Debug)]
pub struct OrdinalIndex {
    global: usize,
    slots: Slots,
}

impl OrdinalIndex {
    /// Reject duplicate, unsorted or out-of-range ordinals before indexing.
    pub fn new(ids: &[usize], global: usize) -> Option<Self> {
        if ids.windows(2).any(|p| p[0] >= p[1]) || ids.last().is_some_and(|&i| i >= global) {
            return None;
        }
        Some(Self {
            global,
            slots: Slots::new(ids, global),
        })
    }

    pub fn global_count(&self) -> usize {
        self.global
    }

    #[inline]
    pub fn get(&self, i: usize) -> Option<usize> {
        if i >= self.global {
            return None;
        }
        self.slots.get(i)
    }

    /// Heap payload in bytes. Excludes the original list and fixed headers.
    pub fn bytes(&self) -> usize {
        self.slots.bytes()
    }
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
                    let index = OrdinalIndex::new(&ids, n).unwrap();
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
        let index = OrdinalIndex::new(&[1, 32, n - 1], n).unwrap();
        assert_eq!(index.bytes(), 12);
        assert_eq!(index.get(n - 1), Some(2));
        assert_eq!(index.get(n), None);
        assert_eq!(OrdinalIndex::new(&[], n).unwrap().bytes(), 0);
    }

    #[test]
    fn ambiguous_and_unknown_rows_are_rejected() {
        for ids in [[2, 1], [1, 1], [0, 5], [0, usize::MAX]] {
            assert!(OrdinalIndex::new(&ids, 5).is_none());
        }
        let full = OrdinalIndex::new(&[0, 1, 2], 3).unwrap();
        assert_eq!(full.global_count(), 3);
        assert_eq!(full.get(3), None);
        assert_eq!(full.bytes(), 0);
    }

    #[test]
    #[cfg(target_pointer_width = "64")]
    fn wide_sparse_catalogues_never_truncate_ordinals() {
        let ids = [3, u32::MAX as usize + 4, usize::MAX - 1];
        let index = OrdinalIndex::new(&ids, usize::MAX).unwrap();
        assert_eq!(index.bytes(), std::mem::size_of_val(&ids));
        for (row, &i) in ids.iter().enumerate() {
            assert_eq!(index.get(i), Some(row));
        }
        assert_eq!(index.get(usize::MAX), None);
    }
}
