//! Change one reconstructed state at a time. Every comparison retains the
//! original HLLC frame. The separate analytic control resolves face rotation.
use super::RefState;
use crate::{
    gas::{Primitive, TRACERS, face_velocity, moving_flux},
    vector::{Vec3, dot, scale, shift, sub},
    voronoi::{
        Face,
        planar::{H, Patch},
    },
};

const COUNT: usize = 10;

fn substitutions(
    [inside, outside]: [Primitive; 2],
    target: Primitive,
    n: Vec3,
) -> [[Primitive; 2]; COUNT] {
    let replace = |q: Primitive| {
        [
            Primitive {
                density: target.density,
                ..q
            },
            Primitive {
                velocity: shift(q.velocity, dot(sub(target.velocity, q.velocity), n), n),
                ..q
            },
            Primitive {
                pressure: target.pressure,
                ..q
            },
        ]
    };
    let [a, b, c] = replace(inside);
    let [d, e, f] = replace(outside);
    [
        [inside, outside],
        [target, outside],
        [inside, target],
        [target, target],
        [a, outside],
        [b, outside],
        [c, outside],
        [inside, d],
        [inside, e],
        [inside, f],
    ]
}

#[derive(Default)]
pub(super) struct Group {
    count: usize,
    weight: f64,
    target: f64,
    defect: f64,
    signed: [f64; COUNT],
    absolute: [f64; COUNT],
    means: [f64; 6],
}

impl Group {
    pub(super) fn show(&self, step: usize, end: usize, class: usize) {
        print!("FRONT {step} {end} {class} {}", self.count);
        for x in [self.weight, self.target, self.defect]
            .into_iter()
            .chain(self.signed)
            .chain(self.absolute)
            .chain(self.means)
        {
            print!(" {x:.16e}");
        }
        println!();
    }
}

#[derive(Clone, Copy)]
pub(super) struct Input<'a> {
    pub face: Face,
    pub states: [Primitive; 2],
    pub parts: [Patch; 3],
    pub reference: RefState,
    pub speeds: &'a [Vec3],
    pub factor: f64,
    pub direct: f64,
    pub target: f64,
}

impl Input<'_> {
    pub(super) fn add(self, totals: &mut [Group; 3]) -> (usize, f64) {
        let Self {
            face,
            states,
            parts,
            reference,
            speeds,
            factor,
            direct,
            target,
        } = self;
        let small = 1e-12 * face.area;
        let class = if parts[1].area <= small {
            0
        } else if parts[0].area + parts[2].area <= small {
            2
        } else {
            1
        };
        let group = &mut totals[class];
        group.count += 1;
        group.target += factor * target;
        let frame = face_velocity(&face, speeds);
        let mut flux = [0.; COUNT];
        let mut integrated = 0.;
        let orient = |[a, b]: [Primitive; 2]| if factor < 0. { [a, b] } else { [b, a] };
        let ordered = orient(states);
        let inward = scale(factor.signum(), face.normal);
        for (i, piece) in parts.iter().enumerate() {
            if piece.area == 0. {
                continue;
            }
            assert!(piece.area > 0.);
            let a = piece.area;
            let resolved = Face {
                from_left: scale(1. / a, piece.moment),
                ..face
            };
            let speed = face_velocity(&resolved, speeds);
            let exact = Primitive {
                density: if i == 1 { reference.rho } else { 1. },
                velocity: [1. - i as f64, 0., 0.],
                pressure: if i == 1 { reference.p } else { 0.6 },
                tracers: [0.; TRACERS],
            };
            integrated += a * moving_flux(&exact, &exact, face.normal, speed, reference.gamma)[0];
            let weight = factor.abs() * a;
            group.weight += weight;
            for (q, values) in ordered.into_iter().zip(group.means.as_chunks_mut::<3>().0) {
                values[0] += weight * (q.density - exact.density);
                values[1] += weight * dot(sub(q.velocity, exact.velocity), inward);
                values[2] += weight * (q.pressure - exact.pressure);
            }
            for (sum, pair) in flux
                .iter_mut()
                .zip(substitutions(ordered, exact, face.normal))
            {
                let [l, r] = orient(pair);
                *sum += a * moving_flux(&l, &r, face.normal, frame, reference.gamma)[0];
            }
        }
        let defect = (integrated - target).abs().max((flux[0] - direct).abs()) / (H * H);
        assert!(defect <= 1e-10, "{defect}");
        group.defect = group.defect.max(defect);
        flux[0] = direct;
        for (i, value) in flux.into_iter().enumerate() {
            let error = factor * (value - target);
            group.signed[i] += error;
            group.absolute[i] += error.abs();
        }
        (class, flux[6])
    }
}

#[test]
fn one_side() {
    let primitive = |x| Primitive {
        density: x,
        velocity: [x, 2. * x, 3. * x],
        pressure: 4. * x,
        tracers: [0.; TRACERS],
    };
    let [a, b, c] = [1., 2., 3.].map(primitive);
    let n = [0.6, 0.8, 0.];
    let rows = substitutions([a, b], c, n);
    assert_eq!(&rows[..4], &[[a, b], [c, b], [a, c], [c, c]]);
    for (side, q) in [a, b].into_iter().enumerate() {
        let start = 4 + 3 * side;
        for pair in &rows[start..start + 3] {
            assert_eq!(pair[1 - side], [b, a][side]);
        }
        assert_eq!(
            rows[start][side],
            Primitive {
                density: c.density,
                ..q
            }
        );
        assert_eq!(
            rows[start + 2][side],
            Primitive {
                pressure: c.pressure,
                ..q
            }
        );
        let v = rows[start + 1][side];
        assert_eq!((v.density, v.pressure), (q.density, q.pressure));
        assert!((dot(sub(v.velocity, c.velocity), n)).abs() < 1e-12);
        assert!(dot(sub(v.velocity, q.velocity), [-0.8, 0.6, 0.]).abs() < 1e-12);
        assert_eq!(v.velocity[2], q.velocity[2]);
    }
}
