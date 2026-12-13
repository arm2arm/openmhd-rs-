//! Short periodic face-birth, face-retirement and mixed-clock controls.
#[path = "topology_clocks/fixture.rs"]
mod fixture;
use fixture::{Audit, H, LIMITS, start};
use mhd_vector_pot::{
    moving3::{
        event::{EventRefinementReport3, EventStep3},
        local_steps::{AdaptiveSteps3, MovingAdvance3, MovingSteps3},
        *,
    },
    operators3::independent_divergence,
};
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
const TAG: &[u8] = b"event clocks v1";

/// At the event boundary insert one child. Resume a second copy from an
/// actual pending checkpoint and require equal edits and final native bytes.
fn follow_event(solver: MovingSteps3) -> Result<AdaptiveSteps3> {
    let mut run = AdaptiveSteps3::new(solver, 8, 17)?;
    let target = run.synchronized().geometry().cells()[13].generator.id;
    let split = run.adapt_with(1, |c, _, _| {
        if c.generator.id == target {
            CellAction3::Split
        } else {
            CellAction3::Keep
        }
    })?;
    let [insert] = split.as_slice() else {
        return Err("missing child".into());
    };
    if run.synchronized().cells().len() != 28 || insert.action != CellAction3::Split {
        return Err("incorrect insertion".into());
    }
    // The first half tick samples the fastest face midpoints. The next
    // tick posts them, leaving their slow neighbours with real transfers.
    let mid = run.advance()?;
    if mid.event.committed_faces != 0 || run.pending_cells() != 0 || run.is_synchronized() {
        return Err("unexpected commit at the first face midpoint".into());
    }
    let fast = run.advance()?;
    let pending = run.pending_cells();
    if pending == 0 || fast.event.committed_mixed_faces == 0 || run.is_synchronized() {
        return Err("no pending gas after insertion".into());
    }
    let checkpoint = run.checkpoint_bytes(TAG)?;
    let (mut restart, tag) = AdaptiveSteps3::from_checkpoint(&checkpoint)?;
    if tag != TAG || restart.checkpoint_bytes(TAG)? != checkpoint {
        return Err("pending checkpoint mismatch".into());
    }
    while !run.is_finished() {
        if run.advance()? != restart.advance()? {
            return Err("pending continuation mismatch".into());
        }
    }
    let retire = |trial: &mut AdaptiveSteps3| {
        trial.adapt_with(1, |c, _, _| {
            if c.generator.id == insert.site.id {
                CellAction3::Merge
            } else {
                CellAction3::Keep
            }
        })
    };
    let merge = retire(&mut run)?;
    let [remove] = merge.as_slice() else {
        return Err("missing retirement".into());
    };
    if !restart.is_finished()
        || !run.is_synchronized()
        || run.synchronized().time() != 2. * H
        || run.synchronized().cells().len() != 27
        || remove.action != CellAction3::Merge
        || remove.site.id != insert.site.id
        || merge != retire(&mut restart)?
        || run.checkpoint_bytes(TAG)? != restart.checkpoint_bytes(TAG)?
    {
        return Err("adaptive event continuation failed".into());
    }
    let worst = |edit: &CellEdit3| edit.budget.map(f64::abs).into_iter().fold(0., f64::max);
    println!(
        "EDIT {pending} {:.12e} {:.12e} {:.12e} {:.12e}",
        worst(insert),
        worst(remove),
        insert.magnetic_energy_change,
        remove.magnetic_energy_change
    );
    Ok(run)
}

