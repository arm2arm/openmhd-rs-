//! Periodic moving-volume controls. See benchmarks/m4/moving-bins.
#[path = "moving_bins/fixture.rs"]
mod fixture;
use mhd_vector_pot::{
    moving3::{PeriodicMhd3, Result, local_steps::MovingSteps3},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{Vec3, fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::io::{BufWriter, Write};

fn snapshot(out: &mut impl Write, s: &PeriodicMhd3, boost: Vec3) -> Result<()> {
    let g = s.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, s.field(), &fits)?;
    for (i, c) in g.cells().iter().enumerate() {
        let q = s.primitives()[i];
        let id = c.generator.id;
        let position = std::array::from_fn::<_, 3, _>(|k| {
            c.generator.position[k] + c.generator.winding.0[k] as f64 - s.time() * boost[k]
        });
        let velocity = std::array::from_fn::<_, 3, _>(|k| q.velocity[k] - boost[k]);
        write!(out, "CELL {}", id.entity())?;
        for x in position
            .into_iter()
            .chain([c.volume, q.density, q.pressure])
            .chain(velocity)
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(c.centroid_offset)
            .chain(s.generator_velocities()[&id])
        {
            if !x.is_finite() {
                return Err("nonfinite moving snapshot".into());
            }
            write!(out, " {x:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

fn execute(problem: &str, mode: &str, n: usize, end: f64, count: usize, boost: Vec3) -> Result<()> {
    let mut run = fixture::start(problem, mode, n, end, count, boost)?;
    let mut out = BufWriter::new(std::io::stdout().lock());
    if problem == "irregular" {
        snapshot(&mut out, run.synchronized(), boost)?;
    }
    let mut resumed = false;
    let mut events = 0;
    while !run.is_finished() {
        let r = run.advance()?;
        let e = r.event;
        events += 1;
        if events > count * 256 {
            return Err("moving event count exceeded".into());
        }
        let pending = run.pending_cells();
        let [a, b, c, d] = e.cells_per_bin;
        let budget = e.budget.into_iter().map(f64::abs).fold(0., f64::max);
        writeln!(
            out,
            "TICK {:.17e} {} {} {a} {b} {c} {d} {} {} {} {} {} {} {} {} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            e.time,
            e.tick,
            e.ticks,
            e.committed_cells,
            e.committed_faces,
            e.committed_mixed_faces,
            e.sampled_faces,
            e.riemann_solves,
            r.restaging_solves,
            e.projections,
            pending,
            e.min_density,
            e.min_pressure,
            budget,
            e.projection_residual,
            r.max_gcl
        )?;
        if problem == "irregular" && e.synchronized && !run.is_finished() {
            snapshot(&mut out, run.synchronized(), boost)?;
        }
        if mode == "resume" && !resumed && pending > 0 {
            let bytes = run.checkpoint_bytes(b"moving-test")?;
            let (recovered, tag) = MovingSteps3::from_checkpoint(&bytes)?;
            if tag != b"moving-test" || bytes != recovered.checkpoint_bytes(&tag)? {
                return Err("moving record mismatch".into());
            }
            run = recovered;
            resumed = true;
        }
    }
    if mode == "resume" && !resumed {
        return Err("restart missed its pending ledger".into());
    }
    snapshot(&mut out, run.synchronized(), boost)?;
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [problem, mode, n, end, count, chart, threads] = args.as_slice() else {
        return Err("usage: moving-bins problem mode n end count rest|boost threads".into());
    };
    let n: usize = n.parse()?;
    let end: f64 = end.parse()?;
    let count: usize = count.parse()?;
    if !(4..=64).contains(&n) || count == 0 || count > 100_000 || end <= 0. {
        return Err("invalid moving sizes".into());
    }
    let boost = match chart.as_str() {
        "rest" => [0.; 3],
        "boost" => [1., -0.5, 0.25],
        _ => return Err("invalid chart".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || {
        execute(problem, mode, n, end, count, boost)
    })?
}
