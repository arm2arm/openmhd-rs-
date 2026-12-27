//! Octrees below the owned cells, shared cell moments, and direct import of
//! the neighbouring cells within the short-range cutoff.
use super::{Result, cells::*, text};
use crate::{
    ComovingParticle, EntityId, ParticleId, Vec3,
    mesh::joined,
    split::tree::{Node, Tree, add_scaled, minimum_image, sub},
};
use mhd_core::dot;
use mhd_parallel::{peers::noted, reduction::Reductions};

/// One cell in tree order. The root is the last node.
pub(super) struct Grown {
    pub nodes: Vec<Node>,
    pub order: Vec<usize>,
    pub position: Vec<Vec3>,
    pub mass: Vec<f64>,
    pub bin: Vec<u8>,
}

impl Grown {
    fn new(particles: &[ComovingParticle], bins: &[u8], top: &Top, length: f64) -> Result<Self> {
        let (nodes, order) = Tree::grow(
            particles,
            bins,
            length,
            top.mid,
            top.width,
            top.depth as usize,
        )
        .map_err(text)?;
        Ok(Self {
            position: order.iter().map(|&i| particles[i].position).collect(),
            mass: order.iter().map(|&i| particles[i].mass).collect(),
            bin: order.iter().map(|&i| bins[i]).collect(),
            nodes,
            order,
        })
    }

    pub fn root(&self) -> usize {
        self.nodes.len() - 1
    }
}

pub(super) struct Forest {
    pub domain: Domain,
    /// Moments of every upper node, including cells of other ranks.
    pub upper: Vec<Node>,
    /// Below this bin all pair kick factors must vanish.
    pub first_bin: usize,
    /// Owned and imported cells. Missing cells are too distant or inactive.
    pub trees: Vec<Option<Grown>>,
    pub length: f64,
    pub imported: usize,
    pub sent: usize,
}

const MOMENTS: usize = 15;
const SOURCE: usize = 33;

/// Lower bound of all pair distances, with the slack of the walk.
pub(super) fn gap(a: &Node, b: &Node, r: Vec3, length: f64) -> f64 {
    dot(r, r).sqrt() - (a.radius + b.radius + 128. * f64::EPSILON * length)
}

fn share_moments(
    l: &impl Reductions,
    domain: &Domain,
    trees: &[Option<Grown>],
) -> Result<Vec<Node>> {
    let mut words = vec![0i64; MOMENTS * domain.cells.len()];
    for (row, tree) in words.as_chunks_mut::<MOMENTS>().0.iter_mut().zip(trees) {
        let Some(tree) = tree else { continue };
        let n = &tree.nodes[tree.root()];
        let floats = [n.mass, n.radius]
            .into_iter()
            .chain(n.center)
            .chain(n.second.into_iter().flatten());
        for (w, x) in row.iter_mut().zip(floats) {
            *w = x.to_bits() as i64;
        }
        row[14] = (i64::from(n.low) << 8) | i64::from(n.high);
    }
    l.sum_slice(&mut words);
    let mut cell = vec![usize::MAX; domain.tops.len()];
    for (c, &t) in domain.cells.iter().enumerate() {
        cell[t] = c;
    }
    let mut upper: Vec<Option<Node>> = (0..domain.tops.len()).map(|_| None).collect();
    // Children always follow their parent in the directory.
    for t in (0..domain.tops.len()).rev() {
        let top = &domain.tops[t];
        let members = 0..top.count as usize;
        if cell[t] != usize::MAX {
            let row = &words[MOMENTS * cell[t]..][..MOMENTS];
            let x = |i: usize| f64::from_bits(row[i] as u64);
            upper[t] = Some(Node {
                members,
                children: Vec::new(),
                mass: x(0),
                radius: x(1),
                center: [x(2), x(3), x(4)],
                second: std::array::from_fn(|i| std::array::from_fn(|k| x(5 + 3 * i + k))),
                low: (row[14] >> 8) as u8,
                high: row[14] as u8,
            });
            continue;
        }
        let parts: Vec<&Node> = top
            .children
            .iter()
            .filter_map(|&c| upper[c].as_ref())
            .collect();
        let origin = parts.first().ok_or("empty upper node")?.center;
        let (mut mass, mut center) = (0., [0.; 3]);
        for n in &parts {
            mass += n.mass;
            add_scaled(&mut center, n.mass, sub(n.center, origin));
        }
        let center = std::array::from_fn(|k| origin[k] + center[k] / mass);
        let mut second = [[0.; 3]; 3];
        for n in &parts {
            let d = sub(n.center, center);
            for (k, row) in second.iter_mut().enumerate() {
                add_scaled(row, 1., n.second[k]);
                add_scaled(row, n.mass * d[k], d);
            }
        }
        upper[t] = Some(Node {
            members,
            children: Vec::new(),
            center,
            radius: 0.,
            mass,
            second,
            low: parts.iter().map(|n| n.low).min().unwrap_or(0),
            high: parts.iter().map(|n| n.high).max().unwrap_or(0),
        });
    }
    let mut upper: Vec<Node> = upper
        .into_iter()
        .collect::<Option<_>>()
        .ok_or("incomplete upper tree")?;

    // The exact radius of the serial tree, from the owners of the members.
    let run = &domain.owned[l.rank()];
    let farthest = l.with_local_team(|| {
        mhd_parallel::map(run.len(), |i| {
            let mut rows = Vec::new();
            if let Some(tree) = &trees[run.start + i] {
                let mut at = domain.tops[domain.cells[run.start + i]].parent;
                while let Some(t) = at {
                    let square = tree.position.iter().fold(0.0_f64, |m, &x| {
                        let d = sub(x, upper[t].center);
                        m.max(dot(d, d))
                    });
                    rows.push((t, square));
                    at = domain.tops[t].parent;
                }
            }
            rows
        })
    })?;
    let mut squares = vec![0.; domain.tops.len()];
    for (t, s) in farthest.into_iter().flatten() {
        squares[t] = f64::max(squares[t], s);
    }
    l.max_slice(&mut squares);
    for (t, n) in upper.iter_mut().enumerate() {
        if cell[t] == usize::MAX {
            n.radius = squares[t].sqrt();
        }
    }
    Ok(upper)
}

