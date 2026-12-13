//! Compare common and individual clocks on the same regularized gas
//! wave and shock. Keep the original displaced generators and analytic ICs.
use super::*;
use mhd_vector_pot::moving3::{MeshMotion3, local_steps::MovingSteps3};
use moving_mesh::three_d::LloydConfig3;

fn start(problem: Problem, n: usize, mixed: bool) -> Result<MovingSteps3> {
    let sim = initial(problem, n, MagneticReconstruction3::Topological)?;
    let dt = problem.duration() / (8 * n) as f64;
    let motion = MeshMotion3::Planes(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let count = sim.geometry().cells().len();
    let run = MovingSteps3::new(sim, motion, problem.duration(), dt, 100_000)?;
    if !mixed {
        return Ok(run);
    }
    // Fast owners start between the two discontinuities in the Sod case.
    // Keep these owners when the mesh moves through a coordinate plane.
    let caps = (0..count)
        .map(|id| {
            if (n / 4..3 * n / 4).contains(&(id % n)) {
                dt / 2.
            } else {
                dt
            }
        })
        .collect();
    run.with_cell_step_caps(caps)
}

#[derive(Default)]
struct Work {
    commits: usize,
    mixed_faces: usize,
    solves: usize,
    pending: usize,
}

fn interval(
    run: &mut MovingSteps3,
    n: usize,
    mixed: bool,
    resume: bool,
) -> Result<([f64; 4], Work)> {
    let cells = n * SIDE * SIDE;
    let bins = if mixed {
        [cells / 2, cells / 2, 0, 0]
    } else {
        [cells, 0, 0, 0]
    };
    let mut work = Work::default();
    let mut minima = [f64::INFINITY; 2];
    let mut residuals = [0_f64; 2];
    let mut restarted = false;
    loop {
        let r = run.advance()?;
        let e = r.event;
        if e.cells_per_bin != bins {
            return Err("unplanned planar schedule".into());
        }
        minima[0] = minima[0].min(e.min_density);
        minima[1] = minima[1].min(e.min_pressure);
        residuals[0] = residuals[0].max(r.max_gcl);
        residuals[1] = residuals[1].max(e.projection_residual);
        work.commits += e.committed_cells;
        work.mixed_faces += e.committed_mixed_faces;
        work.solves += e.riemann_solves;
        work.pending = work.pending.max(run.pending_cells());
        if e.synchronized {
            break;
        }
        if resume && !restarted && run.pending_cells() > 0 {
            let bytes = run.checkpoint_bytes(b"planar-bins")?;
            let (restored, tag) = MovingSteps3::from_checkpoint(&bytes)?;
            if tag != b"planar-bins" || restored.checkpoint_bytes(&tag)? != bytes {
                return Err("invalid pending planar checkpoint".into());
            }
            *run = restored;
            restarted = true;
        }
    }
    if resume != restarted
        || run.pending_cells() != 0
        || work.commits != bins[0] + 2 * bins[1]
        || work.mixed_faces != if mixed { 4 * SIDE * SIDE } else { 0 }
        || (work.pending > 0) != mixed
    {
        return Err("incomplete planar exchange or restart".into());
    }
    Ok(([minima[0], minima[1], residuals[0], residuals[1]], work))
}

pub(super) fn run(problem: Problem, n: usize, mode: &str) -> Result<()> {
    let mixed = match mode {
        "equal" => false,
        "mixed" | "resume" => true,
        _ => return Err("unknown planar clock".into()),
    };
    let mut run = start(problem, n, mixed)?;
    let initial = totals(run.synchronized());
    sample(run.synchronized(), n, 0, true)?;
    let steps = 8 * n;
    for step in 1..=steps {
        let (values, w) = interval(&mut run, n, mixed, mode == "resume" && step == steps / 2)?;
        let sim = run.synchronized();
        if sim.time() != problem.duration() * step as f64 / steps as f64 {
            return Err("unexpected planar clock endpoint".into());
        }
        println!(
            "bins {step} {} {} {} {}",
            w.commits, w.mixed_faces, w.solves, w.pending
        );
        audit(sim, n, step, initial, values)?;
    }
    if !run.is_finished() {
        return Err("unfinished planar run".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mixed_sod_restarts_with_pressure_flux_between_clocks() -> Result<()> {
        let mut sim = start(Problem::Sod, 8, true)?;
        let mut direct = start(Problem::Sod, 8, true)?;
        let (q, w) = interval(&mut sim, 8, true, true)?;
        interval(&mut direct, 8, true, false)?;
        assert_eq!(sim.checkpoint_bytes(&[])?, direct.checkpoint_bytes(&[])?);
        assert!(q[0] > 0. && q[1] > 0. && q[2] <= 1e-12 && q[3] <= 1e-9);
        assert_eq!(w.mixed_faces, 64);
        assert!(
            sim.synchronized()
                .primitives()
                .iter()
                .any(|q| q.velocity[0] > 1e-4)
        );
        sample(sim.synchronized(), 8, 1, false)
    }
}
