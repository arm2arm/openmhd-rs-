//! Ordered mean-field check. A rank receives at most one consecutive
//! interval of the reference order in addition to its gas stencil. Hand
//! off the running sum, never a sum rounded independently for each piece.
use super::*;
use parallel::halo::{HaloRows, RowRoutes};
use std::ops::Range;

const MEAN: u64 = 0x4d33414700000006;

#[derive(Clone, Debug)]
struct Block {
    cells: Range<usize>,
    rank: usize,
}

pub(super) struct Review {
    blocks: Vec<Block>,
    width: usize,
}

/// Count subscriptions in each contiguous review block, retaining only
/// the nonempty (rank, count) pairs. No list of remote gas rows survives.
pub(super) struct Hits {
    n: usize,
    ranks: usize,
    width: usize,
    rows: Vec<Vec<(usize, usize)>>,
}

impl Hits {
    pub(super) fn new(n: usize, ranks: usize) -> Self {
        let width = n.div_ceil(ranks).max(1);
        Self {
            n,
            ranks,
            width,
            rows: vec![Vec::new(); n.div_ceil(width)],
        }
    }

    pub(super) fn record(&mut self, word: usize, bits: &[u64]) {
        for (row, masks) in self.rows.iter_mut().zip(bits.chunks(self.width)) {
            let mut hits = [0usize; 64];
            for &mask in masks {
                let mut live = mask;
                while live != 0 {
                    hits[live.trailing_zeros() as usize] += 1;
                    live &= live - 1;
                }
            }
            row.extend(
                hits.iter()
                    .enumerate()
                    .filter(|&(_, &h)| h != 0)
                    .map(|(i, &h)| (64 * word + i, h)),
            );
        }
    }

    pub(super) fn review(&self, root: usize) -> Review {
        Review::place(self.n, self.ranks, root, |cells, hits| {
            for &(r, count) in &self.rows[cells.start / self.width] {
                hits[r] = count;
            }
        })
    }
}

/// One recipient per gas contribution. Coincident endpoints subscribe
/// exactly once in the checked two-endpoint transport. Stream them in cell
/// order, so even a rank with no local rows agrees on the whole assignment.
pub(super) fn fold_routes(
    rank: usize,
    size: usize,
    owners: &[usize],
    receiver: impl Fn(usize) -> usize,
) -> Result<RowRoutes> {
    let rows = owners
        .iter()
        .enumerate()
        .map(|(i, &owner)| (owner, [receiver(i); 2]));
    Ok(RowRoutes::new(rank, size, rows)?)
}

impl Review {
    pub(super) fn new(plan: &HaloPlan, ranks: usize, root: usize) -> Self {
        Self::assign(plan.owners().len(), ranks, root, |i| plan.receivers(i))
    }

    /// The gas budget is produced by each cell owner. Prefer leaving
    /// those rows in place when choosing the reviewer of an interval.
    pub(super) fn gas(owners: &[usize], ranks: usize, root: usize) -> Self {
        Self::assign(owners.len(), ranks, root, |i| {
            std::slice::from_ref(&owners[i])
        })
    }

    pub(super) fn path(&self) -> Vec<usize> {
        self.blocks.iter().map(|b| b.rank).collect()
    }

    pub(super) fn cells(&self, rank: usize) -> Range<usize> {
        self.blocks
            .iter()
            .find(|b| b.rank == rank)
            .map_or(0..0, |b| b.cells.clone())
    }

