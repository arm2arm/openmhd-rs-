//! Transfer exactly the rows needed by new owners. A continuing face
//! subscriber already has the authenticated history. A newly covered face
//! always comes from its previous left owner, including a periodic self-pair.
use super::*;
use galaxy_types::{CellId, EntityId};
use mhd_io::{Decoder, seal, unseal};
use std::collections::BTreeMap;

const VERSION: u64 = 0x4d33_5357_0000_0001;
type Result<T> = std::result::Result<T, String>;

pub(super) struct Routes {
    give: Vec<Vec<usize>>,
    need: Vec<Vec<usize>>,
}

impl Routes {
    pub(super) fn new(
        rank: usize,
        ranks: usize,
        faces: &[[usize; 2]],
        old: &[usize],
        next: &[usize],
    ) -> Self {
        let mut give = vec![vec![]; ranks];
        let mut need = vec![vec![]; ranks];
        for (j, &[l, r]) in faces.iter().enumerate() {
            let source = old[l];
            for recipient in [Some(next[l]), (next[r] != next[l]).then_some(next[r])]
                .into_iter()
                .flatten()
            {
                if recipient == source || recipient == old[r] {
                    continue;
                }
                if rank == source {
                    give[recipient].push(j);
                }
                if rank == recipient {
                    need[source].push(j);
                }
            }
        }
        // Cell rows follow the face range. A cell can migrate even if
        // all of its faces already touch the receiving rank.
        for (i, (&a, &b)) in old.iter().zip(next).enumerate() {
            if a == b {
                continue;
            }
            if a == rank {
                give[b].push(faces.len() + i);
            }
            if b == rank {
                need[a].push(faces.len() + i);
            }
        }
        Self { give, need }
    }

    pub(super) fn send(
        &self,
        rank: usize,
        tag: &[u8; 32],
        get: impl Fn(usize) -> Result<Vec<u8>>,
    ) -> Result<Vec<Vec<u8>>> {
        let mut out = vec![vec![]; self.give.len()];
        for (peer, faces) in self.give.iter().enumerate() {
            if faces.is_empty() {
                continue;
            }
            let mut w = Encoder::new();
            w.bytes(tag);
            w.usize(rank);
            w.usize(peer);
            for &j in faces {
                w.usize(j);
                w.bytes(&get(j)?);
            }
            out[peer] = seal(VERSION, &w.finish());
        }
        Ok(out)
    }

    pub(super) fn receive(
        &self,
        rank: usize,
        tag: &[u8; 32],
        rows: &[Vec<u8>],
    ) -> Result<BTreeMap<usize, Vec<u8>>> {
        if rows.len() != self.need.len() {
            return Err("incomplete sweep row exchange".into());
        }
        let mut received = BTreeMap::new();
        for (peer, (faces, bytes)) in self.need.iter().zip(rows).enumerate() {
            if faces.is_empty() && bytes.is_empty() {
                continue;
            }
            let mut reader = Decoder::new(unseal(bytes, VERSION)?);
            if faces.is_empty()
                || reader.bytes()? != tag
                || reader.usize()? != peer
                || reader.usize()? != rank
            {
                return Err("wrong sweep row route or generation".into());
            }
            for &j in faces {
                if reader.usize()? != j {
                    return Err("wrong sweep row order".into());
                }
                let row = reader.bytes()?;
                if row.is_empty() || received.insert(j, row.to_vec()).is_some() {
                    return Err("missing or duplicate sweep row".into());
                }
            }
            reader.finish()?;
        }
        Ok(received)
    }
}

impl RetainedSweep3 {
    pub(super) fn cut_tag(&self, tick: u32, old: &[usize], next: &[usize]) -> [u8; 32] {
        let mut stamp = Encoder::new();
        stamp.bytes(&self.generation);
        stamp.u64(u64::from(tick));
        stamp.boolean(self.indexed);
        stamp.usize(self.face_count);
        let mut tag = digest(&[b"retained-sweep-cut-v1", &stamp.finish()]);
        for (a, b) in old.chunks(512).zip(next.chunks(512)) {
            let mut rows = Encoder::new();
            for (&from, &to) in a.iter().zip(b) {
                rows.usize(from);
                rows.usize(to);
            }
            tag = digest(&[&tag, &rows.finish()]);
        }
        tag
    }

    fn check_cut(&self, pairs: &[[usize; 2]], owners: &[usize]) -> Result<()> {
        if self.site_count != owners.len()
            || self.face_count != pairs.len()
            || self
                .cells
                .iter()
                .map(|r| r.0)
                .ne((0..owners.len()).filter(|&i| owners[i] == self.rank))
            || pairs.iter().flatten().any(|&i| i >= owners.len())
        {
            return Err("wrong retained sweep cells or face count".into());
        }
        let allowed = pairs
            .iter()
            .enumerate()
            .filter(|(_, pair)| pair.iter().any(|&i| owners[i] == self.rank))
            .map(|(j, &pair)| (j, pair));
        if self.faces.iter().map(|f| (f.ordinal, f.pair)).ne(allowed) {
            return Err("incomplete or reassigned incident sweep faces".into());
        }
        Ok(())
    }

