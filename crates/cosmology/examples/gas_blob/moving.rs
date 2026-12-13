//! Source-split moving analogue of the guide-field blob.
use super::*;
use mhd_vector_pot::{
    moving3::{MeshMotion3, local_steps::MovingSteps3},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{LloydConfig3, fit::FitOrder3, operator_mesh::OperatorMesh3};

pub(super) fn run(mode: &str) -> Result<()> {
    let (gravity, mixed, restart) = match mode {
        "moving-equal" => (true, false, false),
        "moving-mixed" => (true, true, false),
        "moving-restart" => (true, true, true),
        "moving-control" => (false, true, false),
        _ => return Err("unknown moving gas case".into()),
    };
    let dt = 1. / 512.;
    let steps = 4;
    let end = dt * steps as f64;
    let sim = gas(GUIDE, [0.; 3])?;
    let initial = totals(sim.cells());
    let motion = MeshMotion3::Planes(LloydConfig3 {
        iterations: 1,
        sound_speed_fraction: Some(0.1),
    });
    let mut run = MovingSteps3::new(sim, motion, end, dt, 100_000)?;
    if mixed {
        let caps = run
            .synchronized()
            .geometry()
            .cells()
            .iter()
            .map(|c| {
                if c.generator.position[0] < 0.5 {
                    0.5 * dt
                } else {
                    dt
                }
            })
            .collect();
        run = run.with_cell_step_caps(caps)?;
    }
    let mesh = ParticleMesh::new(SIDE, BOX_LENGTH)?;
    let mut work = 0.;
    let mut pressure = f64::INFINITY;
    let mut density = f64::INFINITY;
    let mut error = 0_f64;
    let mut residual = 0_f64;
    let mut max_gcl = 0_f64;
    let mut max_mean = 0_f64;
    let mut max_solve = 0_f64;
    let mut n_mixed = 0;
    let mut calls = 0;
    for step in 1..=steps {
        let report = run.advance_kdk(dt, |current| {
            calls += 1;
            if gravity {
                forces(&mesh, current, false)
            } else {
                Ok(vec![[0.; 3]; SIDE.pow(3)])
            }
        })?;
        for k in [report.opening, report.closing] {
            work += k.work;
            residual = residual.max(k.work_residual / initial[4]);
        }
        for r in &report.events {
            let e = &r.event;
            if e.synchronized && e.cells_per_bin.iter().filter(|&&b| b > 0).count() > 1 {
                n_mixed += 1;
            }
            pressure = pressure.min(e.min_pressure);
            density = density.min(e.min_density);
            max_gcl = max_gcl.max(r.max_gcl);
            max_solve = max_solve.max(e.projection_residual);
            error = e.budget.into_iter().map(f64::abs).fold(error, f64::max);
        }
        let current = run.synchronized();
        let sum = totals(current.cells());
        for (k, scale) in current.conservation_scales().into_iter().enumerate() {
            let change = if k == 4 { work } else { 0. };
            error = error.max(((sum[k] - initial[k] - change) / scale).abs());
        }
        let mean = std::array::from_fn(|k| {
            current
                .geometry()
                .cells()
                .iter()
                .zip(current.field())
                .map(|(c, b)| c.volume * b[k])
                .sum::<f64>()
                - GUIDE[k]
        });
        max_mean = max_mean.max(norm(mean) / norm(GUIDE));
        if step == 2 && restart {
            let saved = run.checkpoint_bytes(b"moving-blob")?;
            let (next, tag) = MovingSteps3::from_checkpoint(&saved)?;
            if tag != b"moving-blob" || saved != next.checkpoint_bytes(&tag)? {
                return Err("KDK restart differs".into());
            }
            run = next;
        }
    }
    let s = run.synchronized();
    let g = s.geometry();
    let (mass, speed) = core_average(s, s.primitives().iter().map(|q| q.velocity));
    let volume = g.cells().iter().map(|c| c.volume).collect::<Vec<_>>();
    let spread = (volume.iter().copied().fold(0., f64::max)
        - volume.iter().copied().fold(f64::INFINITY, f64::min))
        * SIDE.pow(3) as f64;
    let op = OperatorMesh3::from_validated(g)?;
    let fits = (0..volume.len())
        .map(|i| op.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&op, s.field(), &fits)?;
    let rms = |a: &[f64]| {
        volume
            .iter()
            .zip(a)
            .map(|(v, x)| v * x * x)
            .sum::<f64>()
            .sqrt()
    };
    if !(run.is_finished()
        && calls == steps * 2
        && run.pending_cells() == 0
        && n_mixed == if mixed { steps } else { 0 }
        && pressure > 0.
        && density > 0.
        && error <= 1e-10
        && max_gcl <= 1e-12
        && max_mean <= 1e-9
        && max_solve <= 1e-9
        && residual <= 1e-12)
    {
        return Err(format!("moving KDK gate failed: calls {calls}, mixed {n_mixed}, pressure {pressure}, budget {error}, GCL {max_gcl}, mean {max_mean}, solve {max_solve}, work {residual}").into());
    }
    for (name, value) in [
        ("time", s.time()),
        ("calls", calls as f64),
        ("mixed", n_mixed as f64),
        ("core_mass", mass),
        ("inward", speed),
        ("spread", spread),
        ("work", work),
        ("budget", error),
        ("work_error", residual),
        ("pressure", pressure),
        ("density", density),
        ("mean", max_mean),
        ("gcl", max_gcl),
        ("solve", max_solve),
        ("div_ls", rms(&div.cell_ls)),
        ("div_face", rms(&div.face_mean)),
        ("div_limited", rms(&div.face_limited)),
    ] {
        if !value.is_finite() {
            return Err("nonfinite blob diagnostic".into());
        }
        println!("{name} {value:.17e}");
    }
    let hash = mhd_io::digest(&[&run.checkpoint_bytes(b"moving-blob")?]);
    print!("checkpoint ");
    for x in hash {
        print!("{x:02x}");
    }
    println!();
    Ok(())
}
