//! Reciprocal octree correction for the existing periodic Gaussian PM split.
//! The opening criterion is symmetric. Both forces are derivatives of one
//! approximate interaction energy. See docs/C1_TREEPM.md.
mod isolated;
mod lanes;
mod pull;
use super::{GaussianSplit, ShortRangeKernel};
use crate::{ComovingParticle, Error, Vec3, finite_vector, positive, wrap};
pub use isolated::{isolated_share, isolated_share_with_lanes};
use mhd_core::dot;
use mhd_parallel::partition::{Curve, EntityId, Partition, Site};
pub use pull::{Matter, OwnPull, Pull, isolated_own_pull, isolated_pull};
use std::num::NonZeroUsize;
use std::{array::from_fn, f64::consts::FRAC_2_SQRT_PI, ops::Range};

const LEAF: usize = 16;
const DEPTH: usize = 48;
type Matrix = [Vec3; 3];

/// Terms retained in the expansion of a *pair* of mass distributions.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Multipole {
    Monopole,
    Quadrupole,
}

/// Only the short-range correction, in input order. Potential is shifted
/// to zero at the truncation radius and excludes self-interactions.
#[derive(Debug)]
pub struct ShortForces {
    pub acceleration: Vec<Vec3>,
    pub potential: Vec<f64>,
    pub energy: f64,
    pub nodes: usize,
    pub accepted_groups: u64,
    pub exact_pairs: u64,
    /// Number of unordered particle pairs represented, including exact pairs.
    pub covered_pairs: u64,
}

impl ShortForces {
    fn empty(n: usize, nodes: usize) -> Self {
        Self {
            acceleration: vec![[0.; 3]; n],
            potential: vec![0.; n],
            energy: 0.,
            nodes,
            accepted_groups: 0,
            exact_pairs: 0,
            covered_pairs: 0,
        }
    }
}

#[derive(Clone, Copy)]
pub(crate) struct Opening {
    pub(crate) theta: f64,
    pub(crate) order: Multipole,
    pub(crate) lanes: NonZeroUsize,
}

impl Opening {
    pub(crate) fn new(theta: f64, order: Multipole) -> Result<Self, Error> {
        if !(0.0..=0.7).contains(&theta) {
            return Err(Error::Invalid("octree opening parameter"));
        }
        Ok(Self {
            theta,
            order,
            lanes: NonZeroUsize::MIN,
        })
    }
}

pub(crate) fn sub(a: Vec3, b: Vec3) -> Vec3 {
    from_fn(|k| a[k] - b[k])
}
fn multiply(m: Matrix, d: Vec3) -> Vec3 {
    m.map(|row| dot(row, d))
}
fn trace(m: Matrix) -> f64 {
    m[0][0] + m[1][1] + m[2][2]
}
pub(crate) fn add_scaled(a: &mut Vec3, scale: f64, b: Vec3) {
    for (x, y) in a.iter_mut().zip(b) {
        *x += scale * y;
    }
}

pub(crate) fn minimum_image(a: Vec3, b: Vec3, length: f64) -> Vec3 {
    sub(b, a).map(|d| d - length * (d / length).round())
}

/// Same shifted short law as an exact tree pair. Split the radial panels
/// at the spline joins, Gaussian length scales and support boundary.
pub(crate) struct ShortPotential {
    pub knots: [f64; 8],
    pub cutoff: f64,
    kernel: ShortRangeKernel,
    shift: f64,
}

impl ShortPotential {
    pub fn value(&self, r: f64) -> f64 {
        if r >= self.cutoff {
            0.
        } else {
            self.kernel.potential(r, self.shift)
        }
    }
}

impl GaussianSplit {
    pub(crate) fn short_potential(&self) -> ShortPotential {
        let k = self.kernel;
        let s = k.spline_radius;
        let d = k.inv_diameter.recip();
        let mut knots = [0.5 * s, s, 0.5 * d, d, 2. * d, 3. * d, 4. * d, k.cutoff];
        knots.sort_unstable_by(f64::total_cmp);
        ShortPotential {
            knots,
            cutoff: k.cutoff,
            kernel: k,
            shift: k.shift(),
        }
    }

