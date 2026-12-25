//! One-sided tree walk for each owned cell. It visits the pairs of the serial
//! mutual walk and keeps only the field on its own particles, so cells are
//! independent jobs. A pair of two cells is evaluated once for each of them.
use super::{Result, forest::*, law::*};
use crate::{
    Vec3,
    split::tree::{Field, Node, Side, add_scaled, sub},
};
use mhd_core::dot;
use mhd_parallel::reduction::Reductions;

pub(super) const CLOCKS: usize = 17;
const BATCH: usize = 16;

/// Factor of every pair, or a factor for each pair clock. A pair follows the
/// faster of its two members.
#[derive(Clone, Copy)]
pub(super) enum Weights<'a> {
    One,
    Clocks(&'a [f64]),
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) struct Counts {
    /// Exact pairs inside the cutoff, and accepted node pairs. Each unordered
    /// pair is counted by the owner of its first member only.
    pub exact: u64,
    pub accepted: u64,
    pub covered: [u64; CLOCKS],
}

impl Counts {
    fn add(&mut self, other: &Self) {
        self.exact += other.exact;
        self.accepted += other.accepted;
        for (a, b) in self.covered.iter_mut().zip(other.covered) {
            *a += b;
        }
    }
}

/// Local fields in body order. `cost` is one entry per owned cell.
pub(super) struct Pull {
    pub acceleration: Vec<Vec3>,
    pub potential: Vec<f64>,
    pub cost: Vec<u64>,
    pub counts: Counts,
}

#[derive(Clone, Copy)]
enum At {
    /// Strict ancestor of the target cell, by depth.
    Path(usize),
    Home(usize),
    Upper(usize),
    Cell(usize, usize),
    /// Too far for any pair with the target cell.
    Absent(usize),
}

struct Walk<'a> {
    f: &'a Forest,
    law: &'a Law,
    shift: f64,
    weights: Weights<'a>,
    potential: bool,
    home: usize,
    tree: &'a Grown,
    path: Vec<usize>,
    path_field: Vec<Field>,
    local: Vec<Field>,
    accel: Vec<Vec3>,
    phi: Vec<f64>,
    counts: Counts,
    cost: u64,
}

