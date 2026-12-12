//! Equal-mass 2D Voronoi particle hydrodynamics for the isolated pilot.
//! Compare Hess & Springel 2010 (arXiv:0912.0629), eq. 8. The free boundary,
//! pressure softening and compressive impulse limiter are experiment choices.
use super::{Body, CS};
use mhd_parallel::map;
type P = [f64; 2];
const FREE: usize = usize::MAX;
const CAP: f64 = 1.5;
const FLOOR: f64 = 0.03 * 0.03;
fn dot(a: P, b: P) -> f64 {
    a[0] * b[0] + a[1] * b[1]
}
fn cross(a: P, b: P) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}
fn sub(a: P, b: P) -> P {
    [a[0] - b[0], a[1] - b[1]]
}
fn move_by(a: P, k: f64, b: P) -> P {
    [a[0] + k * b[0], a[1] + k * b[1]]
}
#[derive(Clone, Copy)]
struct Vertex {
    p: P,
    from: usize,
}
struct Polygon {
    v: Vec<Vertex>,
    buf: Vec<Vertex>,
    r2: f64,
}
impl Polygon {
    fn new() -> Self {
        Self {
            v: [[-CAP, -CAP], [CAP, -CAP], [CAP, CAP], [-CAP, CAP]]
                .into_iter()
                .map(|p| Vertex { p, from: FREE })
                .collect(),
            buf: Vec::with_capacity(12),
            r2: 2. * CAP * CAP,
        }
    }
    fn clip(&mut self, axis: P, j: usize) {
        let half = 0.5 * dot(axis, axis);
        if half > 2. * self.r2 {
            return;
        }
        self.buf.clear();
        let mut a = *self.v.last().expect("nonempty cell");
        let mut da = dot(a.p, axis) - half;
        let mut changed = false;
        for &b in &self.v {
            let db = dot(b.p, axis) - half;
            if (db <= 0.) != (da <= 0.) {
                let p = move_by(a.p, da / (da - db), sub(b.p, a.p));
                self.buf.push(Vertex {
                    p,
                    from: if da <= 0. { b.from } else { j },
                });
                changed = true;
            }
            if db <= 0. {
                self.buf.push(b);
            }
            da = db;
            a = b;
        }
        if changed {
            std::mem::swap(&mut self.v, &mut self.buf);
            self.r2 = self.v.iter().map(|v| dot(v.p, v.p)).fold(0., f64::max);
        }
    }
    fn scan(&mut self, tree: &[usize], x: &[P], i: usize, axis: usize) {
        if tree.is_empty() {
            return;
        }
        let m = tree.len() / 2;
        let j = tree[m];
        let d = sub(x[j], x[i]);
        let (near, far) = if d[axis] > 0. {
            (&tree[..m], &tree[m + 1..])
        } else {
            (&tree[m + 1..], &tree[..m])
        };
        self.scan(near, x, i, 1 - axis);
        if d[axis] * d[axis] <= 4. * self.r2 {
            if j != i {
                self.clip(d, j);
            }
            self.scan(far, x, i, 1 - axis);
        }
    }
}

fn split(tree: &mut [usize], x: &[P], k: usize) {
    if tree.len() < 2 {
        return;
    }
    let m = tree.len() / 2;
    let (a, _, b) =
        tree.select_nth_unstable_by(m, |&i, &j| x[i][k].total_cmp(&x[j][k]).then(i.cmp(&j)));
    split(a, x, 1 - k);
    split(b, x, 1 - k);
}

struct Edge {
    j: usize,
    center: P,
    len: f64,
}
pub(super) struct Cell {
    pub area: f64,
    edges: Vec<Edge>,
    degree: usize,
}

// Intersect each edge with the same radius about its owner. On a
// bisector both owners are equidistant, so this gives one common chord.
fn chord(a: P, b: P) -> (f64, P, P) {
    let rr = CAP * CAP;
    if dot(a, a) <= rr && dot(b, b) <= rr {
        return (cross(a, b), a, b);
    }
    let d = sub(b, a);
    let arc = |p, q| rr * cross(p, q).atan2(dot(p, q));
    let dd = dot(d, d);
    if dd == 0. {
        return (0., a, a);
    }
    let along = -dot(a, d) / dd;
    let closest = move_by(a, along, d);
    let span = ((rr - dot(closest, closest)).max(0.) / dd).sqrt();
    let lo = (along - span).max(0.);
    let hi = (along + span).min(1.);
    if lo >= hi {
        return (arc(a, b), a, a);
    }
    let p = move_by(a, lo, d);
    let q = move_by(a, hi, d);
    (arc(a, p) + cross(p, q) + arc(q, b), p, q)
}

