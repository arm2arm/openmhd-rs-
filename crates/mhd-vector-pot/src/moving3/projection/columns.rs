//! Row owners complete the canonical face sum before sending one raw
//! coefficient to the owner of each remote projection column. The receiver
//! divides by volume and builds the diagonal in the original cell order.
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use stage::routing::Route;

const COLUMN: u64 = 0x4d33434f4c000001;
const COMPACT: u64 = 0x4d33434f4c000002;
type Rows = Vec<BTreeMap<usize, Vec3>>;

/// Only a synchronized step retains the transpose beyond the drift.
/// Keep the packet fingerprints until the motion exchange also finishes.
#[derive(Default)]
pub(in super::super) struct ColumnExchange {
    pub stats: [usize; 3],
    pub sent: Vec<Option<[u8; 32]>>,
    pub received: Vec<Option<[u8; 32]>>,
}

fn fingerprints(packets: &[Vec<u8>]) -> Vec<Option<[u8; 32]>> {
    packets
        .iter()
        .map(|p| (!p.is_empty()).then(|| digest(&[p])))
        .collect()
}

struct Exchange<'a> {
    cells: &'a [usize],
    rank: usize,
    size: usize,
    tick: u32,
    time: f64,
    trajectory: [u8; 32],
    compact: bool,
}

