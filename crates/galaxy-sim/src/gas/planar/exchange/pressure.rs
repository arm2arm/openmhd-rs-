//! Test-only pressure ledger on each physical face of the central columns.
use super::{RefState, Stage, budget::accumulate, front::Input};
use crate::{
    gas::{Primitive, face_velocity, moving_flux},
    vector::{Vec3, norm, scale, sub},
    voronoi::planar::H,
};
use std::collections::BTreeMap;

const METHODS: usize = 4;
const TOL: f64 = 1e-10;

#[derive(Clone, Copy)]
pub(super) struct Sample {
    opening: f64,
    center: f64,
    face: f64,
    accepted: f64,
    exact: f64,
    mean: f64,
}

impl Sample {
    pub(super) fn new(
        stage: &Stage<'_>,
        i: usize,
        end: usize,
        [face, center, exact]: [Primitive; 3],
        [l, d, r]: [f64; 3],
        volume: f64,
        reference: RefState,
    ) -> Self {
        let opening = stage.states[i].pressure;
        Self {
            opening,
            center: center.pressure,
            face: face.pressure,
            accepted: if end == 1 {
                (reference.gamma - 1.) * stage.cells[i].thermal() / volume
            } else {
                opening
            },
            exact: exact.pressure,
            mean: (0.6 * (l + r) + reference.p * d) / volume,
        }
    }

    fn slope(self) -> f64 {
        self.face - self.center
    }

    fn pressures(self, patch: f64) -> [f64; METHODS] {
        [
            self.opening + self.slope(),
            self.center,
            self.exact + self.slope(),
            self.center * patch / self.exact,
        ]
    }

    // Terms in next old minus previous new. Keep inter-step sources separate.
    fn change(self, previous: Self) -> [f64; 5] {
        [
            previous.accepted - previous.opening,
            previous.opening - previous.center,
            self.opening - previous.accepted,
            self.slope() - previous.slope(),
            self.face - previous.face,
        ]
    }
}

pub(super) struct Event {
    pub pair: [u64; 2],
    pub class: usize,
    pub time: f64,
    pub step: usize,
    pub end: usize,
}

pub(in crate::gas::planar) struct Endpoint {
    class: usize,
    time: f64,
    area: f64,
    separation: Vec3,
    state: Sample,
}

pub(in crate::gas::planar) type History = BTreeMap<[u64; 2], Endpoint>;

#[derive(Default)]
pub(super) struct Group {
    count: usize,
    weight: f64,
    moments: [f64; 8],
    changes: [f64; 5],
    magnitude: [f64; 5],
    worst: [f64; 3],
    signed: [f64; METHODS],
    absolute: [f64; METHODS],
    skipped: [usize; METHODS],
}

impl Group {
    pub(super) fn add(
        &mut self,
        input: Input<'_>,
        q: Sample,
        event: Event,
        history: &mut History,
        pressure_flux: f64,
    ) {
        let Input {
            face,
            states,
            parts,
            reference,
            speeds,
            factor,
            direct,
            target,
        } = input;
        let Event {
            pair,
            class,
            time,
            step,
            end,
        } = event;
        let separation = scale(-factor.signum(), face.offset);
        let mut change = [0.; 5];
        if end == 1 {
            let item = Endpoint {
                class,
                time,
                area: face.area,
                separation,
                state: q,
            };
            assert!(
                history.insert(pair, item).is_none(),
                "duplicate central pair"
            );
        } else if step != 0 {
            let old = history.remove(&pair).expect("missing endpoint");
            assert_eq!(class, old.class);
            change = q.change(old.state);
            let mismatch = [
                (time - old.time).abs() * reference.s / H,
                (face.area - old.area).abs() / (H * H),
                norm(sub(separation, old.separation)) / H,
                change[2].abs(),
                (q.exact - old.state.exact).abs(),
            ];
            for x in mismatch {
                assert!(x <= TOL, "handoff mismatch {x}");
                self.worst[0] = self.worst[0].max(x);
            }
        }
        let prediction = q.center - q.opening;
        let closure = (q.opening + prediction + q.slope() - q.face)
            .abs()
            .max((change[..4].iter().sum::<f64>() - change[4]).abs());
        assert!(closure <= TOL);
        self.worst[1] = self.worst[1].max(closure);
        self.count += 1;
        let frame = face_velocity(&face, speeds);
        let solve = |pressure| {
            let mut pair = states;
            pair[usize::from(factor > 0.)].pressure = pressure;
            moving_flux(&pair[0], &pair[1], face.normal, frame, reference.gamma)[0]
        };
        let mut exact = 0.;
        let mut flux = [0.; METHODS];
        let mut bad = [false; METHODS];
        for (i, patch) in parts.iter().enumerate().filter(|(_, part)| part.area > 0.) {
            let p = if i == 1 { reference.p } else { 0.6 };
            let weight = factor.abs() * patch.area;
            self.weight += weight;
            accumulate(
                &mut self.moments,
                [
                    q.opening,
                    prediction,
                    q.slope(),
                    q.accepted - q.opening,
                    q.exact,
                    q.mean,
                    q.face,
                    p,
                ],
                weight,
            );
            accumulate(&mut self.changes, change, weight);
            accumulate(&mut self.magnitude, change.map(f64::abs), weight);
            exact += patch.area * solve(q.exact * p / q.exact);
            for (k, value) in q.pressures(p).into_iter().enumerate() {
                assert!(value.is_finite());
                if value > 0. {
                    flux[k] += patch.area * solve(value);
                } else {
                    bad[k] = true;
                }
            }
        }
        let residual = (exact - pressure_flux)
            .abs()
            .max((face.area * solve(q.face) - direct).abs())
            / (H * H);
        assert!(residual <= TOL, "pressure flux {residual}");
        self.worst[2] = self.worst[2].max(residual);
        for (k, mut value) in flux.into_iter().enumerate() {
            if bad[k] {
                self.skipped[k] += 1;
                value = direct;
            }
            let error = factor * (value - target);
            self.signed[k] += error;
            self.absolute[k] += error.abs();
        }
    }

    pub(super) fn show(&self, step: usize, end: usize, class: usize) {
        print!("PRESSURE {step} {end} {class} {}", self.count);
        for x in [self.weight]
            .into_iter()
            .chain(self.moments)
            .chain(self.changes)
            .chain(self.magnitude)
            .chain(self.worst)
            .chain(self.signed)
            .chain(self.absolute)
        {
            print!(" {x:.16e}");
        }
        for count in self.skipped {
            print!(" {count}");
        }
        println!();
    }
}

#[test]
fn components() {
    let a = Sample {
        opening: 1.,
        center: 1.25,
        face: 1.125,
        accepted: 2.,
        exact: 1.5,
        mean: 1.25,
    };
    let b = Sample {
        opening: 2.,
        center: 2.,
        face: 1.5,
        ..a
    };
    assert_eq!(a.pressures(0.75), [0.875, 1.25, 1.375, 0.625]);
    assert_eq!(b.pressures(0.75), [1.5, 2., 1., 1.]);
    assert_eq!(b.change(a), [1., -0.25, 0., -0.375, 0.375]);
    assert_eq!(
        Sample {
            center: a.exact,
            ..a
        }
        .pressures(0.75)[3],
        0.75
    );
}
