//! Ordered cell subscriptions and directed, sealed exchanges. Only the
//! descriptors (one pair of bounds per rank) are common. Empty ranks vote
//! before and after each exchange, including the last batch of a halo.
use super::*;
use mhd_io::{Decoder, Encoder, seal, unseal};
use parallel::{layout::Layout, peers::PeerLayout};
use std::ops::Index;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(in super::super) struct Stamp {
    pub generation: u64,
    pub step: u64,
    pub trial: u64,
    pub stage: u32,
}

impl Stamp {
    pub fn write(self, w: &mut Encoder) {
        for x in [self.generation, self.step, self.trial, self.stage as u64] {
            w.u64(x);
        }
    }
}

pub(in super::super) struct Cut<'a> {
    pub peers: &'a Arc<dyn Peers>,
    pub cells: &'a [CellGeometry3],
    pub own: Range<usize>,
    pub bounds: &'a [usize],
    pub stamp: Stamp,
}

pub(in super::super) fn vote<T>(p: &dyn Peers, value: Result<T>) -> Result<T> {
    let mut bad = [if value.is_err() { 1. } else { 0. }];
    p.most(&mut bad)?;
    if bad[0] != 0. {
        return Err(value
            .err()
            .unwrap_or_else(|| "another wave owner rejected the stage".into()));
    }
    value
}

pub(in super::super) fn put_id(w: &mut Encoder, id: CellId) {
    w.u64(id.entity().namespace());
    w.u64(id.entity().counter());
}

pub(in super::super) fn check_id(d: &mut Decoder<'_>, id: CellId) -> Result<()> {
    if d.u64()? != id.entity().namespace() || d.u64()? != id.entity().counter() {
        return Err("wrong cell in owned wave packet".into());
    }
    Ok(())
}

pub(in super::super) fn check_key(d: &mut Decoder<'_>, key: FaceKey3) -> Result<()> {
    let FaceKey3::Interior { lo, hi, hi_image } = key else {
        return Err("nonperiodic wave".into());
    };
    check_id(d, lo)?;
    check_id(d, hi)?;
    for v in hi_image.0 {
        if d.u64()? != v as u64 {
            return Err("wrong trajectory image".into());
        }
    }
    Ok(())
}

pub(in super::super) fn put_key(w: &mut Encoder, key: FaceKey3) {
    let FaceKey3::Interior { lo, hi, hi_image } = key else {
        unreachable!("validated periodic face")
    };
    put_id(w, lo);
    put_id(w, hi);
    for v in hi_image.0 {
        w.u64(v as u64);
    }
}

pub(in super::super) struct Field<'a, T> {
    own: &'a [T],
    start: usize,
    imported: BTreeMap<usize, T>,
}

impl<T> Field<'_, T> {
    pub fn get(&self, i: usize) -> Option<&T> {
        i.checked_sub(self.start)
            .and_then(|k| self.own.get(k))
            .or_else(|| self.imported.get(&i))
    }
}
impl<T> Index<usize> for Field<'_, T> {
    type Output = T;
    fn index(&self, i: usize) -> &T {
        self.get(i).expect("checked wave dependency")
    }
}

