//! The tree of the particles that the processes divide.
//!
//! All processes refine the cubes with many particles together, until every cube
//! holds few enough. These branches follow each other along the tree. Each process
//! gets a run of them with about the same work, receives their particles and
//! builds them. The branches do not depend on the number of processes, so
//! neither does the tree.
use super::{borrow, *};
use mhd_parallel::peers::exchange_sized;

/// Nodes with more particles than this one are divided by several threads.
const BIG: usize = 4096;
/// Most particles of a branch, unless there are very many of them.
pub(super) const TOP: usize = 1024;
/// Most branches times this number, roughly.
const BRANCHES: usize = 16_384;
/// Work for the fields at each particle.
const PARTICLE: u64 = 4;
const NONE: u32 = u32::MAX;

/// Nodes that follow each other. Their children count from the first one, and
/// so do the ranges of `children`.
#[derive(Default)]
pub(super) struct Run {
    pub(super) heads: Vec<Head>,
    pub(super) moments: Vec<Moments>,
    pub(super) children: Vec<u32>,
}

impl Run {
    /// Appends a node and returns its place.
    pub(super) fn push(&mut self, (mut head, moments): (Head, Moments), children: &[u32]) -> u32 {
        let before = self.children.len();
        self.children.extend(children);
        head.children = [before as u32, self.children.len() as u32];
        self.heads.push(head);
        self.moments.push(moments);
        self.heads.len() as u32 - 1
    }
}

#[derive(Clone, Copy)]
struct Cube {
    mid: Vec3,
    width: f64,
    depth: usize,
}

impl Cube {
    fn slot(&self, x: Vec3) -> usize {
        usize::from(x[0] >= self.mid[0])
            | (usize::from(x[1] >= self.mid[1]) << 1)
            | (usize::from(x[2] >= self.mid[2]) << 2)
    }
    fn part(&self, slot: usize) -> Self {
        let step = |k: usize| if slot & (1 << k) == 0 { -0.25 } else { 0.25 };
        Self {
            mid: from_fn(|k| self.mid[k] + step(k) * self.width),
            width: 0.5 * self.width,
            depth: self.depth + 1,
        }
    }
}

type Entry = ([f64; 4], u32);

fn position(entry: &Entry) -> Vec3 {
    [entry.0[0], entry.0[1], entry.0[2]]
}

/// Adds up the parts of a large node with several threads. The parts and their
/// order do not depend on the threads.
fn added<const N: usize>(
    entries: &[Entry],
    part: impl Fn(&[Entry]) -> [f64; N] + Sync + Send,
    join: impl Fn(&mut [f64; N], &[f64; N]),
) -> [f64; N] {
    if entries.len() <= BIG {
        return part(entries);
    }
    let parts: Vec<_> = entries.par_chunks(BIG).map(part).collect();
    let mut sum = parts[0];
    parts[1..].iter().for_each(|part| join(&mut sum, part));
    sum
}

/// Moments of a node, without its children. As [`Tree::build`], up to the last
/// digits of large nodes.
fn summary(entries: &[Entry], first: usize) -> Result<((Head, Moments), f64), Error> {
    let origin = position(&entries[0]);
    let part = |entries: &[Entry]| {
        let (mut mass, mut center) = (0., [0.; 3]);
        for entry in entries {
            let m = entry.0[3];
            mass += m;
            add_scaled(&mut center, m, sub(position(entry), origin));
        }
        [mass, center[0], center[1], center[2]]
    };
    let [mass, x, y, z] = added(entries, part, |sum, part| {
        (0..4).for_each(|k| sum[k] += part[k]);
    });
    positive(mass, "tree node mass")?;
    let center = [x, y, z];
    let center = finite_vector(from_fn(|k| origin[k] + center[k] / mass), "tree center")?;
    // The last number is the largest squared distance.
    let part = |entries: &[Entry]| {
        let mut second = [[0.; 3]; 3];
        let mut square = 0.0_f64;
        for entry in entries {
            let d = sub(position(entry), center);
            square = square.max(dot(d, d));
            for (row, x) in second.iter_mut().zip(d) {
                add_scaled(row, entry.0[3] * x, d);
            }
        }
        from_fn(|k| if k < 9 { second[k / 3][k % 3] } else { square })
    };
    let found: [f64; 10] = added(entries, part, |sum, part| {
        (0..9).for_each(|k| sum[k] += part[k]);
        sum[9] = sum[9].max(part[9]);
    });
    let square = found[9];
    let second: [[f64; 3]; 3] = from_fn(|i| from_fn(|j| found[3 * i + j]));
    if !square.is_finite() || second.iter().flatten().any(|x| !x.is_finite()) {
        return Err(Error::Nonrepresentable("tree node moments"));
    }
    let head = Head {
        center,
        radius: square.sqrt(),
        first: first as u32,
        count: entries.len() as u32,
        children: [0; 2],
    };
    Ok(((head, Moments { mass, second }), square))
}

