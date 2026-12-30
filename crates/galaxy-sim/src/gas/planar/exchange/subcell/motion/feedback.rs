//! Live gas-only preflight. The ordinary solver consumes these shared rows
//! after this function returns. No labels or reference solution enter here.
use super::{Cloud, Path, Plane, crossings};
use crate::{
    gas::{
        Gas,
        planar::exchange::subcell::live::{Endpoints, Fluxes},
    },
    vector::{Vec3, norm, scale, shift, sub},
    voronoi::planar::{H, V, polygons},
};

pub(in crate::gas::planar::exchange::subcell) fn apply(
    gas: &Gas,
    stage: &Endpoints<'_>,
    opening: &[Option<(Plane, Vec<Vec3>)>],
    rows: &mut [Fluxes; 2],
    index: usize,
) {
    let dt = stage.dt;
    assert_eq!(stage.speeds[0], stage.speeds[1]);
    let speeds = stage.speeds[0];
    let mut worst = 0.0_f64;
    let mut wanted = vec![false; gas.len()];
    let mut available = 0;
    for (entry, face) in opening.iter().zip(&gas.mesh.faces) {
        if entry.is_some() {
            wanted[face.left as usize] = true;
            available += 1;
        }
    }
    for (i, &site) in gas.sites.iter().enumerate() {
        worst = worst.max(
            norm(sub(
                gas.domain.wrap(shift(site, dt, speeds[i])),
                stage.sites[i],
            )) / H,
        );
    }
    let mut clouds: Vec<Option<Cloud>> = (0..gas.len()).map(|_| None).collect();
    let mut paired = 0;
    let mut active = 0;
    let mut roots = 0;
    let mut absent = 0;
    let mut largest = 0.0_f64;
    let mut seen = vec![false; opening.len()];
    polygons(stage.mesh, stage.sites, gas.domain, wanted, |j, ring| {
        let after = stage.mesh.faces[j];
        let (l, r) = (after.left as usize, after.right as usize);
        let Some(&k) = gas.mesh.faces_of(l).iter().find(|&&k| {
            let f = gas.mesh.faces[k as usize];
            f.left == after.left && f.right == after.right
        }) else {
            return;
        };
        let k = k as usize;
        let Some((plane, before)) = &opening[k] else {
            return;
        };
        assert!(!seen[k]);
        seen[k] = true;
        paired += 1;
        let face = gas.mesh.faces[k];
        assert!(face.boost == 0. && after.boost == 0.);
        let Some(nodes) = crossings(*plane, speeds[l], dt, face, after, before, &ring) else {
            return;
        };
        active += 1;
        roots += nodes.len() - 2;
        let path = Path {
            cloud: clouds[l]
                .get_or_insert_with(|| Cloud::new(l, &gas.sites, speeds, gas.domain, dt)),
            face,
            delta: scale(dt, sub(speeds[r], speeds[l])),
            speeds,
            plane: *plane,
            dt,
            gamma: gas.gamma,
        };
        let [trap, _, split] = path.means(after, &nodes, &mut worst, &mut absent);
        // The first and second rows each carry half weight in Gas::step.
        // Leave the native swept volume and zero tracer entries untouched.
        let [first, second] = &mut *rows;
        for row in [&mut first[k].0, &mut second[j].0] {
            assert!(row[5..].iter().all(|v| *v == 0.));
            for i in 0..5 {
                let diff = split[i] - trap[i];
                let prior = row[i];
                row[i] += diff;
                assert!(row[i].is_finite());
                largest = largest.max(dt * diff.abs() / V);
                worst = worst.max(dt * (row[i] - prior - diff).abs() / V);
            }
        }
    });
    println!(
        "FEED {index} {available} {paired} {active} {roots} {absent} {largest:.16e} {worst:.16e}"
    );
    assert!(worst <= 1e-10);
}