    // Pair of unit masses, G = 1. Both sites must already be wrapped.
    pub(crate) fn direct_pair(&self, length: f64) -> impl Fn(Vec3, Vec3) -> Option<(Vec3, f64)> {
        let k = self.kernel;
        let shift = k.shift();
        move |a, b| {
            let d = minimum_image(a, b, length);
            let square = dot(d, d);
            if square >= k.cutoff * k.cutoff {
                return None;
            }
            let r = square.sqrt();
            let factor = k.radial_factor(r);
            Some((d.map(|v| factor * v), k.potential(r, shift)))
        }
    }
}

impl ShortRangeKernel {
    pub(crate) fn shift(self) -> f64 {
        libm::erfc(self.cutoff * self.inv_diameter) / self.cutoff
    }

    // Integral of r * radial_factor(r), continuous at both spline joins.
    pub(crate) fn potential(self, r: f64, shift: f64) -> f64 {
        let t = self.inv_diameter * r;
        if r >= self.spline_radius {
            return shift - libm::erfc(t) / r;
        }
        let x = r / self.spline_radius;
        let spline = if x < 0.5 {
            -14. / 5. + x * x * (16. / 3. + x * x * (-48. / 5. + 32. / 5. * x))
        } else {
            -16. / 5.
                + x * x * (32. / 3. + x * (-16. + x * (48. / 5. - 32. / 15. * x)))
                + 1. / (15. * x)
        };
        let gaussian = if t == 0. {
            FRAC_2_SQRT_PI * self.inv_diameter
        } else {
            libm::erf(t) / r
        };
        spline / self.spline_radius + gaussian + shift
    }
}

pub(crate) struct Node {
    pub(crate) members: Range<usize>,
    pub(crate) children: Vec<usize>,
    pub(crate) center: Vec3,
    pub(crate) radius: f64,
    pub(crate) mass: f64,
    pub(crate) second: Matrix,
    pub(crate) low: u8,
    pub(crate) high: u8,
}

/// What a distant node feels of another one.
#[derive(Clone, Copy)]
pub(crate) struct Moments {
    pub(crate) mass: f64,
    pub(crate) second: Matrix,
}

impl Node {
    pub(crate) fn moments(&self) -> Moments {
        Moments {
            mass: self.mass,
            second: self.second,
        }
    }
}

pub(crate) struct Tree<'a> {
    particles: &'a [ComovingParticle],
    positions: Vec<Vec3>,
    order: Vec<usize>,
    nodes: Vec<Node>,
    length: f64,
    isolated: bool,
    bins: Option<(&'a [u8], u8)>,
}

impl<'a> Tree<'a> {
    /// The subtree of one octant, with the particle order it settles on. The
    /// root comes last. Positions must already be wrapped into the box.
    pub(crate) fn grow(
        particles: &'a [ComovingParticle],
        bins: &'a [u8],
        length: f64,
        mid: Vec3,
        width: f64,
        depth: usize,
    ) -> Result<(Vec<Node>, Vec<usize>), Error> {
        if particles.is_empty() || bins.len() != particles.len() {
            return Err(Error::Invalid("octree particle or bin count"));
        }
        let mut tree = Self {
            particles,
            positions: particles.iter().map(|p| p.position).collect(),
            order: (0..particles.len()).collect(),
            nodes: Vec::new(),
            length,
            isolated: false,
            bins: Some((bins, 0)),
        };
        tree.build(0..particles.len(), mid, width, depth)?;
        Ok((tree.nodes, tree.order))
    }