/// Entries of a node, room for as many, and whether the entries are where they
/// belong in the end. Each level of the tree moves them from one place to the other.
struct Load<'a> {
    entries: &'a mut [Entry],
    spare: &'a mut [Entry],
    home: bool,
}

/// Moves the entries into octants, in their order, and returns the parts that are
/// not empty with their first entries and cubes.
fn divide<'a>(load: Load<'a>, mut first: usize, cube: &Cube) -> Vec<(Load<'a>, usize, Cube)> {
    let Load {
        mut entries,
        mut spare,
        home,
    } = load;
    let key = |entry: &Entry| cube.slot(position(entry));
    let count = |entries: &[Entry]| {
        let mut counts = [0; 8];
        entries.iter().for_each(|entry| counts[key(entry)] += 1);
        counts
    };
    let place = |entries: &[Entry], slots: [&mut [Entry]; 8]| {
        let mut next = [0; 8];
        for entry in entries {
            let slot = key(entry);
            slots[slot][next[slot]] = *entry;
            next[slot] += 1;
        }
    };
    let mut counts = [0; 8];
    let mut rest = &mut *spare;
    if entries.len() > BIG {
        let pieces: Vec<[usize; 8]> = entries.par_chunks(BIG).map(count).collect();
        let mut slots: Vec<[&mut [Entry]; 8]> = Vec::new();
        slots.resize_with(pieces.len(), Default::default);
        for (slot, all) in counts.iter_mut().enumerate() {
            for (slots, counts) in slots.iter_mut().zip(&pieces) {
                slots[slot] = take(&mut rest, counts[slot]);
                *all += counts[slot];
            }
        }
        let parts = entries.par_chunks(BIG).zip(slots);
        parts.for_each(|(entries, slots)| place(entries, slots));
    } else {
        counts = count(entries);
        place(entries, counts.map(|count| take(&mut rest, count)));
    }
    let mut parts = Vec::with_capacity(8);
    for (slot, count) in counts.into_iter().enumerate() {
        let part = Load {
            entries: take(&mut spare, count),
            spare: take(&mut entries, count),
            home: !home,
        };
        if count > 0 {
            parts.push((part, first, cube.part(slot)));
        }
        first += count;
    }
    parts
}

fn opens(count: usize, cube: &Cube, square: f64) -> bool {
    count > LEAF && cube.depth < DEPTH && square > 0.
}

fn whole(load: Load, first: usize, cube: &Cube, run: &mut Run) -> Result<u32, Error> {
    let (node, square) = summary(load.entries, first)?;
    let (mut children, mut count) = ([0; 8], 0);
    if opens(load.entries.len(), cube, square) {
        for (part, first, cube) in divide(load, first, cube) {
            children[count] = whole(part, first, &cube, run)?;
            count += 1;
        }
    } else if !load.home {
        load.spare.copy_from_slice(load.entries);
    }
    Ok(run.push(node, &children[..count]))
}

/// A cube of the upper part of the tree, or a branch if it has no children.
struct Twig {
    cube: Cube,
    count: u64,
    work: u64,
    /// The twigs in the octants, or `NONE`.
    children: [u32; 8],
}

impl Twig {
    fn new(cube: Cube, count: u64, work: u64) -> Self {
        Self {
            cube,
            count,
            work,
            children: [NONE; 8],
        }
    }
    fn is_branch(&self) -> bool {
        self.children == [NONE; 8]
    }
    fn parts(&self) -> impl DoubleEndedIterator<Item = usize> {
        let children = self.children.into_iter();
        children.filter(|&c| c != NONE).map(|c| c as usize)
    }
}