impl Forest {
    /// Collective. `bodies` must be the slice returned with `domain`.
    pub fn new(
        l: &impl Reductions,
        domain: Domain,
        bodies: &[Body],
        length: f64,
        cutoff: f64,
        first_bin: usize,
    ) -> Result<Self> {
        let run = domain.owned[l.rank()].clone();
        let grown = l
            .with_local_team(|| {
                mhd_parallel::map_indexed(run.len(), std::num::NonZeroUsize::MIN, |i| {
                    let part = &bodies[domain.starts[i]..domain.starts[i + 1]];
                    let particles: Vec<_> = part.iter().map(|b| b.p).collect();
                    let bins: Vec<_> = part.iter().map(|b| b.bin).collect();
                    let top = &domain.tops[domain.cells[run.start + i]];
                    Grown::new(&particles, &bins, top, length)
                })
            })
            .and_then(|rows| rows.into_iter().collect::<Result<Vec<_>>>());
        let grown = joined(l, grown)?;
        let mut trees: Vec<Option<Grown>> = (0..domain.cells.len()).map(|_| None).collect();
        for (slot, tree) in trees[run.clone()].iter_mut().zip(grown) {
            *slot = Some(tree);
        }
        let upper = noted("tree moments", || share_moments(l, &domain, &trees))?;
        let mut forest = Self {
            domain,
            upper,
            first_bin,
            trees,
            length,
            imported: 0,
            sent: 0,
        };
        noted("tree import", || forest.import(l, bodies, cutoff))?;
        Ok(forest)
    }

    // A pair follows its faster member. Even a completely slow source is
    // needed by a fast target. Each upper node bounds all cells below it.
    fn active(&self, a: &Node, b: &Node) -> bool {
        usize::from(a.high.max(b.high)) >= self.first_bin
    }

    /// Marks cells with a possible active pair inside the cutoff, by the same tests on all
    /// ranks. Other ranks sent all of these, since they passed [`Self::readers`].
    pub(super) fn reached(&self, c: usize, cutoff: f64) -> Vec<bool> {
        let tops = &self.domain.tops;
        let near = |a: &Node, b: &Node| {
            if !self.active(a, b) {
                return false;
            }
            let r = minimum_image(a.center, b.center, self.length);
            gap(a, b, r, self.length) < cutoff
        };
        let home = self.domain.cells[c];
        let mut line = vec![home];
        while let Some(t) = tops[line[line.len() - 1]].parent {
            line.push(t);
        }
        let mut reached = vec![false; self.trees.len()];
        let mut stack = vec![0];
        while let Some(t) = stack.pop() {
            let node = &self.upper[t];
            if !near(&self.upper[home], node) {
                continue;
            }
            stack.extend(&tops[t].children);
            if tops[t].children.is_empty() {
                // The test of the owner of this cell. The sphere of a node may lie partly
                // outside of that of its parent, so the two tests can differ.
                let sent = line.iter().all(|&t| near(node, &self.upper[t]));
                reached[tops[t].cells.start] = sent;
            }
        }
        reached[c] = true;
        reached
    }