    fn build(
        &mut self,
        members: Range<usize>,
        mid: Vec3,
        width: f64,
        depth: usize,
    ) -> Result<usize, Error> {
        let mut low = u8::MAX;
        let mut high = 0;
        let mut mass = 0.;
        let mut center = [0.; 3];
        let ids = &self.order[members.clone()];
        // Accumulate offsets around a real member, even if a cloud is
        // much smaller than its geometric octant.
        let origin = self.positions[ids[0]];
        for &i in ids {
            let bin = self.bins.map_or(0, |(bins, _)| bins[i]);
            low = low.min(bin);
            high = high.max(bin);
            let m = self.particles[i].mass();
            mass += m;
            add_scaled(&mut center, m, sub(self.positions[i], origin));
        }
        positive(mass, "tree node mass")?;
        center = finite_vector(from_fn(|k| origin[k] + center[k] / mass), "tree center")?;
        let mut second = [[0.; 3]; 3];
        let mut square = 0.0_f64;
        for &i in ids {
            let d = sub(self.positions[i], center);
            square = square.max(dot(d, d));
            for (row, x) in second.iter_mut().zip(d) {
                add_scaled(row, self.particles[i].mass() * x, d);
            }
        }
        if !square.is_finite() || second.iter().flatten().any(|x| !x.is_finite()) {
            return Err(Error::Nonrepresentable("tree node moments"));
        }
        let mut children = Vec::new();
        if members.len() > LEAF && depth < DEPTH && square > 0. {
            let positions = &self.positions;
            let octant = |&i: &usize| -> usize {
                let p = positions[i];
                usize::from(p[0] >= mid[0])
                    | (usize::from(p[1] >= mid[1]) << 1)
                    | (usize::from(p[2] >= mid[2]) << 2)
            };
            let ids = &mut self.order[members.clone()];
            ids.sort_by_key(octant);
            let mut counts = [0usize; 8];
            for i in ids.iter() {
                counts[octant(i)] += 1;
            }
            let mut first = members.start;
            for (slot, count) in counts.into_iter().enumerate() {
                if count == 0 {
                    continue;
                }
                let child = from_fn(|k| {
                    mid[k]
                        + if slot & (1 << k) == 0 {
                            -0.25 * width
                        } else {
                            0.25 * width
                        }
                });
                children.push(self.build(first..first + count, child, 0.5 * width, depth + 1)?);
                first += count;
            }
        }
        let id = self.nodes.len();
        self.nodes.push(Node {
            members,
            children,
            center,
            radius: square.sqrt(),
            mass,
            second,
            low,
            high,
        });
        Ok(id)
    }

    fn image(&self, a: Vec3, b: Vec3) -> Vec3 {
        if self.isolated {
            return sub(b, a);
        }
        minimum_image(a, b, self.length)
    }
}

// Local polynomial at the node center: phi(d)=phi0-a0.d+d.H.d/2.
// Accumulate accepted interactions here, then shift once per tree edge.
#[derive(Clone, Copy, Default)]
pub(crate) struct Field {
    pub(crate) phi: f64,
    pub(crate) accel: Vec3,
    pub(crate) hessian: Matrix,
}

impl Field {
    pub(crate) fn evaluate(self, d: Vec3) -> (f64, Vec3) {
        let hd = multiply(self.hessian, d);
        (
            self.phi - dot(self.accel, d) + 0.5 * dot(hd, d),
            sub(self.accel, hd),
        )
    }

    pub(crate) fn inherit(&mut self, parent: Field, d: Vec3) {
        let (phi, accel) = parent.evaluate(d);
        self.phi += phi;
        add_scaled(&mut self.accel, 1., accel);
        for (row, h) in self.hessian.iter_mut().zip(parent.hessian) {
            add_scaled(row, 1., h);
        }
    }
}

/// Which member of an ordered node pair receives the field.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Side {
    Left,
    Right,
}

/// One accepted pair of mass distributions for G = 1. Both sides follow from
/// the same numbers, so two ranks evaluating one side each stay reciprocal.
pub(crate) struct Coupling {
    potential: f64,
    // Without the leading monopole term, which carries G in its first factor.
    radial: f64,
    direction: Vec3,
    correction: Option<Correction>,
}

struct Correction {
    hessian: Matrix,
    half: [f64; 2],
    along: f64,
    across: f64,
    moment: Vec3,
}

impl ShortRangeKernel {
    #[expect(clippy::too_many_arguments)]
    pub(crate) fn couple(
        self,
        order: Multipole,
        isolated: bool,
        shift: f64,
        a: &Moments,
        b: &Moments,
        r: Vec3,
        d: f64,
    ) -> Coupling {
        let (k, f) = if isolated {
            (-1. / d, 1. / d.powi(3))
        } else {
            (self.potential(d, shift), self.radial_factor(d))
        };
        let correction = (order == Multipole::Quadrupole).then(|| {
            // H = f I + h rr^T, h = f'/d and j3 = h'/d. The Gaussian
            // source has nonzero Laplacian: retain the trace of S.
            let alpha = self.inv_diameter;
            let source = 2. * FRAC_2_SQRT_PI * alpha.powi(3) * (-(alpha * d).powi(2)).exp();
            let h = -(3. * f + source) / (d * d);
            let j3 = (2. * alpha * alpha * source - 5. * h) / (d * d);
            let half = |s| 0.5 * (f * trace(s) + h * dot(r, multiply(s, r)));
            let moment: Matrix =
                from_fn(|m| from_fn(|n| b.mass * a.second[m][n] + a.mass * b.second[m][n]));
            let mr = multiply(moment, r);
            Correction {
                hessian: from_fn(|m| from_fn(|n| h * r[m] * r[n] + if m == n { f } else { 0. })),
                half: [half(a.second), half(b.second)],
                along: h * trace(moment) + j3 * dot(r, mr),
                across: h,
                moment: mr,
            }
        });
        Coupling {
            potential: k,
            radial: f,
            direction: r,
            correction,
        }
    }
}

