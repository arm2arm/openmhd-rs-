//! Exact native rows of the accepted state, held by the opening owners.
//! These owners do not move with the trial ledger. A failed trial must
//! recover the state from before the window, including the old velocities.
mod accepted;
use super::*;
use crate::moving3::checkpoint::{ParentHeader, RECORD_BYTES};
use mhd_io::digest;

const BLOCK: u64 = 0x4d33_5242_0000_0001;

pub(in super::super) enum Parent {
    Resident(Box<PeriodicMhd3>),
    // Immutable between windows. The native witness replaces the obsolete
    // face rates. Only a fresh velocity-dependent stage can advance it.
    Restage(Box<PeriodicMhd3>, [u8; 32], Option<Box<[usize]>>),
    Local(Box<Snapshot>),
}

impl From<PeriodicMhd3> for Parent {
    fn from(sim: PeriodicMhd3) -> Self {
        Self::Resident(Box::new(sim))
    }
}

impl Parent {
    pub(in super::super) fn resident(&self) -> Option<&PeriodicMhd3> {
        match self {
            Self::Resident(state) => Some(state),
            Self::Restage(..) | Self::Local(_) => None,
        }
    }

    pub(in super::super) fn current(&self) -> Option<&PeriodicMhd3> {
        match self {
            Self::Resident(state) | Self::Restage(state, ..) => Some(state),
            Self::Local(_) => None,
        }
    }

    pub(in super::super) fn incident_owners(&self) -> Option<&[usize]> {
        match self {
            Self::Restage(_, _, owners) => owners.as_deref(),
            Self::Local(p) => p.accepted.as_ref().map(|a| a.owners.as_ref()),
            _ => None,
        }
    }

    fn sections(&self) -> Result<(ParentHeader, Vec<u8>)> {
        match self {
            Self::Resident(state) => state.parent_sections(),
            Self::Restage(state, witness, _) => state.parent_sections_with_witness(*witness),
            Self::Local(_) => Err("rollback snapshot already stored".into()),
        }
    }

    pub(in super::super) fn image(
        &self,
        metadata: &[u8],
        layout: Option<&dyn Exchange>,
    ) -> Result<Vec<u8>> {
        match self {
            Self::Resident(state) => state.checkpoint_bytes(metadata),
            Self::Restage(..) => {
                let (header, rows) = self.sections()?;
                Ok(header.image(metadata, &rows))
            }
            Self::Local(snapshot) => {
                snapshot.gather(layout.ok_or("rollback needs its layout")?, metadata)
            }
        }
    }
}

pub(in super::super) struct Snapshot {
    header: ParentHeader,
    parent: [u8; 32],
    // Only the internal identity changes. All output still uses header.image.
    fragmented: bool,
    count: usize,
    local: usize,
    block: Vec<u8>,
    // At a common clock the same native rows support output, the next
    // opening and eventual rollback. Discard these extras on entering a trial.
    accepted: Option<Box<accepted::Accepted>>,
}

