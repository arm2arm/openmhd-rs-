//! Isolated gravity of all particles for processes that hold the same ones.
//!
//! The pairs of nodes are those of [`isolated_share_with_lanes`] with one lane, in
//! the same order. Here one task adds up everything that acts on a few particles
//! near each other, so the data stay in the cache. It looks at both signs of a pair
//! only if both nodes are its own. A process does the tasks of a part of the
//! particles. The result does not depend on the number of processes or threads.
use super::*;
use mhd_parallel::peers::{current, noted, share, share_joined};
use rayon::prelude::*;
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};

/// Pairs of nodes with at most this many particles are not divided further.
const SMALL: usize = 256;
/// Nodes with more particles than this one are built one level at a time.
const BIG: usize = 4096;
/// Pairs of nodes up to this size are opened by one thread.
const COARSE: usize = 8192;
/// Particles whose lanes are added together.
const PIECE: usize = 1024;

/// Accelerations in input order, for all particles.
#[derive(Debug)]
pub struct Pull {
    pub acceleration: Vec<Vec3>,
    pub energy: f64,
}

/// What the opening test reads.
#[derive(Clone, Copy)]
struct Head {
    center: Vec3,
    radius: f64,
    first: u32,
    last: u32,
    /// Range in `Plant::children`.
    children: [u32; 2],
}

impl Head {
    fn len(&self) -> usize {
        (self.last - self.first) as usize
    }
    fn is_leaf(&self) -> bool {
        self.children[0] == self.children[1]
    }
}

/// The octree with its particles in tree order. Children come before their parent.
struct Plant {
    /// Position and mass.
    places: Vec<[f64; 4]>,
    order: Vec<u32>,
    heads: Vec<Head>,
    children: Vec<u32>,
    moments: Vec<Moments>,
    length: f64,
}

/// Nodes that follow each other. Their children count from the first one, and
/// so do the ranges of `children`.
#[derive(Default)]
struct Run {
    heads: Vec<Head>,
    moments: Vec<Moments>,
    children: Vec<u32>,
}

impl Run {
    /// Appends a node and returns its place.
    fn push(&mut self, (mut head, moments): (Head, Moments), children: &[u32]) -> u32 {
        let before = self.children.len();
        self.children.extend(children);
        head.children = [before as u32, self.children.len() as u32];
        self.heads.push(head);
        self.moments.push(moments);
        self.heads.len() as u32 - 1
    }
}

/// A part of the tree in its final order.
enum Branch {
    Whole(Run),
    Parted((Head, Moments), Vec<Branch>),
}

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
        last: (first + entries.len()) as u32,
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

fn branch(load: Load, first: usize, cube: &Cube) -> Result<Branch, Error> {
    if load.entries.len() <= BIG {
        let mut run = Run::default();
        whole(load, first, cube, &mut run)?;
        return Ok(Branch::Whole(run));
    }
    let (node, square) = summary(load.entries, first)?;
    let parts = if opens(load.entries.len(), cube, square) {
        divide(load, first, cube)
            .into_par_iter()
            .map(|(part, first, cube)| branch(part, first, &cube))
            .collect::<Result<_, _>>()?
    } else {
        if !load.home {
            load.spare.copy_from_slice(load.entries);
        }
        Vec::new()
    };
    Ok(Branch::Parted(node, parts))
}

/// A run with the place of its first node and of its first entry in `children`.
/// The last number is what its children lack.
type Piece = (Run, [u32; 2], u32);

impl Branch {
    /// Lists the pieces in order. Returns the place of the root of the branch.
    fn gather(self, end: &mut [u32; 2], pieces: &mut Vec<Piece>) -> u32 {
        let (run, lack) = match self {
            Self::Whole(run) => (run, end[0]),
            Self::Parted(node, parts) => {
                let parts = parts.into_iter();
                let children: Vec<u32> = parts.map(|part| part.gather(end, pieces)).collect();
                let mut run = Run::default();
                run.push(node, &children);
                (run, 0)
            }
        };
        let start = *end;
        end[0] += run.heads.len() as u32;
        end[1] += run.children.len() as u32;
        pieces.push((run, start, lack));
        end[0] - 1
    }
}

/// Takes the first values of a slice.
fn take<'a, T>(rest: &mut &'a mut [T], count: usize) -> &'a mut [T] {
    let (own, more) = std::mem::take(rest).split_at_mut(count);
    *rest = more;
    own
}

