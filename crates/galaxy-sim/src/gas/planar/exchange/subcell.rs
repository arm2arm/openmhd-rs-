//! Local symmetric collision detector, shock tracking and conservative
//! subcell profiles. No column labels, benchmark jump or known cuts enter.
mod geometry;
pub(in crate::gas::planar) mod live;
pub(super) mod measure;
pub(in crate::gas::planar) mod motion;
pub(in crate::gas::planar) mod timing;

use crate::{
    gas::{Gas, Primitive},
    vector::{Vec3, add, dot, norm, scale, shift, sub},
    voronoi::{Domain, Face, WALL},
};

#[derive(Clone, Copy)]
struct Detection {
    point: Vec3,
    interval: [f64; 2],
    weight: f64,
    spacing: f64,
    axis: Vec3,
    drift: Vec3,
    speed: f64,
    states: [Primitive; 3],
}

impl Detection {
    fn new(
        face: &Face,
        site: Vec3,
        centers: [Vec3; 2],
        spacing: f64,
        mut pair: [Primitive; 2],
        gamma: f64,
    ) -> Option<Self> {
        let [a, b] = pair;
        let delta = sub(a.velocity, b.velocity);
        let speed = norm(delta);
        let density = 0.5 * (a.density + b.density);
        let pressure = 0.5 * (a.pressure + b.pressure);
        let sound2 = gamma * pressure / density;
        if speed * speed <= sound2
            || dot(delta, face.normal) <= 0.
            || (a.density - b.density).abs() > 1e-8 * density
            || (a.pressure - b.pressure).abs() > 1e-8 * pressure
        {
            return None;
        }
        let mut axis = scale(1. / speed, delta);
        let mut ends = [centers[0], add(face.offset, centers[1])];
        // Choose a consistent sign for assembling comparable detections.
        let k = (0..3)
            .max_by(|&i, &j| axis[i].abs().total_cmp(&axis[j].abs()))
            .unwrap();
        if axis[k] < 0. {
            axis = scale(-1., axis);
            pair.swap(0, 1);
            ends.swap(0, 1);
        }
        let drift = scale(0.5, add(a.velocity, b.velocity));
        let inflow = 0.5 * speed;
        // Shock-frame incident speed from the ideal-gas Hugoniot.
        let v = 0.25 * (gamma + 1.) * inflow;
        let incident = v + (v * v + sound2).sqrt();
        let outward = incident - inflow;
        let star = Primitive {
            density: density * incident / outward,
            velocity: drift,
            pressure: pressure + density * incident * inflow,
            tracers: a.tracers,
        };
        if !(outward > 0. && star.usable()) {
            return None;
        }
        Some(Self {
            point: add(site, face.from_left),
            interval: ends.map(|p| dot(sub(p, face.from_left), axis)),
            weight: face.area * dot(face.normal, axis).abs(),
            spacing,
            axis,
            drift,
            speed: outward,
            states: [pair[0], star, pair[1]],
        })
    }

    fn consistent(self, other: Self) -> bool {
        let star = self.states[1];
        norm(sub(self.axis, other.axis)) < 1e-8
            && norm(sub(self.drift, other.drift)) < 1e-8 * self.speed
            && (self.speed - other.speed).abs() < 1e-8 * self.speed
            && (star.pressure - other.states[1].pressure).abs() < 1e-8 * star.pressure
            && (star.density - other.states[1].density).abs() < 1e-8 * star.density
    }
}

pub(in crate::gas::planar) struct Tracker {
    domain: Domain,
    events: Vec<Detection>,
    pub(super) elapsed: f64,
}

impl Tracker {
    pub(in crate::gas::planar) fn detect(gas: &Gas, states: &[Primitive]) -> Self {
        assert_eq!(gas.domain.shear.rate, 0.);
        let events = gas
            .mesh
            .faces
            .iter()
            .filter_map(|f| {
                if f.right == WALL {
                    return None;
                }
                let [l, r] = [f.left as usize, f.right as usize];
                let [a, b] = [gas.mesh.shapes[l], gas.mesh.shapes[r]];
                Detection::new(
                    f,
                    gas.sites[l],
                    [a.center, b.center],
                    0.5 * (a.volume.cbrt() + b.volume.cbrt()),
                    [states[l], states[r]],
                    gas.gamma,
                )
            })
            .collect();
        Self {
            domain: gas.domain,
            events,
            elapsed: 0.,
        }
    }

    fn fit(&self, face: &Face, site: Vec3, dt: f64) -> Option<(Plane, Option<Plane>)> {
        let time = self.elapsed + dt;
        let point = add(site, face.from_left);
        let mut found: Option<Detection> = None;
        let (mut width, mut moment) = (0., 0.);
        let (mut left, mut right) = (f64::NEG_INFINITY, f64::INFINITY);
        for &seed in &self.events {
            let d = self
                .domain
                .nearest_image(sub(shift(seed.point, time, seed.drift), point));
            if dot(d, d) > (3. * seed.spacing).powi(2) {
                continue;
            }
            if let Some(old) = found {
                if !old.consistent(seed) {
                    return None;
                }
            } else {
                found = Some(seed);
            }
            let height = dot(d, seed.axis);
            moment += seed.weight * height;
            width += seed.weight;
            left = left.max(height + seed.interval[0]);
            right = right.min(height + seed.interval[1]);
        }
        let seed = found?;
        let plane = |height| Plane {
            states: seed.states,
            axis: seed.axis,
            speed: seed.speed,
            spread: time * seed.speed,
            offset: -height - dot(face.from_left, seed.axis),
        };
        Some((
            plane(moment / width),
            (left <= right).then(|| plane(0.5 * (left + right))),
        ))
    }
}

