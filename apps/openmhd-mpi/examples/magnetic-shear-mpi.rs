//! Rank-shared magnetic face solves. Run with the arguments of magnetic-shear.
#[path = "../../../crates/mhd-vector-pot/examples/magnetic-shear.rs"]
#[allow(dead_code)]
mod shear;
use mpi::{Threading, traits::*};

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        eprintln!("MPI does not support calls from a threaded process");
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let result = openmhd_mpi::peers::run(&world, || std::panic::catch_unwind(|| shear::run(&args)));
    match result {
        Ok(Ok(())) => {}
        Ok(Err(error)) => {
            eprintln!("rank {}: {error}", world.rank());
            world.abort(1);
        }
        Err(_) => world.abort(1),
    }
}
