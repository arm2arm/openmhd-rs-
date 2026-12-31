//! Read-only alternatives for mass transfer at the boundary of the two
//! innermost columns. Every face uses the live motion and stage clock.
mod front;
pub(super) mod pressure;
mod riemann;
pub(super) mod subcell;
use subcell::measure;

use super::{RefState, Stage, Trial, budget, column};
use crate::{
    gas::{FIELDS, Gas, Primitive, TRACERS, face_velocity, moving_flux},
    vector::{Vec3, dot, sub},
    voronoi::planar::{H, Sections, V},
};

const UNIT: f64 = 128. * V;
const COUNT: usize = 5;

fn average(parts: [f64; 3], volume: f64, reference: RefState) -> Primitive {
    let [a, d, b] = parts;
    let mass = a + d * reference.rho + b;
    let u = (a - b) / mass;
    let energy = 1.4 * (a + b) + d * reference.p / (reference.gamma - 1.);
    let value = Primitive {
        density: mass / volume,
        velocity: [u, 0., 0.],
        pressure: (reference.gamma - 1.) * (energy - 0.5 * mass * u * u) / volume,
        tracers: [0.; TRACERS],
    };
    assert!(value.usable());
    value
}

fn extrapolate(state: Primitive, slopes: &[Vec3; FIELDS], displacement: Vec3) -> Primitive {
    let mut row = state.row();
    for (x, g) in row.iter_mut().zip(slopes) {
        *x += dot(*g, displacement);
    }
    let q = Primitive::from_row(row);
    if q.usable() { q } else { state }
}

#[derive(Default)]
struct Balance {
    faces: usize,
    reference: f64,
    slip: f64,
    error: [f64; COUNT],
    absolute: [f64; COUNT],
    worst: [f64; COUNT],
}

impl Balance {
    fn show(&self, step: usize, end: usize, bin: usize) {
        print!("BOUNDARY {step} {end} {bin} {}", self.faces);
        for x in [self.reference, self.slip]
            .into_iter()
            .chain(self.error)
            .chain(self.absolute)
            .chain(self.worst)
        {
            print!(" {x:.16e}");
        }
        println!();
    }
}

