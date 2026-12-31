//! Moving-face quadrature contrast on a prescribed tracked trajectory.
pub(super) mod feedback;
mod polygon;
use super::Plane;
use crate::{
    gas::{
        Gas, face_velocity, moving_flux,
        planar::{Stage, Trial, budget::accumulate},
    },
    vector::{Vec3, add, dot, norm, scale, shift, sub},
    voronoi::{
        Face,
        planar::{H, Patch, Sections, V},
    },
};
use polygon::{Cloud, mismatch};
type Row = [f64; 7]; // mass, momentum, energy, pressure-work contrast, total pressure work
type Change = [[f64; 5]; 2];

struct Path<'a> {
    cloud: &'a Cloud,
    face: Face,
    delta: Vec3,
    speeds: &'a [Vec3],
    plane: Plane,
    dt: f64,
    gamma: f64,
}

fn signed(plane: Plane, face: Face, ring: &[Vec3], sign: f64) -> [f64; 3] {
    let d = |x: Vec3| plane.offset + dot(x, plane.axis) - sign * plane.spread;
    let mut bounds = [f64::INFINITY, d(face.from_left), f64::NEG_INFINITY];
    for &p in ring {
        bounds[0] = bounds[0].min(d(p));
        bounds[2] = bounds[2].max(d(p));
    }
    bounds
}

fn schedule(a: [f64; 3], b: [f64; 3], nodes: &mut Vec<f64>) -> bool {
    for (x, y) in a.into_iter().zip(b) {
        if x * y < 0. {
            nodes.push(x / (x - y));
        }
    }
    a[0].min(b[0]) <= 0. && a[2].max(b[2]) >= 0.
}

fn crossings(
    plane: Plane,
    left_speed: Vec3,
    dt: f64,
    face: Face,
    after: Face,
    before_ring: &[Vec3],
    after_ring: &[Vec3],
) -> Option<Vec<f64>> {
    let v = sub(left_speed, plane.states[1].velocity);
    let end = Plane {
        offset: plane.offset + dt * dot(v, plane.axis),
        spread: plane.spread + dt * plane.speed,
        ..plane
    };
    let mut nodes = vec![0., 1.];
    let mut selected = false;
    for sign in [-1., 1.] {
        selected |= schedule(
            signed(plane, face, before_ring, sign),
            signed(end, after, after_ring, sign),
            &mut nodes,
        );
    }
    if !selected {
        return None;
    }
    nodes.sort_unstable_by(f64::total_cmp);
    nodes.dedup();
    Some(nodes)
}

fn frame(f: Face, p: Patch, speeds: &[Vec3]) -> Vec3 {
    face_velocity(
        &Face {
            from_left: scale(1. / p.area, p.moment),
            ..f
        },
        speeds,
    )
}

fn gauss(nodes: &[f64], mut sample: impl FnMut(f64) -> Row) -> Row {
    let mut sum = [0.; 7];
    let mut weight = 0.;
    for a in nodes.windows(2) {
        let middle = 0.5 * (a[0] + a[1]);
        let half = 0.5 * (a[1] - a[0]);
        let offset = half / 3_f64.sqrt();
        for x in [middle - offset, middle + offset] {
            accumulate(&mut sum, sample(x), half);
            weight += half;
        }
    }
    assert!((weight - 1.).abs() < 1e-10);
    sum
}

