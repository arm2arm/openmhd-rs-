//! Shared upper octree, curve-contiguous ownership and direct migration.
use super::Result;
use crate::{ComovingParticle, EntityId, ParticleId, Vec3, mesh::joined};
use mhd_parallel::{
    partition::{KEY_BITS, hilbert_key},
    reduction::Reductions,
};
use rayon::prelude::*;
use std::ops::Range;

/// Substep levels with their own work estimate. Deeper levels share the last.
pub(super) const LEVELS: usize = 8;

/// Fixed work per particle and walk outside the tree walk, in walk units.
const BASE_COST: i64 = 400;

/// One owned particle. `cost` holds its measured work in the last walk of each
/// level, see `compact`. It sets the rank boundaries for the next such walk.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Body {
    pub key: u64,
    pub p: ComovingParticle,
    pub bin: u8,
    pub cost: [u16; LEVELS],
}

const WORDS: usize = 14;

/// The upper half of an `f32`: any work to better than 1%.
pub(super) fn compact(work: f64) -> u16 {
    ((work as f32).to_bits() >> 16) as u16
}

fn work(cost: u16) -> i64 {
    f32::from_bits(u32::from(cost) << 16) as i64
}

impl Body {
    pub fn new(p: ComovingParticle, length: f64) -> Self {
        Self {
            key: locate(p.position, length),
            p,
            bin: 0,
            cost: [0; LEVELS],
        }
    }

    /// Work in the last walk of each level.
    pub fn works(&self) -> [f64; LEVELS] {
        self.cost.map(|c| work(c) as f64)
    }

    fn write(&self, out: &mut Vec<u8>) {
        let id = self.p.id.entity();
        let [x, y, z] = self.p.position.map(f64::to_bits);
        let [u, v, w] = self.p.canonical_momentum.map(f64::to_bits);
        let pack = |c: &[u16]| c.iter().fold(0, |w, &c| (w << 16) | u64::from(c));
        let (low, high) = self.cost.split_at(LEVELS / 2);
        for word in [
            self.key,
            id.namespace(),
            id.counter(),
            self.p.mass.to_bits(),
            x,
            y,
            z,
            u,
            v,
            w,
            pack(low),
            pack(high),
            u64::from(self.bin),
            !self.key,
        ] {
            out.extend_from_slice(&word.to_le_bytes());
        }
    }

    fn read(bytes: &[u8]) -> Result<Self> {
        let word = |i: usize| u64::from_le_bytes(std::array::from_fn(|k| bytes[8 * i + k]));
        let float = |i| f64::from_bits(word(i));
        if word(13) != !word(0) {
            return Err("damaged particle record".into());
        }
        let p = ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(word(1), word(2))),
            float(3),
            [float(4), float(5), float(6)],
            [float(7), float(8), float(9)],
        )
        .map_err(super::text)?;
        Ok(Self {
            key: word(0),
            p,
            bin: word(12) as u8,
            cost: std::array::from_fn(|k| (word(10 + k / 4) >> (48 - 16 * (k % 4))) as u16),
        })
    }
}

/// Curve key from the midpoint comparisons of the serial octree. A rounded
/// integer grid could put a particle on the other side of an octant face.
pub(super) fn locate(position: Vec3, length: f64) -> u64 {
    hilbert_key(position.map(|x| {
        let (mut mid, mut width, mut cell) = (0.5 * length, length, 0);
        for _ in 0..KEY_BITS {
            let up = x >= mid;
            cell = (cell << 1) | u64::from(up);
            mid += if up { 0.25 * width } else { -0.25 * width };
            width *= 0.5;
        }
        cell
    }))
}

pub(super) struct Top {
    pub parent: Option<usize>,
    /// In the octant order of the serial tree.
    pub children: Vec<usize>,
    pub mid: Vec3,
    pub width: f64,
    pub depth: u32,
    corner: [u64; 3],
    keys: Range<u64>,
    pub count: u64,
    /// Curve-contiguous cells below this node.
    pub cells: Range<usize>,
}

/// The upper tree is identical on all ranks. Ownership is one run of cells.
pub(super) struct Domain {
    pub tops: Vec<Top>,
    /// Upper-tree index of each cell, in curve order.
    pub cells: Vec<usize>,
    pub owned: Vec<Range<usize>>,
    /// First local body of each owned cell, and the end.
    pub starts: Vec<usize>,
    pub moved: usize,
}

/// Bound on particles per cell. Use the global count only: the tree must not
/// change with the number of ranks.
fn cell_limit(total: u64) -> u64 {
    (total / 8192).clamp(32, 2048)
}

fn below(bodies: &[Body], key: u64) -> usize {
    bodies.partition_point(|b| b.key < key)
}

fn sort(bodies: &mut [Body]) {
    // IDs are unique, so an unstable sort still has only one result.
    let order = |b: &Body| (b.key, b.p.id);
    if mhd_parallel::team_size() > 1 {
        bodies.par_sort_unstable_by_key(order);
    } else {
        bodies.sort_unstable_by_key(order);
    }
}

