//! Compare owner-local dyadic steps against the serial solver, including
//! a weighted redistribution while slower cells have outstanding flux.
#[path = "../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs"]
mod fixture;

use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{
    Result,
    local_steps::{DistributedMovingSteps3, Migration3, MovingSteps3},
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{fmt::Write as _, fs, io::Write, num::NonZeroUsize};

enum Driver<'a> {
    Serial(MovingSteps3),
    Parallel(DistributedMovingSteps3<'a, MpiLayout<'a>>),
}

fn segment(layout: Option<&MpiLayout<'_>>, args: &[String]) -> Result<()> {
    if let Some(l) = layout {
        l.agree(args.join("\0").as_bytes())?;
    }
    let [problem, mode, source, stop, destination] = args else {
        return Err("expected gas|wave|irregular mixed|deep new|PATH pending|end PATH".into());
    };
    if !matches!(problem.as_str(), "gas" | "wave" | "irregular")
        || !matches!(mode.as_str(), "mixed" | "deep")
        || !matches!(stop.as_str(), "pending" | "end")
        || (source != "new" && stop != "end")
    {
        return Err("invalid moving owner case".into());
    }
    let (n, end) = if problem == "irregular" {
        (4, 2_f64.powi(-19))
    } else {
        (8, 1. / 512.)
    };
    let key = format!("moving-owners-v1/{problem}/{mode}/{n}/2");
    let key = key.as_bytes();
    let run = if source == "new" {
        fixture::start(problem, mode, n, end, 2, [0.; 3])?
    } else {
        let (run, meta) = MovingSteps3::from_checkpoint(&fs::read(source)?)?;
        if meta != key || run.pending_cells() == 0 {
            return Err("wrong pending owner checkpoint".into());
        }
        run
    };
    let rank = layout.map_or(0, Layout::rank);
    let mut driver = match layout {
        Some(l) => Driver::Parallel(run.distribute(l)?),
        None => Driver::Serial(run),
    };
    let mut rebalanced = false;
    if source != "new" {
        if let Driver::Parallel(run) = &mut driver {
            let b = run.checkpoint_bytes(key)?;
            let m = run.rebalance()?;
            if b != run.checkpoint_bytes(key)? {
                return Err("migration changed the restarted ledger".into());
            }
            println!(
                "RESUME {rank} {} {} {} {} {}",
                run.local_cells(),
                run.local_pending_cells(),
                m.sent,
                m.received,
                m.sent_pending
            );
        }
        rebalanced = true;
    }
    for step in 1..=32 {
        let (report, finished, bytes) = match &mut driver {
            Driver::Serial(run) => (
                run.advance()?,
                run.is_finished(),
                run.checkpoint_bytes(key)?,
            ),
            Driver::Parallel(run) => (
                run.advance()?,
                run.is_finished(),
                run.checkpoint_bytes(key)?,
            ),
        };
        let e = report.event;
        let budget = e.budget.into_iter().map(f64::abs).fold(0_f64, f64::max);
        if !(e.min_density > 0.
            && e.min_pressure > 0.
            && report.max_gcl <= 1e-12
            && budget <= 1e-10
            && e.projection_residual <= 1e-9
            && e.rejected_trials == 0)
        {
            return Err("moving owner diagnostic gate".into());
        }
        let first = e.committed_cells > 0 && !e.synchronized && !rebalanced;
        let (count, pending, migration) = match &mut driver {
            Driver::Serial(run) => (
                if e.synchronized { 0 } else { n.pow(3) },
                run.pending_cells(),
                Migration3::default(),
            ),
            Driver::Parallel(run) => {
                let mut m = Migration3::default();
                if first {
                    m = run.rebalance()?;
                    if bytes != run.checkpoint_bytes(key)? {
                        return Err("migration changed the pending ledger".into());
                    }
                }
                (run.local_cells(), run.local_pending_cells(), m)
            }
        };
        let sha = mhd_io::digest(&[&bytes]);
        let mut hash = String::with_capacity(64);
        for byte in sha {
            write!(&mut hash, "{byte:02x}")?;
        }
        println!(
            "TICK {rank} {step} {count} {pending} {} {} {} {} {} {} {} {} {} {} {} {} {budget} {} {hash}",
            migration.sent,
            migration.received,
            migration.sent_pending,
            e.time,
            e.tick,
            e.ticks,
            e.committed_cells,
            e.committed_faces,
            e.riemann_solves,
            e.min_density,
            e.min_pressure,
            report.max_gcl,
            e.projection_residual
        );
        if finished || (first && stop == "pending") {
            if finished != (stop == "end") {
                return Err("did not encounter a pending owner checkpoint".into());
            }
            if rank == 0 {
                fs::File::create_new(destination)?.write_all(&bytes)?;
            }
            if let Some(l) = layout {
                l.report_halos();
            }
            return Ok(());
        }
        rebalanced = (rebalanced || first) && !e.synchronized;
    }
    Err("moving owner event limit".into())
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let kind = args.next().ok_or("expected serial or thread count")?;
    let args = args.collect::<Vec<_>>();
    if kind == "serial" {
        return segment(None, &args);
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let threads = kind
        .parse::<NonZeroUsize>()
        .unwrap_or_else(|_| world.abort(2));
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let layout = MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert);
    if let Err(e) = segment(Some(&layout), &args) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}
