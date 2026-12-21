//! Bounded batches of unordered subtree pairs. The same opening tests,
//! periodic images and faster-member clock apply above and below a job.
//! Only particle slots and polynomial coefficients in the two subtrees
//! enter a partial sum. Propagation to descendants runs once after merging.
use super::*;

const MAX_MEMBERS: usize = 768;
const MAX_JOBS: usize = 4096;
const MAX_FIELDS: usize = 64 * 1024 * 1024;

/// Statically specialize the same traversal for direct execution, planning
/// and private partials. The serial and MPI walks keep caller-order slots.
pub(super) trait Target {
    fn defer(&mut self, _walk: &mut Walk<'_>, _i: usize, _j: usize) -> bool {
        false
    }
    fn particle(&self, _order: usize, id: usize) -> usize {
        id
    }
    fn node(&self, id: usize) -> usize {
        id
    }
}

impl Target for () {}

#[derive(Clone)]
struct Ranges {
    left: Range<usize>,
    right: Range<usize>,
}

impl Ranges {
    fn len(&self) -> usize {
        self.left.len() + self.right.len()
    }

    fn slot(&self, i: usize) -> usize {
        if i < self.left.end {
            debug_assert!(self.left.contains(&i));
            i - self.left.start
        } else {
            debug_assert!(self.right.contains(&i));
            self.left.len() + (i - self.right.start)
        }
    }

    fn indices(&self) -> impl Iterator<Item = usize> {
        self.left.clone().chain(self.right.clone())
    }
}

#[derive(Clone)]
struct Job {
    i: usize,
    j: usize,
    particles: Ranges,
    nodes: Ranges,
}

impl Target for Job {
    fn particle(&self, order: usize, _id: usize) -> usize {
        self.particles.slot(order)
    }
    fn node(&self, id: usize) -> usize {
        self.nodes.slot(id)
    }
}

impl Job {
    fn new(tree: &Tree<'_>, i: usize, j: usize) -> Self {
        // Tree::build appends each parent after its children. The first
        // descendant starts the contiguous postorder range of this subtree.
        let subtree = |id| {
            let mut first: usize = id;
            while let Some(&next) = tree.nodes[first].children.first() {
                first = next;
            }
            first..id + 1
        };
        let pair = |left: Range<usize>, right: Range<usize>| {
            debug_assert!(i == j || left.end <= right.start);
            Ranges {
                left,
                right: if i == j { 0..0 } else { right },
            }
        };
        Self {
            i,
            j,
            particles: pair(tree.nodes[i].members.clone(), tree.nodes[j].members.clone()),
            nodes: pair(subtree(i), subtree(j)),
        }
    }

    fn bytes(&self) -> usize {
        self.nodes.len() * size_of::<Field>()
            + self.particles.len() * (size_of::<Vec3>() + size_of::<f64>())
    }

    fn evaluate<'a>(&self, base: &Walk<'a>) -> Walk<'a> {
        let mut lane = Walk {
            frontier: None,
            tree: base.tree,
            kernel: base.kernel,
            opening: base.opening,
            gravity: base.gravity,
            shift: base.shift,
            local: vec![Field::default(); self.nodes.len()],
            out: ShortForces::empty(self.particles.len(), self.nodes.len()),
        };
        lane.descend(self.i, self.j, &mut self.clone());
        lane
    }

    fn merge(&self, base: &mut Walk<'_>, lane: Walk<'_>) {
        for (k, p) in self.particles.indices().enumerate() {
            let i = base.tree.order[p];
            add_scaled(&mut base.out.acceleration[i], 1., lane.out.acceleration[k]);
            base.out.potential[i] += lane.out.potential[k];
        }
        for (i, delta) in self.nodes.indices().zip(lane.local) {
            let field = &mut base.local[i];
            field.phi += delta.phi;
            add_scaled(&mut field.accel, 1., delta.accel);
            for (row, h) in field.hessian.iter_mut().zip(delta.hessian) {
                add_scaled(row, 1., h);
            }
        }
        base.out.energy += lane.out.energy;
        base.out.accepted_groups += lane.out.accepted_groups;
        base.out.exact_pairs += lane.out.exact_pairs;
        base.out.covered_pairs += lane.out.covered_pairs;
    }
}

struct Batch {
    jobs: Vec<Job>,
    width: usize,
    limit: usize,
    fields: usize,
}

impl Batch {
    fn flush(&mut self, walk: &mut Walk<'_>) {
        if self.jobs.is_empty() {
            return;
        }
        // Indexed collection fixes the order even on a single-worker
        // restart. No lock or scheduling-dependent reduction enters a sum.
        let results = mhd_parallel::map_indexed(self.jobs.len(), NonZeroUsize::MIN, |i| {
            self.jobs[i].evaluate(walk)
        });
        for (job, result) in self.jobs.drain(..).zip(results) {
            job.merge(walk, result);
        }
        self.fields = 0;
    }
}

impl Target for Batch {
    fn defer(&mut self, walk: &mut Walk<'_>, i: usize, j: usize) -> bool {
        let t = walk.tree;
        if t.nodes[i].members.len().max(t.nodes[j].members.len()) > self.limit {
            // Coarser accepted groups and unsplittable oversized leaves
            // stay on the planner, including coincident particles.
            return false;
        }
        let job = Job::new(t, i, j);
        let bytes = job.bytes();
        if bytes > MAX_FIELDS {
            return false;
        }
        if self.fields + bytes > MAX_FIELDS {
            self.flush(walk);
        }
        self.fields += bytes;
        self.jobs.push(job);
        if self.jobs.len() == self.width {
            self.flush(walk);
        }
        true
    }
}

pub(super) fn run(walk: &mut Walk<'_>, root: usize, lanes: NonZeroUsize) {
    let width = lanes.get().min(MAX_JOBS);
    let mut batch = Batch {
        jobs: Vec::with_capacity(width),
        width,
        limit: (walk.tree.order.len() / 16).clamp(LEAF, MAX_MEMBERS),
        fields: 0,
    };
    walk.descend(root, root, &mut batch);
    batch.flush(walk);
}