fn agree<T>(layout: &dyn Exchange, value: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

fn pack(rank: usize, parent: &[u8; 32], rows: &[u8], ordinals: &[usize]) -> Result<Vec<u8>> {
    let mut w = Encoder::new();
    w.usize(rank);
    w.bytes(parent);
    w.usize(ordinals.len());
    let mut last = None;
    for &i in ordinals {
        if i >= rows.len() / RECORD_BYTES || last.is_some_and(|j| i <= j) {
            return Err("invalid rollback owner ordinals".into());
        }
        last = Some(i);
        w.usize(i);
        w.bytes(&rows[i * RECORD_BYTES..(i + 1) * RECORD_BYTES]);
    }
    Ok(seal(BLOCK, &w.finish()))
}

fn fragment_key(header: &ParentHeader, hashes: &[[u8; 32]]) -> [u8; 32] {
    digest(&[
        b"lloyd-native-parts-v1",
        &header.image(&[], &[]),
        hashes.as_flattened(),
    ])
}

// Blocks contain the ordinary rollback prefix, followed by the canonical
// count and (global ordinal, native row) sequence. Commit that sequence
// before adding the parent identifier to avoid a circular digest.
fn piece(ids: &[usize], records: &[u8]) -> Result<Vec<u8>> {
    if records.len() != ids.len() * RECORD_BYTES || ids.windows(2).any(|p| p[0] >= p[1]) {
        return Err("invalid owner record sequence".into());
    }
    let mut w = Encoder::new();
    w.usize(ids.len());
    for (&i, row) in ids.iter().zip(records.chunks_exact(RECORD_BYTES)) {
        w.usize(i);
        w.bytes(row);
    }
    Ok(w.finish())
}

fn wrap_piece(rank: usize, parent: &[u8; 32], part: &[u8]) -> Vec<u8> {
    let mut w = Encoder::new();
    w.usize(rank);
    w.bytes(parent);
    let mut data = w.finish();
    data.extend_from_slice(part);
    seal(BLOCK, &data)
}

impl Snapshot {
    fn capture_cut(
        layout: &dyn Exchange,
        rank: usize,
        sim: &PeriodicMhd3,
        witness: [u8; 32],
        map: &CellMap,
    ) -> Result<Self> {
        let prepared = (|| -> Result<_> {
            if sim.dual.is_some()
                || !map.global.iter().copied().eq(map
                    .owner
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &r)| (r == rank).then_some(i)))
            {
                return Err("incorrect closing native record owners".into());
            }
            let header = sim.parent_header(witness)?;
            let records = sim.parent_records(map.global.iter().copied())?;
            Ok((header, piece(&map.global, &records)?))
        })();
        let (header, part) = agree(layout, prepared)?;
        let hashes = owner_digests(layout, rank, digest(&[&part]))?;
        let parent = fragment_key(&header, &hashes);
        layout.agree_bytes(&parent)?;
        Ok(Self {
            header,
            parent,
            fragmented: true,
            count: map.owner.len(),
            local: map.global.len(),
            block: wrap_piece(rank, &parent, &part),
            accepted: None,
        })
    }

    fn capture(layout: &dyn Exchange, rank: usize, source: &Parent, map: &CellMap) -> Result<Self> {
        let sim = source.current().ok_or("missing rollback source")?;
        let (header, rows) = agree(layout, source.sections())?;
        let parent = digest(&[&header.image(&[], &rows)]);
        layout.agree_bytes(&parent)?;
        let checked = (|| {
            if sim.dual.is_some()
                || rows.len() / RECORD_BYTES != map.owner.len()
                || !map.global.iter().copied().eq(map
                    .owner
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &r)| (r == rank).then_some(i)))
            {
                return Err("rollback catalogue differs from the opening cut".into());
            }
            pack(rank, &parent, &rows, &map.global)
        })();
        let block = agree(layout, checked)?;
        Ok(Self {
            header,
            parent,
            fragmented: false,
            count: map.owner.len(),
            local: map.global.len(),
            accepted: None,
            block,
        })
    }

    fn join(&self, blocks: &[Vec<u8>], metadata: &[u8]) -> Result<Vec<u8>> {
        let mut rows = vec![0; self.count * RECORD_BYTES];
        let mut seen = vec![false; self.count];
        let mut hashes = Vec::new();
        for (rank, block) in blocks.iter().enumerate() {
            let body = unseal(block, BLOCK)?;
            let mut r = Decoder::new(body);
            if r.usize()? != rank || r.bytes()? != self.parent {
                return Err("wrong rollback rank or generation".into());
            }
            if self.fragmented {
                // rank (8), digest length (8), digest (32), all checked above
                hashes.push(digest(&[&body[48..]]));
            }
            let n = r.count(16 + RECORD_BYTES)?;
            let mut last = None;
            for _ in 0..n {
                let i = r.usize()?;
                let record = r.bytes()?;
                if i >= seen.len()
                    || std::mem::replace(&mut seen[i], true)
                    || last.is_some_and(|j| i <= j)
                    || record.len() != RECORD_BYTES
                {
                    return Err("duplicate or misrouted rollback row".into());
                }
                last = Some(i);
                rows[i * RECORD_BYTES..(i + 1) * RECORD_BYTES].copy_from_slice(record);
            }
            r.finish()?;
        }
        if seen.contains(&false) {
            return Err("missing rollback row".into());
        }
        if self.fragmented {
            if fragment_key(&self.header, &hashes) != self.parent {
                return Err("changed owner rollback fragment".into());
            }
            return Ok(self.header.image(metadata, &rows));
        }
        let original = self.header.image(&[], &rows);
        if digest(&[&original]) != self.parent {
            return Err("changed rollback image".into());
        }
        if metadata.is_empty() {
            Ok(original)
        } else {
            drop(original);
            Ok(self.header.image(metadata, &rows))
        }
    }

    // Only explicit all-rank output and recovery require replication.
    fn gather(&self, layout: &dyn Exchange, metadata: &[u8]) -> Result<Vec<u8>> {
        let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
        let blocks = layout.exchange(&ranks, &|_| Ok(self.block.clone()))?;
        let result = if blocks.len() == ranks.len() {
            self.join(&blocks, metadata)
        } else {
            Err("missing rollback producer".into())
        };
        agree(layout, result)
    }

    pub(super) fn on_writer<L: Layout>(
        &self,
        layout: &L,
        writer: usize,
        metadata: &[u8],
    ) -> Result<Option<Vec<u8>>> {
        let rank = layout.rank();
        let size = layout.ranks().get();
        let mut out = vec![Vec::new(); size];
        if rank != writer {
            out[writer] = self.block.clone();
        }
        let mut blocks = layout.peer_messages(&out)?;
        let result = if blocks.len() != size || !blocks[rank].is_empty() {
            Err("invalid rollback routes".into())
        } else if rank == writer {
            blocks[writer] = self.block.clone();
            self.join(&blocks, metadata).map(Some)
        } else if blocks.iter().all(Vec::is_empty) {
            Ok(None)
        } else {
            Err("rollback data at a non-writer".into())
        };
        agree(layout, result)
    }
}