impl Plant {
    fn new(matter: &[[f64; 4]], least: f64) -> Result<Self, Error> {
        let mut entries: Vec<Entry> = (matter.par_iter().enumerate())
            .map(|(i, x)| (*x, i as u32))
            .collect();
        let bounds = (matter.par_iter().with_min_len(PIECE))
            .fold(
                || [f64::INFINITY; 6],
                |b, x| from_fn(|k| b[k].min(if k < 3 { x[k] } else { -x[k - 3] })),
            )
            .reduce(|| [f64::INFINITY; 6], |a, b| from_fn(|k| a[k].min(b[k])));
        let (low, high): (Vec3, Vec3) = (from_fn(|k| bounds[k]), from_fn(|k| -bounds[3 + k]));
        let length = positive(
            sub(high, low).into_iter().fold(least, f64::max),
            "isolated extent",
        )?;
        let cube = Cube {
            mid: from_fn(|k| 0.5 * high[k] + 0.5 * low[k]),
            width: length,
            depth: 0,
        };
        let (mut end, mut pieces) = ([0; 2], Vec::new());
        let mut spare = vec![Entry::default(); entries.len()];
        let load = Load {
            entries: &mut entries,
            spare: &mut spare,
            home: true,
        };
        branch(load, 0, &cube)?.gather(&mut end, &mut pieces);
        let nothing = Head {
            center: [0.; 3],
            radius: 0.,
            first: 0,
            last: 0,
            children: [0; 2],
        };
        let mut heads = vec![nothing; end[0] as usize];
        let nothing = Moments {
            mass: 0.,
            second: [[0.; 3]; 3],
        };
        let mut moments = vec![nothing; end[0] as usize];
        let mut children = vec![0; end[1] as usize];
        let mut rest = (&mut heads[..], &mut moments[..], &mut children[..]);
        let mut places = Vec::with_capacity(pieces.len());
        for (run, start, lack) in pieces {
            let count = run.heads.len();
            let own = (
                take(&mut rest.0, count),
                take(&mut rest.1, count),
                take(&mut rest.2, run.children.len()),
            );
            places.push((run, start[1], lack, own));
        }
        places.into_par_iter().for_each(|(run, before, lack, own)| {
            for (head, new) in own.0.iter_mut().zip(run.heads) {
                *head = new;
                head.children = head.children.map(|child| child + before);
            }
            own.1.copy_from_slice(&run.moments);
            for (child, new) in own.2.iter_mut().zip(run.children) {
                *child = new + lack;
            }
        });
        let (places, order) = entries.into_par_iter().unzip();
        Ok(Self {
            places,
            order,
            heads,
            children,
            moments,
            length,
        })
    }

    /// The first node of the run of a subtree.
    fn base(&self, root: u32) -> usize {
        let mut base = root as usize;
        while let Some(&child) = self.children(&self.heads[base]).first() {
            base = child as usize;
        }
        base
    }

    fn root(&self) -> usize {
        self.heads.len() - 1
    }

    fn children(&self, head: &Head) -> &[u32] {
        &self.children[head.children[0] as usize..head.children[1] as usize]
    }
}

/// What to do with a pair of different nodes.
enum Step {
    Accept,
    Leaves,
    OpenLeft,
    OpenRight,
}

#[derive(Clone, Copy)]
struct Rules {
    kernel: ShortRangeKernel,
    gravity: f64,
    theta: f64,
}

impl Rules {
    /// The tests of [`Walk::descend`] without periodic images or cutoff.
    fn step(&self, plant: &Plant, a: &Head, b: &Head) -> Step {
        let r = sub(b.center, a.center);
        let d = dot(r, r).sqrt();
        let span = a.radius + b.radius + 128. * f64::EPSILON * plant.length;
        let leaves = a.is_leaf() && b.is_leaf();
        if (!leaves || a.len() * b.len() > 12)
            && span < self.theta * d
            && d - span > self.kernel.spline_radius
        {
            Step::Accept
        } else if leaves {
            Step::Leaves
        } else if b.is_leaf() || (!a.is_leaf() && a.radius >= b.radius) {
            Step::OpenLeft
        } else {
            Step::OpenRight
        }
    }

