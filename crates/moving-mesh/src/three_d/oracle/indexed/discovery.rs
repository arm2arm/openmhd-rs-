//! Periodic site discovery from rank-local coordinates. Only permanent
//! IDs, ownership and a four-byte spatial tag per site are global here.
//! The ordered, complete geometry builder remains the comparison oracle.
mod trajectory;
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use mhd_parallel::layout::Layout;
use std::collections::BTreeSet;
pub use trajectory::OwnedKineticIndex3;

const DIRECTORY: u64 = 0x4d33534954450001;
const HALO: u64 = 0x4d33534954450002;
type Wire<T> = std::result::Result<T, String>;
/// Lookup in global ordinal order. The public site interface accepts
/// explicit pairs. A drift or a new window already owns the two columns.
#[derive(Clone, Copy)]
enum Directory<'a> {
    Pairs(&'a [(CellId, usize)]),
    Drift(&'a [Generator3], &'a [usize]),
    Accepted(&'a [CellGeometry3], &'a [usize]),
}

impl Directory<'_> {
    fn len(self) -> usize {
        match self {
            Self::Pairs(p) => p.len(),
            Self::Drift(g, _) => g.len(),
            Self::Accepted(c, _) => c.len(),
        }
    }
    fn aligned(self) -> bool {
        match self {
            Self::Pairs(_) => true,
            Self::Drift(_, ranks) | Self::Accepted(_, ranks) => ranks.len() == self.len(),
        }
    }
    fn owner(self, i: usize) -> usize {
        match self {
            Self::Pairs(p) => p[i].1,
            Self::Drift(_, ranks) | Self::Accepted(_, ranks) => ranks[i],
        }
    }
    fn id(self, i: usize) -> CellId {
        match self {
            Self::Pairs(p) => p[i].0,
            Self::Drift(g, _) => g[i].id,
            Self::Accepted(c, _) => c[i].generator.id,
        }
    }
    fn rows(self) -> impl Iterator<Item = (CellId, usize)> {
        (0..self.len()).map(move |i| (self.id(i), self.owner(i)))
    }
}

/// The periodic candidate set in the original stable-ID order.
/// Includes every local site and a conservative set of remote sites.
/// A caller must redistribute after a change of position, winding or cut.
pub struct PeriodicSitePatch3 {
    sites: Vec<(usize, Generator3)>,
    size: usize,
    rounds: usize,
    radius_squared: D,
    generation: [u8; 32],
}

impl PeriodicSitePatch3 {
    /// Global ordinal and generator in the original wrapped chart.
    pub fn sites(&self) -> &[(usize, Generator3)] {
        &self.sites
    }
    pub fn bins_per_axis(&self) -> usize {
        self.size
    }
    pub fn directory_rounds(&self) -> usize {
        self.rounds
    }
}

fn agree<T>(layout: &impl Layout, value: Wire<T>) -> Wire<T> {
    layout.agree(&[u8::from(value.is_ok())])?;
    value
}

fn mesh<T>(v: Result<T>) -> Wire<T> {
    v.map_err(|e| e.to_string())
}

fn generation(domain: Domain3, key: &[u8; 32], dir: Directory<'_>) -> [u8; 32] {
    let mut b = Encoder::new();
    b.u64(DIRECTORY);
    b.bytes(key);
    b.floats(&domain.anchor);
    b.floats(&domain.width);
    mhd_io::digest_rows(&[&b.finish()], dir.rows(), |b, (id, r)| {
        b.u64(id.entity().namespace());
        b.u64(id.entity().counter());
        b.usize(r);
    })
}

fn valid_local(
    domain: Domain3,
    dir: Directory<'_>,
    local: &[Generator3],
    rank: usize,
    n: usize,
) -> Wire<()> {
    if domain.boundary != Boundary3::Periodic
        || !dir.aligned()
        || dir.len() == 0
        || dir.len() > HalfSpaceOracle3::MAX_INDEXED_GENERATORS
        || rank >= n
        || (1..dir.len()).any(|i| dir.id(i - 1) >= dir.id(i))
        || (0..dir.len()).any(|i| dir.owner(i) >= n)
        || dir
            .rows()
            .filter(|(_, r)| *r == rank)
            .map(|p| p.0)
            .ne(local.iter().map(|g| g.id))
    {
        return Err("invalid periodic site ownership".into());
    }
    if !local.is_empty() {
        mesh(checked_inputs(
            domain,
            local,
            HalfSpaceOracle3::MAX_INDEXED_GENERATORS,
        ))?;
    }
    Ok(())
}