/// The cube of all particles, their number and its size.
fn root(places: &[[f64; 4]], least: f64, peers: Option<&dyn Peers>) -> Result<Twig, Error> {
    let mut bounds = (places.par_iter().with_min_len(1024))
        .fold(
            || [f64::NEG_INFINITY; 6],
            |b, x| from_fn(|k| b[k].max(if k < 3 { -x[k] } else { x[k - 3] })),
        )
        .reduce(
            || [f64::NEG_INFINITY; 6],
            |a, b| from_fn(|k| a[k].max(b[k])),
        );
    let mut count = [places.len() as i64];
    if let Some(peers) = peers {
        peers.most(&mut bounds).map_err(lost)?;
        peers.sum(&mut count).map_err(lost)?;
    }
    if count[0] == 0 || count[0] >= i64::from(NONE) {
        return Err(Error::Invalid("isolated force layout"));
    }
    let (low, high): (Vec3, Vec3) = (from_fn(|k| -bounds[k]), from_fn(|k| bounds[3 + k]));
    let length = positive(
        sub(high, low).into_iter().fold(least, f64::max),
        "isolated extent",
    )?;
    let cube = Cube {
        mid: from_fn(|k| 0.5 * high[k] + 0.5 * low[k]),
        width: length,
        depth: 0,
    };
    Ok(Twig::new(cube, count[0] as u64, 0))
}

/// Refines the root until no branch holds too many particles. Returns the twigs and
/// the branch of each particle here.
fn twigs(
    matter: &Matter,
    root: Twig,
    peers: Option<&dyn Peers>,
) -> Result<(Vec<Twig>, Vec<u32>), Error> {
    let top = TOP.max(root.count as usize / BRANCHES) as u64;
    let refine = |twig: &Twig| twig.count > top && twig.cube.depth < DEPTH;
    let mut open: Vec<usize> = refine(&root).then_some(0).into_iter().collect();
    let (mut twigs, mut at) = (vec![root], vec![0_u32; matter.places.len()]);
    // Two levels at a time.
    const PARTS: usize = 64;
    while !open.is_empty() {
        let mut row = vec![usize::MAX; twigs.len()];
        for (k, &twig) in open.iter().enumerate() {
            row[twig] = k;
        }
        let cubes: Vec<[Cube; 8]> = (open.iter())
            .map(|&twig| from_fn(|slot| twigs[twig].cube.part(slot)))
            .collect();
        let part = at.len().div_ceil(rayon::current_num_threads()).max(4096);
        let mut tally = (at.par_chunks(part).enumerate())
            .map(|(p, at)| {
                let mut tally = vec![0_i64; 2 * PARTS * open.len()];
                for (i, &at) in at.iter().enumerate() {
                    let (i, k) = (i + p * part, row[at as usize]);
                    if k == usize::MAX {
                        continue;
                    }
                    let [x, y, z, _] = matter.places[i];
                    let slot = twigs[at as usize].cube.slot([x, y, z]);
                    let place = 2 * ((8 * k + slot) * 8 + cubes[k][slot].slot([x, y, z]));
                    tally[place] += 1;
                    tally[place + 1] += matter.work.get(i).map_or(1, |&work| work as i64);
                }
                tally
            })
            .reduce(Vec::new, |mut a, b| {
                if a.is_empty() {
                    return b;
                }
                a.iter_mut().zip(b).for_each(|(a, b)| *a += b);
                a
            });
        tally.resize(2 * PARTS * open.len(), 0);
        if let Some(peers) = peers {
            peers.sum(&mut tally).map_err(lost)?;
        }
        let mut next = Vec::new();
        for ((twig, cubes), tally) in open.iter().zip(cubes).zip(tally.chunks(2 * PARTS)) {
            for (slot, (cube, tally)) in cubes.into_iter().zip(tally.chunks(16)).enumerate() {
                let sum = |k: usize| tally.iter().skip(k).step_by(2).sum::<i64>() as u64;
                if sum(0) == 0 {
                    continue;
                }
                let child = twigs.len();
                twigs[*twig].children[slot] = child as u32;
                twigs.push(Twig::new(cube, sum(0), sum(1)));
                if !refine(&twigs[child]) {
                    continue;
                }
                for (slot, tally) in tally.chunks(2).enumerate() {
                    if tally[0] > 0 {
                        let new = Twig::new(cube.part(slot), tally[0] as u64, tally[1] as u64);
                        if refine(&new) {
                            next.push(twigs.len());
                        }
                        twigs[child].children[slot] = twigs.len() as u32;
                        twigs.push(new);
                    }
                }
            }
        }
        at.par_iter_mut().zip(matter.places).for_each(|(at, x)| {
            loop {
                let twig = &twigs[*at as usize];
                let child = twig.children[twig.cube.slot([x[0], x[1], x[2]])];
                if child == NONE {
                    break;
                }
                *at = child;
            }
        });
        open = next;
    }
    Ok((twigs, at))
}