    /// Pairs in the order of the serial walk, divided down to `limit` particles.
    fn frontier(&self, plant: &Plant, i: u32, j: u32, limit: usize, out: &mut Vec<[u32; 2]>) {
        let (a, b) = (&plant.heads[i as usize], &plant.heads[j as usize]);
        if i == j {
            if a.len() <= limit || a.is_leaf() {
                if a.len() > 1 {
                    out.push([i, i]);
                }
                return;
            }
            let children = plant.children(a);
            for (k, &left) in children.iter().enumerate() {
                for &right in &children[k..] {
                    self.frontier(plant, left, right, limit, out);
                }
            }
            return;
        }
        if a.len().max(b.len()) <= limit {
            out.push([i, j]);
            return;
        }
        match self.step(plant, a, b) {
            Step::Accept | Step::Leaves => out.push([i, j]),
            Step::OpenLeft => {
                for &child in plant.children(a) {
                    self.frontier(plant, child, j, limit, out);
                }
            }
            Step::OpenRight => {
                for &child in plant.children(b) {
                    self.frontier(plant, i, child, limit, out);
                }
            }
        }
    }
}

/// A pair of the frontier seen from one of its nodes: its number and, in the
/// last bit, whether the node is the right one.
type Entry32 = u32;

/// Small subtrees that follow each other and hold all particles. No opened
/// node of the frontier crosses their ends.
struct Units {
    roots: Vec<u32>,
    /// For each unit and one more, where its particles begin.
    starts: Vec<u32>,
    /// Parent of each unit, or the unit itself if it is the root.
    parents: Vec<u32>,
    /// The nodes above the units, from the root down.
    upper: Vec<u32>,
    /// For each node, the unit that holds it. The nodes of `upper` count on from
    /// the last unit.
    of: Vec<u32>,
}

impl Units {
    fn new(plant: &Plant) -> Self {
        let root = plant.root() as u32;
        let (mut roots, mut parents, mut upper) = (Vec::new(), Vec::new(), Vec::new());
        let mut open = vec![(root, root)];
        while let Some((node, parent)) = open.pop() {
            let head = &plant.heads[node as usize];
            if head.len() <= SMALL || head.is_leaf() {
                roots.push(node);
                parents.push(parent);
            } else {
                upper.push(node);
                open.extend(
                    plant
                        .children(head)
                        .iter()
                        .rev()
                        .map(|&child| (child, node)),
                );
            }
        }
        let starts = roots.iter().map(|&unit| plant.heads[unit as usize].first);
        let starts = starts.chain([plant.places.len() as u32]).collect();
        let mut of = vec![0; plant.heads.len()];
        for (unit, &root) in roots.iter().enumerate() {
            of[plant.base(root)..=root as usize].fill(unit as u32);
        }
        for (row, &node) in upper.iter().enumerate() {
            of[node as usize] = (roots.len() + row) as u32;
        }
        Self {
            roots,
            starts,
            parents,
            upper,
            of,
        }
    }
}

/// For the units of a range and the nodes above them, the pairs of the frontier
/// that act on them.
struct Index {
    starts: Vec<usize>,
    entries: Vec<AtomicU32>,
}

impl Index {
    fn new(plant: &Plant, units: &Units, pairs: &[[u32; 2]], own: &Range<usize>) -> Self {
        let all = units.roots.len();
        let count = own.len() + units.upper.len();
        let particles = units.starts[own.start]..units.starts[own.end];
        let above = units.upper.iter().map(|&node| {
            let head = &plant.heads[node as usize];
            head.first < particles.end && particles.start < head.last
        });
        // Whether anything here needs a unit or a node above.
        let mine = (0..all).map(|unit| own.contains(&unit));
        let needed: Vec<bool> = mine.chain(above).collect();
        let visit = |k: usize, found: &mut dyn FnMut(usize, Entry32)| {
            let [i, j] = pairs[k];
            for (side, node) in [(0, i), (1, j)] {
                let unit = units.of[node as usize] as usize;
                if needed[unit] && (side == 0 || i != j) {
                    let before = if unit < all {
                        own.start
                    } else {
                        all - own.len()
                    };
                    found(unit - before, (k as u32) << 1 | side);
                }
            }
        };
        // Every part counts first. Then it knows where its entries go.
        let part = pairs
            .len()
            .div_ceil(4 * rayon::current_num_threads())
            .max(1);
        let part_of = |p: usize| p * part..((p + 1) * part).min(pairs.len());
        let mut counts: Vec<Vec<u32>> = (0..pairs.len().div_ceil(part))
            .into_par_iter()
            .map(|p| {
                let mut counts = vec![0; count];
                part_of(p).for_each(|k| visit(k, &mut |unit, _| counts[unit] += 1));
                counts
            })
            .collect();
        let mut starts = vec![0; count + 1];
        for unit in 0..count {
            let mut offset = 0;
            for counts in &mut counts {
                offset += std::mem::replace(&mut counts[unit], offset);
            }
            starts[unit + 1] = starts[unit] + offset as usize;
        }
        let mut entries = Vec::new();
        entries.resize_with(starts[count], AtomicU32::default);
        counts
            .into_par_iter()
            .enumerate()
            .for_each(|(p, mut next)| {
                part_of(p).for_each(|k| {
                    visit(k, &mut |unit, entry| {
                        entries[starts[unit] + next[unit] as usize].store(entry, Relaxed);
                        next[unit] += 1;
                    });
                });
            });
        Self { starts, entries }
    }

