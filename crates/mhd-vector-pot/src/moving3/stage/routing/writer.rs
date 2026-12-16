//! A synchronized Lloyd parent is restaged before reuse. Only rank zero
//! needs the rate vectors to reconstruct the ordered restart witness.
use super::{CellRate, CellRates, Counts, Decoder, Encoder, Result, Route};
use crate::moving3::ClosingRates;
use mhd_io::{digest, seal, unseal};

const WRITER: usize = 0;
const ROWS: u64 = 0x4d33_5752_0000_0001;
const CLOCK: u64 = 0x4d33_5752_0000_0002;

#[derive(Clone, Copy)]
struct Cut<'a> {
    key: [u8; 32],
    tick: u32,
    owners: &'a [usize],
}

struct Totals {
    bounds: [f64; 2],
    counts: Counts,
    hashes: Vec<[u8; 32]>,
    commitment: [u8; 32],
}

impl Cut<'_> {
    fn header(self, rank: usize, n: usize) -> Encoder {
        let mut w = Encoder::new();
        w.usize(rank);
        w.u64(u64::from(self.tick));
        w.bytes(&self.key);
        w.usize(n);
        w
    }

    fn check(self, r: &mut Decoder<'_>, rank: usize) -> Result<usize> {
        if r.usize()? != rank || r.u64()? != u64::from(self.tick) || r.bytes()? != self.key {
            return Err("stale Lloyd rate cut or producer".into());
        }
        Ok(r.usize()?)
    }

    fn pack(self, rank: usize, ids: &[usize], rows: &CellRates) -> (Vec<u8>, Vec<u8>) {
        let mut w = self.header(rank, ids.len());
        let mut lo = f64::MAX;
        let mut hi = 0_f64;
        for (k, &i) in ids.iter().enumerate() {
            w.usize(i);
            w.floats(&rows.raw[k]);
            w.float(rows.chi[k]);
            w.floats(&rows.target[k]);
            lo = lo.min(rows.limits[k]);
            hi = hi.max(rows.limits[k]);
        }
        let block = seal(ROWS, &w.finish());
        let mut summary = self.header(rank, ids.len());
        summary.usize(rows.counts.solves);
        summary.usize(rows.counts.fallback);
        summary.floats(&[lo, hi]);
        summary.bytes(&digest(&[&block]));
        (block, seal(CLOCK, &summary.finish()))
    }

    fn verify(self, packets: &[Vec<u8>], own: &[u8], rank: usize, size: usize) -> Result<Totals> {
        if self.owners.is_empty()
            || packets.len() != size
            || packets.get(rank).map(Vec::as_slice) != Some(own)
        {
            return Err("missing or changed Lloyd clock summary".into());
        }
        let mut sizes = vec![0; size];
        for &r in self.owners {
            *sizes.get_mut(r).ok_or("invalid Lloyd producer")? += 1;
        }
        let mut bounds = [f64::MAX, 0_f64];
        let mut counts = Counts::default();
        let mut hashes = Vec::with_capacity(size);
        for (source, packet) in packets.iter().enumerate() {
            let mut r = Decoder::new(unseal(packet, CLOCK)?);
            let n = self.check(&mut r, source)?;
            let solves = r.usize()?;
            let fallback = r.usize()?;
            let [lo, hi] = r.floats()?;
            if n != sizes[source]
                || fallback > solves
                || !lo.is_finite()
                || !hi.is_finite()
                || (n == 0 && (lo != f64::MAX || hi != 0. || solves != 0))
                || (n > 0 && (lo <= 0. || hi < lo))
            {
                return Err("invalid Lloyd rate summary".into());
            }
            counts.solves = counts
                .solves
                .checked_add(solves)
                .ok_or("Lloyd solve overflow")?;
            counts.fallback = counts
                .fallback
                .checked_add(fallback)
                .ok_or("Lloyd fallback overflow")?;
            bounds = [bounds[0].min(lo), bounds[1].max(hi)];
            hashes.push(r.bytes()?.try_into()?);
            r.finish()?;
        }
        let commitment = digest(&packets.iter().map(Vec::as_slice).collect::<Vec<_>>());
        Ok(Totals {
            bounds,
            counts,
            hashes,
            commitment,
        })
    }

    fn assemble(self, rows: &mut CellRates, blocks: &[Vec<u8>], hashes: &[[u8; 32]]) -> Result<()> {
        if blocks.len() != hashes.len() {
            return Err("incomplete Lloyd rate fan-in".into());
        }
        let mut readers = Vec::with_capacity(blocks.len());
        for (rank, block) in blocks.iter().enumerate() {
            if digest(&[block]) != hashes[rank] {
                return Err("changed Lloyd rate payload".into());
            }
            let mut r = Decoder::new(unseal(block, ROWS)?);
            let n = self.check(&mut r, rank)?;
            readers.push((r, n));
        }
        // Decode in global ordinal order, including discontiguous owners.
        for (i, &source) in self.owners.iter().enumerate() {
            let (r, left) = readers.get_mut(source).ok_or("unknown Lloyd rate owner")?;
            if *left == 0 || r.usize()? != i {
                return Err("missing or misordered Lloyd rate".into());
            }
            *left -= 1;
            let a: [f64; 3] = r.floats()?;
            let chi = r.float()?;
            let target: [f64; 3] = r.floats()?;
            if !a.iter().chain(&target).chain([&chi]).all(|x| x.is_finite()) {
                return Err("nonfinite Lloyd rate".into());
            }
            rows.raw.push(a);
            rows.chi.push(chi);
            rows.target.push(target);
        }
        for (r, n) in readers {
            if n != 0 {
                return Err("extra Lloyd rate".into());
            }
            r.finish()?;
        }
        Ok(())
    }
}