fn refine(l: &impl Reductions, bodies: &[Body], length: f64, total: u64) -> Result<Vec<Top>> {
    let limit = cell_limit(total);
    let mut tops = vec![Top {
        parent: None,
        children: Vec::new(),
        mid: [0.5 * length; 3],
        width: length,
        depth: 0,
        corner: [0; 3],
        keys: 0..1 << (3 * KEY_BITS),
        count: total,
        cells: 0..0,
    }];
    let mut front = if total > limit { vec![0] } else { Vec::new() };
    while !front.is_empty() {
        let mut next = Vec::with_capacity(8 * front.len());
        for &i in &front {
            let t = &tops[i];
            let low = KEY_BITS - t.depth - 1;
            for slot in 0..8usize {
                let bit = |k: usize| (slot >> k) & 1;
                let corner = std::array::from_fn(|k| t.corner[k] | ((bit(k) as u64) << low));
                let first = hilbert_key(corner) >> (3 * low) << (3 * low);
                next.push(Top {
                    parent: Some(i),
                    children: Vec::new(),
                    mid: std::array::from_fn(|k| {
                        t.mid[k]
                            + if bit(k) == 0 {
                                -0.25 * t.width
                            } else {
                                0.25 * t.width
                            }
                    }),
                    width: 0.5 * t.width,
                    depth: t.depth + 1,
                    corner,
                    keys: first..first + (1 << (3 * low)),
                    count: 0,
                    cells: 0..0,
                });
            }
        }
        let mut counts = l.with_local_team(|| {
            mhd_parallel::map(next.len(), |j| {
                (below(bodies, next[j].keys.end) - below(bodies, next[j].keys.start)) as i64
            })
        })?;
        l.sum_slice(&mut counts);
        // Like the serial tree, never split particles at one position.
        let single: Vec<_> = (0..front.len())
            .filter(|&i| counts[8 * i..8 * i + 8].iter().filter(|&&n| n > 0).count() == 1)
            .collect();
        let mut extent = vec![f64::NEG_INFINITY; 6 * single.len()];
        for (row, &i) in extent.as_chunks_mut::<6>().0.iter_mut().zip(&single) {
            let keys = &tops[front[i]].keys;
            for b in &bodies[below(bodies, keys.start)..below(bodies, keys.end)] {
                for (k, x) in b.p.position.into_iter().enumerate() {
                    row[k] = row[k].max(x);
                    row[k + 3] = row[k + 3].max(-x);
                }
            }
        }
        l.max_slice(&mut extent);
        for (row, &i) in extent.as_chunks::<6>().0.iter().zip(&single) {
            if (0..3).all(|k| row[k] == -row[k + 3]) {
                counts[8 * i..8 * i + 8].fill(0);
            }
        }
        front.clear();
        for (mut t, n) in next.into_iter().zip(counts) {
            if n == 0 {
                continue;
            }
            t.count = n as u64;
            let id = tops.len();
            if t.count > limit && t.depth < KEY_BITS - 1 {
                front.push(id);
            }
            if let Some(p) = t.parent {
                tops[p].children.push(id);
            }
            tops.push(t);
        }
    }
    Ok(tops)
}

/// Midpoint rule of `mhd_parallel::partition` on summed cell costs.
fn cut(costs: &[i64], ranks: usize) -> Vec<Range<usize>> {
    let total: u128 = costs.iter().map(|&w| w as u128).sum();
    let mut owned = Vec::with_capacity(ranks);
    let (mut before, mut i) = (0u128, 0);
    for r in 0..ranks {
        let first = i;
        while i < costs.len() {
            let w = costs[i] as u128;
            let owner = (2 * before + w) * ranks as u128 / (2 * total);
            if owner as usize > r {
                break;
            }
            before += w;
            i += 1;
        }
        owned.push(first..i);
    }
    owned
}

/// Fixed charge per particle for a cut. In a substep most particles are idle.
/// A quarter of the mean work keeps a rank below five times the mean count and
/// costs at most a quarter in balance.
fn charge(work: i64, total: u64, level: usize) -> i64 {
    if level == 0 {
        BASE_COST
    } else {
        BASE_COST.max(work / (4 * total as i64))
    }
}