    /// In the order of the frontier, for a unit counted from the first own one. The
    /// nodes above follow after the last own unit.
    fn of(&self, unit: usize) -> impl Iterator<Item = Entry32> {
        let entries = &self.entries[self.starts[unit]..self.starts[unit + 1]];
        entries.iter().map(|entry| entry.load(Relaxed))
    }
}

/// Fields of the nodes above the own units, handed down, in the order of `Units::upper`.
fn above(
    plant: &Plant,
    rules: Rules,
    units: &Units,
    (pairs, index): (&[[u32; 2]], &Index),
    own: usize,
) -> Vec<Field> {
    let mut fields: Vec<Field> = (0..units.upper.len())
        .into_par_iter()
        .map(|row| {
            let mut field = Field::default();
            for entry in index.of(own + row) {
                let [i, j] = pairs[(entry >> 1) as usize];
                let side = [Side::Left, Side::Right][(entry & 1) as usize];
                rules.interaction(plant, i, j, side, &mut field);
            }
            field
        })
        .collect();
    // Parents come first.
    for (row, &node) in units.upper.iter().enumerate() {
        let head = &plant.heads[node as usize];
        let field = fields[row];
        for &child in plant.children(head) {
            let row = (units.of[child as usize] as usize).checked_sub(units.roots.len());
            if let Some(row) = row {
                let center = plant.heads[child as usize].center;
                fields[row].inherit(field, sub(center, head.center));
            }
        }
    }
    fields
}

impl Rules {
    /// An accepted pair, for one of its nodes.
    fn interaction(&self, plant: &Plant, i: u32, j: u32, side: Side, field: &mut Field) {
        let (a, b) = (&plant.moments[i as usize], &plant.moments[j as usize]);
        let r = sub(
            plant.heads[j as usize].center,
            plant.heads[i as usize].center,
        );
        let d = dot(r, r).sqrt();
        let c = (self.kernel).couple(Multipole::Quadrupole, true, 0., a, b, r, d);
        c.act(self.gravity, a, b, side, field);
    }
}

/// What acts on one unit.
struct Work<'a> {
    plant: &'a Plant,
    rules: Rules,
    /// First particle and first node of the unit.
    first: usize,
    base: usize,
    /// Acceleration and potential of its particles.
    pull: Vec<[f64; 4]>,
    /// Those of its nodes.
    fields: Vec<Field>,
}

impl<'a> Work<'a> {
    fn new(plant: &'a Plant, rules: Rules) -> Self {
        Self {
            plant,
            rules,
            first: 0,
            base: 0,
            pull: Vec::new(),
            fields: Vec::new(),
        }
    }

    /// Accelerations and potentials of the particles of a unit, number `k` of the own ones.
    fn unit(
        &mut self,
        (units, unit, k): (&Units, usize, usize),
        (pairs, index): (&[[u32; 2]], &Index),
        above: &[Field],
    ) -> Vec<[f64; 4]> {
        let plant = self.plant;
        let root = units.roots[unit] as usize;
        let head = &plant.heads[root];
        self.base = plant.base(units.roots[unit]);
        self.first = head.first as usize;
        self.pull = vec![[0.; 4]; head.len()];
        self.fields.clear();
        self.fields.resize(root + 1 - self.base, Field::default());
        for entry in index.of(k) {
            let [i, j] = pairs[(entry >> 1) as usize];
            if i == j {
                self.within(i);
            } else if entry & 1 == 0 {
                self.between::<true>(i, j);
            } else {
                self.between::<false>(i, j);
            }
        }
        let parent = units.parents[unit] as usize;
        if parent != root {
            let field = above[units.of[parent] as usize - units.roots.len()];
            let center = plant.heads[parent].center;
            self.field(root).inherit(field, sub(head.center, center));
        }
        self.distribute(root);
        std::mem::take(&mut self.pull)
    }

    fn field(&mut self, node: usize) -> &mut Field {
        &mut self.fields[node - self.base]
    }

    fn within(&mut self, i: u32) {
        let plant = self.plant;
        let a = &plant.heads[i as usize];
        if a.is_leaf() {
            self.exact(a, a);
            return;
        }
        let children = plant.children(a);
        for (k, &left) in children.iter().enumerate() {
            self.within(left);
            for &right in &children[k + 1..] {
                self.between::<true>(left, right);
                self.between::<false>(left, right);
            }
        }
    }

