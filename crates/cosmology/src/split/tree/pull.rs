//! Isolated gravity of particles that several processes divide.
//!
//! The pairs of nodes are those of [`isolated_share_with_lanes`] with one lane, in
//! the same order. Here one task adds up everything that acts on a few particles
//! near each other, so the data stay in the cache. It looks at both signs of a pair
//! only if both nodes are its own. The result does not depend on the number of
//! processes or threads.
//!
//! The processes agree on the upper part of the tree (`build`). Each one then
//! builds a run of branches, which follow each other along the tree, borrows the nodes that
//! its particles need from the branches of others (`borrow`) and does the tasks of
//! its own particles.
mod borrow;
mod build;
use super::*;
use mhd_parallel::peers::{Peers, current, noted, own_range, share_joined};
use rayon::prelude::*;
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};

/// Pairs of nodes with at most this many particles are not divided further.
const SMALL: usize = 256;
/// Pairs of nodes up to this size are opened by one thread.
const COARSE: usize = 8192;

/// Accelerations in input order, for all particles.
#[derive(Debug)]
pub struct Pull {
    pub acceleration: Vec<Vec3>,
    pub energy: f64,
}

/// Takes the first values of a slice.
fn take<'a, T>(rest: &mut &'a mut [T], count: usize) -> &'a mut [T] {
    let (own, more) = std::mem::take(rest).split_at_mut(count);
    *rest = more;
    own
}

/// What the opening test reads.
#[derive(Clone, Copy)]
struct Head {
    center: Vec3,
    radius: f64,
    /// Place of the first particle, or `u32::MAX` if they are not here.
    first: u32,
    count: u32,
    /// Range in `Plant::children`. `CLOSED` if the node has children that are not here.
    children: [u32; 2],
}

/// No walk of this process may open such a node. It would panic.
const CLOSED: [u32; 2] = [1, 0];

impl Head {
    fn len(&self) -> usize {
        self.count as usize
    }
    fn is_leaf(&self) -> bool {
        self.children[0] == self.children[1]
    }
    fn places(&self) -> Range<usize> {
        self.first as usize..self.first as usize + self.count as usize
    }
}

/// The part of the octree that one process needs: the branches with its own
/// particles, what they need from the others, and all nodes above the branches.
/// Children come before their parent, and the root is last.
struct Plant {
    /// Position and mass, the own ones first.
    places: Vec<[f64; 4]>,
    /// Number of own particles.
    own: usize,
    heads: Vec<Head>,
    children: Vec<u32>,
    moments: Vec<Moments>,
    /// Whether a node holds particles of this process.
    mine: Vec<bool>,
    length: f64,
}

impl Plant {
    /// The first node of the run of a subtree with own particles only.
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

    /// Pairs that act on own particles, in the order of the serial walk, divided down
    /// to `limit` particles.
    fn frontier(&self, plant: &Plant, i: u32, j: u32, limit: usize, out: &mut Vec<[u32; 2]>) {
        if !plant.mine[i as usize] && !plant.mine[j as usize] {
            return;
        }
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

const NOBODY: u32 = u32::MAX;

/// Small subtrees that follow each other and hold all own particles. No opened
/// node of the frontier crosses their ends.
struct Units {
    roots: Vec<u32>,
    /// Parent of each unit, or the unit itself if it is the root.
    parents: Vec<u32>,
    /// The nodes above the units, from the root down.
    upper: Vec<u32>,
    /// For each node, the unit that holds it. The nodes of `upper` count on from
    /// the last unit. `NOBODY` for the nodes of others.
    of: Vec<u32>,
}

impl Units {
    fn new(plant: &Plant) -> Self {
        let root = plant.root() as u32;
        let (mut roots, mut parents, mut upper) = (Vec::new(), Vec::new(), Vec::new());
        let mut open = vec![(root, root)];
        open.retain(|&(root, _)| plant.mine[root as usize]);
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
                        .filter(|&&child| plant.mine[child as usize])
                        .map(|&child| (child, node)),
                );
            }
        }
        let mut of = vec![NOBODY; plant.heads.len()];
        for (unit, &root) in roots.iter().enumerate() {
            of[plant.base(root)..=root as usize].fill(unit as u32);
        }
        for (row, &node) in upper.iter().enumerate() {
            of[node as usize] = (roots.len() + row) as u32;
        }
        Self {
            roots,
            parents,
            upper,
            of,
        }
    }
}

/// For the units and the nodes above them, the pairs of the frontier that act on them.
struct Index {
    starts: Vec<usize>,
    entries: Vec<AtomicU32>,
}