struct Grid {
    size: i64,
    width: [D; 3],
    edges: [Vec<D>; 3],
    diagonal: D,
}

impl Grid {
    fn new(domain: Domain3, size: i64) -> Result<Self> {
        let width = domain.width.map(D::from_f64);
        let edges = [
            edges(domain.anchor[0], &width[0], size)?,
            edges(domain.anchor[1], &width[1], size)?,
            edges(domain.anchor[2], &width[2], size)?,
        ];
        let scale = D::dyadic(1, 2 * size.trailing_zeros() as u8);
        let diagonal = exact_dot(&width, &width)?.mul(&scale)?;
        Ok(Self {
            size,
            width,
            edges,
            diagonal,
        })
    }

    /// A tag stores a bin ordinal and a rounded-up bound on squared
    /// distance to its farthest corner. All comparisons are exact.
    fn tag(&self, site: &Generator3) -> Result<i32> {
        let p = site.position.map(D::from_f64);
        let a = [
            interval(&self.edges[0], &p[0])? as i64,
            interval(&self.edges[1], &p[1])? as i64,
            interval(&self.edges[2], &p[2])? as i64,
        ];
        let limit = corner_radius(&p, a, &self.edges)?;
        let (mut lo, mut hi) = (0, 256);
        while hi - lo > 1 {
            let mid = (hi + lo) / 2;
            if self.diagonal.mul(&D::dyadic(mid, 8))?.cmp(&limit)? == Ordering::Less {
                lo = mid
            } else {
                hi = mid
            }
        }
        Ok((flatten(a, self.size) as i32) * 256 + hi as i32 - 1)
    }

    fn announce(&self, epoch: &[u8; 32], rank: usize, local: &[Generator3]) -> Wire<Vec<u8>> {
        let mut b = Encoder::new();
        let mut identity = Encoder::new();
        b.bytes(epoch);
        b.usize(rank);
        b.u64(self.size as u64);
        for g in local {
            b.i32(mesh(self.tag(g))?);
            encode_site(&mut identity, g);
        }
        b.bytes(&digest(&[&identity.finish()]));
        Ok(seal(DIRECTORY, &b.finish()))
    }

    fn decode(
        &self,
        epoch: &[u8; 32],
        dir: Directory<'_>,
        packets: &[Vec<u8>],
    ) -> Wire<Option<Cover>> {
        let mut blocks = Vec::new();
        for (src, packet) in packets.iter().enumerate() {
            let mut r = Decoder::new(unseal(packet, DIRECTORY)?);
            if r.bytes()? != epoch || r.usize()? != src || r.u64()? != self.size as u64 {
                return Err("wrong periodic site generation, rank or scale".into());
            }
            blocks.push(r);
        }
        let count = self.size.pow(3) as usize;
        let mut bins = vec![Vec::new(); count];
        let mut best = vec![257; count];
        let mut tags = Vec::with_capacity(dir.len());
        for (i, (_, rank)) in dir.rows().enumerate() {
            let tag = blocks.get_mut(rank).ok_or("missing site owner")?.i32()?;
            if tag < 0 || tag as usize / 256 >= count {
                return Err("invalid periodic bin".into());
            }
            let b = tag as usize / 256;
            bins[b].push(i);
            best[b] = best[b].min((tag % 256 + 1) as u64);
            tags.push(tag);
        }
        for mut r in blocks {
            if r.bytes()?.len() != 32 {
                return Err("missing owner digest".into());
            }
            r.finish()?;
        }
        let worst = *best.iter().max().ok_or("empty periodic cover")?;
        if worst > 256 {
            return Ok(None);
        }
        // Every point of the torus is within R of a witness in its bin.
        // A bisector farther than R cannot even touch a Voronoi vertex.
        // Keep equality, including periodic images and nonfacet contacts.
        let radius_squared = mesh(self.diagonal.mul(&D::dyadic(worst, 8)))?;
        let limit = mesh(self.diagonal.mul(&D::dyadic(worst, 6)))?;
        let offsets = mesh(candidate_offsets(
            self.size,
            &self.width,
            &limit,
            MAX_CANDIDATE_IMAGES,
        ))?;
        let key = digest(&packets.iter().map(Vec::as_slice).collect::<Vec<_>>());
        Ok(Some(Cover {
            bins,
            tags,
            offsets,
            radius_squared,
            key,
        }))
    }
}