    /// Other ranks owning a cell with a possible pair inside the cutoff.
    fn readers(&self, c: usize, rank: usize, cutoff: f64) -> Vec<usize> {
        let owned = &self.domain.owned;
        let owner = |cell: usize| owned.partition_point(|r| r.end <= cell);
        let home = &self.upper[self.domain.cells[c]];
        let mut ranks = Vec::new();
        let mut stack = vec![0];
        while let Some(t) = stack.pop() {
            let top = &self.domain.tops[t];
            let (first, last) = (owner(top.cells.start), owner(top.cells.end - 1));
            if first == last && (first == rank || ranks.contains(&first)) {
                continue;
            }
            let node = &self.upper[t];
            if !self.active(home, node) {
                continue;
            }
            let r = minimum_image(home.center, node.center, self.length);
            if gap(home, node, r, self.length) >= cutoff {
                continue;
            }
            if top.children.is_empty() {
                ranks.push(first);
            } else {
                stack.extend(&top.children);
            }
        }
        ranks.sort_unstable();
        ranks
    }

    fn import(&mut self, l: &impl Reductions, bodies: &[Body], cutoff: f64) -> Result<()> {
        let rank = l.rank();
        let run = self.domain.owned[rank].clone();
        let readers = l.with_local_team(|| {
            mhd_parallel::map(run.len(), |i| self.readers(run.start + i, rank, cutoff))
        })?;
        let mut out = vec![Vec::new(); l.ranks().get()];
        for (i, ranks) in readers.iter().enumerate() {
            let part = &bodies[self.domain.starts[i]..self.domain.starts[i + 1]];
            for &r in ranks {
                out[r].extend_from_slice(&((run.start + i) as u64).to_le_bytes());
                for b in part {
                    for x in b.p.position.into_iter().chain([b.p.mass]) {
                        out[r].extend_from_slice(&x.to_bits().to_le_bytes());
                    }
                    out[r].push(b.bin);
                }
                self.sent += part.len();
            }
        }
        let incoming = l.peer_messages(&out);
        drop(out);
        let grown = (|| {
            let incoming = incoming?;
            let mut rows = Vec::new();
            for (source, bytes) in incoming.iter().enumerate() {
                let mut at = 0;
                while at < bytes.len() {
                    let head = bytes.get(at..at + 8).ok_or("short cell import")?;
                    let c = u64::from_le_bytes(head.try_into().map_err(|_| "cell import")?);
                    let c = usize::try_from(c).map_err(|_| "cell import")?;
                    if !self.domain.owned[source].contains(&c) {
                        return Err("cell import from the wrong rank".into());
                    }
                    at += 8;
                    let n = self.domain.tops[self.domain.cells[c]].count as usize;
                    rows.push((
                        c,
                        bytes.get(at..at + SOURCE * n).ok_or("short cell import")?,
                    ));
                    at += SOURCE * n;
                }
            }
            l.with_local_team(|| {
                mhd_parallel::map_indexed(rows.len(), std::num::NonZeroUsize::MIN, |i| {
                    let (c, bytes) = rows[i];
                    let mut bins = Vec::with_capacity(bytes.len() / SOURCE);
                    let mut particles = Vec::with_capacity(bytes.len() / SOURCE);
                    for row in bytes.as_chunks::<SOURCE>().0 {
                        let x =
                            |i: usize| f64::from_le_bytes(std::array::from_fn(|k| row[8 * i + k]));
                        bins.push(row[32]);
                        particles.push(
                            ComovingParticle::from_canonical_momentum(
                                ParticleId::new(EntityId::new(0, 0)),
                                x(3),
                                [x(0), x(1), x(2)],
                                [0.; 3],
                            )
                            .map_err(text)?,
                        );
                    }
                    let top = &self.domain.tops[self.domain.cells[c]];
                    Grown::new(&particles, &bins, top, self.length).map(|g| (c, g))
                })
            })?
            .into_iter()
            .collect::<Result<Vec<_>>>()
        })();
        for (c, g) in joined(l, grown)? {
            self.imported += g.mass.len();
            self.trees[c] = Some(g);
        }
        Ok(())
    }
}
