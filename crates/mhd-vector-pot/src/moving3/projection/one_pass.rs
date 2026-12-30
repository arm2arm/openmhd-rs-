//! One pass over the curl rows for both factors of the normal operator.
//!
//! The ordinary product reads every coefficient twice, once by row and once
//! by column, and is limited by memory bandwidth on wide teams. Here a block
//! of rows forms its part of C x and at once adds its part of Cᵀ V C x to
//! private columns. The private sums are then added in block order.
//!
//! Blocks depend only on the cell count, so results do not depend on the
//! team. The transpose is summed in another grouping than in
//! [`ScreenedCurl::dual_column`] and can differ from it by rounding, hence the
//! separate method [`InductionCorrection3::MeshScaledResidualOnePass`]. The
//! rank-partitioned operator has no such product and rejects that method.
use super::*;
use std::ops::Range;
use std::sync::{Mutex, OnceLock};

/// Rows per block for `cells` rows.
pub(super) fn block_rows(cells: usize) -> usize {
    (cells / 128).clamp(32, 512)
}

/// Distinct columns of some rows in ascending order.
pub(super) fn columns(rows: &[Vec<(usize, Vec3)>]) -> Vec<u32> {
    let mut columns: Vec<_> = rows.iter().flatten().map(|e| e.0 as u32).collect();
    columns.sort_unstable();
    columns.dedup();
    columns
}

/// Contiguous rows. Entries name positions in the ascending list `columns`.
pub(super) struct Block {
    first: usize,
    columns: Vec<u32>,
    ends: Vec<u32>,
    slots: Vec<u32>,
    weights: Vec<Vec3>,
}

/// Private input and output of one block, in the order of its columns.
#[derive(Clone, Default)]
pub(super) struct Private<T = Vec3> {
    input: Vec<T>,
    sums: Vec<T>,
}

impl<T: Copy + Default> Private<T> {
    pub(super) fn sum(&self, slot: usize) -> T {
        self.sums[slot]
    }
    pub(super) fn sums(&self, slots: Range<usize>) -> &[T] {
        &self.sums[slots]
    }
    pub(super) fn clear_sums(&mut self) -> &mut [T] {
        self.sums.fill(T::default());
        &mut self.sums
    }
    /// Gather the input of `block` and clear the sums.
    pub(super) fn start(&mut self, block: &Block, x: &[T]) -> (&[T], &mut [T]) {
        for (value, &j) in self.input.iter_mut().zip(&block.columns) {
            *value = x[j as usize];
        }
        self.sums.fill(T::default());
        (&self.input, &mut self.sums)
    }
}

pub(super) struct OnePass {
    blocks: Vec<Block>,
    /// Positions `(block, slot)` of each column in block order.
    merge: Vec<(u32, u32)>,
    merge_ends: Vec<usize>,
    private: Mutex<Vec<Private>>,
}

/// Built by the first product and shared by all solves with these rows.
pub(super) type Cached = Arc<OnceLock<OnePass>>;

impl OnePass {
    pub(super) fn new(rows: &[Vec<(usize, Vec3)>]) -> Self {
        let n = rows.len();
        assert!(u32::try_from(n).is_ok(), "cell ordinals exceed 32 bits");
        let size = block_rows(n);
        let blocks = parallel::map_indexed(n.div_ceil(size), NonZeroUsize::MIN, |b| {
            let first = b * size;
            let range = first..n.min(first + size);
            let columns = columns(&rows[range.clone()]);
            Block::new(rows, range, columns)
        });
        let mut lists = vec![Vec::new(); n];
        for (b, block) in blocks.iter().enumerate() {
            for (slot, &j) in block.columns.iter().enumerate() {
                lists[j as usize].push((b as u32, slot as u32));
            }
        }
        let mut merge = Vec::with_capacity(lists.iter().map(Vec::len).sum());
        let mut merge_ends = Vec::with_capacity(n);
        for list in lists {
            merge.extend(list);
            merge_ends.push(merge.len());
        }
        let private = blocks.iter().map(Block::private).collect();
        Self {
            blocks,
            merge,
            merge_ends,
            private: Mutex::new(private),
        }
    }

    /// Store `finish(j, y[j])` for y = Cᵀ V C x.
    pub(super) fn apply(
        &self,
        x: &[Vec3],
        volumes: &[f64],
        output: &mut [Vec3],
        finish: impl Fn(usize, Vec3) -> Vec3 + Sync + Send,
    ) {
        // Every apply overwrites all private values, also after a panic.
        let mut guard = self.private.lock().unwrap_or_else(|e| e.into_inner());
        parallel::update_indexed(&mut guard, NonZeroUsize::MIN, |b, private| {
            self.blocks[b].apply(x, volumes, private);
        });
        let private: &[Private] = &guard;
        parallel::fill_indexed(output, CELL_GRAIN, |j| {
            let begin = j.checked_sub(1).map_or(0, |i| self.merge_ends[i]);
            let parts = &self.merge[begin..self.merge_ends[j]];
            let sum = parts.iter().fold([0.; 3], |sum, &(b, slot)| {
                add(sum, private[b as usize].sums[slot as usize])
            });
            finish(j, sum)
        });
    }
}

