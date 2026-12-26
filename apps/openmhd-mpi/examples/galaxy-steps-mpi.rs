//! The timed steps of `galaxy-steps` with the work shared by all ranks.
//!
//! Arguments and results are those of `galaxy-steps`. Each rank moves its own part of the gas and
//! the particles, and all ranks print their times. See benchmarks/galaxy/node-scaling.
#[path = "../../../crates/galaxy-sim/examples/galaxy-steps.rs"]
#[allow(dead_code)]
mod galaxy_steps;
use mpi::{Threading, traits::*};

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        eprintln!("MPI does not support calls from a threaded process");
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let result = openmhd_mpi::peers::run_here(&world, || {
        std::panic::catch_unwind(|| galaxy_steps::run(&args).map_err(|e| e.to_string()))
    });
    // One rank alone cannot continue, so stop all of them.
    match result {
        Ok(Ok(())) => {}
        Ok(Err(error)) => {
            eprintln!("rank {}: {error}", world.rank());
            world.abort(1);
        }
        Err(_) => world.abort(1),
    }
}
