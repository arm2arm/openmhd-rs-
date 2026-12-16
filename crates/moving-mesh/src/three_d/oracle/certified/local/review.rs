//! A 512-cell drift tile has one ordered reviewer. Send the original
//! summaries there and proof hashes only to the other incident ranks.
//! Transfer both words of the compensated sum, never a partial volume.
use super::*;

const CARRY: u64 = 0x564f_524f_434c_000b;
const BODY: usize = 216;
const HASHES: usize = 64;

pub(super) enum Proof<'a> {
    Full(&'a [u8]),
    Hashes(&'a [u8]),
}

impl Proof<'_> {
    pub(super) fn check_packet(self, epoch: &[u8; 32], owner: usize, packet: &[u8]) -> Wire<()> {
        let hash = digest(&[packet]);
        let ok = match self {
            Self::Full(bytes) => {
                let mut m = Decoder::new(unseal(bytes, MOMENT)?);
                m.bytes()? == epoch && m.usize()? == owner && m.bytes()? == hash
            }
            Self::Hashes(bytes) => bytes.len() == HASHES && bytes[..32] == hash,
        };
        if !ok {
            return Err("unconfirmed clip producer".into());
        }
        Ok(())
    }

    pub(super) fn matches(self, packet: &[u8], summary: &[u8]) -> bool {
        match self {
            Self::Full(bytes) => bytes == summary,
            Self::Hashes(bytes) => {
                bytes.len() == HASHES
                    && bytes[..32] == digest(&[packet])
                    && bytes[32..] == digest(&[summary])
            }
        }
    }
}

impl Ledger {
    fn carry(&self, tile: &Tile<'_>, reviewer: usize) -> Vec<u8> {
        let mut w = Encoder::new();
        w.bytes(tile.epoch);
        for value in [
            tile.start,
            reviewer,
            self.cost.global_cells,
            self.cost.global_faces,
            self.vertices,
            self.pending as usize,
        ] {
            w.usize(value);
        }
        w.floats(&self.volume.parts());
        seal(CARRY, &w.finish())
    }

    fn resume(&mut self, tile: &Tile<'_>, reviewer: usize, body: &[u8]) -> Wire<()> {
        let mut d = Decoder::new(unseal(body, CARRY)?);
        if d.bytes()? != tile.epoch || d.usize()? != tile.start || d.usize()? != reviewer {
            return Err("stale ordered clip review".into());
        }
        let cells = d.usize()?;
        let faces = d.usize()?;
        let vertices = d.usize()?;
        let pending = d.usize()?;
        let volume: [f64; 2] = d.floats()?;
        d.finish()?;
        if self.cost.global_cells != tile.start
            || cells != tile.start + tile.placement.len()
            || !(self.cost.global_faces..=4_194_304).contains(&faces)
            || !(self.vertices..=self.vertices + tile.placement.len() * MAX_RAW_VERTICES)
                .contains(&vertices)
            || pending > 16 * MAX_RAW_VERTICES
            || volume.iter().any(|v| !v.is_finite())
            || volume[0] <= 0.
        {
            return Err("invalid ordered clip review".into());
        }
        self.cost.global_cells = cells;
        self.cost.global_faces = faces;
        self.cost.moment_bytes = cells * BODY;
        self.vertices = vertices;
        self.pending = pending as i64;
        self.volume = Sum::from_parts(volume);
        Ok(())
    }
}

type Packets = Vec<Vec<u8>>;

