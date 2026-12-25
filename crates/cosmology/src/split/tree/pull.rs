//! Isolated gravity of all particles for processes that hold the same ones.
//!
//! The sums are those of [`isolated_share_with_lanes`] for one rank, addition
//! by addition. Lane `k` of `n` takes every `n`-th pair of the frontier from
//! the `k`-th one, and the lanes are added in a fixed order. A process carries
//! out the additions of its own particles only: a run of the tree order whose
//! ends split no node of a pair that is opened. A pair between two processes
//! is therefore looked at by both. The result does not depend on their number
//! or on the threads.
use super::*;
use mhd_parallel::peers::{current, noted, share};
use rayon::prelude::*;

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
    nodes: Vec<Node>,
    length: f64,
}

/// A part of the tree in its final order.
enum Branch {
    /// Children count from the first node of the branch.
    Whole(Vec<Node>),
    Parted(Box<Node>, Vec<Branch>),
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

/// Moments of a node, without its children. As [`Tree::build`].
fn summary(entries: &[Entry], first: usize) -> Result<(Node, f64), Error> {
    let origin = position(&entries[0]);
    let (mut mass, mut center) = (0., [0.; 3]);
    for entry in entries {
        let m = entry.0[3];
        mass += m;
        add_scaled(&mut center, m, sub(position(entry), origin));
    }
    positive(mass, "tree node mass")?;
    let center = finite_vector(from_fn(|k| origin[k] + center[k] / mass), "tree center")?;
    let mut second = [[0.; 3]; 3];
    let mut square = 0.0_f64;
    for entry in entries {
        let d = sub(position(entry), center);
        square = square.max(dot(d, d));
        for (row, x) in second.iter_mut().zip(d) {
            add_scaled(row, entry.0[3] * x, d);
        }
    }
    if !square.is_finite() || second.iter().flatten().any(|x| !x.is_finite()) {
        return Err(Error::Nonrepresentable("tree node moments"));
    }
    let node = Node {
        members: first..first + entries.len(),
        children: Vec::new(),
        center,
        radius: square.sqrt(),
        mass,
        second,
        low: 0,
        high: 0,
    };
    Ok((node, square))
}

/// Sorts the entries into octants and returns the parts that are not empty.
fn divide<'a>(
    mut entries: &'a mut [Entry],
    mut first: usize,
    cube: &Cube,
) -> Vec<(&'a mut [Entry], usize, Cube)> {
    let key = |entry: &Entry| cube.slot(position(entry));
    if entries.len() > BIG {
        entries.par_sort_by_key(key);
    } else {
        entries.sort_by_key(key);
    }
    let mut parts = Vec::with_capacity(8);
    for slot in 0..8 {
        let count = entries.partition_point(|entry| key(entry) <= slot);
        let (part, rest) = entries.split_at_mut(count);
        if count > 0 {
            parts.push((part, first, cube.part(slot)));
        }
        entries = rest;
        first += count;
    }
    parts
}

fn opens(count: usize, cube: &Cube, square: f64) -> bool {
    count > LEAF && cube.depth < DEPTH && square > 0.
}

fn whole(
    entries: &mut [Entry],
    first: usize,
    cube: &Cube,
    nodes: &mut Vec<Node>,
) -> Result<usize, Error> {
    let (mut node, square) = summary(entries, first)?;
    if opens(entries.len(), cube, square) {
        for (part, first, cube) in divide(entries, first, cube) {
            node.children.push(whole(part, first, &cube, nodes)?);
        }
    }
    nodes.push(node);
    Ok(nodes.len() - 1)
}

fn branch(entries: &mut [Entry], first: usize, cube: &Cube) -> Result<Branch, Error> {
    if entries.len() <= BIG {
        let mut nodes = Vec::new();
        whole(entries, first, cube, &mut nodes)?;
        return Ok(Branch::Whole(nodes));
    }
    let (node, square) = summary(entries, first)?;
    let parts = if opens(entries.len(), cube, square) {
        divide(entries, first, cube)
            .into_par_iter()
            .map(|(part, first, cube)| branch(part, first, &cube))
            .collect::<Result<_, _>>()?
    } else {
        Vec::new()
    };
    Ok(Branch::Parted(Box::new(node), parts))
}