/// What all processes know of a branch.
#[derive(Clone, Copy)]
pub(super) struct Branch {
    pub(super) head: Head,
    pub(super) moments: Moments,
    /// Largest radius of its leaves.
    pub(super) leaf: f64,
}

pub(super) const HEAD: usize = 6;
const BRANCH: usize = HEAD + MOMENTS + 1;
pub(super) const MOMENTS: usize = 10;

/// A node as numbers. `children` counts them, or tells why they are missing.
pub(super) fn node_row(head: &Head, children: f64, moments: &Moments) -> [f64; HEAD + MOMENTS] {
    let [x, y, z] = head.center;
    let [a, b, c] = moments.second;
    let count = f64::from(head.count);
    from_fn(|k| match k {
        0..6 => [children, count, head.radius, x, y, z][k],
        6 => moments.mass,
        7..10 => a[k - 7],
        10..13 => b[k - 10],
        _ => c[k - 13],
    })
}

/// The node of a row, closed and without particles.
pub(super) fn row_node(row: &[f64]) -> (Head, Moments) {
    let three = |at: usize| from_fn(|k| row[at + k]);
    let head = Head {
        center: three(3),
        radius: row[2],
        first: NONE,
        count: row[1] as u32,
        children: CLOSED,
    };
    let moments = Moments {
        mass: row[6],
        second: [three(7), three(10), three(13)],
    };
    (head, moments)
}

/// The branches in the order of the tree and the nodes above them.
pub(super) struct Upper {
    pub(super) branches: Vec<Branch>,
    /// Parents come after their children.
    pub(super) nodes: Vec<(Head, Moments)>,
    /// The branches below each node.
    pub(super) below: Vec<Range<usize>>,
    /// Children of each node: branches, or nodes that count on from the last branch.
    children: Vec<Vec<u32>>,
}

/// Puts the branches in the order of the tree. Also returns the numbers of the twigs in
/// their new order.
fn listed(twigs: &[Twig], twig: usize, upper: &mut Upper, order: &mut [Vec<u32>; 2]) -> [u32; 2] {
    // The kind of a twig, a branch or not, and its number among those.
    if twigs[twig].is_branch() {
        order[0].push(twig as u32);
        return [0, order[0].len() as u32 - 1];
    }
    let first = order[0].len();
    let children: Vec<[u32; 2]> = twigs[twig]
        .parts()
        .map(|child| listed(twigs, child, upper, order))
        .collect();
    upper.below.push(first..order[0].len());
    // The number of branches is not known yet.
    let children = children.into_iter();
    let children = children.map(|[kind, number]| 2 * number + kind);
    upper.children.push(children.collect());
    order[1].push(twig as u32);
    [1, order[1].len() as u32 - 1]
}

impl Upper {
    /// Moments of the nodes above the branches, from those of their children.
    fn gather(&mut self) -> Result<(), Error> {
        for children in &self.children {
            let of = |child: u32| {
                let child = child as usize;
                match child.checked_sub(self.branches.len()) {
                    None => (self.branches[child].head, self.branches[child].moments),
                    Some(node) => self.nodes[node],
                }
            };
            let origin = of(children[0]).0.center;
            let (mut mass, mut center, mut count) = (0., [0.; 3], 0);
            for (head, moments) in children.iter().map(|&child| of(child)) {
                mass += moments.mass;
                count += head.count;
                add_scaled(&mut center, moments.mass, sub(head.center, origin));
            }
            positive(mass, "tree node mass")?;
            let center = finite_vector(from_fn(|k| origin[k] + center[k] / mass), "tree center")?;
            let mut second = [[0.; 3]; 3];
            for (head, moments) in children.iter().map(|&child| of(child)) {
                let d = sub(head.center, center);
                for ((row, own), x) in second.iter_mut().zip(moments.second).zip(d) {
                    add_scaled(row, 1., own);
                    add_scaled(row, moments.mass * x, d);
                }
            }
            if second.iter().flatten().any(|x| !x.is_finite()) {
                return Err(Error::Nonrepresentable("tree node moments"));
            }
            let head = Head {
                center,
                radius: 0.,
                first: NONE,
                count,
                children: CLOSED,
            };
            self.nodes.push((head, Moments { mass, second }));
        }
        Ok(())
    }