    /// The part of a pair that acts on the left or on the right node.
    fn between<const LEFT: bool>(&mut self, i: u32, j: u32) {
        let plant = self.plant;
        let (a, b) = (&plant.heads[i as usize], &plant.heads[j as usize]);
        match self.rules.step(plant, a, b) {
            Step::Accept => {
                let rules = self.rules;
                let (node, side) = if LEFT {
                    (i, Side::Left)
                } else {
                    (j, Side::Right)
                };
                rules.interaction(plant, i, j, side, self.field(node as usize));
            }
            Step::Leaves if LEFT => self.exact(a, b),
            Step::Leaves => self.exact(b, a),
            Step::OpenLeft => {
                for &child in plant.children(a) {
                    self.between::<LEFT>(child, j);
                }
            }
            Step::OpenRight => {
                for &child in plant.children(b) {
                    self.between::<LEFT>(i, child);
                }
            }
        }
    }

    /// Every particle of the leaf `to` feels those of the leaf `from` one after
    /// another. Which one was left or right does not matter, since both signs
    /// change together.
    fn exact(&mut self, to: &Head, from: &Head) {
        let (plant, rules) = (self.plant, self.rules);
        let (first, last) = (to.first as usize, to.last as usize);
        let start = first - self.first;
        let pull = &mut self.pull[start..start + last - first];
        let sources = &plant.places[from.first as usize..from.last as usize];
        for (piece, pull) in pull.chunks_mut(LEAF).enumerate() {
            let first = first + piece * LEAF;
            let places = &plant.places[first..first + pull.len()];
            let own = first.wrapping_sub(from.first as usize);
            match pull.len() {
                0..=2 => rules.attract::<2>(sources, own, places, pull),
                3..=4 => rules.attract::<4>(sources, own, places, pull),
                5..=8 => rules.attract::<8>(sources, own, places, pull),
                9..=12 => rules.attract::<12>(sources, own, places, pull),
                _ => rules.attract::<LEAF>(sources, own, places, pull),
            }
        }
    }

    /// Hands the fields down to the particles.
    fn distribute(&mut self, id: usize) {
        let plant = self.plant;
        let head = &plant.heads[id];
        let field = *self.field(id);
        if head.is_leaf() {
            for p in head.first as usize..head.last as usize {
                let [x, y, z, _] = plant.places[p];
                let (phi, accel) = field.evaluate(sub([x, y, z], head.center));
                let pull = &mut self.pull[p - self.first];
                pull[3] += phi;
                (0..3).for_each(|k| pull[k] += 1. * accel[k]);
            }
        }
        for &child in plant.children(head) {
            let center = plant.heads[child as usize].center;
            let below = self.field(child as usize);
            below.inherit(field, sub(center, head.center));
            self.distribute(child as usize);
        }
    }
}

/// Potential and force over distance below the softening radius, for unit masses.
/// These are [`ShortRangeKernel::potential`] and [`ShortRangeKernel::radial_factor`]
/// without the Gaussian, in a form that the compiler turns into vectors.
#[inline]
fn softened(kernel: &ShortRangeKernel, r: f64) -> [f64; 2] {
    let x = r / kernel.spline_radius;
    let inner = [
        -14. / 5. + x * x * (16. / 3. + x * x * (-48. / 5. + 32. / 5. * x)),
        32. / 3. + x * x * (32. * x - 192. / 5.),
    ];
    let outer = [
        -16. / 5.
            + x * x * (32. / 3. + x * (-16. + x * (48. / 5. - 32. / 15. * x)))
            + 1. / (15. * x),
        64. / 3. - 48. * x + x * x * (192. / 5. - (32. / 3.) * x) - 1. / (15. * (x * x * x)),
    ];
    let part = if x < 0.5 { inner } else { outer };
    [
        part[0] / kernel.spline_radius,
        part[1] * kernel.inv_spline_cube,
    ]
}

