//! The gravitational wave on cells that split and merge, shared by all ranks.
//! Arguments are those of `jeans-refinement`, and rank 0 prints its output.
//! With `mixed`, ranks hand cells over inside their steps. See
//! benchmarks/m4/jeans-refinement.
#[path = "../../../crates/cosmology/examples/jeans-refinement.rs"]
#[allow(dead_code)]
mod wave;
use mpi::{Threading, traits::*};

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        eprintln!("MPI does not support calls from a threaded process");
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let result = openmhd_mpi::peers::run(&world, || {
        std::panic::catch_unwind(|| wave::run(&args).map_err(|e| e.to_string()))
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