impl Cut<'_> {
    pub fn vote<T>(&self, v: Result<T>) -> Result<T> {
        vote(&**self.peers, v)
    }
    pub fn owner(&self, i: usize) -> usize {
        self.bounds.partition_point(|&b| b <= i) - 1
    }
    pub fn id(&self, i: usize) -> CellId {
        self.cells[i].generator.id
    }
    pub fn ordinal(&self, id: CellId) -> Result<usize> {
        self.cells
            .binary_search_by_key(&id, |c| c.generator.id)
            .map_err(|_| "unknown wave ID".into())
    }
    pub fn encoders(&self) -> Vec<Encoder> {
        (0..self.peers.size()).map(|_| Encoder::new()).collect()
    }
    fn header(&self, src: usize, dst: usize, round: usize) -> Vec<u8> {
        let mut h = Encoder::new();
        self.stamp.write(&mut h);
        for n in [src, dst, round] {
            h.usize(n)
        }
        h.finish()
    }

    pub fn exchange(
        &self,
        phase: u64,
        round: usize,
        out: Vec<Encoder>,
        mut read: impl FnMut(usize, &mut Decoder<'_>) -> Result<()>,
    ) -> Result<()> {
        let rank = self.peers.rank();
        let sent: Vec<_> = out
            .into_iter()
            .enumerate()
            .map(|(r, w)| {
                let body = w.finish();
                if body.is_empty() {
                    return Vec::new();
                }
                let mut packet = self.header(rank, r, round);
                packet.extend(body);
                seal(phase, &packet)
            })
            .collect();
        let _exchange = parallel::profile::stage("field_exchange");
        let layout = PeerLayout::new(self.peers.clone());
        let received = self.vote(layout.peer_messages(&sent).map_err(Into::into))?;
        if parallel::profile::active() {
            parallel::profile::metric(
                "tmp.field_sent",
                sent.iter().map(parallel::profile::capacity).sum(),
            );
            parallel::profile::metric(
                "tmp.field_received",
                received.iter().map(parallel::profile::capacity).sum(),
            );
        }
        let mut unpack = || -> Result<()> {
            if received.len() != self.peers.size() {
                return Err("missing wave source".into());
            }
            for (r, packet) in received.iter().enumerate() {
                let body = if packet.is_empty() {
                    &[][..]
                } else {
                    unseal(packet, phase)?
                        .strip_prefix(self.header(r, rank, round).as_slice())
                        .ok_or("stale or misdirected wave packet")?
                };
                let mut d = Decoder::new(body);
                read(r, &mut d)?;
                d.finish()?;
            }
            Ok(())
        };
        self.vote(unpack())
    }

    /// Request exactly the non-owned ordinals in this stencil batch. Responses
    /// must match the independent ordered request, including every ID.
    pub fn field<'b, const N: usize>(
        &self,
        kind: u64,
        round: usize,
        own: &'b [[f64; N]],
        needed: BTreeSet<usize>,
    ) -> Result<Field<'b, [f64; N]>> {
        let mut wanted = vec![Vec::new(); self.peers.size()];
        let mut out = self.encoders();
        let prepare = || -> Result<()> {
            if own.len() != self.own.len() {
                return Err("wrong owner field length".into());
            }
            for i in needed {
                if i >= self.cells.len() {
                    return Err("sample outside wave mesh".into());
                }
                if !self.own.contains(&i) {
                    let r = self.owner(i);
                    wanted[r].push(i);
                    out[r].usize(i);
                    put_id(&mut out[r], self.id(i));
                }
            }
            let ghosts: usize = wanted.iter().map(Vec::len).sum();
            if self.peers.size() > 1 && ghosts + self.own.len() >= self.cells.len() {
                return Err("wave stencil requires a full field".into());
            }
            Ok(())
        };
        self.vote(prepare())?;
        let mut replies = self.encoders();
        self.exchange(0x557000 + 2 * kind, round, out, |r, d| {
            let mut last = None;
            while let Ok(i) = d.usize() {
                if !self.own.contains(&i) || last.is_some_and(|j| j >= i) {
                    return Err("duplicate or misrouted sample".into());
                }
                last = Some(i);
                check_id(d, self.id(i))?;
                put_id(&mut replies[r], self.id(i));
                replies[r].floats(&own[i - self.own.start]);
            }
            Ok(())
        })?;
        let mut imported = BTreeMap::new();
        self.exchange(0x557001 + 2 * kind, round, replies, |r, d| {
            for &i in &wanted[r] {
                check_id(d, self.id(i))?;
                let row = d.floats::<N>()?;
                if !row.iter().all(|x| x.is_finite()) || imported.insert(i, row).is_some() {
                    return Err("invalid wave halo row".into());
                }
            }
            Ok(())
        })?;
        parallel::profile::metric("field_ghosts", imported.len());
        inventory::payload("tmp.field_ghost_payload", &imported);
        Ok(Field {
            own,
            start: self.own.start,
            imported,
        })
    }

    /// Split overly wide stencils before requesting any physical values.
    /// The split is collective even if only one owner needs it.
    pub fn batches<T>(
        &self,
        mut dependencies: impl FnMut(usize, &mut BTreeSet<usize>) -> Result<()>,
        mut work: impl FnMut(usize, Range<usize>, BTreeSet<usize>) -> Result<Vec<T>>,
    ) -> Result<Vec<T>> {
        let mut start = self.own.start;
        let mut round = 0;
        let mut rows = Vec::with_capacity(self.own.len());
        loop {
            let mut plan = || -> Result<_> {
                let mut needed = BTreeSet::new();
                let mut end = start;
                for i in start..self.own.end {
                    let mut samples = BTreeSet::new();
                    dependencies(i, &mut samples)?;
                    samples.retain(|j| !self.own.contains(j));
                    // Keep the batch halo at most the size of one owner cut,
                    // allowing one larger indivisible row on small cuts.
                    let ghosts = needed.len() + samples.difference(&needed).count();
                    if self.peers.size() > 1 {
                        if i == start && self.own.len() + ghosts >= self.cells.len() {
                            return Err("one stencil covers full wave field".into());
                        }
                        if i != start
                            && (ghosts > self.own.len()
                                || self.own.len() + ghosts >= self.cells.len())
                        {
                            break;
                        }
                    }
                    needed.extend(samples);
                    end = i + 1;
                }
                Ok((end, needed))
            };
            let (end, needed) = self.vote(plan())?;
            rows.extend(self.vote(work(round, start..end, needed))?);
            let mut more = [f64::from(u8::from(end < self.own.end))];
            self.peers.most(&mut more)?;
            if more[0] == 0. {
                break;
            }
            start = end;
            round += 1;
        }
        Ok(rows)
    }
}