impl Exchange<'_> {
    fn outgoing(&self, rows: &Rows) -> Result<(Vec<Vec<u8>>, usize)> {
        if self.rank >= self.size
            || rows.len() != self.cells.len()
            || self.cells.iter().any(|&r| r >= self.size)
            || !self.time.is_finite()
        {
            return Err("invalid column partition".into());
        }
        let mut blocks: Vec<_> = (0..self.size).map(|_| Encoder::new()).collect();
        // In compact mode the receiver already has the full ordered key
        // list. Bind that list to the packet without repeating two u64
        // ordinals for every three-component coefficient.
        let mut order = self
            .compact
            .then(|| (0..self.size).map(|_| Encoder::new()).collect::<Vec<_>>());
        let mut counts = vec![0; self.size];
        for (i, row) in rows.iter().enumerate() {
            if self.cells[i] != self.rank && !row.is_empty() {
                return Err("foreign projection row".into());
            }
            for (&j, v) in row {
                let &dest = self
                    .cells
                    .get(j)
                    .ok_or("projection column outside partition")?;
                if !v.iter().all(|x| x.is_finite()) {
                    return Err("nonfinite projection coefficient".into());
                }
                if dest != self.rank {
                    let block = &mut blocks[dest];
                    if counts[dest] == 0 {
                        block.usize(self.rank);
                        block.usize(dest);
                        block.u64(self.tick.into());
                        block.float(self.time);
                        block.bytes(&self.trajectory);
                    }
                    let keys = match &mut order {
                        Some(per_rank) => &mut per_rank[dest],
                        None => &mut *block,
                    };
                    keys.usize(i);
                    keys.usize(j);
                    block.floats(v);
                    counts[dest] += 1;
                }
            }
        }
        if let Some(keys) = order {
            for ((block, ids), &count) in blocks.iter_mut().zip(keys).zip(&counts) {
                if count != 0 {
                    block.bytes(&digest(&[&ids.finish()]));
                }
            }
        }
        let packets = blocks
            .into_iter()
            .enumerate()
            .map(|(r, b)| {
                if counts[r] == 0 {
                    Vec::new()
                } else {
                    seal(if self.compact { COMPACT } else { COLUMN }, &b.finish())
                }
            })
            .collect();
        Ok((packets, counts.iter().sum()))
    }

    /// The accepted parent tells us which real potential samples enter
    /// each endpoint fit. Both adjacent cells use those coefficients. This
    /// route depends on no remote floating-point coefficients or covariances.
    fn expected(&self, field: &SharedFaceCurl3) -> Result<Vec<Vec<(usize, usize)>>> {
        let mesh = field.mesh();
        if self.cells.len() != mesh.cell_count() {
            return Err("projection catalogue changed".into());
        }
        let mut expected = vec![Vec::new(); self.size];
        if field.direct_owners(0).is_some() {
            // Visit each implicit fit once. A source contributes to the
            // centre and all real neighbours across non-self faces.
            for center in 0..self.cells.len() {
                let neighbours = field
                    .direct_owners(center)
                    .ok_or("incomplete stencil graph")?;
                if neighbours.iter().all(|&i| i == center) {
                    continue;
                }
                for j in field
                    .routing_owners(center)
                    .filter(|&j| self.cells[j] == self.rank)
                {
                    for i in std::iter::once(center).chain(neighbours.iter().copied()) {
                        let peer = self.cells[i];
                        if peer != self.rank {
                            expected[peer].push((i, j));
                        }
                    }
                }
            }
        } else {
            // Each non-self face uses both endpoint fits. Stream its two
            // outputs without asking for an off-rank adjacency. A repeated
            // period image can contribute to the same (row,column) more than
            // once, so retain the canonical sort and deduplication below.
            for f in mesh.face_endpoints() {
                let r = f.right.ok_or("incomplete projection face")?;
                if f.left == r {
                    continue;
                }
                for j in field.routing_owners(f.left).chain(field.routing_owners(r)) {
                    if self.cells[j] != self.rank {
                        continue;
                    }
                    for i in [f.left, r] {
                        let peer = self.cells[i];
                        if peer != self.rank {
                            expected[peer].push((i, j));
                        }
                    }
                }
            }
        }
        for keys in &mut expected {
            keys.sort_unstable();
            keys.dedup();
        }
        Ok(expected)
    }

    fn import(
        &self,
        field: &SharedFaceCurl3,
        packets: &[Vec<u8>],
        rows: &mut Rows,
    ) -> Result<usize> {
        if packets.len() != self.size {
            return Err("wrong number of projection blocks".into());
        }
        let expected = self.expected(field)?;
        let mut count = 0;
        for (src, (block, keys)) in packets.iter().zip(expected).enumerate() {
            if keys.is_empty() {
                if block.is_empty() {
                    continue;
                }
                return Err("unexpected projection block".into());
            }
            let mut r = Decoder::new(unseal(block, if self.compact { COMPACT } else { COLUMN })?);
            if r.usize()? != src
                || r.usize()? != self.rank
                || r.u64()? != u64::from(self.tick)
                || r.float()?.to_bits() != self.time.to_bits()
                || r.bytes()? != self.trajectory
            {
                return Err("wrong projection owner, tick or trajectory".into());
            }
            let mut order = self.compact.then(Encoder::new);
            for (i, j) in keys {
                if let Some(stamp) = &mut order {
                    stamp.usize(i);
                    stamp.usize(j);
                } else if r.usize()? != i || r.usize()? != j {
                    return Err("wrong projection column order".into());
                }
                let v: Vec3 = r.floats()?;
                if !v.iter().all(|x| x.is_finite()) || rows[i].insert(j, v).is_some() {
                    return Err("nonfinite or duplicate projection column".into());
                }
                count += 1;
            }
            if let Some(stamp) = order
                && r.bytes()? != digest(&[&stamp.finish()])
            {
                return Err("wrong implicit projection column order".into());
            }
            r.finish()?;
        }
        Ok(count)
    }
}

impl ScreenedCurl {
    fn complete_columns(
        &mut self,
        rows: Rows,
        cells: &[usize],
        rank: usize,
        width: Vec3,
    ) -> Result<Self> {
        let mask: Vec<_> = cells.iter().map(|&r| r == rank).collect();
        let mut finished = Self::finish(
            std::mem::take(&mut self.volumes),
            rows,
            self.method,
            Some(&mask),
            width,
        )?;
        finished.restricted = self.restricted.take();
        finished.require_true_residual = self.require_true_residual;
        Ok(finished)
    }