pub(super) fn mesh(gas: &[Body]) -> Vec<Cell> {
    let x: Vec<_> = gas.iter().map(|p| [p.x[0], p.x[1]]).collect();
    let mut tree: Vec<_> = (0..x.len()).collect();
    split(&mut tree, &x, 0);
    map(x.len(), |i| {
        let mut poly = Polygon::new();
        poly.scan(&tree, &x, i, 0);
        let mut a = poly.v.last().unwrap().p;
        let mut area = 0.;
        let mut edges = Vec::with_capacity(5);
        let mut degree = 0;
        for b in &poly.v {
            let (twice, p, q) = chord(a, b.p);
            area += 0.5 * twice;
            let u = sub(q, p);
            let len = dot(u, u).sqrt();
            if b.from != FREE && len > 1e-10 {
                degree += 1;
                if b.from > i {
                    edges.push(Edge {
                        j: b.from,
                        center: move_by(p, 0.5, u),
                        len,
                    });
                }
            }
            a = b.p;
        }
        assert!(
            area > 0. && area <= std::f64::consts::PI * CAP * CAP + 1e-8,
            "invalid Voronoi area"
        );
        Cell {
            area,
            edges,
            degree,
        }
    })
}

// Equal particle masses. Every pressure and viscosity impulse has one
// producer and opposite signs. The isothermal closure radiates shock heat.
pub(super) fn kick(gas: &mut [Body], cells: &[Cell], dt: f64) -> f64 {
    let mut dv = vec![[0.; 2]; gas.len()];
    let mut dissipation = 0.;
    for (i, cell) in cells.iter().enumerate() {
        let pi = CS * CS / (cell.area + FLOOR);
        for edge in &cell.edges {
            let j = edge.j;
            let r = [gas[j].x[0] - gas[i].x[0], gas[j].x[1] - gas[i].x[1]];
            let dist = dot(r, r).sqrt();
            assert!(dist > 1e-12, "coincident gas sites");
            let n = r.map(|v| v / dist);
            let c = move_by(edge.center, -0.5, r);
            let pj = CS * CS / (cells[j].area + FLOOR);
            let turn = (pi - pj) / dist.max(2. * dot(c, c).sqrt());
            let rel = [gas[j].v[0] - gas[i].v[0], gas[j].v[1] - gas[i].v[1]];
            let compression = (-dot(n, rel)).max(0.);
            let weight =
                dt * edge.len * (CS + 1.5 * compression) / (cell.area + cells[j].area + 2. * FLOOR);
            let limit = 0.65 / (cells[j].degree.max(cell.degree).max(1) as f64);
            let visc = weight.min(limit) * compression;
            dissipation += gas[i].mass * visc * compression;
            let push = move_by(
                n.map(|e| -e * (0.5 * dt * edge.len * (pi + pj) + visc)),
                dt * edge.len * turn,
                c,
            );
            for (k, v) in push.into_iter().enumerate() {
                dv[i][k] += v;
                dv[j][k] -= v;
            }
        }
    }
    for (p, d) in gas.iter_mut().zip(dv) {
        p.v[0] += d[0];
        p.v[1] += d[1];
    }
    dissipation
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bounded_area_and_reciprocal_compression() {
        let mut g: Vec<_> = (0..81)
            .map(|i| Body {
                x: [(i % 9) as f64 * 0.25, (i / 9) as f64 * 0.25, 0.],
                v: [(4. - (i % 9) as f64) * 0.01, 0., 0.],
                mass: 1.,
            })
            .collect();
        let c = mesh(&g);
        assert!((c[40].area - 0.0625).abs() < 1e-12 && c[40].degree == 4);
        assert!((mesh(&g[..1])[0].area - std::f64::consts::PI * CAP * CAP).abs() < 1e-12);
        assert!(kick(&mut g, &c, 0.25) > 0.);
        for k in 0..2 {
            assert!(g.iter().map(|p| p.v[k]).sum::<f64>().abs() < 1e-12);
        }
    }
}