fn encode_site(w: &mut Encoder, g: &Generator3) {
    w.floats(&g.position);
    for k in g.winding.0 {
        w.u64(k as u64)
    }
}

struct Cover {
    bins: Vec<Vec<usize>>,
    tags: Vec<i32>,
    offsets: Vec<[i64; 3]>,
    radius_squared: D,
    key: [u8; 32],
}

struct Routes {
    send: Vec<Vec<usize>>,
    receive: Vec<Vec<usize>>,
}

impl Cover {
    fn routes(&self, dir: Directory<'_>, rank: usize, n: usize, size: i64) -> Routes {
        let mut send = vec![Vec::new(); n];
        let mut receive = vec![Vec::new(); n];
        let mut needed = vec![false; self.bins.len()];
        for (bin, here) in self.bins.iter().enumerate() {
            if !here.iter().any(|&i| dir.owner(i) == rank) {
                continue;
            }
            let b = bin as i64;
            let xyz = [b / size / size, (b / size) % size, b % size];
            let mut peers = BTreeSet::new();
            for delta in &self.offsets {
                let target = std::array::from_fn(|k| (xyz[k] + delta[k]).rem_euclid(size));
                let j = flatten(target, size);
                needed[j] = true;
                for &i in &self.bins[j] {
                    let other = dir.owner(i);
                    if other != rank {
                        peers.insert(other);
                    }
                }
            }
            // Offsets are symmetric. A peer in a requested bin needs
            // this bin too. Send each real generator at most once.
            for peer in peers {
                send[peer].extend(here.iter().copied().filter(|&i| dir.owner(i) == rank));
            }
        }
        for (i, (_, r)) in dir.rows().enumerate() {
            if r != rank && needed[self.tags[i] as usize / 256] {
                receive[r].push(i)
            }
        }
        for rows in &mut send {
            rows.sort_unstable()
        }
        Routes { send, receive }
    }

    fn outgoing(
        &self,
        rank: usize,
        dir: Directory<'_>,
        local: &[Generator3],
        routes: &Routes,
    ) -> Wire<Vec<Vec<u8>>> {
        routes
            .send
            .iter()
            .enumerate()
            .map(|(dest, ordinals)| {
                if ordinals.is_empty() {
                    return Ok(Vec::new());
                }
                let mut w = Encoder::new();
                w.bytes(&self.key);
                w.usize(rank);
                w.usize(dest);
                for &i in ordinals {
                    let row = local
                        .binary_search_by_key(&dir.id(i), |g| g.id)
                        .map_err(|_| "missing local site")?;
                    w.usize(i);
                    encode_site(&mut w, &local[row]);
                }
                Ok(seal(HALO, &w.finish()))
            })
            .collect()
    }
}

struct Cut<'a> {
    domain: Domain3,
    dir: Directory<'a>,
    rank: usize,
    local: &'a [Generator3],
}

