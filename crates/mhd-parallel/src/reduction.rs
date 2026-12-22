//! Small, fixed-shape collectives. Call only on the communicator thread.
//! The caller agrees on the operation, shape and root before entering.
use crate::layout::{Layout, LocalLayout};

pub trait Reductions: Layout {
    /// Signed word sums. The caller must bound the absolute column sums by i64::MAX.
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N];
    /// Callers turn invalid local inputs into positive infinity before reducing.
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N];
    /// In-place sums of an agreed number of words, with the bound of
    /// `sum_words`. A word with one nonzero contributor keeps its exact bits,
    /// so owners can publish a table by leaving all other entries zero.
    fn sum_slice(&self, values: &mut [i64]) {
        for part in values.chunks_mut(256) {
            let mut row = [0; 256];
            row[..part.len()].copy_from_slice(part);
            part.copy_from_slice(&self.sum_words(row)[..part.len()]);
        }
    }
    /// In-place maxima of an agreed number of values. No NaN.
    fn max_slice(&self, values: &mut [f64]) {
        for part in values.chunks_mut(256) {
            let mut row = [0.; 256];
            row[..part.len()].copy_from_slice(part);
            part.copy_from_slice(&self.maxima(row)[..part.len()]);
        }
    }
    /// Publish one bounded vector from a known owner.
    fn broadcast_row(&self, owner: usize, row: &mut [f64]);
}

impl Reductions for LocalLayout {
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
        local
    }

    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        local
    }

    fn broadcast_row(&self, owner: usize, _row: &mut [f64]) {
        assert_eq!(owner, 0);
    }
}