impl Tile<'_> {
    /// Prefer the largest owner of this tile. Rotate ties across the
    /// communicator so a uniform cut does not concentrate all reviews.
    fn reviewer(&self, size: usize) -> Wire<usize> {
        let mut counts = vec![0usize; size];
        for &peer in self.placement {
            *counts
                .get_mut(peer)
                .ok_or("clip owner outside review team")? += 1;
        }
        let best = counts.iter().max().copied().unwrap_or_default();
        (0..size)
            .map(|i| (self.start / TILE + i) % size)
            .find(|&r| counts[r] == best && best > 0)
            .ok_or_else(|| "empty clip review".into())
    }

    fn pack_review(
        &self,
        size: usize,
        reviewer: usize,
        clips: &[OnceLock<Clip>],
    ) -> Wire<(Packets, Packets)> {
        if clips.len() != self.placement.len() || reviewer >= size {
            return Err("clip review size".into());
        }
        let mut rows = vec![vec![]; clips.len()];
        let mut out: Vec<_> = (0..size).map(|_| Encoder::new()).collect();
        for (i, slot) in clips.iter().enumerate() {
            if (self.placement[i] == self.rank) != slot.get().is_some() {
                return Err("inconsistent clip review owner".into());
            }
            let Some(c) = slot.get() else { continue };
            let owner = self.start + i;
            let row = c.summary(self.epoch, owner);
            if row.len() != BODY {
                return Err("clip review width".into());
            }
            if self.rank != reviewer {
                out[reviewer].usize(owner);
                out[reviewer].bytes(&row);
            }
            let proof = [digest(&[&c.packet]), digest(&[&row])].concat();
            for dest in c.destinations(self.owners, self.rank) {
                if dest != reviewer {
                    let w = out.get_mut(dest).ok_or("unknown incident reviewer")?;
                    w.usize(owner);
                    w.bytes(&proof);
                }
            }
            rows[i] = row;
        }
        Ok((rows, out.into_iter().map(Encoder::finish).collect()))
    }

    fn unpack_review(
        &self,
        reviewer: usize,
        incoming: &[Vec<u8>],
        rows: &mut [Vec<u8>],
    ) -> Wire<usize> {
        let full = self.rank == reviewer;
        let width = if full { BODY } else { HASHES };
        let mut count = 0;
        for (source, bytes) in incoming.iter().enumerate() {
            let mut last = None;
            let chunks = bytes.chunks_exact(width + 16);
            if !chunks.remainder().is_empty() || (source == self.rank && !bytes.is_empty()) {
                return Err("clip review packet length".into());
            }
            for chunk in chunks {
                let mut d = Decoder::new(chunk);
                let j = d
                    .usize()?
                    .checked_sub(self.start)
                    .ok_or("earlier clip review")?;
                if self.placement.get(j) != Some(&source)
                    || last.is_some_and(|k| k >= j)
                    || !rows[j].is_empty()
                {
                    return Err("misplaced clip review".into());
                }
                let row = d.bytes()?;
                if row.len() != width {
                    return Err("clip review row length".into());
                }
                rows[j] = row.to_vec();
                last = Some(j);
                d.finish()?;
                count += 1;
            }
        }
        if full && rows.iter().any(|v| v.len() != BODY) {
            return Err("incomplete clip review".into());
        }
        Ok(count)
    }

    // Bind acknowledgements to this cut, tile and direction. In particular
    // a dropped peer proof cannot become permission for a wider retry.
    fn receipts(&self, bodies: &[Vec<u8>], incoming: bool) -> Packets {
        bodies
            .iter()
            .enumerate()
            .map(|(r, b)| {
                if b.is_empty() {
                    return vec![];
                }
                let (src, dst) = if incoming {
                    (r, self.rank)
                } else {
                    (self.rank, r)
                };
                digest(&[
                    b"clip-route-v1",
                    self.epoch,
                    &(self.start as u64).to_le_bytes(),
                    &(src as u64).to_le_bytes(),
                    &(dst as u64).to_le_bytes(),
                    b,
                ])
                .to_vec()
            })
            .collect()
    }

    pub(super) fn review(
        &self,
        work: &OwnerClipping<'_>,
        clips: &[OnceLock<Clip>],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        ledger: &mut Ledger,
    ) -> Wire<(Packets, bool)> {
        let size = layout.rank_count().get();
        let reviewer = agree(layout, self.reviewer(size))?;
        let full = self.rank == reviewer;
        let (mut rows, out) = agree(
            layout,
            on_team(team, || self.pack_review(size, reviewer, clips)),
        )?;
        let incoming = agree(layout, layout.direct_messages(&out))?;
        let n = agree(
            layout,
            if incoming.len() == size {
                self.unpack_review(reviewer, &incoming, &mut rows)
            } else {
                Err("clip review peer count".into())
            },
        )?;
        let replies = agree(
            layout,
            layout.direct_messages(&self.receipts(&incoming, true)),
        )?;
        agree(
            layout,
            if replies == self.receipts(&out, false) {
                Ok(())
            } else {
                Err("missing or changed clip review receipt".into())
            },
        )?;
        let original = agree(
            layout,
            if full {
                on_team(team, || ledger.tile(work, self.epoch, &rows))
                    .map(|()| Some(ledger.carry(self, reviewer)))
            } else {
                Ok(None)
            },
        )?;
        let packets = agree(
            layout,
            layout.exchange(&[reviewer], &|i| {
                if i != 0 {
                    return Err("unexpected clip review ordinal".into());
                }
                original
                    .clone()
                    .ok_or_else(|| "unassigned clip review".into())
            }),
        )?;
        let body = agree(
            layout,
            match packets.as_slice() {
                [body] if !full || original.as_ref() == Some(body) => Ok(body),
                _ => Err("altered clip review".into()),
            },
        )?;
        layout.agree_bytes(body)?;
        agree(
            layout,
            if full {
                Ok(())
            } else {
                ledger.resume(self, reviewer, body)
            },
        )?;
        let stats = ledger.review.get_or_insert([0; 6]);
        stats[0] += usize::from(full);
        stats[1] += if full { self.placement.len() } else { 0 };
        stats[2] += if full { n } else { 0 };
        stats[3] += if full { 0 } else { n };
        stats[4] += replies.iter().filter(|p| !p.is_empty()).count();
        // Direct length words for summaries and receipts, row count on
        // every sender of the single-result exchange and the remote row.
        stats[5] += 24 * (size - 1)
            + incoming.iter().chain(&replies).map(Vec::len).sum::<usize>()
            + if full { 0 } else { 17 + body.len() };
        Ok((rows, full))
    }
}

