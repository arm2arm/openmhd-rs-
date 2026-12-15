//! Small, fixed-shape collectives. Call only on the communicator thread.
//! The caller agrees on the operation, shape and root before entering.
use crate::layout::{Layout, LocalLayout};

pub trait Reductions: Layout {
    /// Signed word sums. The caller must bound the absolute column sums by i64::MAX.
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N];
    /// Callers turn invalid local inputs into positive infinity before reducing.
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N];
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