impl Branch {
    /// Appends the nodes in runs with the number of nodes before each run.
    /// Returns the index of the last node, which is the root of the branch.
    fn gather(self, count: &mut usize, runs: &mut Vec<(usize, Vec<Node>)>) -> usize {
        let run = match self {
            Self::Whole(nodes) => nodes,
            Self::Parted(mut node, parts) => {
                node.children = parts.into_iter().map(|p| p.gather(count, runs)).collect();
                // These children are final. The run starts at zero for them.
                runs.push((0, vec![*node]));
                *count += 1;
                return *count - 1;
            }
        };
        let first = *count;
        *count += run.len();
        runs.push((first, run));
        *count - 1
    }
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
        let (mut count, mut runs) = (0, Vec::new());
        branch(&mut entries, 0, &cube)?.gather(&mut count, &mut runs);
        let mut nodes = Vec::with_capacity(count);
        for (first, run) in runs {
            nodes.extend(run.into_iter().map(|mut node| {
                node.children.iter_mut().for_each(|child| *child += first);
                node
            }));
        }
        let mut children = Vec::with_capacity(count);
        let heads = nodes
            .iter()
            .map(|node| {
                let before = children.len() as u32;
                children.extend(node.children.iter().map(|&child| child as u32));
                Head {
                    center: node.center,
                    radius: node.radius,
                    first: node.members.start as u32,
                    last: node.members.end as u32,
                    children: [before, children.len() as u32],
                }
            })
            .collect();
        let (places, order) = entries.into_par_iter().unzip();
        Ok(Self {
            places,
            order,
            heads,
            children,
            nodes,
            length,
        })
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
    Accept(Vec3, f64),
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
            Step::Accept(r, d)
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
            Step::Accept(..) | Step::Leaves => out.push([i, j]),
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

/// The part of one lane that acts on the own particles.
struct Lane<'a> {
    plant: &'a Plant,
    rules: Rules,
    own: Range<usize>,
    /// Acceleration and potential of the own particles.
    pull: Vec<[f64; 4]>,
    /// Of the nodes with own particles, see [`Lane::slot`].
    fields: Vec<Field>,
    kept: &'a Kept,
}

/// The nodes that hold particles of a range.
struct Kept {
    /// Those within the range follow each other.
    inner: Range<usize>,
    /// Those that reach beyond it.
    outer: Vec<u32>,
}

impl Kept {
    fn new(plant: &Plant, own: &Range<usize>) -> Self {
        let (mut inner, mut outer) = (0..0, Vec::new());
        let mut open = vec![plant.root() as u32];
        while let Some(node) = open.pop() {
            let head = &plant.heads[node as usize];
            let (first, last) = (head.first as usize, head.last as usize);
            if last <= own.start || first >= own.end {
                continue;
            }
            if first < own.start || last > own.end {
                outer.push(node);
                open.extend(plant.children(head));
                continue;
            }
            // The first descendant begins the run of a subtree.
            let mut least = node as usize;
            while let Some(&child) = plant.children(&plant.heads[least]).first() {
                least = child as usize;
            }
            inner = if inner.is_empty() {
                least..node as usize + 1
            } else {
                inner.start.min(least)..inner.end.max(node as usize + 1)
            };
        }
        outer.sort_unstable();
        Self { inner, outer }
    }

    fn slot(&self, node: usize) -> usize {
        if self.inner.contains(&node) {
            // Nodes that reach beyond the range can lie between these.
            node - self.inner.start
        } else {
            let found = self.outer.partition_point(|&x| (x as usize) < node);
            debug_assert_eq!(self.outer.get(found), Some(&(node as u32)));
            self.inner.len() + found
        }
    }

    fn len(&self) -> usize {
        self.inner.len() + self.outer.len()
    }
}

/// Which of two nodes hold own particles.
#[derive(Clone, Copy)]
struct Sides {
    left: bool,
    right: bool,
}

const WIDTH: usize = LEAF;

