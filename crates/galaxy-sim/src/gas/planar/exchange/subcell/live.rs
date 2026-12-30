//! Test-only paired evolution. Apply the two qualified local reconstructions
//! on any supported face. Analytic comparisons happen after acceptance.
use super::{Tracker, measure::solve};
use crate::{
    gas::{
        FIELDS, Gas, Mesh, Primitive, Row,
        planar::{ACTIVE, Stage, Trial, budget, column, exchange::extrapolate},
    },
    vector::{Vec3, add, norm, scale, shift, sub},
    voronoi::planar::{H, Sections, V, polygons},
};
use rayon::prelude::*;

pub(crate) struct Endpoints<'a> {
    pub mesh: &'a Mesh,
    pub sites: &'a [Vec3],
    pub states: [&'a [Primitive]; 2],
    pub slopes: &'a [[Vec3; FIELDS]],
    pub speeds: [&'a [Vec3]; 2],
    pub dt: f64,
    pub trial: usize,
}

pub(super) type Fluxes = Vec<(Row, f64)>;

pub(crate) fn tracked(gas: &Gas, stage: Endpoints<'_>, mut rows: [Fluxes; 2]) -> [Fluxes; 2] {
    ACTIVE.with_borrow_mut(|slot| {
        let Some(trial) = slot else {
            return;
        };
        let margin = match trial.mode.as_str() {
            "live-area" => false,
            "live-margin" => true,
            _ => return,
        };
        assert_eq!(stage.trial, 0, "unexpected positivity retry");
        let tracker = trial
            .tracker
            .get_or_insert_with(|| Tracker::detect(gas, stage.states[0]));
        let mut opening = trial.feed.then(|| vec![None; gas.mesh.faces.len()]);
        for (j, fluxes) in rows.iter_mut().enumerate() {
            let (mesh, sites, dt) = if j == 0 {
                (&gas.mesh, &gas.sites[..], 0.)
            } else {
                (stage.mesh, stage.sites, stage.dt)
            };
            let time = tracker.elapsed + dt;
            // A conservative periodic bound on the union of all local
            // search balls. It cannot change which detections qualify.
            let advect = |seed: &super::Detection| shift(seed.point, time, seed.drift);
            let Some(first) = tracker.events.first() else {
                continue;
            };
            let origin = advect(first);
            let mut extent = [0.0_f64; 3];
            for seed in &tracker.events {
                let d = gas.domain.nearest_image(sub(advect(seed), origin));
                for k in 0..3 {
                    extent[k] = extent[k].max(d[k].abs() + 3. * seed.spacing);
                }
            }
            let candidates: Vec<_> = mesh
                .faces
                .par_iter()
                .enumerate()
                .filter_map(|(k, f)| {
                    let site = sites[f.left as usize];
                    let d = gas
                        .domain
                        .nearest_image(sub(add(site, f.from_left), origin));
                    if (0..3).any(|axis| d[axis].abs() > extent[axis]) {
                        return None;
                    }
                    let (area, bracket) = tracker.fit(f, site, dt)?;
                    Some((k, if margin { bracket? } else { area }))
                })
                .collect();
            let mut planes = vec![None; mesh.faces.len()];
            let mut wanted = vec![false; mesh.len()];
            for (k, p) in &candidates {
                planes[*k] = Some(*p);
                wanted[mesh.faces[*k].left as usize] = true;
            }
            let mut count = 0;
            let mut worst = 0.0_f64;
            let mut difference = 0.0_f64;
            polygons(mesh, sites, gas.domain, wanted, |k, ring| {
                let Some(plane) = planes[k] else { return };
                let f = mesh.faces[k];
                assert_eq!(f.boost, 0.);
                let cuts = plane.patches(&ring, f.normal);
                let area = cuts.iter().map(|p| p.area).sum::<f64>();
                let moment = cuts.iter().fold([0.; 3], |a, p| add(a, p.moment));
                worst = worst
                    .max((area - f.area).abs() / (H * H))
                    .max(norm(sub(moment, scale(f.area, f.from_left))) / V);
                let trace = |i: usize, location: Vec3| {
                    let q = extrapolate(
                        stage.states[j][i],
                        &stage.slopes[i],
                        sub(location, mesh.shapes[i].center),
                    );
                    plane.states.map(|x| Primitive {
                        tracers: q.tracers,
                        ..x
                    })
                };
                let a = trace(f.left as usize, f.from_left);
                let b = trace(f.right as usize, sub(f.from_left, f.offset));
                let (given, residual) = solve(f, stage.speeds[j], gas.gamma, cuts, a, b);
                worst = worst.max(residual);
                for (x, y) in given.into_iter().zip(fluxes[k].0) {
                    difference = difference.max((x - y).abs() / (H * H));
                }
                // One row, scattered by the ordinary gas step. Preserve
                // the native sweep rate and all subsequent volume work.
                fluxes[k].0 = given;
                if j == 0
                    && let Some(cache) = &mut opening
                {
                    cache[k] = Some((plane, ring));
                }
                count += 1;
            });
            assert!(worst <= 1e-10);
            assert_eq!(count, candidates.len());
            println!(
                "TRACK {} {j} {} {count} {worst:.16e} {difference:.16e}",
                trial.count,
                mesh.faces.len()
            );
        }
        if let Some(cache) = opening {
            super::motion::feedback::apply(gas, &stage, &cache, &mut rows, trial.count);
        }
        tracker.elapsed += stage.dt;
    });
    rows
}

/// Read-only audit on the already integrated trajectory. None of these
/// labels, reference cuts or timing data are used by the flux calculation.
pub(in crate::gas::planar) fn balance(
    gas: &Gas,
    stage: &Stage<'_>,
    sections: &[Sections; 2],
    trial: &Trial,
) {
    let mut group = vec![false; gas.len()];
    let unit = 128. * V;
    let mut change = 0.;
    for &(i, name) in &trial.ids {
        if matches!(column(name), 47 | 48) {
            group[i] = true;
            change += (stage.cells[i].mass - gas.cells[i].mass) / unit;
        }
    }
    assert_eq!(group.iter().filter(|&&b| b).count(), 128);
    let mut boundary = 0.;
    let mut slip = 0.;
    for (j, mesh) in [&gas.mesh, stage.mesh].into_iter().enumerate() {
        let mut counts = [0; 3];
        let mut sums = [[0.; 5]; 3];
        for (k, f) in mesh.faces.iter().enumerate() {
            let (l, r) = (f.left as usize, f.right as usize);
            let sign = match (group[l], group[r]) {
                (true, false) => -1.,
                (false, true) => 1.,
                _ => continue,
            };
            let parts = sections[j].faces[k];
            let class = if parts[1].area <= 1e-12 * f.area {
                0
            } else if parts[0].area + parts[2].area <= 1e-12 * f.area {
                2
            } else {
                1
            };
            let exact = budget::analytic(*f, parts, stage.speeds[j], trial.reference);
            let q = stage.fluxes[j][k].0;
            let factor = sign * stage.dt * 0.5 / unit;
            let error: [f64; 5] = std::array::from_fn(|i| factor * (q[i] - exact[i]));
            let a = &mut sums[class];
            counts[class] += 1;
            a[0] += factor * exact[0];
            a[1] += error[0];
            a[2] += error[0].abs();
            a[3] += norm([error[1], error[2], error[3]]);
            a[4] += error[4].abs();
            boundary += factor * q[0];
            if j == 1 {
                let gain = stage.slips[k];
                let giver = if gain > 0. { r } else { l };
                slip -= sign * gain * stage.predicted[giver].density / unit;
            }
        }
        for (class, row) in sums.into_iter().enumerate() {
            print!("LIVE {} {j} {class} {}", trial.count, counts[class]);
            for x in row {
                print!(" {x:.16e}");
            }
            println!();
        }
    }
    assert!((change - boundary - slip).abs() <= 1e-10);
    println!(
        "CLOSE {} {change:.16e} {boundary:.16e} {slip:.16e}",
        trial.count
    );
}