impl Coupling {
    fn energy(&self, g: f64, a: &Moments, b: &Moments) -> f64 {
        let mut energy = g * a.mass * b.mass * self.potential;
        if let Some(c) = &self.correction {
            energy += g * (b.mass * c.half[0] + a.mass * c.half[1]);
        }
        energy
    }

    /// Add the local polynomial of the chosen side.
    pub(crate) fn act(&self, g: f64, a: &Moments, b: &Moments, side: Side, field: &mut Field) {
        let mut force = self
            .direction
            .map(|v| g * a.mass * b.mass * self.radial * v);
        if let Some(c) = &self.correction {
            add_scaled(&mut force, 0.5 * g * c.along, self.direction);
            add_scaled(&mut force, g * c.across, c.moment);
        }
        let (m, other, sign, index) = match side {
            Side::Left => (a.mass, b.mass, 1., 1),
            Side::Right => (b.mass, a.mass, -1., 0),
        };
        let half = self.correction.as_ref().map_or(0., |c| c.half[index]);
        field.phi += g * (other * self.potential + half);
        add_scaled(&mut field.accel, sign / m, force);
        if let Some(c) = &self.correction {
            for (row, h) in field.hessian.iter_mut().zip(c.hessian) {
                add_scaled(row, g * other, h);
            }
        }
    }
}

/// A prefix of the serial traversal. Each job owns both signs of all
/// forces below an unordered node pair. Never partition particle targets.
struct Frontier {
    limit: usize,
    pairs: Vec<(usize, usize)>,
    sites: Vec<Site>,
}

impl Frontier {
    fn push(&mut self, i: usize, j: usize, position: Vec3, weight: u64) {
        if weight == 0 {
            return;
        }
        self.sites.push(Site {
            id: EntityId::new(1, self.pairs.len() as u64),
            position,
            weight,
        });
        self.pairs.push((i, j));
    }
}

struct Walk<'a> {
    frontier: Option<Frontier>,
    tree: &'a Tree<'a>,
    kernel: ShortRangeKernel,
    opening: Opening,
    gravity: f64,
    shift: f64,
    local: Vec<Field>,
    out: ShortForces,
}