impl Path<'_> {
    fn plane_at(&self, x: f64) -> Plane {
        let p = self.plane;
        let v = sub(self.speeds[self.face.left as usize], p.states[1].velocity);
        Plane {
            offset: p.offset + x * self.dt * dot(v, p.axis),
            spread: p.spread + x * self.dt * p.speed,
            ..p
        }
    }

    fn gas(&self, x: f64, worst: &mut f64, absent: &mut usize) -> Row {
        let Some((f, ring)) = self.cloud.face(self.face, self.delta, x) else {
            *absent += 1;
            return [0.; 7];
        };
        let plane = self.plane_at(x);
        let pieces = plane.patches(&ring, f.normal);
        let area = pieces.iter().map(|p| p.area).sum::<f64>();
        let moment = pieces.iter().fold([0.; 3], |q, p| add(q, p.moment));
        *worst = worst
            .max((area - f.area).abs() / (H * H))
            .max(norm(sub(moment, scale(f.area, f.from_left))) / V);
        let mut row = [0.; 7];
        let star = plane.states[1];
        for (p, state) in pieces.into_iter().zip(plane.states) {
            if p.area <= 0. {
                continue;
            }
            let w = frame(f, p, self.speeds);
            let sweep = p.area * dot(w, f.normal);
            row[5] += sweep * (state.pressure - star.pressure);
            row[6] += sweep * state.pressure;
            let flux = |q: &crate::gas::Primitive, normal| moving_flux(q, q, normal, w, self.gamma);
            let [a, b] = [state, star].map(|q| flux(&q, f.normal));
            let [c, d] = [state, star].map(|q| flux(&q, scale(-1., f.normal)));
            for k in 0..5 {
                let delta = p.area * (a[k] - b[k]);
                assert!(delta.is_finite());
                row[k] += delta;
                *worst = worst.max((delta + p.area * (c[k] - d[k])).abs() / (H * H));
            }
        }
        row
    }

    fn means(&self, after: Face, nodes: &[f64], worst: &mut f64, absent: &mut usize) -> [Row; 3] {
        for (x, f) in [(0., self.face), (1., after)] {
            let found = self
                .cloud
                .face(self.face, self.delta, x)
                .expect("paired face must exist")
                .0;
            *worst = worst.max(mismatch(f, found));
        }
        let mut sample = |x| self.gas(x, worst, absent);
        let mut trap = [0.; 7];
        for x in [0., 1.] {
            accumulate(&mut trap, sample(x), 0.5);
        }
        let whole = gauss(&[0., 1.], &mut sample);
        let split = if nodes.len() == 2 {
            whole
        } else {
            gauss(nodes, sample)
        };
        [trap, whole, split]
    }

    // Only the work scores use the known planar pressure and trajectory.
    fn reference(&self, panels: usize, site: Vec3, time: f64, speed: f64, pressure: f64) -> f64 {
        let mut value = 0.;
        for k in 0..panels {
            let x = (k as f64 + 0.5) / panels as f64;
            let Some((face, ring)) = self.cloud.face(self.face, self.delta, x) else {
                continue;
            };
            let t = x * self.dt;
            let point = shift(site, t, self.speeds[face.left as usize]);
            let ideal = Plane {
                axis: [1., 0., 0.],
                offset: point[0] - 3.,
                spread: (time + t) * speed,
                ..self.plane
            };
            for (p, q) in ideal
                .patches(&ring, face.normal)
                .into_iter()
                .zip([0.6, pressure, 0.6])
            {
                if p.area > 0. {
                    value += q * p.area * dot(frame(face, p, self.speeds), face.normal);
                }
            }
        }
        value / panels as f64
    }
}