    /// Finds the distance of the farthest particle of each node above the branches.
    fn reach(&mut self, own: &Own, peers: Option<&dyn Peers>) -> Result<(), Error> {
        let mut squares: Vec<f64> = (self.nodes.par_iter().zip(&self.below))
            .map(|((head, _), below)| {
                let away = |branch: usize| {
                    let d = sub(self.branches[branch].head.center, head.center);
                    dot(d, d).sqrt()
                };
                // Some particle of a branch is at least as far as its centre of mass.
                let least = below.clone().map(away).fold(0., f64::max) * (1. - 1e-12);
                let here = below.start.max(own.range.start)..below.end.min(own.range.end);
                let far = here
                    .filter(|&branch| away(branch) + self.branches[branch].head.radius >= least);
                far.flat_map(|branch| {
                    let k = branch - own.range.start;
                    &own.entries[own.starts[k]..own.starts[k + 1]]
                })
                .map(|entry| {
                    let d = sub(position(entry), head.center);
                    dot(d, d)
                })
                .fold(0., f64::max)
            })
            .collect();
        if let Some(peers) = peers {
            peers.most(&mut squares).map_err(lost)?;
        }
        for ((head, _), square) in self.nodes.iter_mut().zip(squares) {
            if !square.is_finite() {
                return Err(Error::Nonrepresentable("tree node moments"));
            }
            head.radius = square.sqrt();
        }
        Ok(())
    }
}

/// The branches of one process.
pub(super) struct Own {
    pub(super) range: Range<usize>,
    /// Their particles in tree order, with their numbers on arrival.
    entries: Vec<Entry>,
    /// Where the particles of each branch begin, and their end.
    starts: Vec<usize>,
    pub(super) runs: Vec<Run>,
}

/// Place and mass of a particle, and its branch.
type Arrival = ([f64; 4], u32);

/// A branch of another process with the nodes that it lends, and their particles.
pub(super) type Loan = (usize, Run, Vec<[f64; 4]>);

/// The way of the particles to the processes with their branches.
pub(super) struct Travel {
    /// For each destination, the numbers of the particles that went there.
    /// Empty without other processes.
    sent: Vec<Vec<u32>>,
    /// For the particles in tree order, their numbers on arrival.
    order: Vec<u32>,
    /// For each source and each row of [`Matter`], the numbers of the first
    /// particle and of the one after the last.
    arrived: Vec<[Range<usize>; 2]>,
}

impl Travel {
    /// Sends the particles, with their branches, to the owners of these. Returns
    /// those that arrive in the order of their rows.
    fn out(
        matter: &Matter,
        branch: impl Fn(usize) -> u32 + Sync,
        cuts: &[usize],
        peers: Option<&dyn Peers>,
    ) -> Result<(Self, Vec<Arrival>), Error> {
        let n = matter.places.len();
        let all = (0..n).into_par_iter();
        let mut travel = Self {
            sent: Vec::new(),
            order: Vec::new(),
            arrived: Vec::new(),
        };
        let Some(peers) = peers else {
            let rows = all.map(|i| (matter.places[i], branch(i))).collect();
            return Ok((travel, rows));
        };
        let mut owner = vec![0_u32; cuts[peers.size()]];
        for (rank, ends) in cuts.windows(2).enumerate() {
            owner[ends[0]..ends[1]].fill(rank as u32);
        }
        // In their order for each destination.
        let mut keys: Vec<u64> = all
            .map(|i| u64::from(owner[branch(i) as usize]) << 32 | i as u64)
            .collect();
        keys.par_sort_unstable();
        let ends = (0..=peers.size()).map(|rank| {
            let end = (rank as u64) << 32;
            keys.partition_point(|&key| key < end)
        });
        let ends: Vec<usize> = ends.collect();
        travel.sent = ends
            .windows(2)
            .map(|ends| {
                let keys = keys[ends[0]..ends[1]].par_iter();
                keys.map(|&key| key as u32).collect()
            })
            .collect();
        let out = (travel.sent.par_iter())
            .map(|sent| {
                let first = sent.partition_point(|&i| (i as usize) < matter.first);
                let mut out = Vec::with_capacity(1 + 5 * sent.len());
                out.push(first as f64);
                for &i in sent {
                    let place = matter.places[i as usize];
                    out.extend(place);
                    out.push(f64::from(branch(i as usize)));
                }
                out
            })
            .collect();
        let found = sent(peers, out)?;
        // The first rows of all processes, then the second ones.
        let bad = || Error::Invalid("peers");
        let mut parts: [Vec<&[f64]>; 2] = Default::default();
        for message in &found {
            let (&first, rows) = message.split_first().ok_or_else(bad)?;
            let rows = rows.split_at_checked(5 * first as usize).ok_or_else(bad)?;
            parts[0].push(rows.0);
            parts[1].push(rows.1);
        }
        let mut end = 0;
        let ranges = parts.each_ref().map(|parts| {
            let ranges = parts.iter().map(|part| {
                let start = end;
                end += part.len() / 5;
                start..end
            });
            ranges.collect::<Vec<_>>()
        });
        let [first, second] = ranges;
        travel.arrived = first.into_iter().zip(second).map(|(a, b)| [a, b]).collect();
        let rows = parts
            .into_iter()
            .flatten()
            .flat_map(|part| part.as_chunks::<5>().0);
        let rows = rows.map(|&[x, y, z, m, branch]| ([x, y, z, m], branch as u32));
        Ok((travel, rows.collect()))
    }