#[cfg(test)]
mod tests {
    use super::super::super::tests::fixture;
    use super::*;

    #[test]
    fn tile_review_preserves_order_and_compensation() -> Wire<()> {
        let epoch = [91; 32];
        let owners = [0, 1, 1, 0];
        let tile = Tile {
            start: 0,
            owners: &owners,
            placement: &owners,
            epoch: &epoch,
            rank: 0,
        };
        assert_eq!(tile.reviewer(3)?, 0);
        let next = Tile {
            start: TILE,
            ..tile
        };
        assert_eq!(next.reviewer(3)?, 1);
        assert!(tile.reviewer(1).is_err());
        let mut ledger = Ledger::default();
        for x in [1., f64::EPSILON / 2., f64::EPSILON / 4., f64::EPSILON / 8.] {
            ledger.volume.add(x)
        }
        assert_ne!(ledger.volume.parts()[1], 0.);
        ledger.cost.global_cells = 4;
        ledger.cost.global_faces = 22;
        ledger.vertices = 143;
        ledger.pending = 6;
        let carry = ledger.carry(&tile, 0);
        assert_eq!(carry.len(), 168);
        let mut received = Ledger::default();
        assert!(received.resume(&tile, 1, &carry).is_err());
        assert!(received.resume(&next, 0, &carry).is_err());
        let old = Tile {
            epoch: &[90; 32],
            ..tile
        };
        assert!(received.resume(&old, 0, &carry).is_err());
        let mut dirty = carry.clone();
        dirty[82] ^= 1;
        assert!(received.resume(&tile, 0, &dirty).is_err());
        received.resume(&tile, 0, &carry)?;
        assert!(received.resume(&tile, 0, &carry).is_err());
        assert_eq!(received.cost.moment_bytes, 4 * BODY);
        assert_eq!(
            (
                received.pending,
                received.vertices,
                received.cost.global_faces
            ),
            (6, 143, 22)
        );
        assert_eq!(
            received.volume.parts().map(f64::to_bits),
            ledger.volume.parts().map(f64::to_bits)
        );
        for x in [1., f64::EPSILON / 8., 0.27] {
            received.volume.add(x);
            ledger.volume.add(x);
        }
        assert_eq!(
            received.volume.get().to_bits(),
            ledger.volume.get().to_bits()
        );
        Ok(())
    }

