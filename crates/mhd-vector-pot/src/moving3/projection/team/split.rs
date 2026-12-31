//! Only C x can be reordered. Even an interior row can contribute to
//! the same private column as an earlier boundary row. Keep one curl per
//! owned row until both sets are ready, then replay Cᵀ in original order.
use super::*;

pub(super) trait Product: Triple {
    fn entry(share: &Share, b: usize, i: usize) -> (usize, Self);
    fn accumulate(sum: Self, left: Self, right: Self) -> Self;
    fn weight(self, volume: f64) -> Self;
}

impl Product for Vec3 {
    fn entry(share: &Share, b: usize, i: usize) -> (usize, Self) {
        share.blocks[b].entry(i)
    }
    fn accumulate(sum: Self, left: Self, right: Self) -> Self {
        add(sum, cross(left, right))
    }
    fn weight(self, volume: f64) -> Self {
        self.map(|x| volume * x)
    }
}

impl Product for Single {
    fn entry(share: &Share, b: usize, i: usize) -> (usize, Self) {
        share
            .light
            .as_ref()
            .expect("single precision product")
            .blocks[b]
            .entry(i)
    }
    fn accumulate(sum: Self, left: Self, right: Self) -> Self {
        light::plus(sum, light::turn(left, right))
    }
    fn weight(self, _: f64) -> Self {
        self // Each factor already includes sqrt(V).
    }
}

impl Team<'_> {
    pub(super) fn curls<T: Product>(&self, x: &[T], curls: &mut [Vec<T>], interior: bool) {
        let share = &*self.share;
        parallel::update_indexed(curls, NonZeroUsize::MIN, |b, values| {
            let block = &share.blocks[b];
            let plan = &share.plans[b];
            let rows = if interior {
                &plan.interior
            } else {
                &plan.boundary
            };
            for &k in rows {
                let start = k.checked_sub(1).map_or(0, |j| block.ends()[j]);
                let curl = (start..block.ends()[k]).fold(T::default(), |sum, i| {
                    let (slot, g) = T::entry(share, b, i as usize);
                    T::accumulate(sum, g, x[block.column(slot)])
                });
                values[k] = curl.weight(self.screen.volumes[block.rows().start + k]);
            }
        });
    }

    pub(super) fn transpose<T: Product>(&self, curls: &[Vec<T>], private: &mut [Private<T>]) {
        let share = &*self.share;
        parallel::update_indexed(private, NonZeroUsize::MIN, |b, part| {
            let sums = part.clear_sums();
            let mut start = 0;
            for (&end, &curl) in share.blocks[b].ends().iter().zip(&curls[b]) {
                for i in start..end {
                    let (slot, g) = T::entry(share, b, i as usize);
                    sums[slot] = T::accumulate(sums[slot], curl, g);
                }
                start = end;
            }
        });
    }
}