pub(super) fn evaluate(gas: &Gas, stage: &Stage<'_>, sections: &[Sections; 2], trial: &mut Trial) {
    let reference = trial.reference;
    if trial.mode == "subcell" && trial.tracker.is_none() {
        trial.tracker = Some(subcell::Tracker::detect(gas, stage.states));
    }
    let mut band = vec![usize::MAX; gas.len()];
    let mut names = vec![0; gas.len()];
    let mut measured = 0.;
    let mut expected = 0.;
    for &(i, name) in &trial.ids {
        names[i] = name;
        band[i] = (2 * column(name)).abs_diff(95) / 2;
        if band[i] != 0 {
            continue;
        }
        measured += (stage.cells[i].mass - gas.cells[i].mass) / UNIT;
        let exact = |[a, d, b]: [f64; 3]| a + reference.rho * d + b;
        expected += (exact(sections[1].volumes[i]) - exact(sections[0].volumes[i])) / UNIT;
    }
    assert_eq!(band.iter().filter(|&&b| b == 0).count(), 128);
    let mut native = 0.;
    let mut defect = 0.0_f64;
    let mut integral = 0.;
    for (j, mesh) in [&gas.mesh, stage.mesh].into_iter().enumerate() {
        let states = [stage.states, stage.predicted][j];
        let mut groups = <[front::Group; 3]>::default();
        let mut pressures = <[pressure::Group; 3]>::default();
        let mut joint = <[measure::Group; 3]>::default();
        let scene = measure::Scene {
            mesh,
            states,
            rings: &sections[j].rings,
            speeds: stage.speeds[j],
            sites: if j == 0 { &gas.sites } else { stage.sites },
            gamma: gas.gamma,
            dt: if j == 0 { 0. } else { stage.dt },
        };
        let mut totals = [Balance::default(), Balance::default()];
        for (k, face) in mesh.faces.iter().enumerate() {
            let (left, right) = (face.left as usize, face.right as usize);
            let (side, other) = match (band[left] == 0, band[right] == 0) {
                (true, false) => (-1., right),
                (false, true) => (1., left),
                _ => continue,
            };
            assert!(band[other] != usize::MAX && face.boost == 0.);
            let total = &mut totals[usize::from(band[other] != 1)];
            total.faces += 1;
            let states_at = |i: usize, location| {
                let center = states[i];
                let shape = mesh.shapes[i];
                let live = extrapolate(center, &stage.slopes[i], sub(location, shape.center));
                let ideal = average(sections[j].volumes[i], shape.volume, reference);
                [live, center, ideal]
            };
            let lhs = states_at(left, face.from_left);
            let rhs = states_at(right, sub(face.from_left, face.offset));
            let frame = face_velocity(face, stage.speeds[j]);
            let hllc = |v: usize| {
                moving_flux(&lhs[v], &rhs[v], face.normal, frame, reference.gamma)[0] * face.area
            };
            let exact = |v: usize| {
                riemann::mass(&lhs[v], &rhs[v], face.normal, frame, reference.gamma) * face.area
            };
            let direct = stage.fluxes[j][k].0[0];
            defect = defect.max((hllc(0) - direct).abs() / (H * H));
            let fluxes = [direct, exact(0), hllc(1), exact(1), exact(2)];
            let factor = side * 0.5 * stage.dt / UNIT;
            let analytic =
                budget::analytic(*face, sections[j].faces[k], stage.speeds[j], reference);
            let target = analytic[0];
            if matches!(trial.mode.as_str(), "front" | "pressure" | "subcell") {
                let input = front::Input {
                    face: *face,
                    states: [lhs[0], rhs[0]],
                    parts: sections[j].faces[k],
                    reference,
                    speeds: stage.speeds[j],
                    factor,
                    direct,
                    target,
                };
                let (class, exact_pressure_flux) = input.add(&mut groups);
                if let Some(tracker) = &trial.tracker {
                    joint[class].add(
                        tracker,
                        &scene,
                        measure::Observation {
                            index: k,
                            live: input.states,
                            native: stage.fluxes[j][k].0,
                            target: analytic,
                            exact: input.parts,
                            factor,
                        },
                    );
                }
                if matches!(trial.mode.as_str(), "pressure" | "subcell") {
                    let (i, inner) = if side < 0. { (left, lhs) } else { (right, rhs) };
                    let values = pressure::Sample::new(
                        stage,
                        i,
                        j,
                        inner,
                        sections[j].volumes[i],
                        mesh.shapes[i].volume,
                        reference,
                    );
                    let pair = [names[i], names[other]];
                    let event = pressure::Event {
                        pair,
                        class,
                        time: trial.time + j as f64 * stage.dt,
                        step: trial.count,
                        end: j,
                    };
                    pressures[class].add(
                        input,
                        values,
                        event,
                        &mut trial.handoff,
                        exact_pressure_flux,
                    );
                }
            }
            let mut slip = 0.;
            if j == 1 {
                let gain = stage.slips[k];
                let giver = if gain > 0. { right } else { left };
                slip = -side * gain * stage.predicted[giver].density / UNIT;
            }
            total.reference += factor * target;
            total.slip += slip;
            native += factor * direct + slip;
            integral += factor * target;
            for (method, flux) in fluxes.into_iter().enumerate() {
                let error = factor * (flux - target);
                total.error[method] += error;
                total.absolute[method] += error.abs();
                total.worst[method] = total.worst[method].min(error);
            }
        }
        if matches!(trial.mode.as_str(), "front" | "pressure" | "subcell") {
            for (class, group) in groups.iter().enumerate() {
                group.show(trial.count, j, class);
            }
        }
        if matches!(trial.mode.as_str(), "pressure" | "subcell") {
            if j == 0 {
                assert!(trial.handoff.is_empty(), "unmatched endpoint face");
            }
            for (class, group) in pressures.iter().enumerate() {
                group.show(trial.count, j, class);
            }
        }
        if trial.tracker.is_some() {
            for (class, group) in joint.iter().enumerate() {
                group.show(trial.count, j, class);
            }
        }
        for (bin, total) in totals.iter().enumerate() {
            total.show(trial.count, j, bin);
        }
    }
    if let Some(tracker) = &mut trial.tracker {
        tracker.elapsed += stage.dt;
    }
    assert!(defect <= 1e-10 && (measured - native).abs() <= 1e-10);
    print!("MASS {}", trial.count);
    for value in [
        measured,
        expected,
        integral - expected,
        measured - native,
        defect,
    ] {
        print!(" {value:.16e}");
    }
    println!();
}