impl Cut<'_> {
    fn collect(
        &self,
        grid: &Grid,
        cover: &Cover,
        routes: &Routes,
        packets: &[Vec<u8>],
    ) -> Wire<Vec<(usize, Generator3)>> {
        if packets.len() != routes.receive.len() {
            return Err("missing periodic peer".into());
        }
        let mut records: Vec<_> = self
            .dir
            .rows()
            .enumerate()
            .filter_map(|(i, (_, r))| (r == self.rank).then_some(i))
            .zip(self.local.iter().copied())
            .collect();
        for (src, (packet, expected)) in packets.iter().zip(&routes.receive).enumerate() {
            if expected.is_empty() {
                if !packet.is_empty() {
                    return Err("unexpected site block".into());
                }
                continue;
            }
            let mut r = Decoder::new(unseal(packet, HALO)?);
            if r.bytes()? != cover.key || r.usize()? != src || r.usize()? != self.rank {
                return Err("wrong periodic site route or generation".into());
            }
            for &i in expected {
                if r.usize()? != i {
                    return Err("incorrect periodic site order".into());
                }
                records.push((
                    i,
                    Generator3 {
                        id: self.dir.id(i),
                        position: r.floats()?,
                        winding: Image3([r.u64()? as i64, r.u64()? as i64, r.u64()? as i64]),
                    },
                ));
            }
            r.finish()?;
        }
        records.sort_unstable_by_key(|r| r.0);
        if !records.is_empty() {
            let sites: Vec<_> = records.iter().map(|r| r.1).collect();
            mesh(checked_inputs(
                self.domain,
                &sites,
                HalfSpaceOracle3::MAX_INDEXED_GENERATORS,
            ))?;
            for &(i, ref g) in &records {
                if mesh(grid.tag(g))? != cover.tags[i] {
                    return Err("coordinate disagrees with site directory".into());
                }
            }
        }
        Ok(records)
    }
}

impl HalfSpaceOracle3 {
    /// Discover a conservative set of periodic sites using only local
    /// generator coordinates. The shared directory and the local subset
    /// must both be in increasing persistent ID order. Use a fresh epoch
    /// for each rebuild. Collective, including on idle ranks.
    ///
    /// The result is a search input for this static geometry only. It is
    /// insufficient evidence for a finite trajectory or a further fit ring.
    pub fn discover_periodic_sites(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[Generator3],
        layout: &impl Layout,
    ) -> Wire<PeriodicSitePatch3> {
        Self::discover(
            domain,
            epoch,
            Directory::Pairs(directory),
            local,
            layout,
            false,
        )
    }

    /// Build the exact index in the original global bins. Empty bins in
    /// this view must not trigger recomputation of a *local* cover.
    pub(in crate::three_d::oracle) fn distributed_index(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[Generator3],
        layout: &impl Layout,
    ) -> Wire<(IndexedPeriodicFaces3, [u8; 32])> {
        Self::index_by_order(
            domain,
            epoch,
            Directory::Pairs(directory),
            local,
            layout,
            true,
        )
    }

    pub(in crate::three_d::oracle) fn narrow_index(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[Generator3],
        layout: &impl Layout,
    ) -> Wire<(IndexedPeriodicFaces3, [u8; 32])> {
        Self::index_by_order(
            domain,
            epoch,
            Directory::Pairs(directory),
            local,
            layout,
            false,
        )
    }

    pub(in crate::three_d::oracle) fn drift_index(
        domain: Domain3,
        epoch: [u8; 32],
        sites: &[Generator3],
        owners: &[usize],
        local: &[Generator3],
        layout: &impl Layout,
        paired: bool,
    ) -> Wire<(IndexedPeriodicFaces3, [u8; 32])> {
        Self::index_by_order(
            domain,
            epoch,
            Directory::Drift(sites, owners),
            local,
            layout,
            paired,
        )
    }

    fn index_by_order(
        domain: Domain3,
        epoch: [u8; 32],
        directory: Directory<'_>,
        local: &[Generator3],
        layout: &impl Layout,
        paired: bool,
    ) -> Wire<(IndexedPeriodicFaces3, [u8; 32])> {
        let key = if paired {
            epoch
        } else {
            digest(&[b"narrow-periodic-replay-v1", &epoch])
        };
        let patch = Self::discover(domain, key, directory, local, layout, paired)?;
        let generation = patch.generation;
        let mut cloud = agree(layout, mesh(patch.into_index(domain, directory.len())))?;
        if !paired {
            cloud.bins.order.as_mut().expect("distributed order").probe = true;
        }
        Ok((cloud, generation))
    }

