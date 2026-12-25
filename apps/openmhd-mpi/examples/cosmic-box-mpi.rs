//! The box of gas and dark matter of `cosmic-box` with the work shared by all ranks.
//!
//! Arguments and results are those of `cosmic-box`. Every rank holds its own
//! cells and particles with copies of their neighbours, and writes its own part
//! of the files. See benchmarks/cosmology/gas-box-ranks.
#[path = "../../../crates/galaxy-sim/examples/cosmic-box.rs"]
#[allow(dead_code)]
mod cosmic_box;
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
        std::panic::catch_unwind(|| cosmic_box::run(&args).map_err(|e| e.to_string()))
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