    /// Brings values of the particles in tree order back to where they came from.
    pub(super) fn home(
        &self,
        values: &[[f64; 4]],
        n: usize,
        peers: Option<&dyn Peers>,
    ) -> Result<Vec<[f64; 4]>, Error> {
        // First to the order of arrival.
        let mut place = vec![0_u32; self.order.len()];
        let slots: Vec<AtomicU32> = (0..place.len())
            .into_par_iter()
            .map(|_| AtomicU32::new(0))
            .collect();
        (self.order.par_iter().enumerate().with_min_len(1024))
            .for_each(|(to, &from)| slots[from as usize].store(to as u32, Relaxed));
        place
            .par_iter_mut()
            .zip(slots)
            .for_each(|(place, slot)| *place = slot.into_inner());
        let value = |arrived: usize| values[place[arrived] as usize];
        let Some(peers) = peers else {
            return Ok((0..n)
                .into_par_iter()
                .with_min_len(1024)
                .map(value)
                .collect());
        };
        let out = (self.arrived.par_iter())
            .map(|ranges| {
                let all = ranges.iter().cloned().flatten();
                all.flat_map(value).collect()
            })
            .collect();
        let found = sent(peers, out)?;
        let mut home = vec![[0.; 4]; n];
        for (numbers, message) in self.sent.iter().zip(&found) {
            let rows = message.as_chunks::<4>().0;
            if rows.len() != numbers.len() {
                return Err(Error::Invalid("peers"));
            }
            for (&i, row) in numbers.iter().zip(rows) {
                home[i as usize] = *row;
            }
        }
        Ok(home)
    }
}

/// Exchanges messages. The own one stays here.
pub(super) fn sent(peers: &dyn Peers, mut out: Vec<Vec<f64>>) -> Result<Vec<Vec<f64>>, Error> {
    let rank = peers.rank();
    let own = std::mem::take(&mut out[rank]);
    let mut found = exchange_sized(peers, out).map_err(lost)?;
    found[rank] = own;
    Ok(found)
}

impl Own {
    fn new(
        range: Range<usize>,
        cubes: &[(Cube, usize)],
        rows: Vec<Arrival>,
    ) -> Result<Self, Error> {
        let mut keys: Vec<u64> = (rows.par_iter().enumerate())
            .map(|(i, (_, branch))| u64::from(*branch) << 32 | i as u64)
            .collect();
        keys.par_sort_unstable();
        let mut entries: Vec<Entry> = (keys.par_iter().with_min_len(1024))
            .map(|&key| (rows[key as u32 as usize].0, key as u32))
            .collect();
        let mut starts = vec![0];
        for (_, count) in cubes {
            starts.push(starts[starts.len() - 1] + count);
        }
        if starts[cubes.len()] != entries.len() {
            return Err(Error::Invalid("peers"));
        }
        let mut spare = vec![Entry::default(); entries.len()];
        let mut rest = (&mut entries[..], &mut spare[..]);
        let mut loads = Vec::with_capacity(cubes.len());
        for ((cube, count), &first) in cubes.iter().zip(&starts) {
            let load = Load {
                entries: take(&mut rest.0, *count),
                spare: take(&mut rest.1, *count),
                home: true,
            };
            loads.push((load, first, cube));
        }
        let runs = loads
            .into_par_iter()
            .map(|(load, first, cube)| {
                let mut run = Run::default();
                whole(load, first, cube, &mut run)?;
                Ok(run)
            })
            .collect::<Result<_, Error>>()?;
        Ok(Self {
            range,
            entries,
            starts,
            runs,
        })
    }