impl<'a> Walk<'a> {
    fn node(&self, at: At) -> &'a Node {
        match at {
            At::Path(l) => &self.f.upper[self.path[l]],
            At::Home(k) => &self.tree.nodes[k],
            At::Upper(t) | At::Absent(t) => &self.f.upper[t],
            At::Cell(c, k) => match &self.f.trees[c] {
                Some(tree) => &tree.nodes[k],
                None => unreachable!("only imported cells are opened"),
            },
        }
    }

    fn top(&self, t: usize) -> At {
        let top = &self.f.domain.tops[t];
        if !top.children.is_empty() {
            return At::Upper(t);
        }
        match &self.f.trees[top.cells.start] {
            Some(tree) => At::Cell(top.cells.start, tree.root()),
            None => At::Absent(t),
        }
    }

    fn leaf(&self, at: At) -> bool {
        matches!(at, At::Home(_) | At::Cell(..)) && self.node(at).children.is_empty()
    }

    fn step(&self, level: usize) -> At {
        if level + 1 < self.path.len() {
            At::Path(level + 1)
        } else {
            At::Home(self.tree.root())
        }
    }

    fn factor(&self, clock: u8) -> f64 {
        match self.weights {
            Weights::One => 1.,
            Weights::Clocks(w) => w[usize::from(clock)],
        }
    }

    fn slot(&self, clock: u8) -> usize {
        match self.weights {
            Weights::One => 0,
            Weights::Clocks(_) => usize::from(clock),
        }
    }

    /// Pairs within one node on the path to the target cell, then inside it.
    fn within(&mut self) {
        for level in 0..self.path.len() {
            let top = &self.f.domain.tops[self.path[level]];
            let next = self.step(level);
            let mut left = false;
            for &child in &top.children {
                if self.f.domain.tops[child].cells.contains(&self.home) {
                    left = true;
                } else {
                    self.descend(next, self.top(child), left);
                }
            }
        }
        self.inside(self.tree.root());
    }

    fn inside(&mut self, k: usize) {
        let tree = self.tree;
        let node = &tree.nodes[k];
        if let Weights::Clocks(w) = self.weights
            && w[usize::from(node.low)..=usize::from(node.high)]
                .iter()
                .all(|&x| x == 0.)
        {
            return;
        }
        if node.children.is_empty() {
            self.leaves(node, node, tree, true, true);
            return;
        }
        for (i, &a) in node.children.iter().enumerate() {
            for (j, &b) in node.children.iter().enumerate() {
                if i == j {
                    self.inside(a);
                } else {
                    self.descend(At::Home(a), At::Cell(self.home, b), i < j);
                }
            }
        }
    }

    /// `left` is the place of the target in the ordered pair of the serial
    /// walk. The order decides which of two equal nodes opens first.
    fn descend(&mut self, target: At, source: At, left: bool) {
        let (t, s) = (self.node(target), self.node(source));
        let mut uniform = true;
        let clock = t.high.max(s.high);
        if let Weights::Clocks(w) = self.weights {
            let low = t.low.max(s.low);
            if w[usize::from(low)..=usize::from(clock)]
                .iter()
                .all(|&x| x == 0.)
            {
                return;
            }
            uniform = low == clock;
        }
        self.cost += 4;
        let (a, b) = if left { (t, s) } else { (s, t) };
        let r = nearest(a.center, b.center, self.f.length);
        let d = dot(r, r).sqrt();
        let span = a.radius + b.radius + 128. * f64::EPSILON * self.f.length;
        let kernel = self.law.kernel;
        if d - span >= kernel.cutoff || matches!(source, At::Absent(_)) {
            return;
        }
        let (target_leaf, source_leaf) = (self.leaf(target), self.leaf(source));
        if target_leaf && source_leaf {
            if let At::Cell(c, _) = source
                && let Some(tree) = &self.f.trees[c]
            {
                self.leaves(t, s, tree, left, false);
            }
            return;
        }
        let accept = uniform
            && span < self.law.opening.theta * d
            && d - span > kernel.spline_radius
            && d + span < kernel.cutoff;
        if accept {
            self.accept(target, clock, a, b, r, d, left);
            return;
        }
        let (a_leaf, b_leaf) = if left {
            (target_leaf, source_leaf)
        } else {
            (source_leaf, target_leaf)
        };
        let open_a = b_leaf || (!a_leaf && a.radius >= b.radius);
        if open_a == left {
            match target {
                At::Path(level) => self.descend(self.step(level), source, left),
                _ => {
                    for &k in &t.children {
                        self.descend(At::Home(k), source, left);
                    }
                }
            }
        } else {
            match source {
                At::Upper(u) => {
                    for &child in &self.f.domain.tops[u].children {
                        self.descend(target, self.top(child), left);
                    }
                }
                At::Cell(c, _) => {
                    for &k in &s.children {
                        self.descend(target, At::Cell(c, k), left);
                    }
                }
                At::Path(_) | At::Home(_) | At::Absent(_) => unreachable!("source node"),
            }
        }
    }

    #[expect(clippy::too_many_arguments)]
    fn accept(&mut self, target: At, clock: u8, a: &Node, b: &Node, r: Vec3, d: f64, left: bool) {
        let side = if left { Side::Left } else { Side::Right };
        let g = self.law.gravity * self.factor(clock);
        let (one, other) = (&a.moments(), &b.moments());
        let pair =
            self.law
                .kernel
                .couple(self.law.opening.order, false, self.shift, one, other, r, d);
        self.cost += 40;
        let (field, first) = match target {
            // Cells below an accepted ancestor share it. Count it once.
            At::Path(l) => (
                &mut self.path_field[l],
                self.f.domain.tops[self.path[l]].cells.start == self.home,
            ),
            At::Home(k) => (&mut self.local[k], true),
            _ => unreachable!("target node"),
        };
        pair.act(g, one, other, side, field);
        if left && first {
            self.counts.accepted += 1;
            let slot = self.slot(clock);
            self.counts.covered[slot] += a.members.len() as u64 * b.members.len() as u64;
        }
    }

    fn leaves(&mut self, t: &Node, s: &Node, source: &Grown, left: bool, same: bool) {
        let tree = self.tree;
        let kernel = self.law.kernel;
        let square_cutoff = kernel.cutoff * kernel.cutoff;
        let mut near = 0;
        for p in t.members.clone() {
            let (x, bin) = (tree.position[p], tree.bin[p]);
            let mut sum = [0.; 3];
            let mut phi = 0.;
            let mut first = s.members.start;
            // Select the pairs inside the cutoff first, then apply the law.
            while first < s.members.end {
                let last = (first + BATCH).min(s.members.end);
                let mut row = [([0.; 3], 0.); BATCH];
                for (slot, &y) in row.iter_mut().zip(&source.position[first..last]) {
                    let d = nearest(x, y, self.f.length);
                    *slot = (d, dot(d, d));
                }
                for (q, &(delta, square)) in (first..last).zip(&row) {
                    if square >= square_cutoff || same && p == q {
                        continue;
                    }
                    let clock = bin.max(source.bin[q]);
                    let g = self.law.gravity * self.factor(clock);
                    if g == 0. {
                        continue;
                    }
                    near += 1;
                    let m = g * source.mass[q];
                    add_scaled(&mut sum, m * self.law.radial(square), delta);
                    if self.potential {
                        phi += m * kernel.potential(square.sqrt(), self.shift);
                    }
                    if left && (!same || q > p) {
                        self.counts.exact += 1;
                        let slot = self.slot(clock);
                        self.counts.covered[slot] += 1;
                    }
                }
                first = last;
            }
            add_scaled(&mut self.accel[p], 1., sum);
            self.phi[p] += phi;
        }
        self.cost += (t.members.len() * s.members.len()) as u64 + 8 * near;
    }

    /// Shift every accepted field down to the particles.
    fn finish(&mut self) {
        let tree = self.tree;
        let root = tree.root();
        for level in 0..self.path.len() {
            let from = self.path_field[level];
            let center = self.f.upper[self.path[level]].center;
            if level + 1 < self.path.len() {
                let d = sub(self.f.upper[self.path[level + 1]].center, center);
                self.path_field[level + 1].inherit(from, d);
            } else {
                self.local[root].inherit(from, sub(tree.nodes[root].center, center));
            }
        }
        // Parents follow their children in the node list.
        for k in (0..=root).rev() {
            let node = &tree.nodes[k];
            let field = self.local[k];
            for &child in &node.children {
                self.local[child].inherit(field, sub(tree.nodes[child].center, node.center));
            }
            if node.children.is_empty() {
                for p in node.members.clone() {
                    let (phi, accel) = field.evaluate(sub(tree.position[p], node.center));
                    self.phi[p] += phi;
                    add_scaled(&mut self.accel[p], 1., accel);
                }
            }
        }
    }
}