impl Lane<'_> {
    fn holds(&self, head: &Head) -> bool {
        (head.first as usize) < self.own.end && self.own.start < head.last as usize
    }

    fn visit(&mut self, i: u32, j: u32) {
        let heads = &self.plant.heads;
        let sides = Sides {
            left: self.holds(&heads[i as usize]),
            right: self.holds(&heads[j as usize]),
        };
        if i == j && sides.left {
            self.within(i);
        } else if sides.left || sides.right {
            self.between(i, j, sides);
        }
    }

    fn within(&mut self, i: u32) {
        let plant = self.plant;
        let a = &plant.heads[i as usize];
        if a.is_leaf() {
            let both = Sides {
                left: true,
                right: true,
            };
            for p in a.first as usize..a.last as usize {
                self.exact(p, p + 1..a.last as usize, both);
            }
            return;
        }
        let children = plant.children(a);
        for (k, &left) in children.iter().enumerate() {
            self.visit(left, left);
            for &right in &children[k + 1..] {
                self.visit(left, right);
            }
        }
    }

    fn between(&mut self, i: u32, j: u32, sides: Sides) {
        let plant = self.plant;
        let (a, b) = (&plant.heads[i as usize], &plant.heads[j as usize]);
        match self.rules.step(plant, a, b) {
            Step::Accept(r, d) => self.interaction(i as usize, j as usize, r, d, sides),
            Step::Leaves => {
                for p in a.first as usize..a.last as usize {
                    self.exact(p, b.first as usize..b.last as usize, sides);
                }
            }
            Step::OpenLeft => {
                for &child in plant.children(a) {
                    self.between(child, j, sides);
                }
            }
            Step::OpenRight => {
                for &child in plant.children(b) {
                    self.between(i, child, sides);
                }
            }
        }
    }

    fn interaction(&mut self, i: usize, j: usize, r: Vec3, d: f64, sides: Sides) {
        let (a, b) = (&self.plant.nodes[i], &self.plant.nodes[j]);
        let c = (self.rules.kernel).couple(Multipole::Quadrupole, true, 0., a, b, r, d);
        for (id, side, wanted) in [(i, Side::Left, sides.left), (j, Side::Right, sides.right)] {
            if wanted {
                let field = &mut self.fields[self.kept.slot(id)];
                c.act(self.rules.gravity, a, b, side, field);
            }
        }
    }

    /// One particle and those of a range, one after another.
    fn exact(&mut self, p: usize, range: Range<usize>, sides: Sides) {
        let (plant, rules) = (self.plant, self.rules);
        let [x, y, z, a] = plant.places[p];
        let start = self.own.start;
        let mut sum = if sides.left {
            self.pull[p - start]
        } else {
            [0.; 4]
        };
        let mut first = range.start;
        while first < range.end {
            let last = (first + WIDTH).min(range.end);
            let others = &plant.places[first..last];
            let count = others.len();
            let mut delta = [[0.; WIDTH]; 3];
            let mut square = [0.; WIDTH];
            let (mut k, mut f) = ([0.; WIDTH], [0.; WIDTH]);
            let mut near = false;
            for (q, other) in others.iter().enumerate() {
                let d = [other[0] - x, other[1] - y, other[2] - z];
                (0..3).for_each(|axis| delta[axis][q] = d[axis]);
                square[q] = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
            }
            for q in 0..WIDTH {
                let r = square[q].sqrt();
                let g = rules.gravity / r;
                k[q] = -g;
                f[q] = g / square[q];
                near |= r < rules.kernel.spline_radius;
            }
            if near {
                for q in 0..count {
                    let r = square[q].sqrt();
                    if r < rules.kernel.spline_radius {
                        k[q] = rules.gravity * rules.kernel.potential(r, 0.);
                        f[q] = rules.gravity * rules.kernel.radial_factor(r);
                    }
                }
            }
            if sides.left {
                for (q, other) in others.iter().enumerate() {
                    let scale = other[3] * f[q];
                    for axis in 0..3 {
                        sum[axis] += scale * delta[axis][q];
                    }
                    sum[3] += other[3] * k[q];
                }
            }
            if sides.right {
                let pulls = &mut self.pull[first - start..last - start];
                for (q, pull) in pulls.iter_mut().enumerate() {
                    let scale = -a * f[q];
                    for axis in 0..3 {
                        pull[axis] += scale * delta[axis][q];
                    }
                    pull[3] += a * k[q];
                }
            }
            first = last;
        }
        if sides.left {
            self.pull[p - start] = sum;
        }
    }

    /// Hands the fields down to the own particles.
    fn distribute(&mut self, id: usize) {
        let plant = self.plant;
        let head = &plant.heads[id];
        let field = self.fields[self.kept.slot(id)];
        if head.is_leaf() {
            for p in head.first as usize..head.last as usize {
                let [x, y, z, _] = plant.places[p];
                let (phi, accel) = field.evaluate(sub([x, y, z], head.center));
                let pull = &mut self.pull[p - self.own.start];
                pull[3] += phi;
                (0..3).for_each(|k| pull[k] += 1. * accel[k]);
            }
        }
        for &child in plant.children(head) {
            let below = &plant.heads[child as usize];
            if self.holds(below) {
                let slot = self.kept.slot(child as usize);
                self.fields[slot].inherit(field, sub(below.center, head.center));
                self.distribute(child as usize);
            }
        }
    }
}

