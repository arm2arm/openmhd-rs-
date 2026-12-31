//! Three-process version of the dark ID seam and restart control.
//! Run in a new directory. See gas-box/arepo/history/ids/mpi/TIES.md.
#[path = "../../../crates/galaxy-sim/tests/cosmic_ids.rs"]
#[allow(dead_code)]
mod fixture;

use mpi::{Threading, traits::*};
use std::path::Path;

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled || world.size() != 3 {
        eprintln!("requires three MPI ranks and funneled threads");
        world.abort(2);
    }
    let folder = Path::new("reorder");
    if world.rank() == 0 && std::fs::create_dir(folder).is_err() {
        eprintln!("cannot create a new reorder directory");
        world.abort(2);
    }
    world.barrier();
    let result = openmhd_mpi::peers::run_here(&world, || {
        std::panic::catch_unwind(|| fixture::reorder(folder))
    });
    if result.is_err() {
        world.abort(1);
    }
    println!("rank {} checked two permutations", world.rank());
}