impl Cut<'_> {
    /// Each recipient derives its expected ordered keys from its own incident
    /// faces, independently of the sender. The two mesh slots can differ.
    pub fn deliver<const N: usize>(
        &self,
        phase: u64,
        keys: &[FaceKey3],
        from_left: bool,
        values: &BTreeMap<FaceKey3, [f64; N]>,
    ) -> Result<BTreeMap<FaceKey3, [f64; N]>> {
        let mut out = self.encoders();
        let mut expected = vec![Vec::new(); self.peers.size()];
        let mut prepare = || -> Result<()> {
            if !keys.is_sorted_by(|a, b| a < b) {
                return Err("duplicate or unordered wave face".into());
            }
            for &key in keys {
                let FaceKey3::Interior { lo, hi, .. } = key else {
                    return Err("wall on periodic wave".into());
                };
                let (l, r) = (self.owner(self.ordinal(lo)?), self.owner(self.ordinal(hi)?));
                let (src, dst) = if from_left { (l, r) } else { (r, l) };
                if src == self.peers.rank() {
                    let row = values.get(&key).ok_or("missing producer row")?;
                    if !row.iter().all(|x| x.is_finite()) {
                        return Err("nonfinite wave face data".into());
                    }
                    if dst != src {
                        put_key(&mut out[dst], key);
                        out[dst].floats(row);
                    }
                } else if dst == self.peers.rank() {
                    if values.contains_key(&key) {
                        return Err("wrong wave producer".into());
                    }
                    expected[src].push(key);
                } else {
                    return Err("nonincident wave face".into());
                }
            }
            if values.len() + expected.iter().map(Vec::len).sum::<usize>() != keys.len() {
                return Err("extra producer row".into());
            }
            Ok(())
        };
        self.vote(prepare())?;
        let mut received = BTreeMap::new();
        self.exchange(phase, 0, out, |r, d| {
            for &key in &expected[r] {
                check_key(d, key)?;
                let row = d.floats::<N>()?;
                if !row.iter().all(|x| x.is_finite()) || received.insert(key, row).is_some() {
                    return Err("invalid wave face data".into());
                }
            }
            Ok(())
        })?;
        Ok(received)
    }
}