impl Rules {
    /// Adds the sources one after another to at most `W` particles. Source
    /// `own + t` is particle `t` itself.
    fn attract<const W: usize>(
        &self,
        sources: &[[f64; 4]],
        own: usize,
        places: &[[f64; 4]],
        pull: &mut [[f64; 4]],
    ) {
        let count = places.len();
        let spline = self.kernel.spline_radius;
        let mut place = [[0.; W]; 3];
        let mut sum = [[0.; W]; 4];
        for (t, (x, pull)) in places.iter().zip(&*pull).enumerate() {
            (0..3).for_each(|k| place[k][t] = x[k]);
            (0..4).for_each(|k| sum[k][t] = pull[k]);
        }
        for (s, source) in sources.iter().enumerate() {
            let mut delta = [[0.; W]; 3];
            for k in 0..3 {
                for t in 0..W {
                    delta[k][t] = source[k] - place[k][t];
                }
            }
            let (mut r, mut f, mut phi) = ([0.; W], [0.; W], [0.; W]);
            let mut near = 0_u64;
            for t in 0..W {
                let [x, y, z] = [delta[0][t], delta[1][t], delta[2][t]];
                let square = x * x + y * y + z * z;
                r[t] = square.sqrt();
                let g = self.gravity / r[t];
                phi[t] = -g;
                f[t] = g / square;
                near += u64::from(r[t] < spline);
            }
            if near > 0 {
                for t in 0..W {
                    let soft = softened(&self.kernel, r[t]);
                    if r[t] < spline {
                        phi[t] = self.gravity * soft[0];
                        f[t] = self.gravity * soft[1];
                    }
                }
                let own = s.wrapping_sub(own);
                if own < count {
                    (phi[own], f[own]) = (0., 0.);
                }
            }
            let mass = source[3];
            for t in 0..W {
                let scale = mass * f[t];
                for k in 0..3 {
                    sum[k][t] += scale * delta[k][t];
                }
                sum[3][t] += mass * phi[t];
            }
        }
        for (t, pull) in pull.iter_mut().enumerate() {
            *pull = from_fn(|k| sum[k][t]);
        }
    }

    /// Work of the pair for one of its nodes, in exact pairs. The ratios are
    /// measured ones.
    fn cost(&self, plant: &Plant, i: u32, j: u32) -> u64 {
        let (a, b) = (&plant.heads[i as usize], &plant.heads[j as usize]);
        if i == j {
            return (a.len() * a.len()) as u64;
        }
        1 + match self.step(plant, a, b) {
            Step::Accept => 3,
            Step::Leaves => {
                4 + a.len().next_multiple_of(4) as u64 * b.len().next_multiple_of(4) as u64
            }
            Step::OpenLeft => (plant.children(a).iter())
                .map(|&child| self.cost(plant, child, j))
                .sum(),
            Step::OpenRight => (plant.children(b).iter())
                .map(|&child| self.cost(plant, i, child))
                .sum(),
        }
    }

    /// Runs of units, one for each process, with about the same work.
    fn shares(&self, plant: &Plant, units: &Units, pairs: &[[u32; 2]], size: usize) -> Vec<usize> {
        let n = units.roots.len();
        if size == 1 {
            return vec![0, n];
        }
        // Few of the pairs tell enough about all of them.
        const SOME: usize = 61;
        // Work for the fields at each particle.
        const PARTICLE: u64 = 4;
        let add = |mut work: Vec<u64>, k: usize| {
            let [i, j] = pairs[k * SOME];
            let mut cost = None;
            for node in [i, j] {
                let unit = units.of[node as usize] as usize;
                if unit < n {
                    work[unit] += *cost.get_or_insert_with(|| self.cost(plant, i, j));
                }
            }
            work
        };
        let mut work = (0..pairs.len().div_ceil(SOME))
            .into_par_iter()
            .with_min_len(1024)
            .fold(|| vec![0; n], add)
            .reduce(
                || vec![0; n],
                |mut a, b| {
                    a.iter_mut().zip(b).for_each(|(a, b)| *a += b);
                    a
                },
            );
        for (work, ends) in work.iter_mut().zip(units.starts.windows(2)) {
            *work = *work * SOME as u64 + PARTICLE * u64::from(ends[1] - ends[0]);
        }
        let total: u64 = work.iter().sum::<u64>().max(1);
        let mut cuts = vec![0];
        let mut done = 0;
        for (unit, work) in work.iter().enumerate() {
            // The unit goes to the side that holds most of it.
            while cuts.len() < size
                && (2 * done + work) * size as u64 >= 2 * total * cuts.len() as u64
            {
                cuts.push(unit);
            }
            done += work;
        }
        cuts.resize(size, n);
        cuts.push(n);
        cuts
    }
}

/// Joins parts in their order.
fn joined<T: Copy + Default + Send + Sync>(parts: &[Vec<T>]) -> Vec<T> {
    let mut all = vec![T::default(); parts.iter().map(Vec::len).sum()];
    let mut rest = &mut all[..];
    let places: Vec<_> = (parts.iter())
        .map(|part| (take(&mut rest, part.len()), part))
        .collect();
    let places = places.into_par_iter();
    places.for_each(|(place, part)| place.copy_from_slice(part));
    all
}

