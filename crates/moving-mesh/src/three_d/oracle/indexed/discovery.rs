//! Periodic site discovery from rank-local coordinates. Only permanent
//! IDs, ownership and a four-byte spatial tag per site are global here.
//! The ordered, complete geometry builder remains the comparison oracle.
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use mhd_parallel::layout::Layout;
use std::collections::BTreeSet;

const DIRECTORY: u64 = 0x4d33534954450001;
const HALO: u64 = 0x4d33534954450002;
type Wire<T> = std::result::Result<T, String>;
type Directory = [(CellId, usize)];

/// The periodic candidate set in the original stable-ID order.
/// Includes every local site and a conservative set of remote sites.
/// A caller must redistribute after a change of position, winding or cut.
pub struct PeriodicSitePatch3 {
    sites: Vec<(usize, Generator3)>,
    size: usize,
    rounds: usize,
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

fn generation(domain: Domain3, key: &[u8; 32], dir: &Directory) -> [u8; 32] {
    let mut b = Encoder::new();
    b.u64(DIRECTORY);
    b.bytes(key);
    b.floats(&domain.anchor);
    b.floats(&domain.width);
    for &(id, r) in dir {
        b.u64(id.entity().namespace());
        b.u64(id.entity().counter());
        b.usize(r);
    }
    digest(&[&b.finish()])
}

fn valid_local(
    domain: Domain3,
    dir: &Directory,
    local: &[Generator3],
    rank: usize,
    n: usize,
) -> Wire<()> {
    if domain.boundary != Boundary3::Periodic
        || dir.is_empty()
        || dir.len() > HalfSpaceOracle3::MAX_INDEXED_GENERATORS
        || rank >= n
        || dir.windows(2).any(|p| p[0].0 >= p[1].0)
        || dir.iter().any(|&(_, r)| r >= n)
        || dir
            .iter()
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
        dir: &Directory,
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
        for (i, &(_, rank)) in dir.iter().enumerate() {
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
    key: [u8; 32],
}

struct Routes {
    send: Vec<Vec<usize>>,
    receive: Vec<Vec<usize>>,
}

impl Cover {
    fn routes(&self, dir: &Directory, rank: usize, n: usize, size: i64) -> Routes {
        let mut send = vec![Vec::new(); n];
        let mut receive = vec![Vec::new(); n];
        let mut needed = vec![false; self.bins.len()];
        for (bin, here) in self.bins.iter().enumerate() {
            if !here.iter().any(|&i| dir[i].1 == rank) {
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
                    let other = dir[i].1;
                    if other != rank {
                        peers.insert(other);
                    }
                }
            }
            // Offsets are symmetric. A peer in a requested bin needs
            // this bin too. Send each real generator at most once.
            for peer in peers {
                send[peer].extend(here.iter().copied().filter(|&i| dir[i].1 == rank));
            }
        }
        for (i, &(_, r)) in dir.iter().enumerate() {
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
        dir: &Directory,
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
                        .binary_search_by_key(&dir[i].0, |g| g.id)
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
    dir: &'a Directory,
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
            .iter()
            .enumerate()
            .filter_map(|(i, &(_, r))| (r == self.rank).then_some(i))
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
                        id: self.dir[i].0,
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
        let rank = layout.rank();
        let n = layout.ranks().get();
        agree(layout, valid_local(domain, directory, local, rank, n))?;
        let key = generation(domain, &epoch, directory);
        layout.agree(&key)?;
        let mut size = 1_i64;
        while (2 * size).pow(3) <= directory.len() as i64 {
            size *= 2
        }
        let mut rounds = 0;
        let ranks: Vec<_> = (0..n).collect();
        let cut = Cut {
            domain,
            dir: directory,
            rank,
            local,
        };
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
            let routes = cover.routes(directory, rank, n, size);
            let send = agree(layout, cover.outgoing(rank, directory, local, &routes))?;
            let received = layout.peer_messages(&send)?;
            drop(send);
            let sites = agree(layout, cut.collect(&grid, &cover, &routes, &received))?;
            return Ok(PeriodicSitePatch3 {
                sites,
                size: size as usize,
                rounds,
            });
        }
    }
}

#[cfg(test)]
mod tests;