    /// What the others must know of the branches.
    fn branches(&self) -> Vec<f64> {
        let rows = self.runs.par_iter().map(|run| -> [f64; BRANCH] {
            let last = run.heads.len() - 1;
            let leaves = run.heads.iter().filter(|head| head.is_leaf());
            let leaf = leaves.map(|head| head.radius).fold(0., f64::max);
            let head = &run.heads[last];
            let open = f64::from(u8::from(!head.is_leaf()));
            let row = node_row(head, open, &run.moments[last]);
            from_fn(|k| row.get(k).copied().unwrap_or(leaf))
        });
        rows.collect::<Vec<_>>().into_flattened()
    }

    /// Places and masses of the particles of a node.
    pub(super) fn entries_of(&self, head: &Head) -> impl Iterator<Item = [f64; 4]> {
        self.entries[head.places()].iter().map(|entry| entry.0)
    }

    fn places(&self) -> impl IndexedParallelIterator<Item = [f64; 4]> {
        self.entries.par_iter().map(|entry| entry.0)
    }
}

/// Builds the part of the tree that this process needs.
pub(super) fn plant(
    matter: &Matter,
    rules: Rules,
    peers: Option<&dyn Peers>,
) -> Result<(Plant, Travel), Error> {
    let (rank, size) = peers.map_or((0, 1), |peers| (peers.rank(), peers.size()));
    let (length, twigs, at) = noted("gravity twigs", || {
        let root = root(matter.places, rules.kernel.spline_radius, peers)?;
        let length = root.cube.width;
        twigs(matter, root, peers).map(|(twigs, at)| (length, twigs, at))
    })?;
    let mut upper = Upper {
        branches: Vec::new(),
        nodes: Vec::new(),
        below: Vec::new(),
        children: Vec::new(),
    };
    let mut order = [Vec::new(), Vec::new()];
    listed(&twigs, 0, &mut upper, &mut order);
    let count = order[0].len() as u32;
    for child in upper.children.iter_mut().flatten() {
        *child = *child / 2 + if *child % 2 == 1 { count } else { 0 };
    }
    let mut number = vec![NONE; twigs.len()];
    for (k, &twig) in order[0].iter().enumerate() {
        number[twig as usize] = k as u32;
    }
    let branches = order[0].iter().map(|&twig| &twigs[twig as usize]);
    let work: Vec<u64> = (branches.clone())
        .map(|twig| twig.work + PARTICLE * twig.count)
        .collect();
    let cuts = shares(&work, size);
    let range = cuts[rank]..cuts[rank + 1];
    let (mut travel, rows) = noted("gravity travel", || {
        Travel::out(matter, |i| number[at[i] as usize], &cuts, peers)
    })?;
    let cubes: Vec<(Cube, usize)> = (branches.skip(range.start).take(range.len()))
        .map(|twig| (twig.cube, twig.count as usize))
        .collect();
    let own = noted("gravity tree", || Own::new(range, &cubes, rows))?;
    travel.order = own.entries.par_iter().map(|entry| entry.1).collect();
    noted("gravity top", || {
        let mut all = own.branches();
        if let Some(peers) = peers {
            all = share_joined(peers, all).map_err(lost)?;
        }
        let rows = all.as_chunks::<BRANCH>().0;
        if rows.len() != count as usize {
            return Err(Error::Invalid("peers"));
        }
        let branch = |row: &[f64; BRANCH]| {
            let (mut head, moments) = row_node(row);
            if row[0] == 0. {
                head.children = [0; 2];
            }
            let leaf = row[BRANCH - 1];
            Branch {
                head,
                moments,
                leaf,
            }
        };
        upper.branches = rows.iter().map(branch).collect();
        upper.gather()?;
        upper.reach(&own, peers)
    })?;
    let borrowed = match peers {
        None => Vec::new(),
        Some(peers) => borrow::borrowed(&own, &upper, &cuts, rules, length, peers)?,
    };
    let plant = noted("gravity join", || {
        joined_plant(own, upper, borrowed, length)
    });
    Ok((plant, travel))
}

