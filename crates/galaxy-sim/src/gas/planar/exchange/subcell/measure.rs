//! Test-only comparison of four local joint reconstructions with one
//! reference-cut control. The local calculation never receives true cuts.
use super::{Plane, Tracker};
use crate::{
    gas::{FIELDS, Primitive, Row, face_velocity, moving_flux},
    vector::{Vec3, add, dot, norm, scale, sub},
    voronoi::{
        Face, Mesh,
        planar::{H, Patch},
    },
};

type Trace = [Primitive; 3];

pub(in crate::gas::planar::exchange) struct Scene<'a> {
    pub mesh: &'a Mesh,
    pub sites: &'a [Vec3],
    pub states: &'a [Primitive],
    pub rings: &'a [Vec<Vec3>],
    pub speeds: &'a [Vec3],
    pub gamma: f64,
    pub dt: f64,
}

pub(super) fn solve(
    face: Face,
    speeds: &[Vec3],
    gamma: f64,
    patches: [Patch; 3],
    a: Trace,
    b: Trace,
) -> (Row, f64) {
    let mut total = [0.; FIELDS];
    let mut residual = 0.0_f64;
    for (i, p) in patches.iter().enumerate() {
        if p.area == 0. {
            continue;
        }
        assert!(p.area > 0.);
        let piece = Face {
            from_left: scale(1. / p.area, p.moment),
            ..face
        };
        let frame = face_velocity(&piece, speeds);
        let given = moving_flux(&a[i], &b[i], face.normal, frame, gamma);
        let reverse = moving_flux(&b[i], &a[i], scale(-1., face.normal), frame, gamma);
        for ((sum, x), y) in total.iter_mut().zip(given).zip(reverse) {
            assert!(x.is_finite() && y.is_finite());
            *sum += p.area * x;
            residual = residual.max(p.area * (x + y).abs() / (H * H));
        }
    }
    (total, residual)
}

const METHODS: usize = 6;
#[derive(Default)]
pub(in crate::gas::planar::exchange) struct Group {
    // All, Area support, Margin support, mixed incidence, invalid adjustment.
    counts: [usize; 5],
    // Polygon, volume, conserved adjustment, reverse flux, live flux replay.
    worst: [f64; 5],
    weights: [f64; 5],
    errors: [[f64; 4]; METHODS],
}

struct Choices {
    rows: [Row; 4],
    models: [Option<(Plane, [Patch; 3])>; 2],
}

impl Scene<'_> {
    fn local(
        &self,
        tracker: &Tracker,
        index: usize,
        live: [Primitive; 2],
        native: Row,
        group: &mut Group,
    ) -> Choices {
        let face = self.mesh.faces[index];
        let [l, r] = [face.left as usize, face.right as usize];
        let mut result = Choices {
            rows: [native; 4],
            models: [None; 2],
        };
        let Some((area, margin)) = tracker.fit(&face, self.sites[l], self.dt) else {
            return result;
        };
        let integrate = |cuts, a, b, worst: &mut [f64; 5]| {
            let (row, residual) = solve(face, self.speeds, self.gamma, cuts, a, b);
            worst[3] = worst[3].max(residual);
            row
        };
        for (k, plane) in [Some(area), margin].into_iter().enumerate() {
            let Some(plane) = plane else { continue };
            let cuts = plane.patches(&self.rings[index], face.normal);
            let area = cuts.iter().map(|p| p.area).sum::<f64>();
            let moment = cuts.iter().fold([0.; 3], |s, p| add(s, p.moment));
            let defect = ((area - face.area).abs() / (H * H))
                .max(norm(sub(moment, scale(face.area, face.from_left))) / H.powi(3));
            group.worst[0] = group.worst[0].max(defect);
            group.counts[k + 1] += 1;
            let [a, b] = live.map(|q| {
                plane.states.map(|x| Primitive {
                    tracers: q.tracers,
                    ..x
                })
            });
            result.rows[k] = integrate(cuts, a, b, &mut group.worst);
            result.models[k] = Some((plane, cuts));
        }
        let mut traces = [[live[0]; 3], [live[1]; 3]];
        let mut mixed = traces;
        let mut used = false;
        for (k, (plane, i)) in [(area, l), (area.moved(face.offset), r)]
            .into_iter()
            .enumerate()
        {
            let (fractions, defect) = plane.fractions(self.mesh, self.rings, i);
            group.worst[1] = group.worst[1].max(defect);
            let Some(adjusted) = plane.adjust(fractions, self.states[i], self.gamma) else {
                group.counts[4] += 1;
                return result;
            };
            group.worst[2] = group.worst[2].max(adjusted.defect);
            traces[k] = adjusted.states;
            if adjusted.mixed {
                mixed[k] = adjusted.states;
                used = true;
            }
        }
        group.counts[3] += usize::from(used);
        let cuts = result.models[0].unwrap().1;
        result.rows[2] = integrate(cuts, traces[0], traces[1], &mut group.worst);
        result.rows[3] = if used {
            integrate(cuts, mixed[0], mixed[1], &mut group.worst)
        } else {
            native
        };
        result
    }
}

