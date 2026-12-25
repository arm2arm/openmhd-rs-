//! Times of the messages between processes: a sum over all, a table of all, and rows
//! for the nearest ranks. Each is timed on the thread that calls MPI and through the
//! peers that the programs use, alone and between short pieces of work.
use mhd_parallel::peers::{Peers, current, share};
use mpi::{Threading, collective::SystemOperation, traits::*};
use std::{hint::black_box, sync::Arc, time::Instant};

const CALLS: usize = 200;
/// Words that each process adds to the table, about those of the volume solver.
const TABLE: usize = 44;
/// Words for each of the nearest ranks, and the number of these on each side.
const ROW: usize = 300;
const NEAR: usize = 7;

/// About `micros` microseconds of work that needs the core only.
fn work(rounds: usize) -> f64 {
    (0..rounds).fold(0.5, |x: f64, _| black_box(x * 0.999 + 0.1))
}

fn report(name: &str, rounds: usize, mut call: impl FnMut()) -> (String, f64) {
    call();
    let start = Instant::now();
    for _ in 0..CALLS {
        black_box(work(rounds));
        call();
    }
    let each = 1e6 * start.elapsed().as_secs_f64() / CALLS as f64;
    let alone = Instant::now();
    for _ in 0..CALLS {
        black_box(work(rounds));
    }
    let own = 1e6 * alone.elapsed().as_secs_f64() / CALLS as f64;
    (format!("{name:30} work {own:6.0} us"), each - own)
}

fn through(peers: &Arc<dyn Peers>, rounds: usize) -> Vec<(String, f64)> {
    let (rank, size) = (peers.rank(), peers.size());
    let table = vec![1.0; TABLE];
    let near: Vec<usize> = (1..=NEAR)
        .flat_map(|k| [(rank + k) % size, (rank + size - k % size) % size])
        .filter(|&r| r != rank)
        .collect();
    let (mut out, mut counts) = (vec![Vec::new(); size], vec![0; size]);
    for r in near {
        out[r] = vec![1.0; ROW];
        counts[r] = ROW;
    }
    // As in a transposition of a grid of 256³ complex numbers.
    let part = (2 << 24) / size / size;
    let counts_all: Vec<_> = (0..size)
        .map(|r| if r == rank { 0 } else { part })
        .collect();
    let all: Vec<_> = counts_all.iter().map(|&n| vec![1.0; n]).collect();
    vec![
        report("peers transpose", rounds, || {
            peers.exchange(all.clone(), &counts_all).expect("rows");
        }),
        report("peers sum", rounds, || {
            peers.sum(&mut [1]).expect("sum");
        }),
        report("peers table", rounds, || {
            share(&**peers, table.clone()).expect("table");
        }),
        report("peers rows", rounds, || {
            peers.exchange(out.clone(), &counts).expect("rows");
        }),
    ]
}

fn main() {
    let (universe, _) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    let size = world.size() as usize;
    // The peers can start only once.
    let all = openmhd_mpi::peers::run_here(&world, || {
        let mut all = Vec::new();
        for rounds in [0, 100_000] {
            all.push(report("mpi sum", rounds, || {
                world.all_reduce_into(&1_i64, &mut 0_i64, SystemOperation::sum());
            }));
            let (own, mut found) = (vec![1.0; TABLE], vec![0.0; TABLE * size]);
            all.push(report("mpi table", rounds, || {
                world.all_gather_into(&own[..], &mut found[..]);
            }));
            let part = (2 << 24) / size / size;
            let (own, mut found) = (vec![1.0; part * size], vec![0.0; part * size]);
            all.push(report("mpi transpose", rounds, || {
                world.all_to_all_into(&own[..], &mut found[..]);
            }));
            all.extend(through(&current().expect("peers"), rounds));
        }
        all
    });
    for (name, micros) in all {
        let mut most = 0.0;
        world.all_reduce_into(&micros, &mut most, SystemOperation::max());
        if world.rank() == 0 {
            println!("{size:5} ranks, {name}, at most {most:8.1} us for a call");
        }
    }
}