impl Forest {
    /// Short field on the local bodies. No communication.
    pub fn pull(
        &self,
        l: &impl Reductions,
        law: &Law,
        weights: Weights<'_>,
        potential: bool,
    ) -> Result<Pull> {
        let run = self.domain.owned[l.rank()].clone();
        l.with_local_team(|| {
            let rows = mhd_parallel::map_indexed(run.len(), std::num::NonZeroUsize::MIN, |i| {
                self.cell(run.start + i, law, weights, potential)
            });
            let n = self.domain.starts[run.len()];
            let mut out = Pull {
                acceleration: vec![[0.; 3]; n],
                potential: vec![0.; if potential { n } else { 0 }],
                cost: Vec::with_capacity(run.len()),
                counts: Counts::default(),
            };
            for (i, row) in rows.into_iter().enumerate() {
                let Some((accel, phi, counts, cost)) = row else {
                    return Err("missing owned cell".into());
                };
                let start = self.domain.starts[i];
                for (k, (a, p)) in accel.into_iter().zip(phi).enumerate() {
                    if !a.iter().all(|x| x.is_finite()) || !p.is_finite() {
                        return Err("nonrepresentable tree force or potential".into());
                    }
                    let j = start + self.order(run.start + i, k);
                    out.acceleration[j] = a;
                    if potential {
                        out.potential[j] = p;
                    }
                }
                out.counts.add(&counts);
                out.cost.push(cost);
            }
            Ok(out)
        })?
    }

    fn order(&self, c: usize, k: usize) -> usize {
        self.trees[c].as_ref().map_or(k, |t| t.order[k])
    }

    fn cell(
        &self,
        home: usize,
        law: &Law,
        weights: Weights<'_>,
        potential: bool,
    ) -> Option<(Vec<Vec3>, Vec<f64>, Counts, u64)> {
        let tree = self.trees[home].as_ref()?;
        let mut path = Vec::new();
        let mut at = self.domain.tops[self.domain.cells[home]].parent;
        while let Some(t) = at {
            path.push(t);
            at = self.domain.tops[t].parent;
        }
        path.reverse();
        let n = tree.mass.len();
        let mut walk = Walk {
            f: self,
            law,
            shift: law.kernel.shift(),
            weights,
            potential,
            home,
            tree,
            path_field: vec![Field::default(); path.len()],
            path,
            local: vec![Field::default(); tree.nodes.len()],
            accel: vec![[0.; 3]; n],
            phi: vec![0.; n],
            counts: Counts::default(),
            cost: 0,
        };
        walk.within();
        walk.finish();
        Some((walk.accel, walk.phi, walk.counts, walk.cost))
    }
}
