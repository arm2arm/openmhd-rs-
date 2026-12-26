//! The nodes that one process needs from the branches of the others.
//!
//! Every process knows the first node of every branch. So the owner of a branch can
//! tell which of its nodes the walks of another process may open, and sends
//! these without being asked. The test here is wider than that of the walk: it looks at a
//! branch of the receiver and takes the nearest and largest node that this
//! branch can hold. A walk that needed more would stop with a panic.
use super::{
    build::{HEAD, MOMENTS, Own, Run, Upper, node_row, row_node, sent},
    *,
};
use mhd_parallel::peers::Words;

const NODE: usize = HEAD + MOMENTS;
/// Instead of the number of children.
const SHUT: f64 = -1.;
const FILLED: f64 = -2.;
/// Leaves with no more than this many pairs do not use their moments, see [`Rules::step`].
const FEW: usize = 12;
/// Wider than any error of rounding.
const MARGIN: f64 = 1e-9;

/// A node of the receiver, with everything below it if it is a branch.
#[derive(Clone, Copy)]
struct Guest {
    center: Vec3,
    radius: f64,
    /// Largest radius of a leaf, for a branch.
    leaf: Option<f64>,
}

struct Lender<'a> {
    own: &'a Own,
    rules: Rules,
    length: f64,
}

impl Lender<'_> {
    /// Whether a walk may open a node because of the guest, or use the particles
    /// of a leaf.
    fn opens(&self, node: &Head, guest: &Guest) -> bool {
        let radius = match guest.leaf {
            // A node above the branches itself. It is no leaf.
            None if node.is_leaf() || node.radius < guest.radius => return false,
            None => guest.radius,
            Some(_) if node.is_leaf() && node.len() <= FEW => return true,
            // It opens the larger one of two nodes, unless the other one is a leaf.
            Some(leaf) if node.is_leaf() => leaf,
            Some(leaf) => leaf.max(node.radius.min(2. * guest.radius)),
        };
        let r = sub(node.center, guest.center);
        let mut d = dot(r, r).sqrt() - MARGIN * self.length;
        if guest.leaf.is_some() {
            d -= guest.radius;
        }
        let span = (radius + node.radius) * (1. + MARGIN) + MARGIN * self.length;
        !(span < self.rules.theta * d && d - span > self.rules.kernel.spline_radius)
    }

    /// Writes a node and what the guests need below it.
    fn write(&self, run: &Run, node: usize, guests: &[Guest], out: &mut Vec<f64>) {
        let head = &run.heads[node];
        let guests: Vec<Guest> = (guests.iter().copied())
            .filter(|guest| self.opens(head, guest))
            .collect();
        let children = &run.children[head.children[0] as usize..head.children[1] as usize];
        let kind = match (guests.is_empty(), head.is_leaf()) {
            (true, true) => 0.,
            (true, false) => SHUT,
            (false, true) => FILLED,
            (false, false) => children.len() as f64,
        };
        out.extend(node_row(head, kind, &run.moments[node]));
        if guests.is_empty() {
            return;
        }
        if head.is_leaf() {
            out.extend(self.own.entries_of(head).flatten());
        }
        for &child in children {
            self.write(run, child as usize, &guests, out);
        }
    }
}

/// Reads a node with everything below it. Returns its place in the run.
fn read(rows: &mut Words, run: &mut Run, places: &mut Vec<[f64; 4]>) -> Option<u32> {
    let row: [f64; NODE] = rows.floats()?;
    let (mut head, moments) = row_node(&row);
    let mut children = Vec::new();
    match row[0] {
        SHUT => {
            let node = run.push((head, moments), &[]);
            run.heads[node as usize].children = CLOSED;
            return Some(node);
        }
        FILLED => {
            head.first = places.len() as u32;
            for _ in 0..head.count {
                places.push(rows.floats()?);
            }
        }
        count => {
            for _ in 0..count as usize {
                children.push(read(rows, run, places)?);
            }
        }
    }
    Some(run.push((head, moments), &children))
}

/// The branches of others that lend more than their first node, with these nodes and
/// their particles.
pub(super) fn borrowed(
    own: &Own,
    upper: &Upper,
    cuts: &[usize],
    rules: Rules,
    length: f64,
    peers: &dyn Peers,
) -> Result<Vec<(usize, Run, Vec<[f64; 4]>)>, Error> {
    let lender = Lender { own, rules, length };
    let out = noted("gravity lend", || {
        (0..peers.size())
            .into_par_iter()
            .map(|rank| {
                let theirs = cuts[rank]..cuts[rank + 1];
                if rank == peers.rank() || theirs.is_empty() {
                    return Vec::new();
                }
                let branches = upper.branches[theirs.clone()].iter().map(|branch| Guest {
                    center: branch.head.center,
                    radius: branch.head.radius,
                    leaf: Some(branch.leaf),
                });
                let above = upper.nodes.iter().zip(&upper.below);
                let above = above
                    .filter(|(_, below)| below.start < theirs.end && theirs.start < below.end)
                    .map(|((head, _), _)| Guest {
                        center: head.center,
                        radius: head.radius,
                        leaf: None,
                    });
                let guests: Vec<Guest> = branches.chain(above).collect();
                let parts: Vec<Vec<f64>> = (own.runs.par_iter().enumerate())
                    .map(|(k, run)| {
                        let mut out = vec![(own.range.start + k) as f64, 0.];
                        lender.write(run, run.heads.len() - 1, &guests, &mut out);
                        if out[2] == SHUT || out[2] == 0. {
                            // Every process knows this node.
                            return Vec::new();
                        }
                        out[1] = (out.len() - 2) as f64;
                        out
                    })
                    .collect();
                joined(&parts)
            })
            .collect()
    });
    let found = noted("gravity loans", || sent(peers, out))?;
    noted("gravity borrow", || {
        let bad = || Error::Invalid("peers");
        let mut parts = Vec::new();
        for message in &found {
            let mut rest = Words::new(message);
            while let Some(branch) = rest.index() {
                let count = rest.index().ok_or_else(bad)?;
                parts.push((branch, rest.take(count).ok_or_else(bad)?));
            }
        }
        (parts.into_par_iter())
            .map(|(branch, rows)| {
                let (mut run, mut places) = (Run::default(), Vec::new());
                read(&mut Words::new(rows), &mut run, &mut places).ok_or_else(bad)?;
                Ok((branch, run, places))
            })
            .collect()
    })
}