impl Walk<'_> {
    fn exact(&mut self, i: usize, j: usize, left: usize, right: usize) {
        let t = self.tree;
        if t.bins
            .is_some_and(|(bins, target)| bins[i].max(bins[j]) != target)
        {
            return;
        }
        let delta = t.image(t.positions[i], t.positions[j]);
        let square = dot(delta, delta);
        if square >= self.kernel.cutoff * self.kernel.cutoff {
            return;
        }
        let r = square.sqrt();
        let (k, f) = if t.isolated && r >= self.kernel.spline_radius {
            let g = self.gravity / r;
            (-g, g / square)
        } else {
            (
                self.gravity * self.kernel.potential(r, self.shift),
                self.gravity * self.kernel.radial_factor(r),
            )
        };
        let (a, b) = (t.particles[i].mass(), t.particles[j].mass());
        add_scaled(&mut self.out.acceleration[left], b * f, delta);
        add_scaled(&mut self.out.acceleration[right], -a * f, delta);
        self.out.potential[left] += b * k;
        self.out.potential[right] += a * k;
        self.out.energy += a * b * k;
        self.out.exact_pairs += 1;
        self.out.covered_pairs += 1;
    }

    fn interaction(&mut self, i: usize, j: usize, r: Vec3, d: f64, target: &impl lanes::Target) {
        let (a, b) = (&self.tree.nodes[i], &self.tree.nodes[j]);
        let (one, other) = (&a.moments(), &b.moments());
        let c = self.kernel.couple(
            self.opening.order,
            self.tree.isolated,
            self.shift,
            one,
            other,
            r,
            d,
        );
        // Derivatives with respect to the center and internal offsets.
        for (id, side) in [(i, Side::Left), (j, Side::Right)] {
            let field = &mut self.local[target.node(id)];
            c.act(self.gravity, one, other, side, field);
        }
        self.out.energy += c.energy(self.gravity, one, other);
        self.out.accepted_groups += 1;
        self.out.covered_pairs += a.members.len() as u64 * b.members.len() as u64;
    }

    fn visit(&mut self, i: usize, j: usize) {
        self.descend(i, j, &mut ());
    }

    fn descend(&mut self, i: usize, j: usize, target: &mut impl lanes::Target) {
        let tree = self.tree;
        let (a, b) = (&tree.nodes[i], &tree.nodes[j]);
        let mut uniform = true;
        if let Some((_, target)) = tree.bins {
            let low = a.low.max(b.low);
            let high = a.high.max(b.high);
            if target < low || target > high {
                return;
            }
            uniform = low == high;
        }
        if i == j {
            if target.defer(self, i, j) {
                return;
            }
            if let Some(front) = &mut self.frontier
                && (a.members.len() <= front.limit || a.children.is_empty())
            {
                let n = a.members.len() as u64;
                front.push(i, i, a.center, n * (n - 1) / 2);
                return;
            }
            if a.children.is_empty() {
                for p in a.members.clone() {
                    for q in p + 1..a.members.end {
                        let (u, v) = (tree.order[p], tree.order[q]);
                        self.exact(u, v, target.particle(p, u), target.particle(q, v));
                    }
                }
            } else {
                for (p, &left) in a.children.iter().enumerate() {
                    for &right in &a.children[p..] {
                        self.descend(left, right, target);
                    }
                }
            }
            return;
        }
        let r = tree.image(a.center, b.center);
        let d = dot(r, r).sqrt();
        let span = a.radius + b.radius + 128. * f64::EPSILON * tree.length;
        if d - span >= self.kernel.cutoff {
            return;
        }
        if target.defer(self, i, j) {
            return;
        }
        let leaves = a.children.is_empty() && b.children.is_empty();
        let accept = (!leaves || tree.isolated && a.members.len() * b.members.len() > 12)
            && uniform
            && span < self.opening.theta * d
            && d - span > self.kernel.spline_radius
            && d + span < self.kernel.cutoff;
        if let Some(front) = &mut self.frontier
            && (leaves || accept || a.members.len().max(b.members.len()) <= front.limit)
        {
            let position = if tree.isolated {
                a.center
            } else {
                from_fn(|k| wrap(a.center[k] + 0.5 * r[k], tree.length))
            };
            let weight = if accept {
                1
            } else {
                a.members.len() as u64 * b.members.len() as u64
            };
            front.push(i, j, position, weight);
            return;
        }
        if leaves && !accept {
            for p in a.members.clone() {
                for q in b.members.clone() {
                    let (u, v) = (tree.order[p], tree.order[q]);
                    self.exact(u, v, target.particle(p, u), target.particle(q, v));
                }
            }
        } else if accept {
            // All pairs lie in one smooth radial branch and share one
            // periodic image, because the cutoff is below half a box.
            self.interaction(i, j, r, d, target);
        } else if b.children.is_empty() || (!a.children.is_empty() && a.radius >= b.radius) {
            for &child in &a.children {
                self.descend(child, j, target);
            }
        } else {
            for &child in &b.children {
                self.descend(i, child, target);
            }
        }
    }

    fn distribute(&mut self, id: usize) {
        let tree = self.tree;
        let node = &tree.nodes[id];
        let field = self.local[id];
        if node.children.is_empty() {
            for &i in &tree.order[node.members.clone()] {
                let (phi, accel) = field.evaluate(sub(tree.positions[i], node.center));
                self.out.potential[i] += phi;
                add_scaled(&mut self.out.acceleration[i], 1., accel);
            }
        }
        for &child in &node.children {
            self.local[child].inherit(field, sub(tree.nodes[child].center, node.center));
            self.distribute(child);
        }
    }
}