    fn assign<'a>(
        n: usize,
        ranks: usize,
        root: usize,
        residents: impl Fn(usize) -> &'a [usize],
    ) -> Self {
        Self::place(n, ranks, root, |cells, hits| {
            for i in cells {
                for &rank in residents(i) {
                    hits[rank] += 1;
                }
            }
        })
    }

    fn place(
        n: usize,
        ranks: usize,
        root: usize,
        fill: impl Fn(Range<usize>, &mut [usize]),
    ) -> Self {
        let width = n.div_ceil(ranks).max(1);
        let mut used = vec![false; ranks];
        let mut hits = vec![0usize; ranks];
        let mut blocks = Vec::new();
        // Prefer the rank already holding the most rows. Break ties in the
        // same rotating order as the existing gas reduction.
        for start in (0..n).step_by(width) {
            let cells = start..(start + width).min(n);
            hits.fill(0);
            fill(cells.clone(), &mut hits);
            let rank = (0..ranks)
                .map(|r| (r + root) % ranks)
                .filter(|&r| !used[r])
                .min_by_key(|&r| cells.len() - hits[r])
                .expect("at most one interval per rank");
            used[rank] = true;
            blocks.push(Block { cells, rank });
        }
        Self { blocks, width }
    }

    pub(super) fn receiver(&self, i: usize) -> usize {
        self.blocks[i / self.width].rank
    }

    pub(super) fn count(&self, rank: usize) -> usize {
        self.cells(rank).len()
    }

    pub(super) fn check<const N: usize>(
        &self,
        layout: &dyn Transport,
        epoch: &Epoch,
        model: &Model3,
        stamp: (u32, f64),
        rows: &HaloRows<N>,
        field: impl Fn(&[f64; N]) -> Vec3,
    ) -> Result<()> {
        let rank = layout.local_rank();
        let ranks = layout.rank_count().get();
        let mesh = epoch.magnetic.samples().mesh();
        let mut sum = Sum::default();
        for (index, block) in self.blocks.iter().enumerate() {
            if rank == block.rank {
                // Coverage was agreed before entering the handoffs.
                for (i, row) in rows.range(block.cells.clone()) {
                    sum.add(mesh.cell_at(*i).volume, field(row));
                }
            }
            let Some(next) = self.blocks.get(index + 1) else {
                return agreed(
                    layout,
                    if rank == block.rank {
                        Epoch::check_mean_sum(model, sum.volume, sum.weighted)
                    } else {
                        Ok(())
                    },
                );
            };
            let handoff = Handoff {
                stamp,
                from: block.rank,
                to: next.rank,
                cells: block.cells.clone(),
            };
            let mut out = vec![Vec::new(); ranks];
            if rank == block.rank {
                out[next.rank] = handoff.encode(sum);
            }
            let inbox = layout.direct_messages(&out)?;
            sum = agreed(layout, handoff.receive(rank, ranks, &inbox))?;
        }
        Err("empty magnetic mean plan".into())
    }
}

#[derive(Clone, Copy, Default, PartialEq, Debug)]
struct Sum {
    volume: f64,
    weighted: Vec3,
}

impl Sum {
    fn add(&mut self, volume: f64, field: Vec3) {
        self.volume += volume;
        self.weighted = axpy(self.weighted, volume, field);
    }
}

#[derive(Clone)]
struct Handoff {
    stamp: (u32, f64),
    from: usize,
    to: usize,
    cells: Range<usize>,
}

impl Handoff {
    fn encode(&self, sum: Sum) -> Vec<u8> {
        let mut w = Encoder::new();
        w.u64(u64::from(self.stamp.0));
        w.float(self.stamp.1);
        w.usize(self.from);
        w.usize(self.to);
        w.usize(self.cells.start);
        w.usize(self.cells.end);
        w.float(sum.volume);
        w.floats(&sum.weighted);
        seal(MEAN, &w.finish())
    }

