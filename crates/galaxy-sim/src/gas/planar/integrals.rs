//! Read-only audit of accepted per-face transfers against a moving reference.
//! All increments are positive into the central cell (lower index internally).
use super::{
    ACTIVE, Gas, H, Observer, RefState, Sections, Stage, Trial, V, accumulate,
    budget::{analytic, composition, row},
    column,
};
use crate::{
    gas::{Primitive, conserved},
    vector::{norm, shift, sub},
};
use std::collections::BTreeMap;

mod reference;

type Q = [f64; 5];
type Key = (usize, usize);
const UNIT: f64 = 128. * V;

impl Observer {
    pub(crate) fn integrals(&self) {
        ACTIVE.with_borrow_mut(|slot| {
            let trial = slot.as_mut().unwrap();
            assert_eq!(trial.count, 0);
            trial.interval = true;
            trial.integrals = true;
        });
    }
}

fn peak(q: Q) -> f64 {
    assert!(q.iter().all(|v| v.is_finite()));
    q.into_iter().map(f64::abs).fold(0., f64::max)
}

fn diff(a: Q, b: Q) -> Q {
    std::array::from_fn(|i| a[i] - b[i])
}

#[derive(Default)]
struct Transfer {
    ends: [bool; 2],
    rows: Q,
    trapezoid: Q,
    donor: Q,
    reference: [Q; 2],
    exposure: [f64; 2],
    last_node: Option<(usize, usize)>,
    instant: Stats,
}

impl Transfer {
    fn total(&self) -> Q {
        let mut v = self.rows;
        accumulate(&mut v, self.donor, 1.);
        v
    }

    fn zone(&self) -> usize {
        let [up, down] = self.exposure;
        if down <= 1e-12 * (up + down) {
            0
        } else if up <= 1e-12 * (up + down) {
            2
        } else {
            1
        }
    }
}

#[derive(Default, Clone, Copy)]
struct Stats([f64; 8]);

impl Stats {
    fn add(&mut self, q: Q) {
        let [m, x, y, z, e] = q;
        accumulate(
            &mut self.0,
            [m, x, y, z, e, m.abs(), norm([x, y, z]), e.abs()],
            1. / UNIT,
        );
    }
    fn show(&self) {
        for x in self.0 {
            print!(" {x:.16e}");
        }
    }
}

#[derive(Default, Clone, Copy)]
struct Faces {
    topology: [usize; 4],
    stats: [Stats; 8],
}

impl Faces {
    fn include(&mut self, v: &Transfer) {
        self.topology[usize::from(v.ends[0]) + 2 * usize::from(v.ends[1])] += 1;
        let [coarse, fine] = v.reference;
        // Final error at each quadrature, the rule difference, pre-donor
        // error, rows minus endpoint reference, temporal defect and donor.
        let values = [
            diff(v.total(), fine),
            diff(v.total(), coarse),
            diff(coarse, fine),
            diff(v.rows, fine),
            diff(v.rows, v.trapezoid),
            diff(v.trapezoid, fine),
            v.donor,
        ];
        for (s, q) in self.stats.iter_mut().zip(values) {
            s.add(q);
        }
        accumulate(&mut self.stats[7].0, v.instant.0, 1.);
    }

    fn show(&self, step: usize, group: usize, zone: usize) {
        print!("FACEINT {step} {group} {zone}");
        for n in self.topology {
            print!(" {n}");
        }
        for stats in self.stats {
            stats.show();
        }
        println!();
    }
}

fn give(states: &[Primitive], lhs: usize, rhs: usize, slip: f64, gamma: f64) -> Q {
    let source = if slip > 0. { rhs } else { lhs };
    row(conserved(&states[source], slip, gamma))
}

// Group by generator pair across both endpoint graphs. Every transfer has
// one sign from the central side and one from its neighbour.
fn endpoints(
    gas: &Gas,
    stage: &Stage<'_>,
    sections: &[Sections; 2],
    central: &[bool],
    reference: RefState,
    faces: &mut BTreeMap<Key, Transfer>,
) -> f64 {
    let mut reversed = 0.0_f64;
    for (a, mesh) in [&gas.mesh, stage.mesh].into_iter().enumerate() {
        for (k, &face) in mesh.faces.iter().enumerate() {
            let (left, right) = (face.left as usize, face.right as usize);
            let (i, j, sign) = if central[left] {
                (left, right, -1.)
            } else if central[right] {
                (right, left, 1.)
            } else {
                continue;
            };
            assert_eq!(face.boost, 0.);
            let v = faces.entry((i, j)).or_default();
            assert!(!v.ends[a]);
            v.ends[a] = true;
            let scale = 0.5 * stage.dt * sign;
            let accepted: Q = std::array::from_fn(|m| scale * stage.fluxes[a][k].0[m]);
            let parts = sections[a].faces[k];
            let exact = analytic(face, parts, stage.speeds[a], reference).map(|x| scale * x);
            accumulate(&mut v.rows, accepted, 1.);
            accumulate(&mut v.trapezoid, exact, 1.);
            v.instant.add(diff(accepted, exact));
            let mut other: Q = std::array::from_fn(|m| -scale * stage.fluxes[a][k].0[m]);
            accumulate(&mut other, accepted, 1.);
            if a == 1 {
                // In the solver a positive slip is gain by the stored left.
                let gain = -sign * stage.slips[k];
                v.donor = give(stage.predicted, i, j, gain, reference.gamma);
                accumulate(
                    &mut other,
                    give(stage.predicted, j, i, -gain, reference.gamma),
                    1.,
                );
                accumulate(&mut other, v.donor, 1.);
            }
            reversed = reversed.max(peak(other) / V);
        }
    }
    reversed
}

