//! Search for the sites inside a sphere: a balanced tree over sorted sites.

use crate::vector::{Vec3, dot, sub};

const LEAF: usize = 8;

struct Node {
    low: Vec3,
    high: Vec3,
    range: (u32, u32),
    /// Index of the first child. Zero marks a leaf.
    children: u32,
}

/// A static tree over points.
pub struct Search {
    nodes: Vec<Node>,
    order: Vec<u32>,
    points: Vec<Vec3>,
}

impl Search {
    /// Builds the tree. The result depends only on the points and their order.
    pub fn new(points: &[Vec3]) -> Self {
        let mut order: Vec<u32> = (0..points.len() as u32).collect();
        let mut nodes = Vec::with_capacity(points.len() / 2 + 2);
        nodes.push(bounds(points, &order, 0));
        let mut next = 0;
        while next < nodes.len() {
            let (first, last) = (nodes[next].range.0 as usize, nodes[next].range.1 as usize);
            if last - first > LEAF {
                let width = sub(nodes[next].high, nodes[next].low);
                let axis = (0..3).fold(0, |best, k| if width[k] > width[best] { k } else { best });
                let middle = (last - first) / 2;
                order[first..last].select_nth_unstable_by(middle, |a, b| {
                    let (x, y) = (points[*a as usize][axis], points[*b as usize][axis]);
                    x.total_cmp(&y).then(a.cmp(b))
                });
                nodes[next].children = nodes.len() as u32;
                let split = first + middle;
                let left = bounds(points, &order[first..split], first);
                let right = bounds(points, &order[split..last], split);
                nodes.push(left);
                nodes.push(right);
            }
            next += 1;
        }
        let points = order.iter().map(|&i| points[i as usize]).collect();
        Self {
            nodes,
            order,
            points,
        }
    }

    /// Calls `found(index, squared distance)` for sites with `inner < d^2 <= outer`.
    pub fn shell(&self, center: Vec3, inner: f64, outer: f64, mut found: impl FnMut(u32, f64)) {
        let mut stack = [0_u32; 128];
        let mut depth = 1;
        while depth > 0 {
            depth -= 1;
            let node = &self.nodes[stack[depth] as usize];
            let (mut near, mut far) = (0.0, 0.0);
            #[allow(clippy::needless_range_loop)]
            for k in 0..3 {
                let (a, b) = (node.low[k] - center[k], center[k] - node.high[k]);
                near += a.max(b).max(0.0).powi(2);
                far += a.abs().max(b.abs()).powi(2);
            }
            if near > outer || far <= inner {
                continue;
            }
            if node.children != 0 {
                stack[depth] = node.children;
                stack[depth + 1] = node.children + 1;
                depth += 2;
                continue;
            }
            for slot in node.range.0 as usize..node.range.1 as usize {
                let offset = sub(self.points[slot], center);
                let distance = dot(offset, offset);
                if distance > inner && distance <= outer {
                    found(self.order[slot], distance);
                }
            }
        }
    }
}

fn bounds(points: &[Vec3], members: &[u32], first: usize) -> Node {
    let (mut low, mut high) = ([f64::INFINITY; 3], [f64::NEG_INFINITY; 3]);
    for &member in members {
        for k in 0..3 {
            low[k] = low[k].min(points[member as usize][k]);
            high[k] = high[k].max(points[member as usize][k]);
        }
    }
    Node {
        low,
        high,
        range: (first as u32, (first + members.len()) as u32),
        children: 0,
    }
}