    fn receive(&self, rank: usize, ranks: usize, inbox: &[Vec<u8>]) -> Result<Sum> {
        if inbox.len() != ranks
            || inbox
                .iter()
                .enumerate()
                .any(|(i, packet)| packet.is_empty() == (rank == self.to && i == self.from))
        {
            return Err("wrong magnetic mean route".into());
        }
        if rank != self.to {
            return Ok(Sum::default());
        }
        let mut r = Decoder::new(unseal(&inbox[self.from], MEAN)?);
        if r.u64()? != u64::from(self.stamp.0)
            || r.float()?.to_bits() != self.stamp.1.to_bits()
            || r.usize()? != self.from
            || r.usize()? != self.to
            || r.usize()? != self.cells.start
            || r.usize()? != self.cells.end
        {
            return Err("stale magnetic mean interval".into());
        }
        let sum = Sum {
            volume: r.float()?,
            weighted: r.floats()?,
        };
        r.finish()?;
        if !sum.volume.is_finite()
            || sum.volume <= 0.
            || !sum.weighted.iter().all(|v| v.is_finite())
        {
            return Err("invalid magnetic mean accumulator".into());
        }
        Ok(sum)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ordered_budget_routes_match_global_review_and_single_root() -> Result<()> {
        for (n, size) in [(0, 1), (3, 7), (27, 4), (257, 67), (384, 96)] {
            let owners: Vec<usize> = (0..n).map(|i| (i * 13 + 1) % size).collect();
            for root in [0, size / 2, size - 1] {
                for review in [None, Some(Review::gas(&owners, size, root))] {
                    let receiver = |i| review.as_ref().map_or(root, |r| r.receiver(i));
                    let global = HaloPlan::new(owners.clone(), (0..n).map(|i| (i, receiver(i))))?;
                    let first = fold_routes(0, size, &owners, receiver)?;
                    for rank in 0..size {
                        let p = fold_routes(rank, size, &owners, receiver)?;
                        assert_eq!(p.count(), n);
                        assert_eq!(p.signature(), first.signature());
                        let mut local = vec![];
                        let mut kept = vec![];
                        let mut send = vec![vec![]; size];
                        let mut recv = vec![vec![]; size];
                        for (i, &owner) in global.owners().iter().enumerate() {
                            if owner == rank {
                                local.push(i);
                                if global.wanted(i, rank) {
                                    kept.push(i);
                                } else {
                                    send[global.receivers(i)[0]].push(i);
                                }
                            } else if global.wanted(i, rank) {
                                recv[owner].push(i);
                            }
                        }
                        assert_eq!(p.local(), local);
                        assert_eq!(p.kept(), kept);
                        assert_eq!(p.send(), send);
                        assert_eq!(p.recv(), recv);
                    }
                }
            }
        }
        let idle = |dst| fold_routes(2, 3, &[0], |_| dst);
        assert_ne!(idle(0)?.signature(), idle(1)?.signature());
        assert!(idle(3).is_err());
        assert!(fold_routes(0, 3, &[3], |_| 0).is_err());
        Ok(())
    }

    #[test]
    fn word_counts_choose_the_same_reviewers_for_every_rotation() -> Result<()> {
        for (n, ranks) in [(0, 1), (3, 7), (27, 4), (257, 67), (384, 96)] {
            let owners: Vec<usize> = (0..n).map(|i| (i * 7) % ranks).collect();
            let requests =
                (0..n).flat_map(|i| [(i, i % ranks), (i, (3 * i) % ranks), (i, (7 * i) % ranks)]);
            let global = HaloPlan::new(owners, requests)?;
            let mut hits = Hits::new(n, ranks);
            for word in 0..ranks.div_ceil(64) {
                let masks: Vec<_> = (0..n)
                    .map(|i| {
                        global
                            .receivers(i)
                            .iter()
                            .filter(|&&r| r / 64 == word)
                            .fold(0u64, |bits, &r| bits | (1u64 << (r % 64)))
                    })
                    .collect();
                hits.record(word, &masks);
            }
            for root in 0..ranks {
                let reference = Review::new(&global, ranks, root);
                let actual = hits.review(root);
                assert_eq!(actual.path(), reference.path());
                for i in 0..n {
                    assert_eq!(actual.receiver(i), reference.receiver(i));
                }
            }
        }
        Ok(())
    }

    #[test]
    fn assigns_disjoint_blocks_to_existing_subscribers() -> Result<()> {
        let gas = HaloPlan::new(
            vec![2, 2, 1, 1, 0],
            [(0, 2), (1, 2), (2, 1), (3, 1), (4, 0)],
        )?;
        let p = Review::new(&gas, 3, 0);
        assert_eq!(
            (0..5).map(|i| p.receiver(i)).collect::<Vec<_>>(),
            gas.owners()
        );
        for ranks in 3..=8 {
            let p = Review::new(&gas, ranks, 1);
            let mut load = vec![0; ranks];
            for i in 0..5 {
                load[p.receiver(i)] += 1;
            }
            assert!(load.iter().all(|&count| count <= 5usize.div_ceil(ranks)));
        }
        let overlap = HaloPlan::new(vec![0, 0, 1, 1], (0..4).flat_map(|i| [(i, 0), (i, 1)]))?;
        let p = Review::new(&overlap, 2, 1);
        assert_eq!((p.receiver(0), p.receiver(3)), (1, 0));
        Ok(())
    }

    #[test]
    fn handoff_preserves_rounding_and_rejects_bad_inputs() -> Result<()> {
        let h = Handoff {
            stamp: (1, 0.125),
            from: 1,
            to: 2,
            cells: 0..2,
        };
        let mut a = Sum::default();
        for x in [1e20, 0.] {
            a.add(1., [x; 3]);
        }
        let mut inbox = vec![Vec::new(), h.encode(a), Vec::new()];
        let mut b = h.receive(2, 3, &inbox)?;
        for x in [-1e20, 1.] {
            b.add(1., [x; 3]);
        }
        assert_eq!(
            b,
            Sum {
                volume: 4.,
                weighted: [1.; 3]
            }
        );
        assert!(h.receive(0, 3, &inbox).is_err());
        assert!(h.receive(2, 3, &inbox[..2]).is_err());
        inbox[0] = inbox[1].clone();
        assert!(h.receive(2, 3, &inbox).is_err());
        inbox[0].clear();
        inbox[1][32] ^= 1;
        assert!(h.receive(2, 3, &inbox).is_err());
        for alternate in [
            Handoff {
                stamp: (5, 0.125),
                ..h.clone()
            },
            Handoff {
                stamp: (1, 0.5),
                ..h.clone()
            },
            Handoff {
                cells: 2..4,
                ..h.clone()
            },
            Handoff { to: 0, ..h.clone() },
        ] {
            inbox[1] = alternate.encode(a);
            assert!(h.receive(2, 3, &inbox).is_err());
        }
        for bad in [
            Sum::default(),
            Sum {
                weighted: [f64::NAN; 3],
                ..a
            },
        ] {
            inbox[1] = h.encode(bad);
            assert!(h.receive(2, 3, &inbox).is_err());
        }
        inbox[1].clear();
        assert!(h.receive(2, 3, &inbox).is_err());
        assert_eq!(h.receive(0, 3, &inbox)?, Sum::default());
        Ok(())
    }
}