impl Route<'_> {
    pub(in super::super) fn on_writer(
        self,
        key: [u8; 32],
        counts: &[Counts],
        evaluate: impl Fn(usize) -> Result<CellRate> + Send + Sync,
    ) -> Result<(CellRates, ClosingRates)> {
        let ids = self.writer_cells.ok_or("no Lloyd writer cut")?;
        let size = self.transport.rank_count().get();
        let rank = self.transport.local_rank();
        let cut = Cut {
            key,
            tick: self.tick,
            owners: self.cells,
        };
        let mut rows = self.local(ids, counts, evaluate)?;
        let (mut block, summary) = cut.pack(rank, ids, &rows);
        rows.raw = Vec::new();
        rows.chi = Vec::new();
        rows.target = Vec::new();
        let ranks: Vec<_> = (0..size).collect();
        let packets = self.transport.exchange(&ranks, &|_| Ok(summary.clone()))?;
        // Each producer checks its own echoed contribution. All peers must
        // then agree on those exact bytes before taking the direct route.
        let checked = cut.verify(&packets, &summary, rank, size);
        self.transport
            .agree_bytes(checked.as_ref().map_or(&[][..], |v| &v.commitment[..]))?;
        let totals = checked?;
        rows.counts = totals.counts;
        let metadata = packets
            .iter()
            .enumerate()
            .filter(|(r, _)| *r != rank)
            .map(|(_, p)| p.len())
            .sum();
        let mut out = vec![Vec::new(); size];
        if rank != WRITER {
            out[WRITER] = std::mem::take(&mut block);
        }
        let mut incoming = self.transport.direct_messages(&out)?;
        let received = incoming.iter().map(Vec::len).sum();
        if incoming.len() != size || !incoming[rank].is_empty() || (rank != WRITER && received != 0)
        {
            return Err("unexpected Lloyd rate destination".into());
        }
        if rank == WRITER {
            incoming[WRITER] = block;
            cut.assemble(&mut rows, &incoming, &totals.hashes)?;
        }
        // The caller agrees on the result on every rank before computing
        // the witness curl. Local timestep limits never leave their owner.
        let closing = ClosingRates {
            bounds: totals.bounds,
            commitment: totals.commitment,
            inventory: [
                ids.len(),
                rows.raw.len(),
                self.cells.len(),
                received,
                metadata,
            ],
        };
        Ok((rows, closing))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rows(ids: &[usize]) -> CellRates {
        CellRates {
            raw: ids.iter().map(|&i| [i as f64, 0., -0.]).collect(),
            chi: ids.iter().map(|&i| -(i as f64)).collect(),
            target: ids.iter().map(|&i| [1., i as f64, 0.]).collect(),
            limits: ids.iter().map(|&i| 1. / (i + 1) as f64).collect(),
            counts: Counts {
                solves: 2 * ids.len(),
                fallback: ids.len(),
            },
            published: vec![],
        }
    }

    #[test]
    fn writer_rates_validate_idle_producers_order_and_finite_values() -> Result<()> {
        let cut = Cut {
            key: [33; 32],
            tick: 8,
            owners: &[2, 0, 2],
        };
        let ids = [&[1][..], &[][..], &[0, 2][..]];
        let (blocks, packets): (Vec<_>, Vec<_>) = ids
            .iter()
            .enumerate()
            .map(|(r, v)| cut.pack(r, v, &rows(v)))
            .unzip();
        let totals = cut.verify(&packets, &packets[1], 1, 3)?;
        assert_eq!(totals.bounds, [1. / 3., 1.]);
        assert_eq!((totals.counts.solves, totals.counts.fallback), (6, 3));
        assert_eq!(
            blocks.iter().map(Vec::len).collect::<Vec<_>>(),
            [192, 128, 256]
        );
        assert!(packets.iter().all(|p| p.len() == 200));
        let mut got = rows(&[]);
        cut.assemble(&mut got, &blocks, &totals.hashes)?;
        let expected = rows(&[0, 1, 2]);
        assert_eq!(got.raw, expected.raw);
        assert_eq!(got.chi, expected.chi);
        assert_eq!(got.target, expected.target);
        assert_eq!(got.raw[1][2].to_bits(), (-0.0_f64).to_bits());
        assert!(got.limits.is_empty());
        for wrong in [
            Cut { tick: 7, ..cut },
            Cut {
                key: [34; 32],
                ..cut
            },
            Cut {
                owners: &[2, 1, 2],
                ..cut
            },
        ] {
            assert!(wrong.verify(&packets, &packets[1], 1, 3).is_err());
        }
        assert!(cut.verify(&packets[..2], &packets[0], 0, 3).is_err());
        assert!(cut.verify(&packets, &packets[0], 1, 3).is_err());
        let mut bad = rows(&[0, 2]);
        bad.chi[1] = f64::NAN;
        // Re-seal and re-hash to exercise the receiver below both envelopes.
        for (ids, data) in [
            (&[2, 0][..], rows(&[2, 0])),
            (&[0][..], rows(&[0])),
            (&[0, 2][..], bad),
        ] {
            let mut changed = blocks.clone();
            changed[2] = cut.pack(2, ids, &data).0;
            assert!(
                cut.assemble(&mut rows(&[]), &changed, &totals.hashes)
                    .is_err()
            );
            let mut hashes = totals.hashes.clone();
            hashes[2] = digest(&[&changed[2]]);
            assert!(cut.assemble(&mut rows(&[]), &changed, &hashes).is_err());
        }
        Ok(())
    }
}
