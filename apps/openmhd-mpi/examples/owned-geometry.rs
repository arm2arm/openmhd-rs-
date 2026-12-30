//! Standalone C02 initial geometry check. Run once with one process to
//! create the reference, then with two and three processes to verify it.
#[path = "../../../crates/moving-mesh/tests/data/c02_owned.rs"]
mod c02;
use mpi::{Threading, traits::*};
use std::fs::File;

fn check(path: &str) -> Result<(), Box<dyn std::error::Error>> {
    let peers = mhd_parallel::peers::current().unwrap();
    let (rank, size) = (peers.rank(), peers.size());
    match size {
        1 => c02::reference(&mut File::create_new(path)?)?,
        2 | 3 => {
            let mesh = c02::verify(peers, &mut File::open(path)?)?;
            let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
            let peak = status
                .lines()
                .find(|line| line.starts_with("VmHWM:"))
                .unwrap_or("RSS unavailable");
            println!(
                "GEOMETRY ranks={size} rank={rank} {:?} {peak}",
                mesh.stats()
            );
        }
        _ => return Err("expected 1, 2 or 3 processes".into()),
    }
    Ok(())
}

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2)
    }
    let path = std::env::args().nth(1).expect("reference file");
    let result = openmhd_mpi::peers::run_divided(&world, || {
        mhd_parallel::with_threads(2, || check(&path).map_err(|e| e.to_string())).and_then(|r| r)
    });
    if let Err(e) = result {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
}
