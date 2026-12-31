//! Conservative comparisons component by component. Face signs are outward
//! from the stored left cell. The same flux goes into its two adjacent cells.
use super::{RefState, Stage};
use crate::{
    gas::{Conserved, Gas, conserved},
    vector::{Vec3, add, dot, scale, shift, sub},
    voronoi::{
        Face,
        planar::{Patch, Sections, V},
    },
};

pub(super) mod clock;

type Q = [f64; 5];
pub(super) type Terms = [f64; 7];

pub(super) fn row(q: Conserved) -> Q {
    [
        q.mass,
        q.momentum[0],
        q.momentum[1],
        q.momentum[2],
        q.energy,
    ]
}

pub(super) fn composition(up: [f64; 3], r: RefState) -> Q {
    let [l, d, b] = up;
    [
        l + r.rho * d + b,
        l - b,
        0.,
        0.,
        (l + b) * 1.4 + d * (r.p / (r.gamma - 1.)),
    ]
}

fn velocity(q: Q) -> Vec3 {
    [q[1] / q[0], q[2] / q[0], q[3] / q[0]]
}

fn with_kinetic(q: Q, k: f64) -> Terms {
    [q[0], q[1], q[2], q[3], q[4], k, q[4] - k]
}

fn state(q: Q) -> Terms {
    let v = velocity(q);
    with_kinetic(q, 0.5 * q[0] * dot(v, v))
}

fn change(a: Q, b: Q, q: Q) -> Terms {
    let (u, v) = (velocity(a), velocity(b));
    let dk = 0.5 * (dot(add(u, v), [q[1], q[2], q[3]]) - dot(u, v) * q[0]);
    with_kinetic(q, dk)
}

pub(super) fn difference(a: Terms, b: Terms) -> Terms {
    std::array::from_fn(|i| a[i] - b[i])
}

pub(super) fn accumulate<const M: usize>(out: &mut [f64; M], values: [f64; M], factor: f64) {
    for (x, y) in out.iter_mut().zip(values) {
        *x += factor * y;
    }
}

/// Exact planar ALE flux at this instant. Normal face velocity is affine
/// over the face. The first moments of the pieces give its integral.
pub(super) fn analytic(face: Face, parts: [Patch; 3], speeds: &[Vec3], reference: RefState) -> Q {
    let a = speeds[face.left as usize];
    let b = speeds[face.right as usize];
    let mut flux = [0.; 5];
    let states = [
        (1., 1., 0.6),
        (reference.rho, 0., reference.p),
        (1., -1., 0.6),
    ];
    let n = face.normal;
    for (patch, (rho, u, p)) in parts.into_iter().zip(states) {
        let area = patch.area;
        let center = shift(patch.moment, -0.5 * area, face.offset);
        let turn = dot(sub(a, b), center) / dot(face.offset, face.offset);
        let swept = dot(shift(scale(area * 0.5, add(a, b)), turn, face.offset), n);
        let through = area * u * n[0];
        let mass = rho * (through - swept);
        let energy = 0.5 * rho * u * u + p / (reference.gamma - 1.);
        let q = [
            mass,
            mass * u + p * area * n[0],
            p * area * n[1],
            p * area * n[2],
            (through - swept) * energy + p * through,
        ];
        accumulate(&mut flux, q, 1.);
    }
    flux
}

#[derive(Clone, Copy, Default)]
pub(super) struct Sample {
    pub time: f64,
    pub x: f64,
    pub volume: f64,
    pub parts: [f64; 3],
    pub q: Q,
    pub target: Q,
}

impl Sample {
    pub fn error(self) -> Terms {
        difference(state(self.q), state(self.target))
    }

    pub fn observables(self) -> [f64; 5] {
        let (q, r) = (state(self.q), state(self.target));
        let m = q[0] / r[0];
        let p = q[6] / r[6];
        let l = p.ln() - (5. / 3.) * m.ln();
        [m - 1., p - 1., l, l.abs(), l * l]
    }

    pub fn print(self, event: &str) {
        print!("AT {event}");
        for v in [self.time, self.x, self.volume]
            .into_iter()
            .chain(self.parts)
            .chain(self.q)
        {
            print!(" {v:.16e}");
        }
        println!();
    }
}

pub(super) struct Transfer {
    pub start: Sample,
    pub end: Sample,
    pub terms: [Terms; 4],
    pub volume: [f64; 3],
}

impl Transfer {
    pub(super) fn reference_increment(&self, increment: Q) -> Terms {
        change(self.start.target, self.end.target, increment)
    }

    pub fn new(
        gas: &Gas,
        stage: &Stage<'_>,
        sections: &[Sections; 2],
        reference: RefState,
        i: usize,
        time: f64,
    ) -> Self {
        let dt = stage.dt;
        let meshes = [&gas.mesh, stage.mesh];
        let sites = [&gas.sites[..], stage.sites];
        let samples = [0, 1].map(|j| {
            let shape = meshes[j].shapes[i];
            let parts = sections[j].volumes[i];
            let q = row(if j == 0 { gas.cells[i] } else { stage.cells[i] });
            Sample {
                time: time + dt * j as f64,
                x: sites[j][i][0] + shape.center[0] - 3.,
                volume: shape.volume,
                parts,
                q,
                target: composition(parts, reference),
            }
        });
        let [start, end] = samples;
        let mut terms = [[0.; 7]; 4];
        let mut swept = [0.; 3];
        let mut budget = difference(state(start.q), state(end.q));
        terms[3] = difference(state(start.target), state(end.target));
        for j in [0, 1] {
            for &index in meshes[j].faces_of(i) {
                let k = index as usize;
                let face = meshes[j].faces[k];
                let left = face.left as usize == i;
                let factor = if left { -0.5 * dt } else { 0.5 * dt };
                let (q, w) = stage.fluxes[j][k];
                let exact = analytic(face, sections[j].faces[k], stage.speeds[j], reference);
                let flux = change(start.q, end.q, std::array::from_fn(|m| q[m]));
                let target = change(start.target, end.target, exact);
                accumulate(&mut budget, flux, factor);
                accumulate(&mut terms[j], difference(flux, target), factor);
                accumulate(&mut terms[3], target, factor);
                swept[j] -= factor * w;
                if j == 1 {
                    let slip = stage.slips[k];
                    let donor = if slip > 0. { face.right } else { face.left } as usize;
                    let moved = if left { slip } else { -slip };
                    let delta = row(conserved(&stage.predicted[donor], moved, reference.gamma));
                    let increment = change(start.q, end.q, delta);
                    accumulate(&mut budget, increment, 1.);
                    accumulate(&mut terms[2], increment, 1.);
                    swept[2] += moved;
                }
            }
        }
        assert!(budget.iter().all(|v| v.abs() / V <= 1e-10), "{budget:?}");
        Self {
            start,
            end,
            terms,
            volume: swept,
        }
    }
}