impl<'a, L: Layout> DistributedMovingSteps3<'a, L> {
    /// Opt in collectively. The original form keeps direct read access to
    /// the full parent. In the owner-local form use resident_parent at a
    /// common close, or rollback_window to explicitly discard a mixed trial.
    pub fn with_owner_rollback<const LOCAL: bool>(
        self,
    ) -> Result<DistributedMovingSteps3<'a, L, LOCAL>> {
        self.layout.agree(&[u8::from(LOCAL)])?;
        let mut session = DistributedMovingSteps3 {
            run: self.run,
            layout: self.layout,
            placement: self.placement,
            lloyd_close: false,
            incident_close: false,
            replay_planes: false,
            owner_parent: false,
            stencil_open: false,
            compact_columns: false,
            writer_rates: false,
            owner_gas_close: false,
            owner_close_matrix: false,
            owner_close_field: false,
            closing_samples: ClosingSamples::Gathered,
            tight_path: false,
            path_halo: false,
            cap_clock: false,
            sweep_transport: self.sweep_transport,
        };
        // A restart can enter in the middle of a mixed window.
        session.store_parent()?;
        Ok(session)
    }
}

impl<L: Layout, const LOCAL: bool> DistributedMovingSteps3<'_, L, LOCAL> {
    pub(super) fn store_parent(&mut self) -> Result<()> {
        if LOCAL {
            if let Some(t) = &self.run.active {
                if let Parent::Local(p) = &mut self.run.parent {
                    // A change in the active partition must never shift the backup.
                    p.accepted = None;
                    return Ok(());
                }
                let map = t.map.as_ref().ok_or("missing rollback partition")?;
                let snapshot =
                    Snapshot::capture(self.layout, self.layout.rank(), &self.run.parent, map)?;
                self.run.parent = Parent::Local(Box::new(snapshot));
            }
        }
        Ok(())
    }

    /// A complete reusable parent. Absent during local rollback and after
    /// an opt-in Lloyd close. Use closed_field for common-time diagnostics.
    pub fn resident_parent(&self) -> Option<&PeriodicMhd3> {
        self.run.parent.resident()
    }

    /// (global records, local records, sealed local block bytes), or None
    /// outside the mixed portion of a window.
    pub fn rollback_storage(&self) -> Option<[usize; 3]> {
        match &self.run.parent {
            Parent::Local(p) if p.accepted.is_none() => Some([p.count, p.local, p.block.len()]),
            _ => None,
        }
    }

    /// Native records retained after an irregular Lloyd close. Returns the
    /// global count, local count and local sealed bytes, excluding shared
    /// geometry, the diagnostic field, cut, hashes and scalar parameters.
    pub fn accepted_storage(&self) -> Option<[usize; 3]> {
        match &self.run.parent {
            Parent::Local(p) if p.accepted.is_some() => Some([p.count, p.local, p.block.len()]),
            _ => None,
        }
    }

    /// Collective rejection. Restore the accepted clock, fields and mesh
    /// only after the native reader verifies the complete parent. If this
    /// fails the backup remains intact and recovery can be tried again.
    pub fn rollback_window(&mut self) -> Result<()> {
        self.rollback_with_assembly(ParentAssembly3::Replicated, None)
            .map(|_| ())
    }

    /// Rebuild a fragmented parent using the requested geometry and face
    /// ownership. A resident or unopened parent requires no reconstruction.
    pub fn rollback_with_assembly(
        &mut self,
        assembly: ParentAssembly3,
        team: Option<&parallel::RankTeam>,
    ) -> Result<Option<ParentWork3>> {
        let mut work = None;
        if let Parent::Local(p) = &self.run.parent {
            if p.accepted.is_some() {
                // A failed opening has not consumed the accepted rows.
                self.placement.committed = 0;
                self.run.active = None;
                return Ok(None);
            }
            let bytes = p.gather(self.layout, &[])?;
            let (sim, meta, summary) =
                PeriodicMhd3::restore_parent(&bytes, self.layout, team, assembly)?;
            work = summary;
            let rebuilt = (|| -> Result<PeriodicMhd3> {
                if !meta.is_empty() || sim.checkpoint_bytes(&[])? != bytes {
                    return Err("rollback rebuild mismatch".into());
                }
                Ok(sim)
            })();
            self.run.parent = agree(self.layout, rebuilt)?.into();
        }
        self.placement.committed = 0;
        self.run.active = None;
        Ok(work)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::local_steps::moving_tests::cloud;
    use parallel::layout::LocalLayout;
    use std::{cell::Cell, num::NonZeroUsize};

    fn session() -> Result<MovingSteps3> {
        let cap = 1. / 512.;
        let motion = MeshMotion3::Planes(LloydConfig3 {
            iterations: 1,
            sound_speed_fraction: Some(0.1),
        });
        MovingSteps3::new(cloud(false, true)?, motion, cap, cap, 100_000)?.with_cell_step_caps(
            (0..64)
                .map(|i| if i % 4 < 2 { cap / 2. } else { cap })
                .collect(),
        )
    }

    #[test]
    fn owner_close_reassembles_disjoint_native_rows_and_rejects_resealed_edits() -> Result<()> {
        let run = session()?;
        let sim = run.synchronized();
        let (header, rows) = sim.parent_sections()?;
        let mut pieces = Vec::new();
        for rank in 0..3 {
            let ids: Vec<_> = (0..sim.state.len())
                .filter(|i| 2 * (i % 2) == rank)
                .collect();
            let local: Vec<u8> = ids
                .iter()
                .flat_map(|&i| {
                    rows[i * RECORD_BYTES..(i + 1) * RECORD_BYTES]
                        .iter()
                        .copied()
                })
                .collect();
            pieces.push(piece(&ids, &local)?);
        }
        let hashes: Vec<_> = pieces.iter().map(|p| digest(&[p])).collect();
        let parent = fragment_key(&header, &hashes);
        let mut blocks: Vec<_> = pieces
            .iter()
            .enumerate()
            .map(|(r, p)| wrap_piece(r, &parent, p))
            .collect();
        let s = Snapshot {
            header,
            parent,
            fragmented: true,
            count: sim.state.len(),
            local: 0,
            block: blocks[1].clone(),
            accepted: None,
        };
        let meta = b"metadata\\0";
        assert_eq!(s.join(&blocks, meta)?, sim.checkpoint_bytes(meta)?);
        assert!(
            s.join(
                &[blocks[0].clone(), wrap_piece(1, &parent, &pieces[2])],
                meta
            )
            .is_err()
        );
        assert!(s.join(&blocks[..2], meta).is_err());
        *pieces[2].last_mut().unwrap() ^= 1;
        blocks[2] = wrap_piece(2, &parent, &pieces[2]);
        assert!(s.join(&blocks, meta).is_err());
        Ok(())
    }

    #[test]
    fn interleaved_backup_checks_empty_ranks_identity_and_resealed_rows() -> Result<()> {
        let run = session()?;
        let sim = run.synchronized();
        let (header, rows) = sim.parent_sections()?;
        let parent = digest(&[&sim.checkpoint_bytes(&[])?]);
        let even = (0..64).step_by(2).collect::<Vec<_>>();
        let odd = (1..64).step_by(2).collect::<Vec<_>>();
        let s = Snapshot {
            header,
            parent,
            fragmented: false,
            count: 64,
            local: 32,
            accepted: None,
            block: pack(0, &parent, &rows, &even)?,
        };
        let middle = pack(1, &parent, &rows, &[])?;
        let blocks = vec![s.block.clone(), middle, pack(2, &parent, &rows, &odd)?];
        let meta = b"\0rank-independent\xff";
        assert_eq!(s.join(&blocks, meta)?, sim.checkpoint_bytes(meta)?);
        assert!(s.join(&blocks[..2], meta).is_err());
        assert!(pack(1, &parent, &rows, &[1, 1]).is_err());
        assert!(pack(1, &parent, &rows, &[64]).is_err());
        let mut bad = blocks.clone();
        bad.swap(2, 0);
        assert!(s.join(&bad, meta).is_err());
        let mut bad = blocks.clone();
        bad[1] = pack(1, &[3; 32], &rows, &[])?;
        assert!(s.join(&bad, meta).is_err());
        bad[1] = pack(1, &parent, &rows, &[0])?;
        assert!(s.join(&bad, meta).is_err());
        let mut changed = rows;
        changed[RECORD_BYTES + 46] ^= 1;
        let mut bad = blocks;
        bad[2] = pack(2, &parent, &changed, &odd)?;
        assert!(s.join(&bad, meta).is_err());
        Ok(())
    }

    #[test]
    fn owner_backup_matches_every_tick_and_resumes_a_pending_window() -> Result<()> {
        let layout = LocalLayout(NonZeroUsize::MIN);
        let mut serial = session()?;
        let open = |r: MovingSteps3| {
            r.distribute_partitioned_gas(&layout, None)?
                .with_owner_rollback::<true>()
        };
        let mut run = open(session()?)?;
        let mut resumed = false;
        while !serial.is_finished() {
            let expected = serial.advance()?;
            assert_eq!(run.advance_profiled(None)?.0, expected);
            assert_eq!(run.resident_parent().is_some(), expected.event.synchronized);
            if !expected.event.synchronized {
                assert_eq!(run.rollback_storage().unwrap()[..2], [64, 64]);
            }
            for meta in [b"\x00\xff".as_slice(), b"other"] {
                let b = serial.checkpoint_bytes(meta)?;
                assert_eq!(run.checkpoint_bytes(meta)?, b);
                assert_eq!(run.checkpoint_on_rank(meta, 0)?.as_ref(), Some(&b));
                if !resumed && run.local_pending_cells() > 0 {
                    run = open(MovingSteps3::from_checkpoint(&b)?.0)?;
                    assert!(run.resident_parent().is_none());
                    run.rebalance()?;
                    assert_eq!(run.checkpoint_bytes(meta)?, b);
                    resumed = true;
                }
            }
        }
        assert!(resumed && run.is_finished() && run.rollback_storage().is_none());
        Ok(())
    }

    struct Fault(Cell<bool>);
    impl Layout for Fault {
        fn rank(&self) -> usize {
            0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::MIN
        }
        fn packets<F>(
            &self,
            owners: &[usize],
            compute: F,
        ) -> std::result::Result<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
        {
            let mut messages = LocalLayout(self.ranks()).packets(owners, compute)?;
            if self.0.replace(false) {
                messages.clear();
            }
            Ok(messages)
        }
    }

    #[test]
    fn rejected_trial_and_failed_recovery_keep_the_original_parent() -> Result<()> {
        let layout = Fault(Cell::new(false));
        let mut run = session()?
            .distribute(&layout)?
            .with_owner_rollback::<true>()?;
        let start = run.checkpoint_bytes(b"before")?;
        run.advance()?;
        run.advance()?;
        assert!(run.local_pending_cells() > 0);
        let pending = run.checkpoint_bytes(b"pending")?;
        layout.0.set(true);
        assert!(run.rollback_window().is_err());
        assert_eq!(run.checkpoint_bytes(b"pending")?, pending);
        run.rollback_window()?;
        assert_eq!(run.checkpoint_bytes(b"before")?, start);
        run.advance()?;
        run.advance()?;
        run.run.active.as_mut().unwrap().h.cells[0].conserved[0] = f64::NAN;
        assert!(run.advance().is_err());
        assert_eq!(run.local_pending_cells(), 0);
        assert_eq!(run.local_commits(), 0);
        assert_eq!(run.checkpoint_bytes(b"before")?, start);
        run.advance()?;
        run.advance()?;
        assert_eq!(run.checkpoint_bytes(b"pending")?, pending);
        Ok(())
    }
}