impl Block {
    pub(super) fn new(rows: &[Vec<(usize, Vec3)>], range: Range<usize>, columns: Vec<u32>) -> Self {
        let part = &rows[range.clone()];
        let count = part.iter().map(Vec::len).sum();
        let mut block = Block {
            first: range.start,
            columns,
            ends: Vec::with_capacity(part.len()),
            slots: Vec::with_capacity(count),
            weights: Vec::with_capacity(count),
        };
        for row in part {
            for &(j, weight) in row {
                let slot = block.columns.binary_search(&(j as u32));
                block.slots.push(slot.expect("listed column") as u32);
                block.weights.push(weight);
            }
            block.ends.push(block.slots.len() as u32);
        }
        block
    }

    pub(super) fn rows(&self) -> Range<usize> {
        self.first..self.first + self.ends.len()
    }

    pub(super) fn private<T: Copy + Default>(&self) -> Private<T> {
        Private {
            input: vec![T::default(); self.columns.len()],
            sums: vec![T::default(); self.columns.len()],
        }
    }

    pub(super) fn sums_only<T: Copy + Default>(&self) -> Private<T> {
        Private {
            input: Vec::new(),
            sums: vec![T::default(); self.columns.len()],
        }
    }

    /// Remap only the gathered input ordinals. Column slots and the
    /// order of all contributions stay fixed.
    pub(super) fn remap(&mut self, slot: impl Fn(usize) -> usize) {
        for j in &mut self.columns {
            *j = slot(*j as usize) as u32;
        }
    }

    pub(super) fn column(&self, slot: usize) -> usize {
        self.columns[slot] as usize
    }

    pub(super) fn entry(&self, i: usize) -> (usize, Vec3) {
        (self.slots[i] as usize, self.weights[i])
    }

    pub(super) fn slots(&self) -> &[u32] {
        &self.slots
    }
    /// End of each row in the lists of entries.
    pub(super) fn ends(&self) -> &[u32] {
        &self.ends
    }
    /// Cell and weights of each row.
    pub(super) fn weights(&self) -> impl Iterator<Item = (usize, &[Vec3])> {
        let mut begin = 0;
        self.ends.iter().enumerate().map(move |(k, &end)| {
            let row = &self.weights[begin..end as usize];
            begin = end as usize;
            (self.first + k, row)
        })
    }

    pub(super) fn apply(&self, x: &[Vec3], volumes: &[f64], private: &mut Private) {
        let (input, sums) = private.start(self, x);
        let mut begin = 0;
        for (volume, &end) in volumes[self.first..].iter().zip(&self.ends) {
            let end = end as usize;
            let slots = &self.slots[begin..end];
            let weights = &self.weights[begin..end];
            begin = end;
            let curl = slots.iter().zip(weights).fold([0.; 3], |sum, (&slot, &g)| {
                add(sum, cross(g, input[slot as usize]))
            });
            let weighted = curl.map(|b| volume * b);
            for (&slot, &g) in slots.iter().zip(weights) {
                let sum = &mut sums[slot as usize];
                *sum = add(*sum, cross(weighted, g));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::parallel::with_threads;
    use std::collections::BTreeMap;

    /// Unequal rows on a ring, with a few far entries in both directions.
    fn operator(n: usize) -> ScreenedCurl {
        let value = |i: usize, j: usize, k: usize| ((7 * i + 13 * j + 5 * k) as f64).sin();
        let rows = (0..n)
            .map(|i| {
                (0..5 + i % 4)
                    .map(|k| (i + k * k + n - 6) % n)
                    .chain([(i + n / 2) % n])
                    .map(|j| (j, std::array::from_fn(|k| value(i, j, k))))
                    .collect::<BTreeMap<_, Vec3>>()
            })
            .collect();
        let volumes = (0..n).map(|i| 1. + 0.3 * (i as f64).cos()).collect();
        ScreenedCurl::from_rows(
            volumes,
            rows,
            InductionCorrection3::MeshScaledResidual,
            [1.; 3],
        )
        .unwrap()
    }

    #[test]
    fn one_pass_agrees_with_two_passes_on_every_team() {
        for n in [1, 31, 32, 33, 500, 5000] {
            let screen = operator(n.max(20));
            let n = screen.rows.len();
            let x: Vec<Vec3> = (0..n)
                .map(|i| std::array::from_fn(|k| ((3 * i + k) as f64).cos()))
                .collect();
            let (mut weighted, mut expected) = (vec![[0.; 3]; n], vec![[0.; 3]; n]);
            screen.normal_into(&x, &mut weighted, &mut expected);
            let peak = expected.iter().flatten().fold(0_f64, |a, b| a.max(b.abs()));
            let mut serial: Option<Vec<Vec3>> = None;
            for threads in [1, 2, 5] {
                let found = with_threads(threads, || {
                    let blocks = OnePass::new(&screen.rows);
                    let mut out = vec![[f64::NAN; 3]; n];
                    // A second product must not see the first one's sums.
                    for _ in 0..2 {
                        blocks.apply(&x, &screen.volumes, &mut out, |i, y| {
                            screen.screened(&x, i, y)
                        });
                    }
                    out
                })
                .unwrap();
                for (a, b) in found.iter().flatten().zip(expected.iter().flatten()) {
                    assert!((a - b).abs() <= 1e-14 * peak, "{a} {b} {peak}");
                }
                let words =
                    |v: &[Vec3]| -> Vec<_> { v.iter().flatten().map(|x| x.to_bits()).collect() };
                match &serial {
                    None => serial = Some(found),
                    Some(first) => assert_eq!(words(first), words(&found)),
                }
            }
        }
    }
}
