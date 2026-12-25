//! A balanced tree over sites, to find them from near to far.

use crate::vector::{Vec3, dot, sub};
use rayon::prelude::*;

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
        // The nodes of one level follow each other, and so do their points.
        let mut level = 0..1;
        while !level.is_empty() {
            let mut parts = Vec::with_capacity(level.len());
            let (mut rest, mut done) = (&mut order[..], 0);
            for node in level.clone() {
                let (first, last) = (nodes[node].range.0 as usize, nodes[node].range.1 as usize);
                if last - first > LEAF {
                    let (part, more) = rest[first - done..].split_at_mut(last - first);
                    parts.push((node, part));
                    (rest, done) = (more, last);
                }
            }
            let size = parts.first().map_or(1, |(_, part)| part.len());
            let halves: Vec<_> = parts
                .into_par_iter()
                .with_min_len(4096_usize.div_ceil(size))
                .map(|(node, part)| (node, halve(points, &nodes[node], part)))
                .collect();
            level = nodes.len()..nodes.len() + 2 * halves.len();
            for (node, halves) in halves {
                nodes[node].children = nodes.len() as u32;
                nodes.extend(halves);
            }
        }
        let points = order.iter().map(|&i| points[i as usize]).collect();
        Self {
            nodes,
            order,
            points,
        }
    }

    /// Adds the points nearest to `x` to `best`, which keeps the `count` nearest
    /// of all calls with their squared distances, from near to far.
    pub fn nearest(&self, x: Vec3, count: usize, best: &mut Vec<(f64, u32)>) {
        let mut open = vec![(0.0, 0)];
        while let Some((least, node)) = open.pop() {
            if best.len() == count && least > best[count - 1].0 {
                continue;
            }
            match self.parts(node) {
                Parts::Nodes(parts) => {
                    let mut parts = parts.map(|part| {
                        let (low, high) = self.bounds(part);
                        (apart(x, low, high), part)
                    });
                    // The nearer part comes last and is opened first.
                    parts.sort_by(|a, b| b.0.total_cmp(&a.0));
                    open.extend(parts);
                }
                Parts::Points(names, points) => {
                    for (&name, &point) in names.iter().zip(points) {
                        let away = sub(point, x);
                        let found = (dot(away, away), name);
                        let place = best.partition_point(|old| *old < found);
                        if place < count {
                            best.insert(place, found);
                            best.truncate(count);
                        }
                    }
                }
            }
        }
    }

    /// The indices of the points in an order that keeps near ones together.
    pub fn into_order(self) -> Vec<u32> {
        self.order
    }

    /// Bounds of a node. The root is node 0.
    pub fn bounds(&self, node: u32) -> (Vec3, Vec3) {
        let node = &self.nodes[node as usize];
        (node.low, node.high)
    }

    /// The two parts of a node, or its points.
    pub fn parts(&self, node: u32) -> Parts<'_> {
        let node = &self.nodes[node as usize];
        if node.children != 0 {
            return Parts::Nodes([node.children, node.children + 1]);
        }
        let range = node.range.0 as usize..node.range.1 as usize;
        Parts::Points(&self.order[range.clone()], &self.points[range])
    }
}

/// See [`Search::parts`].
pub enum Parts<'a> {
    Nodes([u32; 2]),
    /// Indices and positions.
    Points(&'a [u32], &'a [Vec3]),
}

/// Squared distance of a point from a box.
pub fn apart(x: Vec3, low: Vec3, high: Vec3) -> f64 {
    let mut sum = 0.0;
    for ((x, low), high) in x.iter().zip(low).zip(high) {
        sum += (low - x).max(x - high).max(0.0).powi(2);
    }
    sum
}

/// Sorts the points of a node into its two parts.
fn halve(points: &[Vec3], node: &Node, order: &mut [u32]) -> [Node; 2] {
    let width = sub(node.high, node.low);
    let axis = (0..3).fold(0, |best, k| if width[k] > width[best] { k } else { best });
    let middle = order.len() / 2;
    order.select_nth_unstable_by(middle, |a, b| {
        let (x, y) = (points[*a as usize][axis], points[*b as usize][axis]);
        x.total_cmp(&y).then(a.cmp(b))
    });
    let (left, right) = order.split_at(middle);
    let first = node.range.0 as usize;
    [
        bounds(points, left, first),
        bounds(points, right, first + middle),
    ]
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