impl Index {
    fn new(units: &Units, pairs: &[[u32; 2]]) -> Self {
        let count = units.roots.len() + units.upper.len();
        let visit = |k: usize, found: &mut dyn FnMut(usize, Entry32)| {
            let [i, j] = pairs[k];
            for (side, node) in [(0, i), (1, j)] {
                let unit = units.of[node as usize];
                if unit != NOBODY && (side == 0 || i != j) {
                    found(unit as usize, (k as u32) << 1 | side);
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

    /// In the order of the frontier. The nodes above follow after the last unit.
    fn of(&self, unit: usize) -> impl Iterator<Item = Entry32> {
        let entries = &self.entries[self.starts[unit]..self.starts[unit + 1]];
        entries.iter().map(|entry| entry.load(Relaxed))
    }
}

/// Fields of the nodes above the units, handed down, in the order of `Units::upper`.
fn above(
    plant: &Plant,
    rules: Rules,
    units: &Units,
    (pairs, index): (&[[u32; 2]], &Index),
) -> Vec<Field> {
    let mut fields: Vec<Field> = (0..units.upper.len())
        .into_par_iter()
        .map(|row| {
            let mut field = Field::default();
            for entry in index.of(units.roots.len() + row) {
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
            let of = units.of[child as usize];
            let row = (of as usize).checked_sub(units.roots.len());
            if let Some(row) = row.filter(|_| of != NOBODY) {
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
    /// Work for the unit, in exact pairs. The ratios are measured ones.
    cost: u64,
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
            cost: 0,
        }
    }

    /// Accelerations and potentials of the particles of a unit, and its cost.
    fn unit(
        &mut self,
        (units, unit): (&Units, usize),
        (pairs, index): (&[[u32; 2]], &Index),
        above: &[Field],
    ) -> (Vec<[f64; 4]>, u64) {
        let plant = self.plant;
        let root = units.roots[unit] as usize;
        let head = &plant.heads[root];
        self.base = plant.base(units.roots[unit]);
        self.first = head.first as usize;
        self.cost = 0;
        self.pull = vec![[0.; 4]; head.len()];
        self.fields.clear();
        self.fields.resize(root + 1 - self.base, Field::default());
        for entry in index.of(unit) {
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
        (std::mem::take(&mut self.pull), self.cost)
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
        self.cost += 1;
        match self.rules.step(plant, a, b) {
            Step::Accept => {
                self.cost += 3;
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
        let first = to.first as usize;
        self.cost += 4 + to.len().next_multiple_of(4) as u64 * from.len() as u64;
        let start = first - self.first;
        let pull = &mut self.pull[start..start + to.len()];
        let sources = &plant.places[from.places()];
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
            for p in head.places() {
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

/// Runs of the parts, one for each process, with about the same work.
fn shares(work: &[u64], size: usize) -> Vec<usize> {
    let total: u64 = work.iter().sum::<u64>().max(1);
    let mut cuts = vec![0];
    let mut done = 0;
    for (part, work) in work.iter().enumerate() {
        // The part goes to the side that holds most of it.
        while cuts.len() < size && (2 * done + work) * size as u64 >= 2 * total * cuts.len() as u64
        {
            cuts.push(part);
        }
        done += work;
    }
    cuts.resize(size, work.len());
    cuts.push(work.len());
    cuts
}

/// Particles of one process, with places, masses and the work for each in the last
/// call, or no work at all if it is not known.
///
/// All processes together hold two rows of particles. The first `first` ones here
/// belong to the first row and the others to the second. Both rows go on
/// from one process to the next one. Only the order in them matters.
#[derive(Clone, Copy, Debug)]
pub struct Matter<'a> {
    pub places: &'a [[f64; 4]],
    pub first: usize,
    pub work: &'a [f64],
}

/// Accelerations of the particles of one process, in their order.
#[derive(Debug)]
pub struct OwnPull {
    pub acceleration: Vec<Vec3>,
    /// Measure of the work for each particle, for the next call.
    pub work: Vec<f64>,
    /// Energy of all particles of all processes.
    pub energy: f64,
}

/// Newtonian accelerations of particles that the processes of a scope of
/// [`mhd_parallel::peers`] divide in any way. The result does not depend on it.
pub fn isolated_own_pull(
    matter: Matter,
    gravity: f64,
    epsilon: f64,
    theta: f64,
) -> Result<OwnPull, Error> {
    positive(gravity, "isolated G")?;
    let n = matter.places.len();
    if matter.first > n || !(matter.work.is_empty() || matter.work.len() == n) {
        return Err(Error::Invalid("isolated force layout"));
    }
    if matter.places.par_iter().flatten().any(|x| !x.is_finite()) {
        return Err(Error::Nonrepresentable("isolated particle"));
    }
    Opening::new(theta, Multipole::Quadrupole)?;
    let kernel = isolated::kernel(epsilon)?;
    let rules = Rules {
        kernel,
        gravity,
        theta,
    };
    let peers = current().filter(|peers| peers.size() > 1);
    let peers = peers.as_deref();
    let (plant, travel) = build::plant(&matter, rules, peers)?;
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
    let index = &noted("gravity index", || Index::new(units, &pairs));
    let above = noted("gravity upper", || {
        above(plant, rules, units, (&pairs, index))
    });
    let out: Vec<(Vec<[f64; 4]>, u64)> = noted("gravity walk", || {
        (0..units.roots.len())
            .into_par_iter()
            .with_max_len(1)
            .map_init(
                || Work::new(plant, rules),
                |work, unit| work.unit((units, unit), (&pairs, index), &above),
            )
            .collect()
    });
    noted("gravity sum", || {
        // Acceleration and work of the own particles in tree order, and the sum of
        // mass times potential in each unit.
        let mut own = vec![[0.; 4]; plant.own];
        let (mut rest, mut left) = (&mut own[..], &plant.places[..plant.own]);
        let mut parts = Vec::with_capacity(out.len());
        for (unit, work) in &out {
            let (masses, more) = left.split_at(unit.len());
            parts.push((unit, work, take(&mut rest, unit.len()), masses));
            left = more;
        }
        let binding: Vec<f64> = parts
            .into_par_iter()
            .map(|(unit, work, own, masses)| {
                let each = (work / unit.len() as u64) as f64;
                let mut sum = 0.;
                for ((row, pull), body) in own.iter_mut().zip(unit).zip(masses) {
                    *row = [pull[0], pull[1], pull[2], each];
                    sum += pull[3] * body[3];
                }
                sum
            })
            .collect();
        let binding = match peers {
            None => binding,
            Some(peers) => share_joined(peers, binding).map_err(lost)?,
        };
        let rows = travel.home(&own, n, peers)?;
        let twice: f64 = binding.iter().sum();
        if !twice.is_finite() || rows.par_iter().flatten().any(|x| !x.is_finite()) {
            return Err(Error::Nonrepresentable("isolated force"));
        }
        let (acceleration, work) = (rows.par_iter())
            .map(|&[x, y, z, work]| ([x, y, z], work))
            .unzip();
        Ok(OwnPull {
            acceleration,
            work,
            energy: 0.5 * twice,
        })
    })
}

fn lost(_: String) -> Error {
    Error::Invalid("peers")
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
    let peers = current().filter(|peers| peers.size() > 1);
    let own = own_range(matter.len());
    let matter = Matter {
        places: &matter[own.clone()],
        first: own.len(),
        work: &[],
    };
    let found = isolated_own_pull(matter, gravity, epsilon, theta)?;
    let acceleration = match peers {
        None => found.acceleration,
        Some(peers) => {
            let all = share_joined(&*peers, found.acceleration.into_flattened()).map_err(lost)?;
            all.as_chunks().0.to_vec()
        }
    };
    Ok(Pull {
        acceleration,
        energy: found.energy,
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
            // Nodes above the branches round their moments in another way.
            let free = if n > build::TOP { 1e-11 } else { 0. };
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

    /// Uneven parts, two rows, and borders that follow the work of an earlier call.
    #[test]
    fn particles_may_lie_in_any_process() {
        let matter = matter(20_000);
        let whole = isolated_pull(&matter, 43007.1, 0.1, 0.5).unwrap();
        // The second row begins at 3000.
        let run = |rank: usize| {
            let part = |from: usize, to: usize, ends: [usize; 4]| {
                (from + ends[rank]).min(to)..(from + ends[rank + 1]).min(to)
            };
            let (a, b) = (
                part(0, 3000, [0, 10, 10, 3000]),
                part(3000, 20_000, [0, 9000, 9000, 17_000]),
            );
            let places = [&matter[a.clone()], &matter[b.clone()]].concat();
            let mut work = Vec::new();
            for _ in 0..3 {
                let own = Matter {
                    places: &places,
                    first: a.len(),
                    work: &work,
                };
                let found = isolated_own_pull(own, 43007.1, 0.1, 0.5).unwrap();
                let expected = [
                    &whole.acceleration[a.clone()],
                    &whole.acceleration[b.clone()],
                ];
                assert_eq!(found.acceleration, expected.concat(), "{rank}");
                assert_eq!(found.energy, whole.energy);
                assert!(found.work.iter().all(|&work| work > 0.));
                work = found.work;
            }
        };
        local::run(3, run);
    }
}