    /// Only the scratch endpoint is touched until every rank has checked
    /// the received keys, coefficient values and completed diagonal.
    pub(in super::super) fn exchange_columns(
        &mut self,
        field: &SharedFaceCurl3,
        route: &Route<'_>,
        time: f64,
        trajectory: [u8; 32],
        compact: bool,
    ) -> Result<ColumnExchange> {
        let layout = route.transport;
        let x = Exchange {
            cells: route.cells,
            rank: layout.local_rank(),
            size: layout.rank_count().get(),
            tick: route.tick,
            time,
            trajectory,
            compact,
        };
        let staged = (|| -> Result<_> {
            if !field.owner_columns()
                || !self.restricted.as_ref().is_some_and(|ids| {
                    ids.iter()
                        .copied()
                        .eq((0..x.cells.len()).filter(|&i| x.cells[i] == x.rank))
                })
            {
                return Err("inconsistent restricted column map".into());
            }
            let rows = self.pending.take().ok_or("missing owned projection rows")?;
            let (out, sent) = x.outgoing(&rows)?;
            Ok((rows, out, sent))
        })();
        layout.agree_bytes(&[u8::from(staged.is_ok())])?;
        let (mut rows, out, sent) = staged?;
        let packets = layout.direct_messages(&out)?;
        let mut exchange = ColumnExchange::default();
        if route.lloyd_close {
            exchange.sent = fingerprints(&out);
            exchange.received = fingerprints(&packets);
        }
        drop(out);
        let received_bytes = packets.iter().map(Vec::len).sum();
        let done = (|| -> Result<_> {
            let received = x.import(field, &packets, &mut rows)?;
            Ok((
                self.complete_columns(rows, x.cells, x.rank, field.mesh().domain().width)?,
                received,
            ))
        })();
        layout.agree_bytes(&[u8::from(done.is_ok())])?;
        let (completed, received) = done?;
        *self = completed;
        exchange.stats = [sent, received, received_bytes];
        Ok(exchange)
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::shuffled_geometry;
    use super::*;

    #[test]
    fn owner_rows_reproduce_dense_columns_and_reject_wrong_peers() -> Result<()> {
        check_exchange(false)
    }

    #[test]
    fn compact_columns_bind_the_order_on_uneven_and_idle_ranks() -> Result<()> {
        check_exchange(true)
    }

    fn check_exchange(compact: bool) -> Result<()> {
        let support = shuffled_geometry(5);
        let g = support.geometry();
        let full = SharedFaceCurl3::from_validated(g)?;
        let n = g.cells().len();
        let method = InductionCorrection3::Screened;
        let reference = ScreenedCurl::new(&full, method)?;
        let owners = (0..n).map(|i| (i / 20) % 3).collect::<Vec<_>>();
        let exchange = |rank| Exchange {
            cells: &owners,
            rank,
            size: 4,
            tick: 7,
            time: 0.25,
            trajectory: [3; 32],
            compact,
        };
        let mut pending = Vec::new();
        let mut sent = Vec::new();
        let mut total = 0;
        for rank in 0..4 {
            let ids = (0..n).filter(|&i| owners[i] == rank).collect::<Vec<_>>();
            let incident = g
                .faces()
                .iter()
                .enumerate()
                .filter_map(|(j, f)| {
                    (owners[f.left as usize] == rank || owners[f.right.unwrap() as usize] == rank)
                        .then_some(j)
                })
                .collect::<Vec<_>>();
            let field = SharedFaceCurl3::for_cells(
                full.mesh().clone(),
                g,
                &full,
                &ids,
                &[],
                Some(&incident),
                true,
            )?;
            assert_eq!(field.moment_count(), incident.len());
            // Compare against the original face-by-face transpose, even
            // on the idle rank where every stencil is remote.
            let graph = SharedFaceCurl3::for_stencils(
                full.mesh().clone(),
                g,
                &full.window_keys(true)?,
                &ids,
                &[],
                Some(&incident),
                true,
            )?;
            let ex = exchange(rank);
            assert_eq!(ex.expected(&field)?, ex.expected(&graph)?);
            for i in 0..n {
                let set = |op: &SharedFaceCurl3| {
                    op.routing_owners(i)
                        .collect::<std::collections::BTreeSet<_>>()
                };
                assert_eq!(set(&graph), set(&full));
                assert_eq!(graph.sample_count(i), full.sample_count(i));
            }
            let mut screen = ScreenedCurl::assemble(&field, method, Some(&ids))?;
            assert!(screen.complete().is_err());
            let rows = screen.pending.take().unwrap();
            let (out, count) = exchange(rank).outgoing(&rows)?;
            let payload: usize = out.iter().map(Vec::len).sum();
            let peers = out.iter().filter(|v| !v.is_empty()).count();
            assert_eq!(
                payload,
                if compact {
                    176 * peers + 24 * count
                } else {
                    136 * peers + 40 * count
                }
            );
            assert!(out[rank].is_empty());
            assert_eq!(out.iter().all(Vec::is_empty), rank == 3);
            total += count;
            sent.push(out);
            pending.push((ids, screen, rows, field));
        }
        let mut count = 0;
        for (rank, (ids, mut screen, mut rows, field)) in pending.into_iter().enumerate() {
            let packets = sent.iter().map(|out| out[rank].clone()).collect::<Vec<_>>();
            let x = exchange(rank);
            if rank == 0 {
                let bad = |p: &[Vec<u8>]| x.import(&field, p, &mut rows.clone()).is_err();
                let mut missing = packets.clone();
                missing[1].clear();
                assert!(bad(&missing));
                let mut wrong = packets.clone();
                wrong.swap(1, 2);
                assert!(bad(&wrong));
                let mut corrupt = packets.clone();
                corrupt[1][36] ^= 1;
                assert!(bad(&corrupt));
                let mut replay = exchange(rank);
                replay.tick += 1;
                assert!(replay.import(&field, &packets, &mut rows.clone()).is_err());
                replay = exchange(rank);
                replay.trajectory[0] ^= 1;
                assert!(replay.import(&field, &packets, &mut rows.clone()).is_err());
                let opposite = Exchange {
                    compact: !compact,
                    ..exchange(rank)
                };
                assert!(
                    opposite
                        .import(&field, &packets, &mut rows.clone())
                        .is_err()
                );
                if compact {
                    // Reseal each bad payload. In particular a different
                    // ordinal list with an equal count must still fail.
                    let original = unseal(&packets[1], COMPACT)?;
                    for damage in 0..4 {
                        let mut changed = original.to_vec();
                        let last = changed.len() - 1;
                        match damage {
                            0 => changed[last] ^= 1,
                            1 => changed[72..80].copy_from_slice(&f64::NAN.to_le_bytes()),
                            2 => {
                                changed.drain(72..96);
                            }
                            _ => changed.extend_from_within(72..96),
                        }
                        let mut substituted = packets.clone();
                        substituted[1] = seal(COMPACT, &changed);
                        assert!(bad(&substituted));
                    }
                } else {
                    let mut substituted = packets.clone();
                    let mut raw = unseal(&packets[1], COLUMN)?.to_vec();
                    // Header is four scalar words, length and a 32-byte digest.
                    raw[72..80].copy_from_slice(&u64::MAX.to_le_bytes());
                    substituted[1] = seal(COLUMN, &raw);
                    assert!(bad(&substituted));
                    let mut nonfinite = unseal(&packets[1], COLUMN)?.to_vec();
                    nonfinite[88..96].copy_from_slice(&f64::NAN.to_le_bytes());
                    substituted[1] = seal(COLUMN, &nonfinite);
                    assert!(bad(&substituted));
                    let mut extra = unseal(&packets[1], COLUMN)?.to_vec();
                    extra.extend_from_within(72..112);
                    substituted[1] = seal(COLUMN, &extra);
                    assert!(bad(&substituted));
                }
            }
            count += x.import(&field, &packets, &mut rows)?;
            let cut = screen.complete_columns(rows, &owners, rank, field.mesh().domain().width)?;
            assert_eq!(cut.restricted.as_deref(), Some(ids.as_slice()));
            for (i, &owner) in owners.iter().enumerate() {
                if owner == rank {
                    assert_eq!(cut.rows[i], reference.rows[i]);
                    assert_eq!(cut.transpose[i], reference.transpose[i]);
                    assert_eq!(
                        cut.diagonal[i].map(f64::to_bits),
                        reference.diagonal[i].map(f64::to_bits)
                    );
                } else {
                    assert!(cut.rows[i].is_empty() && cut.transpose[i].is_empty());
                }
            }
        }
        assert!(total > 0);
        assert_eq!(total, count);
        Ok(())
    }
}
