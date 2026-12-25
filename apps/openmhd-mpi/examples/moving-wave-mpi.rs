//! The moving wave ladder with its projection solve shared by all ranks.
//! Arguments and output are those of `moving-wave-ladder`. Every rank prints
//! the same results, and rank 0 writes the checkpoints. A rank keeps only the
//! polygons of its own cells. See benchmarks/m2/shared-solve and
//! benchmarks/m3/own-faces.
#[path = "../../../crates/mhd-vector-pot/examples/moving-wave-ladder.rs"]
#[allow(dead_code)]
mod ladder;
use mpi::{Threading, traits::*};

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        eprintln!("MPI does not support calls from a threaded process");
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    println!("RANK {} {}", world.rank(), world.size());
    let result = openmhd_mpi::peers::run_divided(&world, || {
        std::panic::catch_unwind(|| ladder::run(&args).map_err(|e| e.to_string()))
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
