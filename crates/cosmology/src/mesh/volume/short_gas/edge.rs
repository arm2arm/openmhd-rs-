//! Double boundary integral, reduced to products of oriented edges.
use super::{Error, Vec3, Work, add, norm, primitive::Primitive, sub};
use mhd_core::{cross, dot};
use std::array::from_fn;

#[derive(Clone, Copy)]
pub(super) struct Edge {
    normal: Vec3,
    outward: Vec3,
    segment: Segment,
}

#[derive(Clone, Copy)]
struct Segment {
    mid: Vec3,
    half: Vec3,
    radius: f64,
}

impl Edge {
    pub fn new(normal: Vec3, a: Vec3, b: Vec3) -> Result<Self, Error> {
        let half = sub(b, a).map(|x| 0.5 * x);
        let radius = super::positive(norm(half), "gas edge radius")?;
        let mid = from_fn(|k| a[k] + half[k]);
        Ok(Self {
            normal,
            outward: cross(half.map(|v| v / radius), normal),
            segment: Segment { mid, half, radius },
        })
    }
}

impl Segment {
    fn at(&self, t: f64) -> Vec3 {
        from_fn(|k| self.mid[k] + t * self.half[k])
    }
    fn side(&self, t: f64) -> Self {
        Self {
            mid: self.at(t),
            half: self.half.map(|x| x * 0.5),
            radius: 0.5 * self.radius,
        }
    }
}

// Any common tangent works, including on parallel faces. Subtract
// nearly parallel normals first to avoid cancellation in the cross.
fn tangent(a: Vec3, b: Vec3) -> Vec3 {
    let sign = dot(a, b).signum();
    let mut t = cross(a, from_fn(|k| b[k] - sign * a[k]));
    if norm(t) == 0. {
        let axis = if a[0].abs() < 0.8 {
            [1., 0., 0.]
        } else {
            [0., 1., 0.]
        };
        t = cross(a, axis);
    }
    let length = norm(t);
    t.map(|v| v / length)
}

struct Pair<'a> {
    a: &'a Edge,
    b: &'a Edge,
    t: Vec3,
    left: f64,
    right: f64,
    cosine: f64,
}

impl Pair<'_> {
    // Translation along t of both face points leaves J unchanged.
    // Integrate the common derivative of (x+y)·t J/2 by parts on
    // both faces. The remaining face integrals of J are projected
    // triangles; the linear residuals yield a single P edge product.
    // Differentiate that same scalar with x and y measured from
    // the midpoint of the two rigidly translated generators.
    fn sample(&self, k: &Primitive, x: Vec3, y: Vec3) -> [f64; 4] {
        let (a, b, t) = (self.a, self.b, self.t);
        let d = sub(x, y);
        let r = norm(d);
        let v = k.at(r);
        let ha = dot(d, a.normal);
        let hb = dot(d, b.normal);
        let l = self.left * dot(x, t);
        let u = self.right * dot(y, t);
        let da = dot(d, a.outward);
        let db = -dot(d, b.outward);
        let [ra, ar, az] = if self.right == 0. {
            [0.; 3]
        } else {
            k.triangle(r, v, ha.abs())
        };
        let [rb, br, bz] = if self.left == 0. {
            [0.; 3]
        } else {
            k.triangle(r, v, hb.abs())
        };
        let both = self.left * self.right;
        let mut out = [0.; 4];
        out[0] = -(l * db * rb + u * da * ra + both * v.p);
        let shift = 0.5 * (self.left * db * rb - self.right * da * ra);
        for i in 0..3 {
            let ga = d[i] * ar + a.normal[i] * ha * az;
            let gb = d[i] * br + b.normal[i] * hb * bz;
            out[i + 1] = l * (db * gb - b.outward[i] * rb)
                + u * (da * ga + a.outward[i] * ra)
                + shift * t[i]
                + both * d[i] * v.j;
        }
        out
    }

    fn panels(
        &self,
        w: &mut Work<'_>,
        a: Segment,
        b: Segment,
        depth: u32,
    ) -> Result<[f64; 4], Error> {
        // A lower bound on edge separation from the two interval boxes.
        let gap = norm(from_fn(|k| {
            ((a.mid[k] - b.mid[k]).abs() - a.half[k].abs() - b.half[k].abs()).max(0.)
        }));
        // R also samples P(|h|). A long edge can cross the opposite
        // plane where every point on the opposite edge is still far.
        let plane = |half: Vec3, n: Vec3| {
            let span = dot(half, n).abs();
            let nearest = (dot(sub(a.mid, b.mid), n).abs() - span).max(0.);
            2. * span > 1.25 * (nearest + w.floor)
        };
        let split_a = self.left != 0. && plane(a.half, self.b.normal);
        let split_b = self.right != 0. && plane(b.half, self.a.normal);
        let radial = 2. * a.radius.max(b.radius) > 1.25 * (gap + w.floor);
        if radial || split_a || split_b {
            if depth >= 96 {
                return Err(Error::Nonrepresentable("gas edge subdivision"));
            }
            let mut sum = [0.; 4];
            for sign in [-0.5, 0.5] {
                let v = if split_a || (!split_b && a.radius >= b.radius) {
                    self.panels(w, a.side(sign), b, depth + 1)?
                } else {
                    self.panels(w, a, b.side(sign), depth + 1)?
                };
                add(&mut sum, v);
            }
            return Ok(sum);
        }
        let count = w
            .panels
            .checked_mul(w.panels)
            .and_then(|n| n.checked_mul(64))
            .ok_or(Error::Allocation)?;
        w.charge(count)?;
        let mut sum = [0.; 4];
        if let Some(k) = w.kernel {
            gauss(a, w.panels, |x, wx| {
                gauss(b, w.panels, |y, wy| {
                    add(&mut sum, self.sample(k, x, y).map(|q| wx * wy * q));
                })
            });
            let scale = self.cosine * a.radius * b.radius;
            sum = sum.map(|v| v * scale);
        }
        Ok(sum)
    }
}

fn gauss(s: Segment, count: usize, mut eval: impl FnMut(Vec3, f64)) {
    const NODES: [(f64, f64); 4] = [
        (0.183_434_642_495_649_8, 0.362_683_783_378_362),
        (0.525_532_409_916_329, 0.313_706_645_877_887_3),
        (0.796_666_477_413_626_7, 0.222_381_034_453_374_5),
        (0.960_289_856_497_536_3, 0.101_228_536_290_376_3),
    ];
    let h = (count as f64).recip();
    for i in 0..count {
        let center = (2. * i as f64 + 1.) * h - 1.;
        for (x, w) in NODES {
            eval(s.at(center - h * x), w * h);
            eval(s.at(center + h * x), w * h);
        }
    }
}

pub(super) fn integrate(
    w: &mut Work<'_>,
    a: &Edge,
    b: &Edge,
    offset: Vec3,
) -> Result<[f64; 4], Error> {
    let cosine = dot(a.normal, b.normal);
    if cosine == 0. {
        return Ok([0.; 4]);
    }
    let t = tangent(a.normal, b.normal);
    let left = dot(a.outward, t);
    let right = dot(b.outward, t);
    if left == 0. && right == 0. {
        return Ok([0.; 4]);
    }
    let pair = Pair {
        a,
        b,
        t,
        left,
        right,
        cosine,
    };
    let mut x = a.segment;
    let mut y = b.segment;
    for (i, u) in offset.into_iter().enumerate() {
        x.mid[i] -= 0.5 * u;
        y.mid[i] += 0.5 * u;
    }
    pair.panels(w, x, y, 0)
}
