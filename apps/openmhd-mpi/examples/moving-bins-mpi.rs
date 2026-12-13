//! Compare complete moving checkpoints, including a restart with pending
//! fluxes, across MPI layouts. Use the same executable for the serial run.
#[path = "../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs"]
mod fixture;
use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{Result, local_steps::MovingSteps3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{fs, io::Write, num::NonZeroUsize};

fn segment(layout: Option<&MpiLayout<'_>>, args: &[String]) -> Result<()> {
    if let Some(l) = layout {
        l.agree(args.join("\0").as_bytes())?;
    }
    let [problem, mode, source, stop, destination] = args else {
        return Err("expected gas|wave equal|mixed new|PATH pending|end PATH".into());
    };
    if !matches!(problem.as_str(), "gas" | "wave")
        || !matches!(mode.as_str(), "equal" | "mixed")
        || !matches!(stop.as_str(), "pending" | "end")
    {
        return Err("unknown moving MPI segment".into());
    }
    let key = format!("moving-mpi-v1/{problem}/{mode}/8/2");
    let mut run = if source == "new" {
        fixture::start(problem, mode, 8, 1. / 512., 2, [0.; 3])?
    } else {
        let bytes = fs::read(source)?;
        let (run, meta) = MovingSteps3::from_checkpoint(&bytes)?;
        if meta != key.as_bytes() || run.pending_cells() == 0 {
            return Err("wrong moving restart".into());
        }
        run
    };
    let mut events = 0;
    let mut min_pressure = f64::INFINITY;
    let mut max_gcl = 0_f64;
    let mut max_budget = 0_f64;
    let mut solves = 0;
    while !run.is_finished() {
        let r = if let Some(l) = layout {
            run.advance_with_distributed_faces(l)?
        } else {
            run.advance()?
        };
        let e = r.event;
        events += 1;
        min_pressure = min_pressure.min(e.min_pressure);
        max_gcl = max_gcl.max(r.max_gcl);
        max_budget = e
            .budget
            .into_iter()
            .map(f64::abs)
            .fold(max_budget, f64::max);
        solves += e.riemann_solves;
        if !(e.min_density > 0.
            && e.min_pressure > 0.
            && r.max_gcl <= 1e-12
            && max_budget <= 1e-10
            && e.projection_residual <= 1e-9
            && events <= 8)
        {
            return Err("moving MPI diagnostic gate".into());
        }
        if stop == "pending" && run.pending_cells() > 0 {
            break;
        }
    }
    if events == 0
        || (stop == "pending") != (run.pending_cells() > 0)
        || (stop == "end") != run.is_finished()
    {
        return Err("moving segment did not reach requested stop".into());
    }
    let bytes = run.checkpoint_bytes(key.as_bytes())?;
    if let Some(l) = layout {
        l.agree(&bytes)?;
    }
    let rank = layout.map_or(0, |l| l.rank());
    if rank == 0 {
        fs::File::create_new(destination)?.write_all(&bytes)?;
    }
    if let Some(l) = layout {
        println!(
            "MOVING {rank} {} {events} {} {} {} {min_pressure} {max_gcl} {max_budget} {solves}",
            l.ranks(),
            l.work.get(),
            l.bytes_received.get(),
            run.pending_cells()
        );
    }
    Ok(())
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
    let layout = MpiLayout::new(&world, team, false).with_curve(Curve::PeanoHilbert);
    if let Err(e) = segment(Some(&layout), &args) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}