/// Sort, refine, cut by the cost of a level and migrate. The result on each
/// rank is one slice of the global (key, ID) order.
pub(super) fn decompose(
    l: &impl Reductions,
    mut bodies: Vec<Body>,
    length: f64,
    total: u64,
    level: usize,
) -> Result<(Domain, Vec<Body>)> {
    let (rank, ranks) = (l.rank(), l.ranks().get());
    bodies = l.with_local_team(|| {
        sort(&mut bodies);
        bodies
    })?;
    let mut tops = refine(l, &bodies, length, total)?;
    let mut cells: Vec<_> = (0..tops.len())
        .filter(|&i| tops[i].children.is_empty())
        .collect();
    cells.sort_unstable_by_key(|&i| tops[i].keys.start);
    let firsts: Vec<_> = cells.iter().map(|&i| tops[i].keys.start).collect();
    for t in &mut tops {
        let at = |key| firsts.partition_point(|&k| k < key);
        t.cells = at(t.keys.start)..at(t.keys.end);
    }
    let ends: Vec<_> = l.with_local_team(|| {
        mhd_parallel::map(cells.len(), |c| below(&bodies, tops[cells[c]].keys.end))
    })?;
    let begin = |c: usize| if c == 0 { 0 } else { ends[c - 1] };
    let mut costs = l.with_local_team(|| {
        mhd_parallel::map(cells.len(), |c| {
            bodies[begin(c)..ends[c]]
                .iter()
                .map(|b| work(b.cost[level]))
                .sum::<i64>()
        })
    })?;
    l.sum_slice(&mut costs);
    let fixed = charge(costs.iter().sum(), total, level);
    for (cost, &t) in costs.iter_mut().zip(&cells) {
        *cost += fixed * tops[t].count as i64;
    }
    let owned = cut(&costs, ranks);

    let mut out = vec![Vec::new(); ranks];
    let span = |r: &Range<usize>| {
        begin(r.start)..if r.is_empty() {
            begin(r.start)
        } else {
            ends[r.end - 1]
        }
    };
    let mut moved = 0;
    for (r, run) in owned.iter().enumerate() {
        if r != rank {
            let part = &bodies[span(run)];
            moved += part.len();
            out[r].reserve_exact(8 * WORDS * part.len());
            for b in part {
                b.write(&mut out[r]);
            }
        }
    }
    let mut kept = bodies[span(&owned[rank])].to_vec();
    drop(bodies);
    let incoming = l.peer_messages(&out);
    drop(out);
    let run = owned[rank].clone();
    let expected: u64 = cells[run.clone()].iter().map(|&t| tops[t].count).sum();
    let bodies = joined(
        l,
        (|| {
            let stayed = kept.len();
            for bytes in incoming? {
                if bytes.len() % (8 * WORDS) != 0 {
                    return Err("invalid particle migration width".into());
                }
                for row in bytes.as_chunks::<{ 8 * WORDS }>().0 {
                    kept.push(Body::read(row)?);
                }
            }
            if kept.len() as u64 != expected {
                return Err("particle count changed in migration".into());
            }
            if kept.len() != stayed {
                kept = l.with_local_team(|| {
                    sort(&mut kept);
                    kept
                })?;
            }
            Ok(kept)
        })(),
    )?;
    let mut starts = Vec::with_capacity(run.len() + 1);
    starts.push(0);
    for &t in &cells[run] {
        let first = starts[starts.len() - 1];
        starts.push(first + tops[t].count as usize);
    }
    Ok((
        Domain {
            tops,
            cells,
            owned,
            starts,
            moved,
        },
        bodies,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cuts_cover_cells_once_in_curve_order() {
        for ranks in [1, 2, 3, 7, 20] {
            for costs in [vec![1; 11], vec![1, 1, 90, 1, 1], vec![5]] {
                let owned = cut(&costs, ranks);
                assert_eq!(owned.len(), ranks);
                let mut next = 0;
                for r in owned {
                    assert_eq!(r.start, next);
                    next = r.end;
                }
                assert_eq!(next, costs.len());
            }
        }
        assert_eq!(cut(&[1, 1, 1, 1], 2), [0..2, 2..4]);
    }

    #[test]
    fn records_keep_every_bit_and_reject_damage() {
        let p = ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(7, u64::MAX)),
            0.1,
            [0.3, -0.0, 0.7],
            [1e-300, -2.5, 3.],
        )
        .unwrap();
        let mut b = Body::new(p, 1.);
        (b.bin, b.cost) = (9, std::array::from_fn(|k| u16::MAX - k as u16));
        let mut bytes = Vec::new();
        b.write(&mut bytes);
        assert_eq!(bytes.len(), 8 * WORDS);
        assert_eq!(Body::read(&bytes).unwrap(), b);
        bytes[0] ^= 1;
        assert!(Body::read(&bytes).is_err());
    }

    #[test]
    fn stored_work_is_close_and_idle_particles_still_count() {
        assert_eq!(work(compact(0.)), 0);
        for x in [1., 7., 1234., 67_000., 3e6, 2e9] {
            let kept = work(compact(x)) as f64;
            assert!(kept <= x && kept > 0.99 * x, "{x} {kept}");
        }
        assert_eq!(charge(8_000_000, 100, 0), BASE_COST);
        assert_eq!(charge(8_000_000, 100, 3), 20_000);
        assert_eq!(charge(0, 100, 3), BASE_COST);
    }
}