    fn discover(
        domain: Domain3,
        epoch: [u8; 32],
        directory: Directory<'_>,
        local: &[Generator3],
        layout: &impl Layout,
        paired: bool,
    ) -> Wire<PeriodicSitePatch3> {
        let (grid, mut cover, rounds) =
            Self::occupied_cover(domain, epoch, directory, local, layout, paired)?;
        let rank = layout.rank();
        let n = layout.ranks().get();
        let size = grid.size;
        let cut = Cut {
            domain,
            dir: directory,
            rank,
            local,
        };
        if paired {
            // Both owner clips are replayed on an incident rank. The
            // opposite generator lies within 2R of an owned site, and
            // its active bisectors within a further 2R. Route out to
            // 4R, including ties. The clip itself still uses only 2R.
            let offsets = || {
                let limit = cover.radius_squared.mul(&D::dyadic(16, 0))?;
                candidate_offsets(size, &grid.width, &limit, MAX_CANDIDATE_IMAGES)
            };
            cover.offsets = agree(layout, mesh(offsets()))?;
        }
        let routes = cover.routes(directory, rank, n, size);
        let send = agree(layout, cover.outgoing(rank, directory, local, &routes))?;
        let received = layout.peer_messages(&send)?;
        drop(send);
        let sites = agree(layout, cut.collect(&grid, &cover, &routes, &received))?;
        Ok(PeriodicSitePatch3 {
            sites,
            size: size as usize,
            rounds,
            radius_squared: cover.radius_squared,
            generation: cover.key,
        })
    }

    fn occupied_cover(
        domain: Domain3,
        epoch: [u8; 32],
        directory: Directory<'_>,
        local: &[Generator3],
        layout: &impl Layout,
        paired: bool,
    ) -> Wire<(Grid, Cover, usize)> {
        let rank = layout.rank();
        let n = layout.ranks().get();
        agree(layout, valid_local(domain, directory, local, rank, n))?;
        let mut key = generation(domain, &epoch, directory);
        if paired {
            key = digest(&[b"paired-periodic-clips-v1", &key]);
        }
        layout.agree(&key)?;
        let mut size = 1_i64;
        while (2 * size).pow(3) <= directory.len() as i64 {
            size *= 2
        }
        let mut rounds = 0;
        let ranks: Vec<_> = (0..n).collect();
        loop {
            rounds += 1;
            let grid = agree(layout, mesh(Grid::new(domain, size)))?;
            let packet = agree(layout, grid.announce(&key, rank, local))?;
            let packets = layout.packets(&ranks, |src| {
                if src != rank {
                    return Err("foreign periodic announcement".into());
                }
                Ok(packet.clone())
            })?;
            let value = agree(
                layout,
                if packets.len() == n && packets[rank] == packet {
                    grid.decode(&key, directory, &packets)
                } else {
                    Err("inconsistent periodic announcement".into())
                },
            )?;
            layout.agree(&[u8::from(value.is_some())])?;
            let Some(cover) = value else {
                if size == 1 {
                    return Err("no occupied periodic cover".into());
                }
                size /= 2;
                continue;
            };
            layout.agree(&cover.key)?;
            return Ok((grid, cover, rounds));
        }
    }
}

impl PeriodicSitePatch3 {
    fn into_index(self, domain: Domain3, total: usize) -> Result<IndexedPeriodicFaces3> {
        let size = self.size as i64;
        let grid = Grid::new(domain, size)?;
        let (global, sites): (Vec<_>, Vec<_>) = self.sites.into_iter().unzip();
        let points: Vec<_> = sites.iter().map(|g| g.position.map(D::from_f64)).collect();
        let mut owners = vec![Vec::new(); self.size.pow(3)];
        let mut addresses = Vec::with_capacity(points.len());
        for (i, p) in points.iter().enumerate() {
            let address = [
                interval(&grid.edges[0], &p[0])? as i64,
                interval(&grid.edges[1], &p[1])? as i64,
                interval(&grid.edges[2], &p[2])? as i64,
            ];
            owners[flatten(address, size)].push(i);
            addresses.push(address);
        }
        let limit = self.radius_squared.mul(&D::dyadic(4, 0))?;
        let bins = PeriodicBins {
            order: Some(SiteOrder {
                global,
                total,
                probe: false,
            }),
            size,
            owners,
            addresses,
            points,
            offsets: candidate_offsets(size, &grid.width, &limit, MAX_CANDIDATE_IMAGES)?,
            twice_radius_squared: self.radius_squared.add(&self.radius_squared)?,
            radius_squared: self.radius_squared,
        };
        Ok(IndexedPeriodicFaces3 {
            sites,
            domain,
            width: grid.width,
            length: domain.width.into_iter().fold(0.0, f64::max),
            bins,
            last_left_owner: None,
        })
    }
}

#[cfg(test)]
mod tests;
