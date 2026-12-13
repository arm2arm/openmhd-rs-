//! Two-dimensional gas pilot with rank-owned Voronoi clipping and Riemann solves.
//! The PM grid, area correction, remap and final assembled state remain replicated.
#[path = "../../../crates/cosmology/examples/planar_gas/mod.rs"]
mod planar_gas;

use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, time::Instant};

fn main() {
    let (universe, support) =
        mpi::initialize_with_threading(Threading::Funneled).expect("MPI initialization");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let Some((threads, rest)) = args
        .split_first()
        .and_then(|(n, rest)| n.parse::<NonZeroUsize>().ok().map(|t| (t, rest)))
    else {
        eprintln!("expected THREADS [--reference] PROFILE SIDE CAP IC EPOCHS");
        world.abort(2);
    };
    let team = RankTeam::new(threads).unwrap_or_else(|error| {
        eprintln!("{error}");
        world.abort(2)
    });
    let layout = MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert);
    let start = Instant::now();
    let result = layout.agree(args.join("\0").as_bytes()).and_then(|()| {
        if rest.first().is_some_and(|s| s == "--reference") {
            if world.size() != 1 {
                return Err("serial reference requires one rank".into());
            }
            planar_gas::run(&rest[1..], None, true)
        } else {
            planar_gas::run(rest, Some(&layout), world.rank() == 0)
        }
    });
    if let Err(error) = result {
        eprintln!("rank {}: {error}", world.rank());
        world.abort(1);
    }
    eprintln!(
        "gas-mpi rank={} ranks={} threads={} work={} received={} exchange={:.9} wall={:.9}",
        world.rank(),
        world.size(),
        threads,
        layout.work.get(),
        layout.bytes_received.get(),
        layout.exchange_seconds.get(),
        start.elapsed().as_secs_f64()
    );
}
