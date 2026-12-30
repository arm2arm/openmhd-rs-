//! The box of gas and dark matter of `cosmic-box` with the work shared by all ranks.
//!
//! Arguments and results are those of `cosmic-box`. Every rank holds its own
//! cells and particles with copies of their neighbours, and writes its own part
//! of the files. See benchmarks/cosmology/gas-box-ranks. Thermal and wind
//! stars-zero-uv runs use distributed restart and per-rank birth histories.
//! See benchmarks/cosmology/source-driver-mpi for examples.
//! Prefix the normal arguments with `--mpi-profile` to print one
//! inclusive report per rank. Use `--mpi-profile-counted` instead to
//! partition by counted gravity work throughout the profiled run.
//! `--mpi-profile-single-pass` uses counted work and skips the provisional
//! walk when the particle catalogue has no previous work estimates.
//! See benchmarks/cosmology/source-profile.
#[path = "../../../crates/galaxy-sim/examples/cosmic-box.rs"]
#[allow(dead_code)]
mod cosmic_box;
use cosmology::TreePmBalance;
use mhd_parallel::peers::{current, profile};
use mpi::{Threading, collective::SystemOperation, traits::*};

/// All ranks reach this collective after the timed driver. The smallest
/// world rank names the domain even under cyclic placement. Shared-memory
/// support alone gives no information about the physical host name.
fn domain_report(world: &impl Communicator) {
    let rank = world.rank();
    let local = world.split_shared(rank);
    let mut leader = rank;
    local.process_at_rank(0).broadcast_into(&mut leader);
    println!(
        "MPI_DOMAIN {rank} {} {leader} {} {}",
        world.size(),
        local.rank(),
        local.size()
    );
}

fn profile_report(rank: i32, report: profile::Report) {
    // Linux VmHWM covers this whole process including initialization.
    // Zero means unavailable. Do not infer this from periodic RSS samples.
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let peak = status
        .lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .and_then(|s| s.split_whitespace().next()?.parse::<u64>().ok())
        .unwrap_or_default()
        * 1024;
    println!("MPI_PEAK {rank} {peak}");
    println!("MPI_TEAM {rank} {}", mhd_parallel::team_size());
    let rows = std::iter::once(("all", report.total)).chain(report.phases);
    for (name, row) in rows {
        println!(
            "MPI_PHASE {rank} {} {} {} {} {} {} {} {name}",
            row.invocations,
            row.elapsed.as_nanos(),
            row.calls,
            row.communication.as_nanos(),
            row.sent,
            row.received,
            row.reduced
        );
    }
}

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        eprintln!("MPI does not support calls from a threaded process");
        world.abort(2);
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    let (measure, args) = match args.split_first() {
        Some((flag, rest)) if flag == "--mpi-profile" => (Some(TreePmBalance::Measured), rest),
        Some((flag, rest)) if flag == "--mpi-profile-counted" => {
            (Some(TreePmBalance::Counted), rest)
        }
        Some((flag, rest)) if flag == "--mpi-profile-single-pass" => {
            (Some(TreePmBalance::CountedSinglePass), rest)
        }
        _ => (None, args.as_slice()),
    };
    // A mixed command line would strand some ranks in split_shared.
    // Vote once before any rank can open or append an output file.
    let flag = match measure {
        None => 1_i32,
        Some(TreePmBalance::Measured) => 2,
        Some(TreePmBalance::Counted) => 4,
        Some(TreePmBalance::CountedSinglePass) => 8,
    };
    let mut flags = 0_i32;
    world.all_reduce_into(&flag, &mut flags, SystemOperation::bitwise_or());
    if flags != flag {
        eprintln!("MPI ranks requested different profiling modes");
        world.abort(2);
    }
    let result = openmhd_mpi::peers::run_here(&world, || {
        let run = || cosmic_box::run(args).map_err(|e| e.to_string());
        std::panic::catch_unwind(|| {
            if let Some(balance) = measure {
                let (out, report) =
                    balance.scope(|| profile::measure(current().expect("MPI peers"), run));
                println!("MPI_BALANCE {} {balance:?}", world.rank());
                profile_report(world.rank(), report);
                out
            } else {
                run()
            }
        })
    });
    // One rank alone cannot continue, so stop all of them.
    match result {
        Ok(Ok(())) => {
            if measure.is_some() {
                domain_report(&world);
            }
            if args.first().is_some_and(|s| s == "stars-zero-uv") {
                println!(
                    "SOURCE rank={} size={} pid={}",
                    world.rank(),
                    world.size(),
                    std::process::id()
                );
            }
        }
        Ok(Err(error)) => {
            eprintln!("rank {}: {error}", world.rank());
            world.abort(1);
        }
        Err(_) => world.abort(1),
    }
}
