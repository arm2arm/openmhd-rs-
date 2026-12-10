//! Peano–Hilbert scheduling of independent work.
//!
//! A [`CurveSchedule`] lists indices along a space-filling curve and splits
//! that list into contiguous ranges of balanced cost. It only decides which
//! team member evaluates which index: every result is stored at its own index
//! and every reduction keeps its order, so outputs never depend on a schedule.
use rayon::prelude::*;
use std::{cell::RefCell, ops::Range, sync::Arc};

/// Bits per axis of [`hilbert_key3`].
pub const HILBERT_BITS: u32 = 21;

/// Contiguous curve ranges per team member. More than one lets idle members
/// take over the ranges of slower ones.
const RANGES_PER_MEMBER: usize = 4;

/// Peano–Hilbert key of a point in an orthorhombic box, with
/// [`HILBERT_BITS`] bits per axis (Skilling 2004, AIP Conf. Proc. 707, 381).
pub fn hilbert_key3(position: [f64; 3], origin: [f64; 3], width: [f64; 3]) -> Result<u64, String> {
    let mut x = [0u32; 3];
    for axis in 0..3 {
        let u = (position[axis] - origin[axis]) / width[axis];
        if !position[axis].is_finite() || !(0.0..=1.0).contains(&u) {
            return Err("curve point outside its finite box".into());
        }
        let cells = 1u64 << HILBERT_BITS;
        x[axis] = ((u * cells as f64) as u64).min(cells - 1) as u32;
    }
    Ok(transpose_key(axes_to_transpose(x)))
}

/// Skilling's in-place conversion of grid coordinates to the transposed
/// Hilbert index.
fn axes_to_transpose(mut x: [u32; 3]) -> [u32; 3] {
    let m = 1u32 << (HILBERT_BITS - 1);
    let mut q = m;
    while q > 1 {
        let p = q - 1;
        for i in 0..3 {
            if x[i] & q != 0 {
                x[0] ^= p;
            } else {
                let t = (x[0] ^ x[i]) & p;
                x[0] ^= t;
                x[i] ^= t;
            }
        }
        q >>= 1;
    }
    for i in 1..3 {
        x[i] ^= x[i - 1];
    }
    let mut t = 0;
    let mut q = m;
    while q > 1 {
        if x[2] & q != 0 {
            t ^= q - 1;
        }
        q >>= 1;
    }
    x.map(|v| v ^ t)
}

/// Interleave the transposed index, most significant bit and axis 0 first.
fn transpose_key(x: [u32; 3]) -> u64 {
    let mut key = 0u64;
    for bit in (0..HILBERT_BITS).rev() {
        for v in x {
            key = (key << 1) | u64::from((v >> bit) & 1);
        }
    }
    key
}

/// Indices in curve order with their cumulative cost.
#[derive(Clone, Debug)]
pub struct CurveSchedule {
    order: Vec<usize>,
    /// `prefix[k]` is the cost of `order[..k]`.
    prefix: Vec<u64>,
}

impl CurveSchedule {
    /// Order indices by curve key, ties by index, with a positive cost each.
    pub fn new(keys: &[u64], cost: &[u64]) -> Result<Self, String> {
        if keys.len() != cost.len() || cost.contains(&0) {
            return Err("one positive cost per curve key is required".into());
        }
        let mut order: Vec<_> = (0..keys.len()).collect();
        order.sort_unstable_by_key(|&i| (keys[i], i));
        let mut prefix = Vec::with_capacity(order.len() + 1);
        let mut total = 0u64;
        prefix.push(0);
        for &i in &order {
            total = total.checked_add(cost[i]).ok_or("curve cost overflow")?;
            prefix.push(total);
        }
        Ok(Self { order, prefix })
    }

    pub fn len(&self) -> usize {
        self.order.len()
    }

    pub fn is_empty(&self) -> bool {
        self.order.is_empty()
    }

    /// Indices in curve order.
    pub fn order(&self) -> &[usize] {
        &self.order
    }

    /// `parts` contiguous curve ranges, each holding about `1/parts` of the cost.
    pub fn ranges(&self, parts: usize) -> Vec<Range<usize>> {
        let total = u128::from(*self.prefix.last().unwrap_or(&0));
        let parts = parts.clamp(1, self.order.len().max(1));
        let bound = |p: usize| {
            let target = total * p as u128;
            self.prefix
                .partition_point(|&c| u128::from(c) * (parts as u128) < target)
                .min(self.order.len())
        };
        (0..parts)
            .map(|p| bound(p)..bound(p + 1))
            .filter(|r| !r.is_empty())
            .collect()
    }

