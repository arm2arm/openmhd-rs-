//! One rank-owned TreePM trajectory: Peano–Hilbert domains, local octrees
//! and FFT slabs. See benchmarks/cosmology/treepm/distributed.
#[path = "../../../crates/cosmology/examples/treepm_box/mod.rs"]
mod treepm_box;
use mhd_parallel::{RankTeam, layout::Layout};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, process::ExitCode, time::Instant};

fn main() -> ExitCode {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (threads, rest) = match args.as_slice() {
        [flag, n, rest @ ..] if flag == "--threads" => (
            n.parse::<NonZeroUsize>().unwrap_or_else(|_| world.abort(2)),
            rest,
        ),
        _ => (NonZeroUsize::MIN, &args[..]),
    };
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let l = MpiLayout::new(&world, team, false);
    let start = Instant::now();
    if let Err(e) = l
        .agree(&threads.get().to_le_bytes())
        .and_then(|_| treepm_box::run(&l, rest).map_err(|e| e.to_string()))
    {
        if world.rank() == 0 {
            eprintln!("treepm-box-mpi rejected: {e}");
        }
        return ExitCode::FAILURE;
    }
    eprintln!(
        "treepm-complete rank={} ranks={} workers={threads} received={} elapsed_s={:.9}",
        world.rank(),
        world.size(),
        l.bytes_received.get(),
        start.elapsed().as_secs_f64()
    );
    ExitCode::SUCCESS
}
