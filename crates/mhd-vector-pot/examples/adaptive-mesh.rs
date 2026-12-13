//! Periodic adaptive 3D MHD controls. See benchmarks/m4/adaptation.
#[path = "adaptive_mesh/fixture.rs"]
mod fixture;
use fixture::setup;
use mhd_vector_pot::{
    moving3::{local_steps::*, *},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3, *};
use std::io::{BufWriter, Write};

fn snapshot(out: &mut impl Write, s: &PeriodicMhd3, boost: Vec3) -> Result<()> {
    let g = s.geometry();
    let mesh = OperatorMesh3::from_validated(g)?;
    let fits = (0..g.cells().len())
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, s.field(), &fits)?;
    writeln!(out, "STATE {:.17e} {}", s.time(), g.cells().len())?;
    for (i, c) in g.cells().iter().enumerate() {
        let q = s.primitives()[i];
        let id = c.generator.id;
        let p: Vec3 = std::array::from_fn(|k| {
            c.generator.position[k] + c.generator.winding.0[k] as f64 - s.time() * boost[k]
        });
        let v: Vec3 = std::array::from_fn(|k| q.velocity[k] - boost[k]);
        let w: Vec3 = std::array::from_fn(|k| s.generator_velocities()[&id][k] - boost[k]);
        let u = &s.cells()[i];
        write!(out, "CELL {}", id.entity())?;
        for x in p
            .into_iter()
            .chain([c.volume, q.density, q.pressure])
            .chain(v)
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(c.centroid_offset)
            .chain(w)
            .chain(u.conserved)
            .chain(u.potential)
            .chain([u.phi])
        {
            if !x.is_finite() {
                return Err("nonfinite adaptive frame".into());
            }
            write!(out, " {x:.17e}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

fn record(out: &mut impl Write, edits: &[CellEdit3]) -> Result<()> {
    let [edit] = edits else {
        return Err("expected one adaptive edit".into());
    };
    let defect = edit.budget.iter().map(|x| x.abs()).fold(0., f64::max);
    writeln!(
        out,
        "EDIT {:?} {} {} {} {:.17e} {defect:.17e} {:.17e}",
        edit.action,
        edit.target.entity(),
        edit.site.id.entity(),
        edit.overlaps.transfers.len(),
        edit.overlaps.relative_residual,
        edit.magnetic_energy_change
    )?;
    for r in &edit.overlaps.transfers {
        writeln!(out, "VOLUME {} {:.17e}", r.owner.entity(), r.volume)?;
    }
    Ok(())
}

fn patch(out: &mut impl Write, run: &mut AdaptiveSteps3, n: usize) -> Result<()> {
    let i = (n / 2 - 1) * (1 + n + n * n);
    let insert = run.adapt_with(1, |c, _, _| {
        if c.generator.id.entity().counter() == i as u64 {
            CellAction3::Split
        } else {
            CellAction3::Keep
        }
    })?;
    record(out, &insert)?;
    snapshot(out, run.synchronized(), [0.; 3])?;
    let remove = run.adapt_with(1, |c, _, _| {
        if c.generator.id == insert[0].site.id {
            CellAction3::Merge
        } else {
            CellAction3::Keep
        }
    })?;
    record(out, &remove)?;
    snapshot(out, run.synchronized(), [0.; 3])
}

fn restore(run: &mut AdaptiveSteps3) -> Result<()> {
    let bytes = run.checkpoint_bytes(b"adapt")?;
    let (copy, tag) = AdaptiveSteps3::from_checkpoint(&bytes)?;
    if tag != b"adapt" || copy.checkpoint_bytes(&tag)? != bytes {
        return Err("adaptive checkpoint mismatch".into());
    }
    *run = copy;
    Ok(())
}

fn execute(n: usize, mode: &str, boost: Vec3) -> Result<()> {
    let mut run = setup(n, mode, boost)?;
    let mut out = BufWriter::new(std::io::stdout().lock());
    snapshot(&mut out, run.synchronized(), boost)?;
    if matches!(mode, "patch" | "field" | "uniform") {
        let cycles = if mode == "patch" { 1 } else { 8 };
        for _ in 0..cycles {
            patch(&mut out, &mut run, n)?;
        }
        out.flush()?;
        return Ok(());
    }
    let mut restarts = 0;
    for window in 0..4 {
        if mode != "fixed" {
            let edits = fixture::edit(&mut run, window)?;
            record(&mut out, &edits)?;
            snapshot(&mut out, run.synchronized(), boost)?;
            if mode == "resume" && window == 2 {
                restore(&mut run)?;
                restarts += 1;
            }
        }
        loop {
            let r = run.advance()?;
            let e = r.event;
            let [a, b, c, d] = e.cells_per_bin;
            let budget = e.budget.into_iter().map(f64::abs).fold(0., f64::max);
            let pending = run.pending_cells();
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
            if mode == "resume" && restarts == 0 && pending > 0 {
                restore(&mut run)?;
                restarts += 1;
            }
            if e.synchronized {
                break;
            }
        }
        snapshot(&mut out, run.synchronized(), boost)?;
    }
    if !run.is_finished() || (mode == "resume" && restarts != 2) {
        return Err("incomplete adaptive case".into());
    }
    out.flush()?;
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [mode, n, chart, threads] = args.as_slice() else {
        return Err(
            "usage: adaptive-mesh patch|field|uniform|mixed|resume|equal|fixed n rest|boost threads".into(),
        );
    };
    let n: usize = n.parse()?;
    if !matches!(
        (mode.as_str(), n),
        ("patch" | "field", 4 | 8) | ("uniform" | "mixed" | "resume" | "equal" | "fixed", 4)
    ) {
        return Err("unsupported validation case".into());
    }
    let boost = match chart.as_str() {
        "rest" => [0.; 3],
        "boost" if !matches!(mode.as_str(), "patch" | "field" | "uniform") => [1., -0.5, 0.25],
        _ => return Err("invalid boost".into()),
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || execute(n, mode, boost))?
}