pub(in crate::gas::planar) fn corrections(
    gas: &Gas,
    stage: &Stage<'_>,
    sections: &[Sections; 2],
    trial: &Trial,
) -> Vec<Change> {
    let tracker = trial.tracker.as_ref().unwrap();
    let dt = stage.dt;
    assert_eq!(stage.speeds[0], stage.speeds[1]);
    let speeds = stage.speeds[0];
    let mut mask = vec![false; gas.len()];
    for &(i, _) in &trial.ids {
        mask[i] = true;
    }
    let mut changes = vec![[[0.; 5]; 2]; gas.len()];
    let mut clouds: Vec<Option<Cloud>> = (0..gas.len()).map(|_| None).collect();
    let mut worst = 0.0_f64;
    for (i, &site) in gas.sites.iter().enumerate() {
        worst = worst.max(
            norm(sub(
                gas.domain.wrap(shift(site, dt, speeds[i])),
                stage.sites[i],
            )) / H,
        );
    }
    let incident = |f: &Face| mask[f.left as usize] || mask[f.right as usize];
    let closing = stage.mesh.faces.iter().filter(|f| incident(f)).count();
    let (mut opening, mut paired, mut supported, mut active, mut roots, mut absent) =
        (0, 0, 0, 0, 0, 0);
    let mut work = [0.; 9];
    for (k, &face) in gas.mesh.faces.iter().enumerate() {
        if !incident(&face) {
            continue;
        }
        opening += 1;
        let (l, r) = (face.left as usize, face.right as usize);
        let Some(&j) = stage.mesh.faces_of(l).iter().find(|&&j| {
            let next = stage.mesh.faces[j as usize];
            next.left == face.left && next.right == face.right
        }) else {
            continue;
        };
        let j = j as usize;
        let after = stage.mesh.faces[j];
        paired += 1;
        let Some((area, margin)) = tracker.fit(&face, gas.sites[l], -dt) else {
            continue;
        };
        let plane = if trial.mode == "live-area" {
            area
        } else {
            let Some(p) = margin else { continue };
            p
        };
        supported += 1;
        let Some(nodes) = crossings(
            plane,
            speeds[l],
            dt,
            face,
            after,
            &sections[0].rings[k],
            &sections[1].rings[j],
        ) else {
            continue;
        };
        active += 1;
        roots += nodes.len() - 2;
        let cloud =
            clouds[l].get_or_insert_with(|| Cloud::new(l, &gas.sites, speeds, gas.domain, dt));
        let path = Path {
            cloud,
            face,
            delta: scale(dt, sub(speeds[r], speeds[l])),
            speeds,
            plane,
            dt,
            gamma: gas.gamma,
        };
        let [trap, whole, split] = path.means(after, &nodes, &mut worst, &mut absent);
        let mut measured = [trap[6]; 3];
        for (m, row) in [whole, split].into_iter().enumerate() {
            measured[m + 1] += row[5] - trap[5];
            let diff: [f64; 5] = std::array::from_fn(|i| row[i] - trap[i]);
            accumulate(&mut changes[l][m], diff, -dt);
            accumulate(&mut changes[r][m], diff, dt);
        }
        let targets = [16, 32].map(|n| {
            path.reference(
                n,
                gas.sites[l],
                trial.time,
                trial.reference.s,
                trial.reference.p,
            )
        });
        let scale = dt / (512. * V);
        for (m, target) in targets.into_iter().enumerate() {
            work[4 * m] += scale * target.abs();
            for (index, actual) in measured.into_iter().enumerate() {
                work[4 * m + 1 + index] += scale * (target - actual).abs();
            }
        }
        work[8] += scale * (targets[0] - targets[1]).abs();
    }
    for m in 0..2 {
        let mut total = [0.; 5];
        for pair in &changes {
            accumulate(&mut total, pair[m], 1.);
        }
        for x in total {
            worst = worst.max(x.abs() / V);
        }
    }
    assert!(worst <= 1e-10, "moving geometry or flux {worst}");
    print!(
        "MOTION {} {opening} {closing} {paired} {supported} {active} {roots} {absent} {worst:.16e}",
        trial.count
    );
    for v in work {
        print!(" {v:.16e}");
    }
    println!();
    changes
}

#[test]
fn translating() {
    use crate::voronoi::Domain;
    let sites: Vec<_> = (0..343)
        .map(|k| [k % 7, (k / 7) % 7, k / 49].map(|i| (i as f64 + 0.5) * H))
        .collect();
    let speeds = vec![[0.2, 0., 0.]; sites.len()];
    let cloud = Cloud::new(171, &sites, &speeds, Domain::cube(7. * H, true), H);
    let face = Face {
        left: 171,
        right: 172,
        area: H * H,
        normal: [1., 0., 0.],
        offset: [H, 0., 0.],
        from_left: [0.5 * H, 0., 0.],
        boost: 0.,
    };
    let mut states = [super::example().1[0]; 3];
    for q in &mut states {
        q.velocity = [0.; 3];
    }
    states[1].pressure += 1.;
    let plane = Plane {
        states,
        axis: face.normal,
        spread: 0.,
        offset: -0.3 * H,
        speed: 0.5,
    };
    let path = Path {
        cloud: &cloud,
        face,
        delta: [0.; 3],
        speeds: &speeds,
        plane,
        dt: H,
        gamma: 5. / 3.,
    };
    let (_, ring) = cloud.face(face, path.delta, 0.).unwrap();
    let mut nodes = vec![0., 1.];
    assert!(schedule(
        signed(plane, face, &ring, 1.),
        signed(path.plane_at(1.), face, &ring, 1.),
        &mut nodes
    ));
    nodes.sort_unstable_by(f64::total_cmp);
    nodes.dedup();
    assert!((nodes[1] - 2. / 3.).abs() < 1e-12);
    let mut worst = 0.;
    let mut absent = 0;
    let row = gauss(&nodes, |x| path.gas(x, &mut worst, &mut absent));
    assert!(absent == 0 && worst < 1e-10);
    assert!((row[6] / (H * H) - 0.2 * (0.6 + 1. / 3.)).abs() < 1e-12);
    assert!((row[1] / (H * H) + 2. / 3.).abs() < 1e-12);
}
