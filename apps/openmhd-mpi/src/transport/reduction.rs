use super::MpiLayout;
use mhd_parallel::reduction::Reductions;
use mpi::{collective::SystemOperation, traits::*};

impl Reductions for MpiLayout<'_> {
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
        let mut out = [0; N];
        self.world
            .all_reduce_into(&local[..], &mut out[..], SystemOperation::sum());
        out
    }

    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        let mut out = [0.; N];
        self.world
            .all_reduce_into(&local[..], &mut out[..], SystemOperation::max());
        out
    }

    // Bounded messages keep every count within the MPI integer range.
    fn sum_slice(&self, values: &mut [i64]) {
        for part in values.chunks_mut(1 << 24) {
            let local = part.to_vec();
            self.world
                .all_reduce_into(&local[..], part, SystemOperation::sum());
        }
    }

    fn max_slice(&self, values: &mut [f64]) {
        for part in values.chunks_mut(1 << 24) {
            let local = part.to_vec();
            self.world
                .all_reduce_into(&local[..], part, SystemOperation::max());
        }
    }

    fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
        self.world.process_at_rank(owner as i32).broadcast_into(row)
    }
}