/// Runs of particles, one for each process, with about the same work.
fn shares(plant: &Plant, pairs: &[Vec<[u32; 2]>], size: usize) -> Vec<usize> {
    let n = plant.places.len();
    if size == 1 {
        return vec![0, n];
    }
    // No opened node of the frontier crosses the ends of these.
    let mut ends = Vec::new();
    let mut open = vec![plant.root() as u32];
    while let Some(node) = open.pop() {
        let head = &plant.heads[node as usize];
        if head.len() <= SMALL || head.is_leaf() {
            ends.push(head.last as usize);
        } else {
            open.extend(plant.children(head).iter().rev());
        }
    }
    // Every particle costs something, and so does every partner of a node.
    let work = pairs
        .par_iter()
        .fold(
            || vec![0_u64; ends.len()],
            |mut work, pairs| {
                for &[i, j] in pairs {
                    let (a, b) = (&plant.heads[i as usize], &plant.heads[j as usize]);
                    if a.len().max(b.len()) > SMALL {
                        continue;
                    }
                    let cost = (a.len() * b.len()).min(32 * (a.len() + b.len())) as u64;
                    for head in [a, b] {
                        work[ends.partition_point(|&end| end <= head.first as usize)] += cost;
                    }
                }
                work
            },
        )
        .reduce(
            || vec![0_u64; ends.len()],
            |mut a, b| {
                a.iter_mut().zip(b).for_each(|(a, b)| *a += b);
                a
            },
        );
    let total: u64 = work.iter().sum::<u64>().max(1);
    let mut cuts = vec![0];
    let mut done = 0;
    for (end, work) in ends.iter().zip(&work) {
        // The unit goes to the side that holds most of it.
        while cuts.len() < size && (2 * done + work) * size as u64 >= 2 * total * cuts.len() as u64
        {
            cuts.push(end - unit(&ends, *end));
        }
        done += work;
    }
    cuts.resize(size, n);
    cuts.push(n);
    cuts
}

