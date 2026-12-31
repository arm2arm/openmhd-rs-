//! Integrate the known planar solution over actual, independently rebuilt
//! moving polyhedra. No fitted jump, tracking data, predicted crossing or
//! candidate geometry enters this path.
use super::{Key, Q, RefState, Transfer, accumulate, peak};
use crate::{
    gas::planar::budget::analytic,
    vector::{Vec3, add, dot, norm, scale, shift},
    voronoi::{
        Domain, Face,
        planar::{H, Patch, periodic_sides, slice},
    },
};
use rayon::prelude::*;
use std::collections::BTreeMap;

pub(super) struct Path<'a> {
    pub sites: &'a [Vec3],
    pub velocity: &'a [Vec3],
    pub domain: Domain,
    pub cells: &'a [usize],
    pub central: &'a [bool],
    pub jump: RefState,
    pub t: f64,
    pub dt: f64,
}

// Differentiate |x-x_i|² = |x-x_j|² at the common patch. Compute the
// integrated normal velocity directly from relative first moments.
fn flux(offset: Vec3, [a, b]: [Vec3; 2], parts: [Patch; 3], r: RefState) -> Q {
    let d = norm(offset);
    let n = scale(1. / d, offset);
    let mut total = [0.; 5];
    for (q, (rho, u, p)) in parts
        .into_iter()
        .zip([(1., 1., 0.6), (r.rho, 0., r.p), (1., -1., 0.6)])
    {
        let left = dot(a, q.moment);
        let right = dot(b, shift(q.moment, -q.area, offset));
        let swept = (left - right) / d;
        let transport = q.area * n[0] * u - swept;
        let m = rho * transport;
        let pressure = p * q.area;
        let energy = m * u * u * 0.5 + p * (transport / (r.gamma - 1.) + q.area * n[0] * u);
        accumulate(
            &mut total,
            [
                m,
                m * u + pressure * n[0],
                pressure * n[1],
                pressure * n[2],
                energy,
            ],
            1.,
        );
    }
    total
}

struct Node {
    faces: Vec<(Key, Q, [f64; 2])>,
    reverse: f64,
}

impl Path<'_> {
    fn sample(&self, t: f64) -> Node {
        let sites = self
            .sites
            .iter()
            .zip(self.velocity)
            .map(|(&x, &v)| self.domain.wrap(shift(x, t, v)))
            .collect::<Vec<_>>();
        let mut node = Node {
            faces: Vec::new(),
            reverse: 0.,
        };
        let travel = self.jump.s * (self.t + t);
        periodic_sides(&sites, self.domain, self.cells, |i, j, offset, ring| {
            if self.central[j] && j < i {
                return;
            }
            // Unique nearest image for this quiet box.
            assert!(
                offset
                    .iter()
                    .zip(self.domain.width)
                    .all(|(&x, w)| x.abs() < 0.5 * w)
            );
            let n = scale(1. / norm(offset), offset);
            let pieces = slice(ring, n, sites[i][0], travel);
            let weights = [pieces[0].area + pieces[2].area, pieces[1].area];
            let area = weights[0] + weights[1];
            if area <= 0. {
                return;
            }
            let direct = flux(
                offset,
                [self.velocity[i], self.velocity[j]],
                pieces,
                self.jump,
            );
            // Existing endpoint formula, now oriented from j toward i, with
            // all first moments referred to the opposite periodic image.
            let parts = pieces.map(|q| Patch {
                area: q.area,
                moment: shift(q.moment, -q.area, offset),
            });
            let moment = parts.iter().fold([0.; 3], |a, p| add(a, p.moment));
            let reverse = Face {
                left: j as u32,
                right: i as u32,
                normal: scale(-1., n),
                from_left: scale(1. / area, moment),
                offset: scale(-1., offset),
                area,
                boost: 0.,
            };
            let mut residual = analytic(reverse, parts, self.velocity, self.jump);
            accumulate(&mut residual, direct, 1.);
            node.reverse = node.reverse.max(peak(residual) / (H * H));
            node.faces.push(((i, j), direct, weights));
        });
        node
    }

    pub(super) fn integrate(&self, faces: &mut BTreeMap<Key, Transfer>) -> f64 {
        let mut worst = 0.0_f64;
        for (k, panels) in [16, 64].into_iter().enumerate() {
            let weight = self.dt / (2 * panels) as f64;
            let nodes = (0..2 * panels)
                .into_par_iter()
                .map(|j| {
                    let sign = if j % 2 == 0 { -1. } else { 1. };
                    self.sample(weight * ((2 * (j / 2) + 1) as f64 + sign / 3.0_f64.sqrt()))
                })
                .collect::<Vec<_>>();
            for (index, node) in nodes.into_iter().enumerate() {
                worst = worst.max(node.reverse);
                for (key, value, exposure) in node.faces {
                    let entry = faces.entry(key).or_default();
                    assert_ne!(entry.last_node.replace((k, index)), Some((k, index)));
                    accumulate(&mut entry.reference[k], value, -weight);
                    if k == 1 {
                        accumulate(&mut entry.exposure, exposure, weight);
                    }
                }
            }
        }
        worst
    }
}

#[test]
fn patch_velocity() {
    // x=1 bisector. Both sites translate by 1/4 along x, the left
    // site's extra unit y velocity gives w_n = 1/4 + y/2.
    let r = RefState {
        rho: 2.,
        p: 3.,
        s: 1.,
        gamma: 5. / 3.,
    };
    let patch = Patch {
        area: 2.,
        moment: [2., 1., 0.],
    };
    let zero = Patch::default();
    let vel = [[0.25, 1., 0.], [0.25, 0., 0.]];
    let q = flux([2., 0., 0.], vel, [patch, zero, zero], r);
    let expected = [1., 2.2, 0., 0., 2.6];
    for (x, y) in q.into_iter().zip(expected) {
        assert!((x - y).abs() < 1e-14);
    }
    let post = flux([2., 0., 0.], vel, [zero, patch, zero], r);
    for (x, y) in post.into_iter().zip([-2., 6., 0., 0., -4.5]) {
        assert!((x - y).abs() < 1e-14);
    }
}
