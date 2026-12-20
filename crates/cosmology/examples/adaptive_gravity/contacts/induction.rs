//! Isolate the first nonzero independent div B in the crossed magnetic baseline.
//! The diagnostic never projects the measured field or feeds it back to the solver.
use super::*;
use mhd_vector_pot::operators3::SharedFaceCurl3;
use std::f64::consts::{PI, TAU};

const MEAN: Vec3 = [0.25, 0., 0.];
const DT: f64 = H / 2.;

fn snapshot_field(s: &PeriodicMhd3, step: usize, side: usize) -> Result<()> {
    if s.cells().len() != side.pow(3) {
        return Err("wrong induction inventory".into());
    }
    let curl = SharedFaceCurl3::from_validated(s.geometry())?;
    let mesh = curl.mesh();
    let fits = (0..mesh.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let a: Vec<_> = s.cells().iter().map(|q| q.potential).collect();
    let rebuilt = curl.apply(&a)?;
    let div = independent_divergence(mesh, s.field(), &fits)?;
    if step == 0 {
        // Exact cube averages of curl_z-potential for k=(1,2,0).
        // The continuum divergence vanishes. The centered differences use
        // unequal modified wave numbers even before any numerical evolution.
        let h = PI / side as f64;
        let amp = 1e-3 * (h.sin() / h) * ((2. * h).sin() / (2. * h));
        let exact: Vec<_> = mesh
            .cells()
            .iter()
            .map(|c| {
                let [x, y, _] = c.centroid;
                let f = amp * (TAU * (x + 2. * y)).cos();
                [MEAN[0] + 2. * f, -f, 0.]
            })
            .collect();
        let sample = independent_divergence(mesh, &exact, &fits)?;
        for (i, c) in mesh.cells().iter().enumerate() {
            let [x, y, _] = c.centroid;
            let centered = amp
                * side as f64
                * (TAU * (x + 2. * y)).sin()
                * ((4. * h).sin() - 2. * (2. * h).sin());
            let actual = [
                sample.cell_ls[i],
                sample.face_mean[i],
                sample.face_limited[i],
            ];
            if !actual.into_iter().all(f64::is_finite)
                || (actual[0] - centered).abs() > 1e-12
                || (actual[1] - centered).abs() > 1e-12
            {
                return Err("manufactured divergence mismatch".into());
            }
            println!(
                "EXACT {i} {:.17e} {:.17e} {:.17e}",
                actual[0], actual[1], actual[2]
            );
        }
    }
    let mut mean = [0.; 3];
    for (i, c) in s.geometry().cells().iter().enumerate() {
        let b = s.field()[i];
        for k in 0..3 {
            if (rebuilt[i][k] + MEAN[k] - b[k]).abs() > 1e-12 {
                return Err("reconstructed and stored magnetic field differ".into());
            }
            mean[k] += b[k] * c.volume;
        }
        let q = s.primitives()[i];
        let diagnostics = [div.cell_ls[i], div.face_mean[i], div.face_limited[i]];
        print!("CELL {step} {i}");
        for v in c
            .generator
            .position
            .into_iter()
            .chain(mesh.cells()[i].centroid)
            .chain([c.volume])
            .chain(a[i])
            .chain(b)
            .chain(diagnostics)
            .chain(s.cells()[i].conserved)
            .chain([q.pressure])
        {
            if !v.is_finite() {
                return Err("nonfinite induction measurement".into());
            }
            print!(" {v:.17e}");
        }
        println!();
    }
    if mean
        .into_iter()
        .zip(MEAN)
        .any(|(x, y)| (x - y).abs() > 1e-10)
    {
        return Err("induction mean field".into());
    }
    Ok(())
}

pub(crate) fn run(motion: &str, clocks: &str, gravity: &str) -> Result<()> {
    run_grid(8, motion, clocks, gravity, 1)
}

pub(crate) fn run_grid(
    side: usize,
    motion: &str,
    clocks: &str,
    gravity: &str,
    subdivisions: usize,
) -> Result<()> {
    let fast = match clocks {
        "mixed" => false,
        "fast" => true,
        _ => return Err("expected mixed or fast".into()),
    };
    let live = match gravity {
        "live" => true,
        "off" => false,
        _ => return Err("expected live or off".into()),
    };
    if subdivisions > 4 && (motion != "fixed" || live) {
        return Err("time refinement requires fixed cells without gravity".into());
    }
    let (mut gas, mut dm) = smooth::Smooth::induction(side, motion, fast, subdivisions)?;
    let dt = DT / subdivisions as f64;
    if dm.len() != 512 {
        return Err("unexpected particle count".into());
    }
    let mesh = ParticleMesh::new(16, 1.)?;
    if side != 8 || subdivisions != 1 {
        println!("GRID {side} 16 8");
    }
    println!("INDUCTION {motion} {clocks} {gravity} {dt:.17e}");
    snapshot_field(gas.synchronized(), 0, side)?;
    for step in 1..=4 * subdivisions {
        let start = totals(gas.synchronized(), &dm);
        let mut calls = 0;
        let mut work = 0.;
        let force = |s: &PeriodicMhd3| -> Result<Vec<Vec3>> {
            if calls >= 2 || s.time() != (step - 1 + calls) as f64 * dt {
                return Err("unexpected induction kick".into());
            }
            let opening = calls == 0;
            calls += 1;
            if !live {
                return Ok(vec![[0.; 3]; s.cells().len()]);
            }
            let g = s.geometry();
            let forces =
                mesh.volume_cic(g, volume::NODE_LIMIT)?
                    .forces(g, &volume::masses(s), &dm, 1.)?;
            if forces.particles.len() != dm.len() {
                return Err("missing particle acceleration".into());
            }
            for (p, acc) in dm.iter_mut().zip(forces.particles) {
                let (next, w) = joint::kick(*p, acc, opening, dt)?;
                *p = next;
                work += w;
            }
            Ok(forces.gas)
        };
        let report = if fast && motion != "fixed" {
            gas.advance_kdk_on_plane_path(dt, 1, force)?
        } else {
            gas.advance_kdk(dt, force)?
        };
        let state = gas.synchronized();
        if calls != 2 || !gas.is_synchronized() || state.time() != step as f64 * dt {
            return Err("incomplete induction interval".into());
        }
        let end = totals(state, &dm);
        work += report.opening.work + report.closing.work;
        for k in 0..5 {
            let residual = end[k] - start[k] - if k == 4 { work } else { 0. };
            if !residual.is_finite() || residual.abs() > 1e-10 {
                return Err("induction budget".into());
            }
        }
        let mut mixed = 0;
        let mut cells = 0;
        let mut opened = 0;
        for t in &report.events {
            if !t.max_gcl.is_finite() || t.max_gcl > 1e-10 || t.event.rejected_trials != 0 {
                return Err("unreviewed induction clock or geometry".into());
            }
            mixed += t.event.committed_mixed_faces;
            cells += t.event.committed_cells;
            opened += usize::from(t.restaging_solves > 0);
        }
        if (fast && report.events.len() != 2)
            || mixed != if fast { 0 } else { 2 * side.pow(3) }
            || cells
                != if fast {
                    2 * side.pow(3)
                } else {
                    3 * side.pow(3) / 2
                }
            || opened != usize::from(motion != "fixed")
        {
            return Err(format!("induction schedule at {step}: {} ticks, {mixed} mixed faces, {cells} cell updates, {opened} motion selections",report.events.len()).into());
        }
        println!(
            "CLOSE {step} {} {mixed} {cells} {opened} {work:.17e}",
            report.events.len()
        );
        if step % subdivisions == 0 {
            snapshot_field(state, step / subdivisions, side)?;
        }
    }
    if !gas.is_finished() {
        return Err("incomplete induction trajectory".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_unknown_controls() {
        for side in [0, 4, 9, 64, usize::MAX] {
            assert!(run_grid(side, "fixed", "mixed", "live", 1).is_err());
        }
        assert!(run("prescribed", "fast", "live").is_err());
        assert!(run("fluid", "synchronized", "live").is_err());
        assert!(run("fixed", "mixed", "particles").is_err());
    }
    #[test]
    fn time_refinement_rejects_unregistered_or_confounding_cases() {
        for sub in [0, 2, 5, 32, usize::MAX] {
            assert!(run_grid(8, "fixed", "mixed", "off", sub).is_err());
        }
        for sub in [8, 16] {
            assert!(run_grid(8, "fluid", "fast", "off", sub).is_err());
            assert!(run_grid(8, "fixed", "mixed", "live", sub).is_err());
        }
    }
    #[test]
    fn initial_cube_checks_the_centered_symbol() -> Result<()> {
        let (gas, _) = smooth::Smooth::induction(8, "fixed", true, 1)?;
        assert!(snapshot_field(gas.synchronized(), 0, 16).is_err());
        snapshot_field(gas.synchronized(), 0, 8)
    }
}