/// Number of particles of the unit that stops at `end`.
fn unit(ends: &[usize], end: usize) -> usize {
    let place = ends.partition_point(|&x| x < end);
    end - if place > 0 { ends[place - 1] } else { 0 }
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
/// `sums` fixes the order of the additions. Inside a scope of
/// [`mhd_parallel::peers`], where every process must pass the same particles,
/// each one finds a part of the accelerations. All return the same result.
pub fn isolated_pull(
    matter: &[[f64; 4]],
    gravity: f64,
    epsilon: f64,
    theta: f64,
    sums: NonZeroUsize,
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
    let pairs: Vec<Vec<[u32; 2]>> = noted("gravity pairs", || {
        let root = plant.root() as u32;
        let mut coarse = Vec::new();
        rules.frontier(plant, root, root, COARSE, &mut coarse);
        coarse
            .into_par_iter()
            .map(|[i, j]| {
                let mut pairs = Vec::new();
                rules.frontier(plant, i, j, SMALL, &mut pairs);
                pairs
            })
            .collect()
    });
    let peers = current().filter(|peers| peers.size() > 1);
    let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
    let cuts = noted("gravity shares", || shares(plant, &pairs, size));
    let own = cuts[rank]..cuts[rank + 1];
    let kept = &Kept::new(plant, &own);
    let count: usize = pairs.iter().map(Vec::len).sum();
    let lanes = sums.get().min(count).max(1);
    let mut found: Vec<Vec<[f64; 4]>> = noted("gravity walk", || {
        (0..lanes)
            .into_par_iter()
            .with_max_len(1)
            .map(|index| {
                let mut lane = Lane {
                    plant,
                    rules,
                    own: own.clone(),
                    pull: vec![[0.; 4]; own.len()],
                    fields: vec![Field::default(); kept.len()],
                    kept,
                };
                let mut next = index;
                for pairs in &pairs {
                    while let Some(&[i, j]) = pairs.get(next) {
                        lane.visit(i, j);
                        next += lanes;
                    }
                    next -= pairs.len();
                }
                if !own.is_empty() {
                    lane.distribute(plant.root());
                }
                lane.pull
            })
            .collect()
    });
    noted("gravity sum", || {
        let mut out = found.pop().unwrap_or_default();
        out.par_chunks_mut(PIECE).enumerate().for_each(|(b, out)| {
            for lane in &found {
                for (sum, value) in out.iter_mut().zip(&lane[b * PIECE..]) {
                    (0..4).for_each(|k| sum[k] += 1. * value[k]);
                }
            }
        });
        drop(found);
        let out = match &peers {
            None => vec![out],
            Some(peers) => {
                let message = out.as_flattened().to_vec();
                let messages = share(&**peers, message).map_err(|_| Error::Invalid("peers"))?;
                let whole = |words: Vec<f64>| words.as_chunks().0.to_vec();
                messages.into_par_iter().map(whole).collect()
            }
        };
        if out.iter().map(Vec::len).sum::<usize>() != n {
            return Err(Error::Invalid("peers"));
        }
        let mut acceleration = vec![[0.; 3]; n];
        let mut twice = 0.;
        let rows = out.iter().flatten().zip(&plant.places).zip(&plant.order);
        for ((pull, place), &i) in rows {
            acceleration[i as usize] = [pull[0], pull[1], pull[2]];
            twice += place[3] * pull[3];
        }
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

    fn reference(matter: &[[f64; 4]], lanes: usize) -> ShortForces {
        let particles: Vec<_> = matter
            .iter()
            .enumerate()
            .map(|(i, x)| {
                let id = ParticleId::new(EntityId::new(0, i as u64));
                let place = [x[0], x[1], x[2]];
                ComovingParticle::from_canonical_momentum(id, x[3], place, [0.; 3]).unwrap()
            })
            .collect();
        let lanes = NonZeroUsize::new(lanes).unwrap();
        isolated_share_with_lanes(&particles, 43007.1, 0.1, 0.5, 0, NonZeroUsize::MIN, lanes)
            .unwrap()
    }

    #[test]
    fn any_number_of_processes_repeats_the_reference() {
        for (n, lanes) in [(1, 3), (2, 1), (50, 7), (30_000, 1), (30_000, 96)] {
            let matter = matter(n);
            let expected = reference(&matter, lanes);
            for size in [1, 2, 5] {
                for found in local::run(size, |_| {
                    let lanes = NonZeroUsize::new(lanes).unwrap();
                    isolated_pull(&matter, 43007.1, 0.1, 0.5, lanes).unwrap()
                }) {
                    assert_eq!(found.acceleration, expected.acceleration, "{n} {size}");
                    let error = (found.energy - expected.energy).abs();
                    assert!(error <= 1e-12 * expected.energy.abs(), "{n} {size} {error}");
                }
            }
        }
    }
}
