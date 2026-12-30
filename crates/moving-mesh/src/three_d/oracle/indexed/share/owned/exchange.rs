//! Rank boxes and sealed, generation-specific point-to-point subscriptions.
use super::*;
use galaxy_types::EntityId;
use mhd_io::{digest, digest_rows, seal, unseal};
use mhd_parallel::layout::Layout;
use mhd_parallel::peers::PeerLayout;

const HEADER: u64 = 0x5540;
pub(super) const SITES: u64 = 0x5541;
pub(super) const SIDES: u64 = 0x5542;
pub(super) const FACES: u64 = 0x5543;
pub(super) const METRICS: u64 = 0x5544;

fn write_id(w: &mut Encoder, id: CellId) {
    w.u64(id.entity().namespace());
    w.u64(id.entity().counter());
}

fn read_id(r: &mut Decoder<'_>) -> Wire<CellId> {
    Ok(CellId::new(EntityId::new(r.u64()?, r.u64()?)))
}

pub(super) fn write_site(w: &mut Encoder, g: &Generator3) {
    write_id(w, g.id);
    w.floats(&g.position);
    for a in g.winding.0 {
        w.u64(a as u64);
    }
}

pub(super) fn read_site(r: &mut Decoder<'_>) -> Wire<Generator3> {
    Ok(Generator3 {
        id: read_id(r)?,
        position: r.floats()?,
        winding: Image3([r.u64()? as i64, r.u64()? as i64, r.u64()? as i64]),
    })
}

/// Interval of the occupied arc on each axis. A reversed pair spans a seam.
/// Choosing the widest gap only affects efficiency, never inclusion.
struct Bounds([Vec3; 2]);
impl Bounds {
    fn new(domain: Domain3, sites: &[Generator3]) -> Self {
        let mut edges = [[0.; 3]; 2];
        for k in 0..3 {
            let mut x: Vec<_> = sites.iter().map(|g| g.position[k]).collect();
            x.sort_unstable_by(f64::total_cmp);
            let mut lo = x[0];
            let mut hi = x[x.len() - 1];
            let mut gap = domain.width[k] - (hi - lo);
            for p in x.windows(2) {
                if p[1] - p[0] > gap {
                    gap = p[1] - p[0];
                    [hi, lo] = [p[0], p[1]];
                }
            }
            edges[0][k] = lo;
            edges[1][k] = hi;
        }
        Self(edges)
    }

    fn wants(&self, domain: Domain3, g: &Generator3, reach: f64) -> bool {
        (0..3).all(|k| {
            let (lo, hi) = (self.0[0][k], self.0[1][k]);
            let (x, width) = (g.position[k], domain.width[k]);
            let low = (lo - reach).next_down();
            let high = (hi + reach).next_up();
            if hi < lo {
                x >= low || x <= high
            } else {
                (low <= x && x <= high)
                    || (x + width).next_up() >= low && (x + width).next_down() <= high
                    || (x - width).next_up() >= low && (x - width).next_down() <= high
            }
        })
    }
}

pub(super) struct Team {
    pub peers: Arc<dyn Peers>,
    layout: PeerLayout,
    pub rank: usize,
    pub total: usize,
    pub ranges: Vec<Range<usize>>,
    bounds: Vec<Option<Bounds>>,
    pub key: [u8; 32],
    pub domain: Domain3,
    pub generation: u64,
}

pub(super) fn collective<T>(peers: &dyn Peers, stage: &str, value: Wire<T>) -> Wire<T> {
    let mut bad = [if value.is_err() {
        (peers.rank() + 1) as f64
    } else {
        0.
    }];
    peers.most(&mut bad)?;
    if bad[0] != 0. {
        return Err(format!(
            "owned geometry {stage}, failing rank {}: {}",
            bad[0] as usize - 1,
            value
                .err()
                .unwrap_or_else(|| "peer rejected certificate".into())
        ));
    }
    value
}