    pub(super) fn pack(&self, j: usize) -> Result<Vec<u8>> {
        let mut w = Encoder::new();
        if j < self.face_count {
            let slot = self
                .faces
                .binary_search_by_key(&j, |f| f.ordinal)
                .map_err(|_| "missing old sweep face")?;
            let f = &self.faces[slot];
            w.usize(f.pair[0]);
            w.usize(f.pair[1]);
            w.float(f.area);
            w.floats(&f.normal);
            w.float(f.flux);
            w.bytes(&f.identity);
        } else {
            let slot = self
                .cells
                .binary_search_by_key(&(j - self.face_count), |r| r.0)
                .map_err(|_| "missing old sweep cell")?;
            let (_, id, volume) = self.cells[slot];
            w.u64(id.entity().namespace());
            w.u64(id.entity().counter());
            w.float(volume);
        }
        Ok(w.finish())
    }

    pub(super) fn transferred(
        &self,
        pairs: &[[usize; 2]],
        next: &[usize],
        generation: [u8; 32],
        mut rows: BTreeMap<usize, Vec<u8>>,
    ) -> Result<Self> {
        let mut cells = Vec::new();
        for (i, &owner) in next.iter().enumerate() {
            if owner != self.rank {
                continue;
            }
            if let Ok(s) = self.cells.binary_search_by_key(&i, |r| r.0) {
                cells.push(self.cells[s]);
                continue;
            }
            let bytes = rows
                .remove(&(self.face_count + i))
                .ok_or("missing incoming volume")?;
            let mut r = Decoder::new(&bytes);
            let id = CellId::new(EntityId::new(r.u64()?, r.u64()?));
            let volume = r.float()?;
            r.finish()?;
            if !volume.is_finite() || volume <= 0. {
                return Err("invalid incoming volume".into());
            }
            cells.push((i, id, volume));
        }
        let mut faces = Vec::new();
        for (j, &pair) in pairs.iter().enumerate() {
            if !pair.iter().any(|&i| next[i] == self.rank) {
                continue;
            }
            if let Ok(s) = self.faces.binary_search_by_key(&j, |r| r.ordinal) {
                faces.push(self.faces[s].clone());
                continue;
            }
            let bytes = rows.remove(&j).ok_or("missing incoming sweep face")?;
            let mut r = Decoder::new(&bytes);
            let endpoints = [r.usize()?, r.usize()?];
            let area = r.float()?;
            let normal: Vec3 = r.floats()?;
            let flux = r.float()?;
            let identity = r.bytes()?;
            r.finish()?;
            if endpoints != pair
                || !area.is_finite()
                || area <= 0.
                || !flux.is_finite()
                || !normal.iter().all(|v| v.is_finite())
                || identity.len() < 56
            {
                return Err("invalid incoming sweep face".into());
            }
            faces.push(Face {
                ordinal: j,
                pair,
                area,
                normal,
                flux,
                identity: identity.into(),
            });
        }
        if !rows.is_empty() {
            return Err("unused incoming sweep row".into());
        }
        let result = Self {
            generation,
            cells,
            faces,
            ..*self
        };
        result.check_cut(pairs, next)?;
        Ok(result)
    }

    /// Rebuild the old endpoint on a new partition. No row changes until
    /// every rank accepts its complete, sealed, correctly ordered delivery.
    pub fn migrate<L: Layout>(
        &mut self,
        layout: &L,
        tick: u32,
        pairs: &[[usize; 2]],
        old: &[usize],
        next: &[usize],
    ) -> Result<()> {
        let rank = layout.rank();
        let size = layout.ranks().get();
        let send = (|| {
            if self.rank != rank
                || rank >= size
                || next.len() != old.len()
                || old.iter().chain(next).any(|&r| r >= size)
            {
                return Err("wrong retained sweep partition".to_owned());
            }
            self.check_cut(pairs, old)?;
            let tag = self.cut_tag(tick, old, next);
            let plan = Routes::new(rank, size, pairs, old, next);
            let out = plan.send(rank, &tag, |j| self.pack(j))?;
            Ok((tag, plan, out))
        })();
        layout.agree(send.as_ref().map_or(&[0u8][..], |v| &v.0[..]))?;
        let (tag, plan, out) = send?;
        if old == next {
            return Ok(());
        }
        let rows = layout.peer_messages(&out)?;
        let checked = plan
            .receive(rank, &tag, &rows)
            .and_then(|incoming| self.transferred(pairs, next, tag, incoming));
        layout.agree(&[u8::from(checked.is_ok())])?;
        *self = checked?;
        Ok(())
    }
}