#[derive(Default, Clone, Copy)]
struct Cell {
    actual: Q,
    fine: Q,
    coarse: Q,
    rows: Q,
    time: Q,
    donor: Q,
    boundary: Q,
    internal: Q,
}

impl Cell {
    fn add(&mut self, v: &Transfer, sign: f64, internal: bool) {
        let [coarse, fine] = v.reference;
        accumulate(&mut self.actual, v.total(), sign);
        accumulate(&mut self.fine, fine, sign);
        accumulate(&mut self.coarse, coarse, sign);
        accumulate(&mut self.rows, diff(v.rows, v.trapezoid), sign);
        accumulate(&mut self.time, diff(v.trapezoid, fine), sign);
        accumulate(&mut self.donor, v.donor, sign);
        let side = if internal {
            &mut self.internal
        } else {
            &mut self.boundary
        };
        accumulate(side, diff(v.total(), fine), sign);
    }

    fn values(&self, actual: Q, exact: Q) -> [Q; 9] {
        [
            diff(actual, exact),
            diff(self.fine, exact),
            diff(self.coarse, exact),
            diff(actual, self.fine),
            self.rows,
            self.time,
            self.donor,
            self.boundary,
            self.internal,
        ]
    }
}

pub(super) fn measure(gas: &Gas, stage: &Stage<'_>, sections: &[Sections; 2], trial: &Trial) {
    let step = trial.count;
    let r = trial.reference;
    let cells = trial
        .ids
        .iter()
        .filter(|(_, name)| matches!(column(*name), 47 | 48))
        .map(|&(i, _)| i)
        .collect::<Vec<_>>();
    assert_eq!(cells.len(), 128);
    let mut central = vec![false; gas.len()];
    for &i in &cells {
        central[i] = true;
    }
    assert_eq!(stage.speeds[0], stage.speeds[1]);
    let path = reference::Path {
        sites: &gas.sites,
        velocity: stage.speeds[0],
        domain: gas.domain,
        cells: &cells,
        central: &central,
        jump: r,
        t: trial.time,
        dt: stage.dt,
    };
    assert_eq!(gas.domain.shear.rate, 0.);
    let mut position = 0.0_f64;
    for (i, &site) in gas.sites.iter().enumerate() {
        let end = gas.domain.wrap(shift(site, stage.dt, path.velocity[i]));
        position = position.max(norm(sub(end, stage.sites[i])) / H);
    }
    let mut faces = BTreeMap::new();
    let reverse = endpoints(gas, stage, sections, &central, r, &mut faces);
    let reference_reverse = path.integrate(&mut faces);
    let mut groups = [[Faces::default(); 3]; 2];
    let mut scatter = vec![Cell::default(); gas.len()];
    let mut boundary = [0.; 5];
    for ((i, j), v) in faces {
        let internal = central[j];
        groups[usize::from(internal)][v.zone()].include(&v);
        scatter[i].add(&v, 1., internal);
        if internal {
            scatter[j].add(&v, -1., true);
        } else {
            accumulate(&mut boundary, v.total(), 1.);
        }
    }

    let mut residual = 0.0_f64;
    let mut sums = [Stats::default(); 9];
    for &i in &cells {
        let actual = diff(row(stage.cells[i]), row(gas.cells[i]));
        let exact = diff(
            composition(sections[1].volumes[i], r),
            composition(sections[0].volumes[i], r),
        );
        let ledger = diff(actual, scatter[i].actual);
        residual = residual.max(peak(ledger) / V);
        accumulate(&mut boundary, actual, -1.);
        for (s, q) in sums.iter_mut().zip(scatter[i].values(actual, exact)) {
            s.add(q);
        }
    }
    let checks = [
        position,
        reverse,
        reference_reverse,
        residual,
        peak(boundary) / UNIT,
    ];
    print!("CELLINT {step}");
    for x in checks {
        print!(" {x:.16e}");
    }
    for stats in sums {
        stats.show();
    }
    println!();
    assert!(checks.iter().all(|&x| x <= 1e-10), "{checks:?}");
    for (group, bins) in groups.into_iter().enumerate() {
        for (zone, bin) in bins.into_iter().enumerate() {
            bin.show(step, group, zone);
        }
    }
}