    /// Evaluate `work` at every index, each curve range on one team member,
    /// and return the results in index order.
    pub fn map<T: Send>(&self, work: impl Fn(usize) -> T + Sync + Send) -> Vec<T> {
        let n = self.len();
        let ranges = self.ranges(crate::team_size() * RANGES_PER_MEMBER);
        // Each range sorts its results into blocks of the output index range;
        // each block is then assembled on its own.
        let blocks = ranges.len().max(1);
        let block = n.div_ceil(blocks).max(1);
        let computed: Vec<Vec<Vec<(usize, T)>>> = ranges
            .into_par_iter()
            .with_max_len(1)
            .map(|range| {
                let mut out: Vec<Vec<(usize, T)>> = (0..blocks).map(|_| Vec::new()).collect();
                for &i in &self.order[range] {
                    out[i / block].push((i, work(i)));
                }
                out
            })
            .collect();
        let mut by_block: Vec<Vec<Vec<(usize, T)>>> = (0..blocks)
            .map(|_| Vec::with_capacity(computed.len()))
            .collect();
        for per_range in computed {
            for (b, items) in per_range.into_iter().enumerate() {
                by_block[b].push(items);
            }
        }
        by_block
            .into_par_iter()
            .enumerate()
            .flat_map_iter(|(b, lists)| {
                let start = b * block;
                let mut slots: Vec<Option<T>> =
                    (start..n.min(start + block)).map(|_| None).collect();
                for (i, value) in lists.into_iter().flatten() {
                    slots[i - start] = Some(value);
                }
                slots
                    .into_iter()
                    .map(|slot| slot.expect("a curve schedule covers every index once"))
            })
            .collect()
    }
}

thread_local! {
    static INSTALLED: RefCell<Vec<Arc<CurveSchedule>>> = const { RefCell::new(Vec::new()) };
}

/// Run `work` with these schedules applied to the team maps of matching
/// length started from this thread. Schedules never change results.
pub fn with_schedules<T>(schedules: &[Arc<CurveSchedule>], work: impl FnOnce() -> T) -> T {
    struct Restore(usize);
    impl Drop for Restore {
        fn drop(&mut self) {
            INSTALLED.with(|s| s.borrow_mut().truncate(self.0));
        }
    }
    let restore = Restore(INSTALLED.with(|s| {
        let mut installed = s.borrow_mut();
        let previous = installed.len();
        installed.extend(schedules.iter().cloned());
        previous
    }));
    let value = work();
    drop(restore);
    value
}

/// The innermost installed schedule over `len` indices, if any.
pub(crate) fn installed(len: usize) -> Option<Arc<CurveSchedule>> {
    INSTALLED.with(|s| s.borrow().iter().rev().find(|c| c.len() == len).cloned())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hilbert_order_steps_between_face_neighbours_of_a_regular_grid() {
        for n in [2usize, 4, 8, 16] {
            let cell = |i: usize| [i % n, (i / n) % n, i / (n * n)];
            let keys: Vec<_> = (0..n * n * n)
                .map(|i| {
                    let p = cell(i).map(|j| (j as f64 + 0.5) / n as f64);
                    hilbert_key3(p, [0.; 3], [1.; 3]).unwrap()
                })
                .collect();
            let schedule = CurveSchedule::new(&keys, &vec![1; keys.len()]).unwrap();
            let mut seen = vec![false; keys.len()];
            for pair in schedule.order().windows(2) {
                let [a, b] = [cell(pair[0]), cell(pair[1])];
                let step: usize = (0..3).map(|k| a[k].abs_diff(b[k])).sum();
                assert_eq!(step, 1, "n = {n}");
            }
            for &i in schedule.order() {
                assert!(!std::mem::replace(&mut seen[i], true));
            }
            assert!(seen.into_iter().all(|s| s));
        }
    }

    #[test]
    fn ranges_cover_the_curve_with_balanced_cost() {
        let keys: Vec<u64> = (0..1000).map(|i| (i * 7919) % 1000).collect();
        let cost: Vec<u64> = (0..1000).map(|i| 1 + i % 5).collect();
        let schedule = CurveSchedule::new(&keys, &cost).unwrap();
        let total: u64 = cost.iter().sum();
        for parts in [1, 3, 8, 32] {
            let ranges = schedule.ranges(parts);
            assert_eq!(ranges.first().unwrap().start, 0);
            assert_eq!(ranges.last().unwrap().end, 1000);
            for pair in ranges.windows(2) {
                assert_eq!(pair[0].end, pair[1].start);
            }
            for r in &ranges {
                let c: u64 = schedule.order()[r.clone()].iter().map(|&i| cost[i]).sum();
                assert!(
                    c * parts as u64 <= total + 5 * parts as u64,
                    "{parts} {c} {total}"
                );
            }
        }
    }

    #[test]
    fn scheduled_maps_return_results_in_index_order_on_every_team() {
        let keys: Vec<u64> = (0..5000).map(|i| (i * 104_729) % 5003).collect();
        let schedule = Arc::new(CurveSchedule::new(&keys, &vec![1; 5000]).unwrap());
        let expected: Vec<_> = (0..5000).map(|i| (i as f64).sqrt().to_bits()).collect();
        for threads in [1, 2, 3, 8] {
            let (actual, after) = crate::with_threads(threads, || {
                let actual = with_schedules(&[schedule.clone()], || {
                    assert!(installed(5000).is_some());
                    crate::map(5000, |i| (i as f64).sqrt().to_bits())
                });
                (actual, installed(5000).is_none())
            })
            .unwrap();
            assert_eq!(actual, expected);
            assert!(after);
        }
    }
}
