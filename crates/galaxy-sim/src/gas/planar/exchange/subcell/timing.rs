//! Read-only temporal quadrature on each frozen endpoint face. Local fits
//! only. The reference clock and shock geometry are external to this code.
use super::Plane;
use crate::{
    gas::{
        Gas, moving_flux,
        planar::{Stage, Trial, budget::accumulate},
    },
    vector::{Vec3, add, dot, norm, scale, sub},
    voronoi::{
        Face,
        planar::{H, Sections, V},
    },
};

type GasRow = [f64; 5];
type Pair = [GasRow; 2];

struct Sweep<'a> {
    ring: &'a [Vec3],
    face: Face,
    start: Plane,
    drift: f64,
    dt: f64,
}

impl<'a> Sweep<'a> {
    fn new(ring: &'a [Vec3], face: Face, mut plane: Plane, end: usize, dt: f64) -> Self {
        let drift = dot(plane.axis, plane.states[1].velocity);
        if end == 1 {
            plane.offset += dt * drift;
            plane.spread = (plane.spread - dt * plane.speed).max(0.);
        }
        Self {
            ring,
            face,
            start: plane,
            drift,
            dt,
        }
    }

    fn at(&self, x: f64) -> Plane {
        let mut plane = self.start;
        plane.offset -= x * self.dt * self.drift;
        plane.spread += x * self.dt * plane.speed;
        plane
    }

    fn breaks(&self) -> Vec<f64> {
        let mut nodes = vec![0., 1.];
        for &v in self.ring {
            let d = self.start.offset + dot(v, self.start.axis);
            for sign in [-1., 1.] {
                let rate = self.dt * (self.drift + sign * self.start.speed);
                if rate != 0. {
                    let x = (d - sign * self.start.spread) / rate;
                    if x > 0. && x < 1. {
                        nodes.push(x);
                    }
                }
            }
        }
        nodes.sort_unstable_by(f64::total_cmp);
        nodes.dedup();
        nodes
    }

    fn areas(&self, x: f64, worst: &mut f64) -> [f64; 3] {
        let pieces = self.at(x).patches(self.ring, self.face.normal);
        let areas = pieces.map(|q| q.area);
        let moment = pieces.iter().fold([0.; 3], |a, p| add(a, p.moment));
        *worst = worst
            .max((areas.iter().sum::<f64>() - self.face.area).abs() / (H * H))
            .max(norm(sub(moment, scale(self.face.area, self.face.from_left))) / V);
        areas
    }

    fn average(&self, nodes: &[f64], worst: &mut f64) -> [f64; 3] {
        let mut total = [0.; 3];
        let mut weights = 0.;
        for w in nodes.windows(2) {
            let center = 0.5 * (w[0] + w[1]);
            let half = 0.5 * (w[1] - w[0]);
            let offset = half / 3_f64.sqrt();
            for node in [center - offset, center + offset] {
                accumulate(&mut total, self.areas(node, worst), half);
                weights += half;
            }
        }
        *worst = worst.max((weights - 1.).abs());
        total
    }

    fn correction(&self, gamma: f64, worst: &mut f64) -> (Pair, usize) {
        let a = self.areas(0., worst);
        let b = self.areas(1., worst);
        let knots = self.breaks();
        let whole = self.average(&[0., 1.], worst);
        let split = if knots.len() == 2 {
            whole
        } else {
            self.average(&knots, worst)
        };
        let mut rows = [[0.; 5]; 2];
        for (i, q) in self.start.states.iter().enumerate() {
            let normal = self.face.normal;
            let flux = moving_flux(q, q, normal, [0.; 3], gamma);
            let opposite = moving_flux(q, q, scale(-1., normal), [0.; 3], gamma);
            for (row, area) in rows.iter_mut().zip([whole[i], split[i]]) {
                let delta = area - 0.5 * (a[i] + b[i]);
                for k in 0..5 {
                    assert!(flux[k].is_finite() && opposite[k].is_finite());
                    row[k] += delta * flux[k];
                    *worst = worst.max((delta * (flux[k] + opposite[k])).abs() / (H * H));
                }
            }
        }
        (rows, knots.len() - 2)
    }
}