impl Team {
    pub fn new(
        peers: Arc<dyn Peers>,
        domain: Domain3,
        generation: u64,
        local: &[Generator3],
    ) -> Wire<Self> {
        let layout = PeerLayout::new(peers.clone());
        let rank = peers.rank();
        let size = peers.size();
        let mut w = Encoder::new();
        w.u64(generation);
        w.floats(&domain.anchor);
        w.floats(&domain.width);
        let prefix = w.finish();
        let mut w = Encoder::new();
        w.bytes(&prefix);
        w.usize(rank);
        w.usize(local.len());
        if let (Some(first), Some(last)) = (local.first(), local.last()) {
            write_id(&mut w, first.id);
            write_id(&mut w, last.id);
            for x in Bounds::new(domain, local).0 {
                w.floats(&x);
            }
        }
        w.bytes(&digest_rows(&[], local, write_site));
        let header = seal(HEADER, &w.finish());
        let packets = layout.packets(&(0..size).collect::<Vec<_>>(), |_| Ok(header.clone()));
        let packets = collective(&*peers, "bounds", packets)?;
        let parse = || -> Wire<_> {
            if domain.boundary != Boundary3::Periodic
                || packets.len() != size
                || packets[rank] != header
            {
                return Err("inconsistent periodic bounds".into());
            }
            let mut total = 0usize;
            let mut last = None;
            let mut ranges = Vec::new();
            let mut bounds = Vec::new();
            for (r, packet) in packets.iter().enumerate() {
                let mut d = Decoder::new(unseal(packet, HEADER)?);
                if d.bytes()? != prefix || d.usize()? != r {
                    return Err("generation/domain mismatch".into());
                }
                let n = d.usize()?;
                let end = total.checked_add(n).ok_or("site count overflow")?;
                ranges.push(total..end);
                total = end;
                bounds.push(if n > 0 {
                    let first = read_id(&mut d)?;
                    if last.is_some_and(|id| id >= first) {
                        return Err("overlapping or unordered ID ranges".into());
                    }
                    last = Some(read_id(&mut d)?);
                    Some(Bounds([d.floats()?, d.floats()?]))
                } else {
                    None
                });
                if d.bytes()?.len() != 32 {
                    return Err("invalid generator digest".into());
                }
                d.finish()?;
            }
            if total == 0
                || total > HalfSpaceOracle3::MAX_INDEXED_GENERATORS
                || ranges.iter().any(|r| r.len() == total)
            {
                return Err(
                    "distributed path requires a nonempty split within the indexed limit".into(),
                );
            }
            text(checked_local(domain, local))?;
            Ok((total, ranges, bounds))
        };
        let (total, ranges, bounds) = collective(&*peers, "directory", parse())?;
        let key = digest(&packets.iter().map(Vec::as_slice).collect::<Vec<_>>());
        layout.agree(&key)?;
        Ok(Self {
            peers,
            layout,
            domain,
            generation,
            rank,
            total,
            ranges,
            bounds,
            key,
        })
    }

    pub fn agree<T>(&self, stage: &str, value: Wire<T>) -> Wire<T> {
        collective(&*self.peers, stage, value)
    }

    pub fn agree_radius(&self, radius: f64) -> Wire<()> {
        self.layout.agree(&radius.to_le_bytes())
    }

    pub fn send_to(&self, local: &[Generator3], reach: f64) -> Vec<Vec<usize>> {
        self.bounds
            .iter()
            .enumerate()
            .map(|(r, b)| {
                let Some(b) = b.as_ref().filter(|_| r != self.rank) else {
                    return Vec::new();
                };
                local
                    .iter()
                    .enumerate()
                    .filter(|(_, g)| b.wants(self.domain, g, reach))
                    .map(|(i, _)| i)
                    .collect()
            })
            .collect()
    }

    pub fn exchange(
        &self,
        phase: u64,
        stats: &mut OwnedGeometryStats3,
        out: Vec<Encoder>,
        mut accept: impl FnMut(usize, &mut Decoder<'_>, usize) -> Wire<()>,
    ) -> Wire<()> {
        let packets: Vec<_> = out
            .into_iter()
            .enumerate()
            .map(|(dest, w)| {
                let body = w.finish();
                if body.is_empty() {
                    return Vec::new();
                }
                let mut e = Encoder::new();
                e.bytes(&self.key);
                e.usize(stats.rounds);
                e.usize(self.rank);
                e.usize(dest);
                e.bytes(&body);
                seal(phase, &e.finish())
            })
            .collect();
        let incoming = self.agree("exchange", self.layout.peer_messages(&packets))?;
        let sent = packets.iter().map(Vec::len).sum::<usize>();
        let received = incoming.iter().map(Vec::len).sum::<usize>();
        if phase == SITES {
            stats.site_sent_bytes += sent;
            stats.site_received_bytes += received;
        }
        stats.sent_bytes += sent;
        stats.received_bytes += received;
        stats.peak_exchange_bytes = stats.peak_exchange_bytes.max(sent + received);
        drop(packets);
        let mut decode = || -> Wire<()> {
            if incoming.len() != self.peers.size() {
                return Err("missing peer".into());
            }
            for (src, p) in incoming.iter().enumerate() {
                let body = if p.is_empty() {
                    &[][..]
                } else {
                    let mut d = Decoder::new(unseal(p, phase)?);
                    if d.bytes()? != self.key
                        || d.usize()? != stats.rounds
                        || d.usize()? != src
                        || d.usize()? != self.rank
                    {
                        return Err("stale or misrouted packet".into());
                    }
                    let body = d.bytes()?;
                    d.finish()?;
                    body
                };
                let mut d = Decoder::new(body);
                accept(src, &mut d, body.len())?;
                d.finish()?;
            }
            Ok(())
        };
        self.agree("packet certificate", decode())
    }
}

fn checked_local(domain: Domain3, local: &[Generator3]) -> Result<()> {
    if !local.is_empty() {
        let sorted = checked_inputs(domain, local, HalfSpaceOracle3::MAX_INDEXED_GENERATORS)?;
        if sorted != local {
            return Err(GeometryError3::InvalidTopology(
                "unordered local generators",
            ));
        }
    }
    Ok(())
}