/// Puts the own branches, those of others with what they lent, and the nodes above
/// them into one tree.
fn joined_plant(own: Own, upper: Upper, borrowed: Vec<Loan>, length: f64) -> Plant {
    let count = own.entries.len();
    let mut places: Vec<[f64; 4]> = own.places().collect();
    let first_own = own.range.start;
    // Branches of others with nothing but their first node.
    let mut lent = vec![false; upper.branches.len()];
    lent[own.range.clone()].fill(true);
    borrowed
        .iter()
        .for_each(|(branch, ..)| lent[*branch] = true);
    // For each run: its branch, and where its particles begin.
    let mut runs: Vec<(usize, Run, u32)> = Vec::with_capacity(own.runs.len() + borrowed.len());
    runs.extend(
        own.runs
            .into_iter()
            .enumerate()
            .map(|(k, run)| (first_own + k, run, 0)),
    );
    let own_nodes: usize = runs.iter().map(|(_, run, _)| run.heads.len()).sum();
    for (branch, run, more) in borrowed {
        runs.push((branch, run, places.len() as u32));
        places.extend(more);
    }
    let bare = lent.iter().enumerate().filter(|(_, lent)| !**lent);
    let mut single = Run::default();
    let mut roots = vec![NONE; upper.branches.len()];
    let nodes: usize = runs.iter().map(|(_, run, _)| run.heads.len()).sum();
    for (branch, _) in bare {
        let Branch { head, moments, .. } = upper.branches[branch];
        roots[branch] = (nodes + single.heads.len()) as u32;
        single.heads.push(head);
        single.moments.push(moments);
    }
    let links: usize = runs.iter().map(|(_, run, _)| run.children.len()).sum();
    let nothing = Head {
        center: [0.; 3],
        radius: 0.,
        first: 0,
        count: 0,
        children: [0; 2],
    };
    let mut heads = vec![nothing; nodes];
    let nothing = Moments {
        mass: 0.,
        second: [[0.; 3]; 3],
    };
    let mut moments = vec![nothing; nodes];
    let mut children = vec![0; links];
    let mut rest = (&mut heads[..], &mut moments[..], &mut children[..]);
    let (mut node, mut link) = (0_u32, 0_u32);
    let mut parts = Vec::with_capacity(runs.len());
    for (branch, run, first) in runs {
        let (count, links) = (run.heads.len(), run.children.len());
        let to = (
            take(&mut rest.0, count),
            take(&mut rest.1, count),
            take(&mut rest.2, links),
        );
        parts.push((run, [node, link, first], to));
        node += count as u32;
        link += links as u32;
        roots[branch] = node - 1;
    }
    parts
        .into_par_iter()
        .for_each(|(run, [node, link, first], to)| {
            for (head, new) in to.0.iter_mut().zip(run.heads) {
                *head = new;
                if new.children != CLOSED {
                    head.children = new.children.map(|child| child + link);
                }
                if new.first != NONE {
                    head.first = new.first + first;
                }
            }
            to.1.copy_from_slice(&run.moments);
            for (child, new) in to.2.iter_mut().zip(run.children) {
                *child = new + node;
            }
        });
    heads.append(&mut single.heads);
    moments.append(&mut single.moments);
    let mut mine = vec![false; heads.len()];
    mine[..own_nodes].fill(true);
    let before = heads.len() as u32;
    let branches = upper.branches.len() as u32;
    for (below, (mut head, own)) in upper.children.iter().zip(upper.nodes) {
        let id = |child: u32| match child.checked_sub(branches) {
            None => roots[child as usize],
            Some(node) => before + node,
        };
        let first = children.len() as u32;
        children.extend(below.iter().map(|&child| id(child)));
        head.children = [first, children.len() as u32];
        mine.push(below.iter().any(|&child| mine[id(child) as usize]));
        heads.push(head);
        moments.push(own);
    }
    Plant {
        places,
        own: count,
        heads,
        children,
        moments,
        mine,
        length,
    }
}