/// Accumulate one conservative correction per shared polygon. The caller
/// retains the ordinary stage states, mesh flux, sweep and all later updates.
pub(in crate::gas::planar) fn corrections(
    gas: &Gas,
    stage: &Stage<'_>,
    sections: &[Sections; 2],
    trial: &Trial,
) -> Vec<Pair> {
    let tracker = trial.tracker.as_ref().unwrap();
    let mut mask = vec![false; gas.len()];
    for &(i, _) in &trial.ids {
        mask[i] = true;
    }
    let mut changes = vec![[[0.; 5]; 2]; gas.len()];
    for (j, mesh) in [&gas.mesh, stage.mesh].into_iter().enumerate() {
        let sites = if j == 0 { &gas.sites[..] } else { stage.sites };
        let mut worst = 0.0_f64;
        let mut counts = [0usize; 4];
        for (k, &face) in mesh.faces.iter().enumerate() {
            let l = face.left as usize;
            let r = face.right as usize;
            if !mask[l] && !mask[r] {
                continue;
            }
            counts[0] += 1;
            // tracked() has already advanced its clock to the end of this step.
            let dt = if j == 0 { -stage.dt } else { 0. };
            let Some((area, bracket)) = tracker.fit(&face, sites[l], dt) else {
                continue;
            };
            let plane = match trial.mode.as_str() {
                "live-area" => area,
                "live-margin" => {
                    let Some(p) = bracket else { continue };
                    p
                }
                _ => unreachable!(),
            };
            let sweep = Sweep::new(&sections[j].rings[k], face, plane, j, stage.dt);
            let (rows, n) = sweep.correction(gas.gamma, &mut worst);
            counts[1] += 1;
            counts[2] += usize::from(n > 0);
            counts[3] += n;
            for (m, row) in rows.into_iter().enumerate() {
                accumulate(&mut changes[l][m], row, -0.5 * stage.dt);
                accumulate(&mut changes[r][m], row, 0.5 * stage.dt);
            }
        }
        let [total, active, crossed, knots] = counts;
        assert!(worst <= 1e-10);
        println!(
            "CROSS {} {j} {total} {active} {crossed} {knots} {worst:.16e}",
            trial.count
        );
    }
    for m in 0..2 {
        let mut total = [0.; 5];
        for cell in &changes {
            accumulate(&mut total, cell[m], 1.);
        }
        assert!(total.iter().all(|v| v.abs() / V <= 1e-10));
    }
    changes
}

fn control(axis: Vec3, offset: f64, speed: f64, answer: f64) {
    let (mut face, pair) = super::example();
    face.normal = [0., 0., 1.];
    face.from_left = [0.; 3];
    let ring = [
        [-0.5, -0.5, 0.],
        [0.5, -0.5, 0.],
        [0.5, 0.5, 0.],
        [-0.5, 0.5, 0.],
    ];
    let mut states = [pair[0]; 3];
    for q in &mut states {
        q.velocity = [0.; 3];
    }
    states[1].pressure += 1.;
    let start = Plane {
        axis,
        offset,
        speed,
        spread: 0.,
        states,
    };
    let mut worst = 0.;
    let sweep = Sweep::new(&ring, face, start, 0, 1.);
    let end = sweep.at(1.);
    for query in [sweep, Sweep::new(&ring, face, end, 1, 1.)] {
        let knots = query.breaks();
        let integral = query.average(&knots, &mut worst)[1];
        let mean = 0.5 * (query.areas(0., &mut worst)[1] + query.areas(1., &mut worst)[1]);
        let (rows, n) = query.correction(5. / 3., &mut worst);
        assert!(n > 0 && worst <= 1e-10);
        assert!((integral - answer).abs() < 1e-12);
        assert!((rows[1][3] + mean - answer).abs() < 1e-12);
        assert!((rows[0][3] + mean - answer).abs() > 1e-5);
    }
}

#[test]
fn aligned() {
    // All four vertices cross at t = 0.1.
    control([0., 0., 1.], 0.1, 1., 0.9);
}

#[test]
fn oblique() {
    // The swept triangle has area (t - 0.1)^2/2 after the first crossing.
    let a = 1. / 2_f64.sqrt();
    control([a, a, 0.], 1.1 * a, a, 0.9_f64.powi(3) / 6.);
}