#[derive(Clone, Copy)]
struct Plane {
    states: [Primitive; 3],
    axis: Vec3,
    speed: f64,
    spread: f64,
    // Projected distance from contact to the current left site.
    offset: f64,
}

#[derive(Clone, Copy)]
struct Adjustment {
    states: [Primitive; 3],
    mixed: bool,
    defect: f64,
}

impl Plane {
    fn moved(mut self, by: Vec3) -> Self {
        self.offset += dot(by, self.axis);
        self
    }

    /// Match the cell's mass, all momentum components and energy without
    /// hiding relative kinetic energy in the gas pressure.
    fn adjust(self, fraction: [f64; 3], center: Primitive, gamma: f64) -> Option<Adjustment> {
        let mut mass = 0.;
        let mut drift = [0.; 3];
        let mut pressure = 0.;
        for (f, q) in fraction.into_iter().zip(self.states) {
            mass += f * q.density;
            drift = shift(drift, f * q.density, q.velocity);
            pressure += f * q.pressure;
        }
        drift = scale(1. / mass, drift);
        let ratio = center.density / mass;
        let mut kinetic = 0.;
        for (f, q) in fraction.into_iter().zip(self.states) {
            let dv = sub(q.velocity, drift);
            kinetic += 0.5 * f * q.density * dot(dv, dv);
        }
        let factor = (center.pressure - (gamma - 1.) * ratio * kinetic) / pressure;
        let states = self.states.map(|q| Primitive {
            density: ratio * q.density,
            velocity: add(center.velocity, sub(q.velocity, drift)),
            pressure: factor * q.pressure,
            tracers: center.tracers,
        });
        if !states.iter().all(Primitive::usable) {
            return None;
        }
        let mut total = [0.; 5];
        for (f, q) in fraction.into_iter().zip(states) {
            let u = crate::gas::conserved(&q, f, gamma);
            for (a, b) in total.iter_mut().zip([
                u.mass,
                u.momentum[0],
                u.momentum[1],
                u.momentum[2],
                u.energy,
            ]) {
                *a += b;
            }
        }
        let target = crate::gas::conserved(&center, 1., gamma);
        let defect = total
            .into_iter()
            .zip([
                target.mass,
                target.momentum[0],
                target.momentum[1],
                target.momentum[2],
                target.energy,
            ])
            .map(|(a, b)| (a - b).abs())
            .fold(0., f64::max);
        let mixed = fraction.iter().filter(|&&f| f > 1e-12).count() > 1;
        Some(Adjustment {
            states,
            mixed,
            defect,
        })
    }
}

#[cfg(test)]
fn example() -> (Face, [Primitive; 2]) {
    let n = [0.6, 0.8, 0.];
    let face = Face {
        left: 0,
        right: 1,
        normal: n,
        area: 1.,
        offset: n,
        from_left: scale(0.5, n),
        boost: 0.,
    };
    let pair = [1., -1.].map(|s| Primitive {
        density: 1.,
        pressure: 0.6,
        velocity: shift([1.3, -1.7, 0.4], s, n),
        tracers: [0.; crate::gas::TRACERS],
    });
    (face, pair)
}

#[test]
fn detect() {
    let (f, mut pair) = example();
    let find = |a| Detection::new(&f, [0.; 3], [[0.; 3]; 2], 1., a, 5. / 3.);
    let e = find(pair).unwrap();
    let s = (13_f64.sqrt() - 1.) / 3.;
    assert!((e.speed - s).abs() < 1e-12);
    assert!((e.states[1].density - 1. - 1. / s).abs() < 1e-12);
    assert!((e.states[1].pressure - 1.6 - s).abs() < 1e-12);
    let tracker = Tracker {
        domain: Domain::cube(9., true),
        events: vec![e],
        elapsed: 0.,
    };
    let (a, b) = tracker.fit(&f, [0.; 3], 0.).unwrap();
    assert!((a.offset + 0.5).abs() < 1e-12 && (a.offset - b.unwrap().offset).abs() < 1e-12);
    let dt = 0.1;
    let (a, _) = tracker.fit(&f, scale(dt, e.drift), dt).unwrap();
    assert!((a.offset + 0.5).abs() < 1e-12 && (a.spread - s * dt).abs() < 1e-12);
    assert!(find([pair[0]; 2]).is_none());
    assert!(find([pair[1], pair[0]]).is_none());
    pair[1].pressure *= 2.;
    assert!(find(pair).is_none());
}

#[test]
fn moments() {
    let (f, pair) = example();
    let e = Detection::new(&f, [0.; 3], [[0.; 3]; 2], 1., pair, 5. / 3.).unwrap();
    let p = Plane {
        states: e.states,
        axis: e.axis,
        speed: e.speed,
        spread: 0.5,
        offset: 0.,
    };
    let q = Primitive {
        pressure: 1.2,
        density: 1.7,
        ..pair[0]
    };
    let a = p.adjust([0.3, 0.5, 0.2], q, 5. / 3.).unwrap();
    assert!(a.defect < 1e-12 && a.mixed);
    let a = p.adjust([1., 0., 0.], q, 5. / 3.).unwrap();
    assert!(a.defect < 1e-12 && !a.mixed);
    assert!((a.states[0].pressure - q.pressure).abs() < 1e-12);
    assert!(
        p.adjust(
            [0.5, 0., 0.5],
            Primitive {
                pressure: 0.01,
                ..q
            },
            5. / 3.
        )
        .is_none()
    );
}