pub(crate) fn calculate(
    split: &GaussianSplit,
    length: f64,
    particles: &[ComovingParticle],
    gravity: f64,
    opening: Opening,
    bins: Option<(&[u8], u8)>,
    shard: Option<(usize, NonZeroUsize)>,
) -> Result<ShortForces, Error> {
    positive(gravity, "tree gravitational constant")?;
    let n = particles.len();
    if n == 0 || n > u32::MAX as usize || bins.is_some_and(|(levels, _)| levels.len() != n) {
        return Err(Error::Invalid("octree particle or bin count"));
    }
    let mut order: Vec<_> = (0..n).collect();
    order.sort_unstable_by_key(|&i| particles[i].id());
    for w in order.windows(2) {
        if particles[w[0]].id() == particles[w[1]].id() {
            return Err(Error::DuplicateParticle(particles[w[0]].id()));
        }
    }
    let positions = particles
        .iter()
        .map(|p| p.position().map(|x| wrap(x, length)))
        .collect();
    let mut tree = Tree {
        particles,
        positions,
        order,
        nodes: Vec::new(),
        length,
        isolated: false,
        bins,
    };
    let root = tree.build(0..n, [0.5 * length; 3], length, 0)?;
    let nodes = tree.nodes.len();
    let kernel = split.kernel;
    let shift = kernel.shift();
    if shard.is_some_and(|(rank, ranks)| rank >= ranks.get()) {
        return Err(Error::Invalid("octree rank"));
    }
    let frontier = shard.map(|(_, ranks)| Frontier {
        limit: (n / ranks / 4).max(LEAF),
        pairs: Vec::new(),
        sites: Vec::new(),
    });
    let mut walk = Walk {
        frontier,
        tree: &tree,
        kernel,
        gravity,
        opening,
        shift,
        local: vec![Field::default(); nodes],
        out: ShortForces::empty(n, nodes),
    };
    if shard.is_none() && opening.lanes.get() > 1 && n > LEAF {
        lanes::run(&mut walk, root, opening.lanes);
    } else {
        walk.visit(root, root);
    }
    if let Some((rank, ranks)) = shard {
        let front = walk
            .frontier
            .take()
            .ok_or(Error::Invalid("tree frontier"))?;
        let owners = Partition::with_curve(
            &front.sites,
            [0.; 3],
            [length; 3],
            ranks,
            Curve::PeanoHilbert,
        )
        .map_err(|_| Error::Invalid("tree partition"))?;
        for (site, (i, j)) in front.sites.iter().zip(front.pairs) {
            if owners
                .owner(site.id)
                .map_err(|_| Error::Invalid("tree ownership"))?
                == rank
            {
                walk.visit(i, j);
            }
        }
    }
    walk.distribute(root);
    let out = walk.out;
    if !out.energy.is_finite()
        || out
            .potential
            .iter()
            .chain(out.acceleration.iter().flatten())
            .any(|x| !x.is_finite())
    {
        return Err(Error::Nonrepresentable("tree force or potential"));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    mod batched;
    use super::*;
    use crate::{EntityId, ParticleId, ParticleMesh};
    use mhd_core::cross;

    fn point(i: usize, mass: f64, pos: Vec3) -> ComovingParticle {
        ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(1, i as u64)),
            mass,
            pos,
            [0.; 3],
        )
        .unwrap()
    }
    fn mesh(theta: f64, order: Multipole) -> ParticleMesh {
        ParticleMesh::gaussian_split_tsc(32, 1., 0.008)
            .unwrap()
            .with_octree(theta, order)
            .unwrap()
    }

    fn clouds() -> Vec<ComovingParticle> {
        (0..80)
            .map(|i| {
                let x = i as f64;
                let y = if i < 40 { 0. } else { 1. };
                point(
                    i,
                    (1. + 0.2 * (x * 1.3).sin()) / 80.,
                    [
                        0.417 + y * 0.153 + 0.004 * (1.7 * x).sin(),
                        0.292 + y * 0.027 + 0.002 * (2.3 * x).cos(),
                        0.336 + y * 0.013 + 0.003 * (1.1 * x).cos(),
                    ],
                )
            })
            .collect()
    }

    fn norm(x: Vec3) -> f64 {
        dot(x, x).sqrt()
    }

    #[test]
    fn exact_spline_potential_and_screened_tail_differentiate_to_force() {
        let field = mesh(0., Multipole::Quadrupole);
        let x = 0.25;
        for r in [0.0, 0.004, 0.0112, 0.017, 0.0224, 0.073, 0.224] {
            let at = |delta: f64| {
                field
                    .tree_short(
                        &[
                            point(0, 0.3, [x, 0., 0.]),
                            point(1, 0.8, [x + delta, 0., 0.]),
                        ],
                        1.3,
                    )
                    .unwrap()
            };
            let step = 1e-7;
            let gradient = (at(r + step).energy - at(r - step).energy) / (2. * step);
            let f = at(r);
            let force = f.acceleration[0][0] * 0.3;
            assert!(
                (gradient - force).abs() < 2e-6 * (1. + force.abs()),
                "r={r} {gradient} {force}"
            );
            assert_eq!(f.exact_pairs, 1);
            assert!((force + 0.8 * f.acceleration[1][0]).abs() < 1e-12);
        }
    }

    #[test]
    fn full_open_matches_direct_periodic_buckets_near_seams_and_cutoff() {
        let mut points = clouds();
        for x in [-0.001, 0.001, 1.001, 0.125, 0.5, 0.50000001, 0.49999999] {
            points.push(point(points.len(), 0.05, [x, 0.95, 0.84]));
        }
        let direct = ParticleMesh::gaussian_split(32, 1., 0.008).unwrap();
        let short = direct.short_range(&points).unwrap().unwrap();
        let mut count = 0;
        for i in 0..points.len() {
            short.for_each_within(i, |j| i < j, |_, _, _| count += 1);
        }
        let tree = mesh(0., Multipole::Quadrupole);
        let values = tree.tree_short(&points, 1.5).unwrap();
        assert_eq!(values.accepted_groups, 0);
        assert_eq!(values.exact_pairs, count);
        for (i, &v) in values.acceleration.iter().enumerate() {
            let expected = short.acceleration(i, &points, 1.5);
            assert!(norm(sub(v, expected)) < 1e-11 * (1. + norm(expected)));
        }
        let mut seam = clouds();
        for p in &mut seam {
            p.position[0] += 0.5;
        }
        let exact = tree.tree_short(&seam, 1.).unwrap();
        let grouped = mesh(0.35, Multipole::Quadrupole)
            .tree_short(&seam, 1.)
            .unwrap();
        assert!(grouped.accepted_groups > 0);
        assert_eq!(exact.covered_pairs, grouped.covered_pairs);
        for (a, b) in exact.acceleration.into_iter().zip(grouped.acceleration) {
            assert!(norm(sub(a, b)) < 0.05);
        }
    }

    #[test]
    fn mutual_quadrupole_matches_energy_derivatives_and_cancels_torque() {
        let p = clouds();
        let approx = mesh(0.3, Multipole::Quadrupole);
        let f = approx.tree_short(&p, 1.7).unwrap();
        assert_eq!(f.accepted_groups, 1);
        assert_eq!(f.covered_pairs, 80 * 79 / 2);
        assert_eq!(f.exact_pairs, 40 * 39);
        let mut net = [0.; 3];
        let mut torque = [0.; 3];
        let mut energy = 0.;
        for (i, b) in p.iter().enumerate() {
            add_scaled(&mut net, b.mass(), f.acceleration[i]);
            add_scaled(
                &mut torque,
                b.mass(),
                cross(b.position(), f.acceleration[i]),
            );
            energy += 0.5 * b.mass() * f.potential[i];
        }
        assert!(norm(net) < 1e-11 && norm(torque) < 1e-11);
        assert!((energy - f.energy).abs() < 1e-11);
        for i in [3, 67] {
            for axis in 0..4 {
                let at = |delta: f64| {
                    let mut modified = p.clone();
                    if axis == 3 {
                        modified[i].mass += delta;
                    } else {
                        modified[i].position[axis] += delta;
                    }
                    let result = approx.tree_short(&modified, 1.7).unwrap();
                    assert_eq!(result.accepted_groups, 1);
                    result.energy
                };
                let h = 2e-7;
                let measured = (at(h) - at(-h)) / (2. * h);
                let expected = if axis == 3 {
                    f.potential[i]
                } else {
                    -p[i].mass() * f.acceleration[i][axis]
                };
                assert!(
                    (measured - expected).abs() < 2e-6 * (1. + expected.abs()),
                    "{measured} {expected}"
                );
            }
        }
        let exact = mesh(0., Multipole::Quadrupole).tree_short(&p, 1.7).unwrap();
        let mono = mesh(0.3, Multipole::Monopole).tree_short(&p, 1.7).unwrap();
        let err = |est: &ShortForces| {
            est.acceleration
                .iter()
                .zip(&exact.acceleration)
                .map(|(&a, &b)| norm(sub(a, b)).powi(2))
                .sum::<f64>()
                .sqrt()
        };
        assert!(err(&f) < 0.25 * err(&mono));
    }

    #[test]
    fn bins_cover_each_unordered_pair_once_and_preserve_reciprocity() {
        let p = clouds();
        let field = mesh(0.3, Multipole::Quadrupole);
        let bins: Vec<_> = (0..p.len())
            .map(|i| if i < 40 { (i % 2) as u8 } else { 2 })
            .collect();
        let all = field.tree_short(&p, 1.0).unwrap();
        let mut sum = vec![[0.; 3]; p.len()];
        let mut total = 0;
        for level in 0..3 {
            let part = field.tree_bin(&p, 1., Some((&bins, level))).unwrap();
            let mut net = [0.; 3];
            for (i, &a) in part.acceleration.iter().enumerate() {
                add_scaled(&mut sum[i], 1., a);
                add_scaled(&mut net, p[i].mass(), a);
            }
            assert!(norm(net) < 1e-11);
            assert_eq!(part.covered_pairs, [190, 590, 2380][level as usize]);
            total += part.covered_pairs;
        }
        assert_eq!(total, all.covered_pairs);
        for (a, b) in sum.into_iter().zip(all.acceleration) {
            assert!(norm(sub(a, b)) < 1e-10);
        }
    }

    #[test]
    fn hilbert_shares_recover_the_mutual_walk_without_double_counting() {
        let mut p = clouds();
        for v in &mut p {
            v.position[0] += 0.5;
        }
        let m = mesh(0.3, Multipole::Quadrupole);
        let reference = m.tree_short(&p, 1.3).unwrap();
        let combined = m.forces(&p, 1.3).unwrap();
        for n in [1, 3, 7, 96] {
            let count = NonZeroUsize::new(n).unwrap();
            assert!(m.tree_share(&p, 1.3, n, count).is_err());
            let mut field = m.tree_long(&p, 1.3).unwrap();
            let mut phi = vec![0.; p.len()];
            let mut energy = 0.;
            let mut pairs = 0;
            let mut exact = 0;
            let mut groups = 0;
            for rank in 0..n {
                let share = m.tree_share(&p, 1.3, rank, count).unwrap();
                pairs += share.covered_pairs;
                exact += share.exact_pairs;
                groups += share.accepted_groups;
                energy += share.energy;
                for i in 0..p.len() {
                    phi[i] += share.potential[i];
                    add_scaled(&mut field[i], 1., share.acceleration[i]);
                }
            }
            assert_eq!(pairs, reference.covered_pairs);
            assert_eq!(groups, reference.accepted_groups);
            assert_eq!(exact, reference.exact_pairs);
            assert!((energy - reference.energy).abs() < 2e-11);
            for i in 0..p.len() {
                assert!(norm(sub(field[i], combined[i])) < 2e-10);
                assert!((phi[i] - reference.potential[i]).abs() < 2e-11);
            }
        }
    }

    #[test]
    fn stable_ids_and_degenerate_clouds() {
        let field = mesh(0.3, Multipole::Quadrupole);
        let mut p = clouds();
        let result = field.tree_short(&p, 1.).unwrap();
        p.reverse();
        let other = field.tree_short(&p, 1.).unwrap();
        assert!(
            result
                .acceleration
                .into_iter()
                .eq(other.acceleration.into_iter().rev())
        );
        assert_eq!(result.energy, other.energy);
        assert!(field.tree_short(&[], 1.).is_err());
        assert!(field.tree_short(&[p[0], p[0]], 1.).is_err());
        assert!(field.tree_short(&p, f64::NAN).is_err());
        assert!(
            ParticleMesh::new(32, 1.)
                .unwrap()
                .with_octree(0.2, Multipole::Quadrupole)
                .is_err()
        );
        for theta in [f64::NAN, -0.01, 0.71] {
            assert!(Opening::new(theta, Multipole::Quadrupole).is_err());
        }
        for x in &mut p {
            x.position = [0.99; 3];
        }
        let result = field.tree_short(&p, 1.).unwrap();
        assert_eq!(result.nodes, 1);
        assert_eq!(result.exact_pairs, 80 * 79 / 2);
        assert!(result.acceleration.iter().flatten().all(|&x| x == 0.));
    }
}
