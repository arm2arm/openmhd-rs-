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
    #[cfg(feature = "wave-profile")]
    if std::env::var_os("OPENMHD_WAVE_PROFILE").is_some() {
        let physics = args.join(" ");
        if !matches!(args.len(), 10)
            || !matches!(args[1].as_str(), "16" | "64" | "128")
            || physics
                != format!(
                    "standing {} jitter sampled reuse 128 3 1 {} {}",
                    args[1], args[8], args[9]
                )
        {
            eprintln!("wave profile requires the registered first reuse interval");
            world.abort(2);
        }
        mhd_parallel::profile::start(world.rank() as usize, world.size() as usize);
    }
    let result = openmhd_mpi::peers::run_divided(&world, || {
        std::panic::catch_unwind(|| ladder::run(&args).map_err(|e| e.to_string()))
    });
    // One rank alone cannot continue, so stop all of them.
    match result {
        Ok(Ok(())) => {
            #[cfg(feature = "wave-profile")]
            mhd_parallel::profile::finish();
        }
        Ok(Err(error)) => {
            eprintln!("rank {}: {error}", world.rank());
            world.abort(1);
        }
        Err(_) => world.abort(1),
    }
}