    #[test]
    fn directed_clip_reviews_verify_both_hashes_and_idle_peers() -> Wire<()> {
        let (domain, sites) = fixture();
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(true);
        let epoch = [19; 32];
        let owners = [0, 1, 1, 0, 1, 0, 0, 1];
        let tile = |rank| Tile {
            start: 0,
            owners: &owners,
            placement: &owners,
            epoch: &epoch,
            rank,
        };
        let mut source = Vec::new();
        let mut expected = Vec::new();
        let mut original = Vec::new();
        for _ in 0..3 {
            source.push(
                (0..owners.len())
                    .map(|_| OnceLock::new())
                    .collect::<Vec<_>>(),
            );
        }
        for (i, &r) in owners.iter().enumerate() {
            let packet = work.certificate(i, &epoch)?;
            let (piece, kept) = work.decode_certificate(i, &epoch, &packet)?;
            let clip = Clip {
                packet,
                piece,
                kept,
            };
            expected.push(clip.summary(&epoch, i));
            original.push(clip.packet.clone());
            assert!(source[r][i].set(clip).is_ok());
        }
        let packed = source
            .iter()
            .enumerate()
            .map(|(r, clips)| tile(r).pack_review(3, 0, clips))
            .collect::<Wire<Vec<_>>>()?;
        let input = |r: usize| packed.iter().map(|(_, b)| b[r].clone()).collect::<Vec<_>>();
        let mut full = packed[0].0.clone();
        assert_eq!(tile(0).unpack_review(0, &input(0), &mut full)?, 4);
        assert_eq!(full, expected);
        let mut partial = packed[1].0.clone();
        assert_eq!(tile(1).unpack_review(0, &input(1), &mut partial)?, 4);
        assert!(input(2).iter().all(Vec::is_empty));
        let mut missing = packed[0].0.clone();
        let mut omitted = input(0);
        omitted[1].clear();
        assert!(tile(0).unpack_review(0, &omitted, &mut missing).is_err());
        let mut wrong = input(0);
        wrong.swap(1, 2);
        assert!(
            tile(0)
                .unpack_review(0, &wrong, &mut packed[0].0.clone())
                .is_err()
        );
        let mut truncated = input(0);
        truncated[1].pop();
        assert!(
            tile(0)
                .unpack_review(0, &truncated, &mut packed[0].0.clone())
                .is_err()
        );
        let me = tile(0);
        let peer = tile(1);
        let receipt = me.receipts(&packed[0].1, false);
        let mut delivered = input(1);
        assert_eq!(receipt[1], peer.receipts(&delivered, true)[0]);
        delivered[0][20] ^= 1;
        assert_ne!(receipt[1], peer.receipts(&delivered, true)[0]);
        assert!(
            peer.decode(&work, 0, &original[0], Proof::Hashes(&partial[0]))
                .is_ok()
        );
        let mut bad = partial[0].clone();
        bad[45] ^= 1;
        assert!(
            peer.decode(&work, 0, &original[0], Proof::Hashes(&bad))
                .is_err()
        );
        let order = indexed::SiteOrder {
            global: (0..sites.len()).collect(),
            total: sites.len(),
            probe: true,
        };
        assert!(!needs_sites(
            FORMAT,
            &order,
            &epoch,
            0,
            &original[0],
            Proof::Hashes(&partial[0])
        )?);
        bad[3] ^= 1;
        assert!(needs_sites(FORMAT, &order, &epoch, 0, &original[0], Proof::Hashes(&bad)).is_err());
        assert!(!Proof::Hashes(&partial[0][..63]).matches(&original[0], &expected[0]));
        Ok(())
    }
}