/// Whether all processes hold the same numbers. Processors that round a
/// library function differently would let the states drift apart.
fn alike(matter: &[[f64; 4]]) -> bool {
    let Some(peers) = current().filter(|peers| peers.size() > 1) else {
        return true;
    };
    let pieces: Vec<u64> = matter
        .par_chunks(PIECE)
        .map(|piece| {
            piece.iter().flatten().fold(0, |sum: u64, x| {
                (sum.rotate_left(5) ^ x.to_bits()).wrapping_mul(0x9E37_79B9_7F4A_7C15)
            })
        })
        .collect();
    let sum = pieces.iter().fold(matter.len() as u64, |sum, piece| {
        (sum.rotate_left(5) ^ piece).wrapping_mul(0x9E37_79B9_7F4A_7C15)
    });
    // Two halves, since a message holds numbers and not bits.
    let halves = vec![(sum >> 32) as f64, (sum & 0xFFFF_FFFF) as f64];
    share(&*peers, halves).is_ok_and(|all| all.iter().all(|other| *other == all[0]))
}

/// Newtonian accelerations of particles with the given positions and masses.
///
/// Inside a scope of [`mhd_parallel::peers`], where every process must pass the same
/// particles, each one finds a part of the accelerations. All return the same result.
pub fn isolated_pull(
    matter: &[[f64; 4]],
    gravity: f64,
    epsilon: f64,
    theta: f64,
) -> Result<Pull, Error> {
    positive(gravity, "isolated G")?;
    let n = matter.len();
    if n == 0 || n >= u32::MAX as usize {
        return Err(Error::Invalid("isolated force layout"));
    }
    if matter.par_iter().flatten().any(|x| !x.is_finite()) {
        return Err(Error::Nonrepresentable("isolated particle"));
    }
    Opening::new(theta, Multipole::Quadrupole)?;
    let kernel = isolated::kernel(epsilon)?;
    let rules = Rules {
        kernel,
        gravity,
        theta,
    };
    if !alike(matter) {
        return Err(Error::Invalid("processes with different particles"));
    }
    let plant = noted("gravity tree", || Plant::new(matter, kernel.spline_radius))?;
    let plant = &plant;
    let pairs: Vec<[u32; 2]> = noted("gravity pairs", || {
        let root = plant.root() as u32;
        let mut coarse = Vec::new();
        rules.frontier(plant, root, root, COARSE, &mut coarse);
        let parts: Vec<Vec<[u32; 2]>> = coarse
            .into_par_iter()
            .map(|[i, j]| {
                let mut pairs = Vec::new();
                rules.frontier(plant, i, j, SMALL, &mut pairs);
                pairs
            })
            .collect();
        joined(&parts)
    });
    if pairs.len() > (u32::MAX >> 1) as usize {
        return Err(Error::Invalid("isolated force layout"));
    }
    let units = &Units::new(plant);
    let peers = current().filter(|peers| peers.size() > 1);
    let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
    let cuts = noted("gravity shares", || {
        rules.shares(plant, units, &pairs, size)
    });
    let own = cuts[rank]..cuts[rank + 1];
    let index = &noted("gravity index", || Index::new(plant, units, &pairs, &own));
    let above = noted("gravity upper", || {
        above(plant, rules, units, (&pairs, index), own.len())
    });
    let out: Vec<Vec<[f64; 4]>> = noted("gravity walk", || {
        own.into_par_iter()
            .enumerate()
            .with_max_len(1)
            .map_init(
                || Work::new(plant, rules),
                |work, (k, unit)| work.unit((units, unit, k), (&pairs, index), &above),
            )
            .collect()
    });
    noted("gravity sum", || {
        // Accelerations of the own particles in tree order, and the sum of mass times
        // potential in each unit.
        let first = units.starts[cuts[rank]] as usize;
        let places = &plant.places[first..units.starts[cuts[rank + 1]] as usize];
        let mut own = vec![0.; 3 * places.len()];
        let (mut rest, mut left) = (&mut own[..], places);
        let mut parts = Vec::with_capacity(out.len());
        for unit in &out {
            let (masses, more) = left.split_at(unit.len());
            parts.push((unit, take(&mut rest, 3 * unit.len()), masses));
            left = more;
        }
        let binding: Vec<f64> = parts
            .into_par_iter()
            .map(|(unit, own, masses)| {
                let mut sum = 0.;
                let rows = own.as_chunks_mut::<3>().0.iter_mut();
                for ((row, pull), body) in rows.zip(unit).zip(masses) {
                    row.copy_from_slice(&pull[..3]);
                    sum += pull[3] * body[3];
                }
                sum
            })
            .collect();
        let (all, binding) = match &peers {
            None => (own, binding),
            Some(peers) => {
                let share = |own| share_joined(&**peers, own).map_err(|_| Error::Invalid("peers"));
                (share(own)?, share(binding)?)
            }
        };
        let all = all.as_chunks::<3>().0;
        if all.len() != n {
            return Err(Error::Invalid("peers"));
        }
        // Where each particle of the input is in the tree.
        let place: Vec<AtomicU32> = (0..n).into_par_iter().map(|_| AtomicU32::new(0)).collect();
        (plant.order.par_iter().enumerate().with_min_len(PIECE))
            .for_each(|(place_of, &i)| place[i as usize].store(place_of as u32, Relaxed));
        let acceleration: Vec<Vec3> = place
            .par_iter()
            .with_min_len(PIECE)
            .map(|place| all[place.load(Relaxed) as usize])
            .collect();
        let twice: f64 = binding.iter().sum();
        if !twice.is_finite() || acceleration.par_iter().flatten().any(|x| !x.is_finite()) {
            return Err(Error::Nonrepresentable("isolated force"));
        }
        Ok(Pull {
            acceleration,
            energy: 0.5 * twice,
        })
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ParticleId;
    use mhd_parallel::peers::local;

    /// Two clumps of different mass, a stream, and particles in one place.
    fn matter(n: usize) -> Vec<[f64; 4]> {
        let mut state = 7_u64;
        let mut random = || {
            state = state
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (state >> 11) as f64 / (1_u64 << 53) as f64
        };
        (0..n)
            .map(|i| {
                let x: Vec3 = from_fn(|_| random() - 0.5);
                let r = 30. * random().powi(4);
                let (at, m) = match i % 5 {
                    0..3 => (0., 1e-3),
                    3 => (90., 4e-3),
                    _ => (90. * random(), 1e-5),
                };
                let size = dot(x, x).sqrt();
                let place = |k: usize| at + r * x[k] / size;
                if i < 40 {
                    [1., 2., 3., m]
                } else {
                    [place(0), place(1), place(2), m]
                }
            })
            .collect()
    }

    fn reference(matter: &[[f64; 4]]) -> ShortForces {
        let particles: Vec<_> = matter
            .iter()
            .enumerate()
            .map(|(i, x)| {
                let id = ParticleId::new(EntityId::new(0, i as u64));
                let place = [x[0], x[1], x[2]];
                ComovingParticle::from_canonical_momentum(id, x[3], place, [0.; 3]).unwrap()
            })
            .collect();
        let one = NonZeroUsize::MIN;
        isolated_share_with_lanes(&particles, 43007.1, 0.1, 0.5, 0, one, one).unwrap()
    }

    #[test]
    fn the_short_form_of_the_softening_has_the_same_bits() {
        let kernel = isolated::kernel(0.137).unwrap();
        for i in 0..100_000 {
            let r = f64::from(i) * 1e-5 * kernel.spline_radius;
            let found = softened(&kernel, r).map(f64::to_bits);
            let expected = [kernel.potential(r, 0.), kernel.radial_factor(r)];
            assert_eq!(found, expected.map(f64::to_bits), "{r}");
        }
    }

    #[test]
    fn any_number_of_processes_repeats_the_reference() {
        for n in [1, 2, 50, 4000, 30_000] {
            let matter = matter(n);
            let expected = reference(&matter);
            let pull = |_| isolated_pull(&matter, 43007.1, 0.1, 0.5).unwrap();
            let alone = pull(0);
            // Nodes with more particles than `BIG` round their moments in another way.
            let free = if n > BIG { 1e-11 } else { 0. };
            let pairs = alone.acceleration.iter().zip(&expected.acceleration);
            for (found, expected) in pairs {
                let error = sub(*found, *expected);
                let (error, size) = (dot(error, error), dot(*expected, *expected));
                assert!(error.sqrt() <= free * size.sqrt(), "{n} {error} {size}");
            }
            let error = (alone.energy - expected.energy).abs();
            assert!(error <= 1e-12 * expected.energy.abs(), "{n} {error}");
            for size in [2, 5] {
                for found in local::run(size, pull) {
                    assert_eq!(found.acceleration, alone.acceleration, "{n} {size}");
                    assert_eq!(found.energy, alone.energy, "{n} {size}");
                }
            }
        }
    }
}