pub(in crate::gas::planar::exchange) struct Observation {
    pub index: usize,
    pub live: [Primitive; 2],
    pub native: Row,
    pub target: [f64; 5],
    pub exact: [Patch; 3],
    pub factor: f64,
}

impl Group {
    pub(in crate::gas::planar::exchange) fn add(
        &mut self,
        tracker: &Tracker,
        scene: &Scene<'_>,
        sample: Observation,
    ) {
        let Observation {
            index,
            live,
            native,
            target,
            exact,
            factor,
        } = sample;
        let face = scene.mesh.faces[index];
        self.counts[0] += 1;
        let frame = face_velocity(&face, scene.speeds);
        let replay = moving_flux(&live[0], &live[1], face.normal, frame, scene.gamma);
        for (a, b) in native.into_iter().zip(replay) {
            self.worst[4] = self.worst[4].max((a - b * face.area).abs() / (H * H));
        }
        let Choices { rows, models } = scene.local(tracker, index, live, native, self);
        let mut diagnostic = native;
        self.weights[0] += factor.abs() * face.area;
        for (j, m) in models.into_iter().enumerate() {
            let Some((p, cuts)) = m else { continue };
            let point = add(scene.sites[face.left as usize], face.from_left);
            // The benchmark axis and location appear only in the scoring.
            let projected = p.offset + dot(p.axis, face.from_left);
            let shift = projected - (point[0] - 3.) * p.axis[0].signum();
            self.weights[1 + j] += factor.abs() * face.area * shift.abs() / H;
            self.weights[3 + j] += factor.abs() * (cuts[1].area - exact[1].area).abs();
            if j == 0 {
                let mut known = exact;
                if p.axis[0] < 0. {
                    known.reverse();
                }
                let (q, residual) =
                    solve(face, scene.speeds, scene.gamma, known, p.states, p.states);
                self.worst[3] = self.worst[3].max(residual);
                diagnostic = q;
            }
        }
        assert!(self.worst.iter().all(|&x| x <= 1e-10), "{:?}", self.worst);
        for (sum, row) in self
            .errors
            .iter_mut()
            .zip([native, rows[0], rows[1], rows[2], rows[3], diagnostic])
        {
            let err: [f64; 5] = std::array::from_fn(|k| factor * (row[k] - target[k]));
            sum[0] += err[0];
            sum[1] += err[0].abs();
            sum[2] += norm([err[1], err[2], err[3]]);
            sum[3] += err[4].abs();
        }
    }

    pub(in crate::gas::planar::exchange) fn show(&self, step: usize, end: usize, class: usize) {
        print!("SUBCELL {step} {end} {class}");
        for n in self.counts {
            print!(" {n}");
        }
        for v in self
            .worst
            .into_iter()
            .chain(self.weights)
            .chain(self.errors.into_iter().flatten())
        {
            print!(" {v:.16e}");
        }
        println!();
    }
}

#[test]
fn shared_frame() {
    let (f, states) = super::example();
    let v = [[0.4, -0.1, 0.2], [0.2, 0.5, -0.4]];
    let a = [states[0], states[1], states[0]];
    let b = [states[1], states[1], states[0]];
    let pieces = [0.2, 0.3, 0.5].map(|area| Patch {
        area,
        moment: scale(area, f.from_left),
    });
    let gamma = 5. / 3.;
    let (row, residual) = solve(f, &v, gamma, pieces, a, b);
    let reversed = Face {
        left: 1,
        right: 0,
        normal: scale(-1., f.normal),
        offset: scale(-1., f.offset),
        from_left: sub(f.from_left, f.offset),
        ..f
    };
    let (other, rev_res) = solve(
        reversed,
        &v,
        gamma,
        pieces.map(|q| Patch {
            area: q.area,
            moment: scale(q.area, reversed.from_left),
        }),
        b,
        a,
    );
    assert!(residual.max(rev_res) < 1e-10);
    for (x, y) in row.into_iter().zip(other) {
        assert!((x + y).abs() < 1e-12);
    }
    let boost = [-0.8, 0.9, 1.1];
    let moved = |q: Primitive| Primitive {
        velocity: add(q.velocity, boost),
        ..q
    };
    let (raised, err) = solve(
        f,
        &v.map(|u| add(u, boost)),
        gamma,
        pieces,
        a.map(moved),
        b.map(moved),
    );
    assert!(err < 1e-10 && (raised[0] - row[0]).abs() < 1e-12);
    for i in 0..3 {
        assert!((raised[i + 1] - row[i + 1] - boost[i] * row[0]).abs() < 1e-12);
    }
    let work = dot(boost, [row[1], row[2], row[3]]) + 0.5 * dot(boost, boost) * row[0];
    assert!((raised[4] - row[4] - work).abs() < 1e-12);
}