fn run(path: &str, field: &str, chart: &str) -> Result<()> {
    let boost = match chart {
        "rest" | "sync" => [0.; 3],
        "boost" => [0.25, -0.125, 0.0625],
        _ => return Err("unknown frame".into()),
    };
    if !matches!(field, "uniform" | "wave") {
        return Err("unknown field".into());
    }
    let sync = chart == "sync";
    let mut solver = start(path, field, boost)?;
    let parent = solver.checkpoint_bytes(TAG)?;
    let mut audits: [Audit; 3] = std::array::from_fn(|_| {
        Audit::new(
            solver
                .synchronized()
                .cells()
                .iter()
                .map(|c| c.conserved)
                .collect(),
        )
    });
    let histories = std::cell::RefCell::new(&mut audits);
    let record = |level: u8, step: &EventStep3, state: &PeriodicMhd3| {
        if step.clocks.is_none() != sync {
            return Err("unexpected time integrator".into());
        }
        histories.borrow_mut()[usize::from(level - 8)].observe(
            step,
            state,
            field == "uniform",
            boost,
        )
    };
    let review = |r: &EventRefinementReport3, s: &PeriodicMhd3| -> Result<()> {
        if !r.within_candidate_tolerance || s.time() != H {
            return Err("invalid terminal state".into());
        }
        for (i, a) in histories.borrow().iter().enumerate() {
            if a.intervals != r.branches[i].intervals
                || a.max_uniform > 1e-10
                || a.pending.iter().any(|p| *p != [0.; 5])
                || (sync && (a.mixed != 0 || a.commits != a.intervals * 27 || a.deferred != 0))
                || (!sync
                    && (a.mixed == 0
                        || a.commits >= a.intervals * 27
                        || (path != "smooth" && a.deferred == 0)))
                || (path != "smooth" && path != "death" && a.births == 0)
                || (path != "smooth" && path != "birth" && a.deaths == 0)
                || (!sync
                    && matches!(path, "offset" | "fluid" | "lloyd" | "jitter" | "chain")
                    && a.deferred_contacts == 0)
            {
                return Err(format!(
                    "coverage level {} births={} deaths={} deferred={} contacts={} uniform={}",
                    i + 8,
                    a.births,
                    a.deaths,
                    a.deferred,
                    a.deferred_contacts,
                    a.max_uniform
                )
                .into());
            }
        }
        Ok(())
    };
    let result = if sync {
        solver.advance_reviewed_event(H, LIMITS, record, review)
    } else if path == "smooth" {
        solver.advance_reviewed_local_event(H, LIMITS, record, review)
    } else {
        solver
            .advance_resolving_events(LIMITS, record, review)
            .and_then(|outcome| match outcome {
                MovingAdvance3::Topology(report) => Ok(*report),
                MovingAdvance3::Tick(_) => Err("topology test followed the ordinary path".into()),
            })
    };
    if result.is_err() {
        assert_eq!(parent, solver.checkpoint_bytes(TAG)?);
    }
    let report = result?;
    for (i, a) in audits.iter().enumerate() {
        println!(
            "BRANCH {} {} {} {} {} {} {} {:.12e} {:.12e} {:.12e}",
            i + 8,
            a.intervals,
            a.births,
            a.deaths,
            a.commits,
            a.mixed,
            a.deferred,
            a.max_error,
            a.max_uniform,
            report.branches[i].max_gcl_residual
        );
        println!("CONTACTS {} {}", i + 8, a.deferred_contacts);
    }
    for pair in report.pairs {
        println!(
            "PAIR {:.12e} {:.12e} {:.12e}",
            pair.exchange.signed.into_iter().fold(0., f64::max),
            pair.endpoint.gas_max.into_iter().fold(0., f64::max),
            pair.endpoint.field_vector_max
        );
    }
    let bytes = solver.checkpoint_bytes(TAG)?;
    let (resume, tag) = MovingSteps3::from_checkpoint(&bytes)?;
    if solver.is_finished() != (path != "chain")
        || resume.is_finished() != solver.is_finished()
        || tag != TAG
        || resume.checkpoint_bytes(TAG)? != bytes
    {
        return Err("synchronized event restart differs".into());
    }
    let continued;
    let s = if path == "chain" {
        continued = follow_event(solver)?;
        continued.synchronized()
    } else {
        solver.synchronized()
    };
    let mesh = OperatorMesh3::from_validated(s.geometry())?;
    let fits = (0..27)
        .map(|i| mesh.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&mesh, s.field(), &fits)?;
    for (i, q) in s.primitives().iter().enumerate() {
        print!("CELL {i}");
        for v in [q.density, q.pressure]
            .into_iter()
            .chain((0..3).map(|k| q.velocity[k] - boost[k]))
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(s.cells()[i].potential)
            .chain([s.cells()[i].phi])
        {
            if !v.is_finite() {
                return Err("nonfinite endpoint".into());
            }
            print!(" {v:.17e}");
        }
        println!();
    }
    println!("PASS {path} {field} {chart}");
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [path, field, chart, threads] = args.as_slice() else {
        return Err("expected path field chart threads".into());
    };
    moving_mesh::parallel::with_threads(threads.parse()?, || run(path, field, chart))?
}
