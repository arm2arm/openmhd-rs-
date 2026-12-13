//! Resume one of the four accepted short C03 Drift controls on a new rank layout.
//! Each rank reconstructs the initial checkpoint. The two fresh face sweeps
//! per Heun step are distributed. All ranks verify the complete ending state.
use mhd_io::{Decoder, Encoder, digest};
use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{PeriodicMhd3, Result};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{fs, io::Write, num::NonZeroUsize, time::Instant};

const SCHEMA: &str = "openmhd-c03-projected-initial-cartesian-drift-hlld-segment-v1";

fn identity(fixture: &str, motion: &str, end: f64) -> [u8; 32] {
    let mut tag = Encoder::new();
    tag.string(SCHEMA);
    tag.string(fixture);
    tag.u64(8);
    tag.string(motion);
    tag.float(end);
    tag.u64(4);
    tag.boolean(false);
    tag.bytes(&[]);
    digest(&[&tag.finish()])
}

fn resume(layout: &MpiLayout<'_>, args: &[String]) -> Result<()> {
    layout.agree(args.join("\0").as_bytes())?;
    let [problem, motion, src, count, dst] = args else {
        return Err("expected vortex|blast fixed|rigid-rest INPUT STEPS OUTPUT".into());
    };
    let (fixture, end) = match problem.as_str() {
        "vortex" => ("periodic-orszag-tang-v1", 1. / 512.),
        "blast" => ("periodic-blast-v1", 1. / 8192.),
        _ => return Err("unsupported short problem".into()),
    };
    let key = identity(fixture, motion, end);
    let bytes = fs::read(src)?;
    layout.agree(&bytes)?;
    let (mut sim, meta) = PeriodicMhd3::from_checkpoint(&bytes)?;
    let mut reader = Decoder::new(&meta);
    if !matches!(motion.as_str(), "fixed" | "rigid-rest")
        || reader.string()? != SCHEMA
        || reader.bytes()? != key
    {
        return Err("wrong Drift checkpoint identity".into());
    }
    let first = reader.usize()?;
    let last = first
        .checked_add(count.parse()?)
        .ok_or("step count overflow")?;
    let dt = end / 4.;
    if first == 0
        || first >= last
        || last > 4
        || sim.time() != reader.float()?
        || sim.time() != first as f64 * dt
        || sim.cells().len() != 512
    {
        return Err("wrong checkpoint time, mesh or step range".into());
    }
    reader.finish()?;
    let mut minimum = f64::INFINITY;
    let mut residual = 0_f64;
    let mut solves = 0;
    let start = Instant::now();
    for _ in first..last {
        let report = sim.step_with_distributed_faces(dt, layout)?;
        solves += report.riemann_solves;
        for stage in [&report.predictor, &report.corrector] {
            if !(stage.min_density > 0.
                && stage.min_pressure > 0.
                && stage.solve.true_residual <= 1e-9
                && stage.max_gcl_residual <= 1e-12
                && stage.max_relative_sweep_correction <= 1e-12
                && stage.exchanges.len() == 3 * 512)
            {
                return Err("invalid stage in MPI Drift step".into());
            }
            minimum = minimum.min(stage.min_pressure);
            residual = residual.max(stage.solve.true_residual);
        }
    }
    let elapsed = start.elapsed().as_secs_f64();
    let mut meta = Encoder::new();
    meta.string(SCHEMA);
    meta.bytes(&key);
    meta.usize(last);
    meta.float(sim.time());
    let checkpoint = sim.checkpoint_bytes(&meta.finish())?;
    layout.agree(&checkpoint)?;
    if layout.rank() == 0 {
        fs::File::create_new(dst)?.write_all(&checkpoint)?;
    }
    println!(
        "DRIFT {} {} {} {} {} {} {} {} {} {} {}",
        layout.rank(),
        layout.ranks(),
        first,
        last,
        layout.work.get(),
        layout.bytes_received.get(),
        layout.exchange_seconds.get(),
        elapsed,
        minimum,
        residual,
        solves
    );
    Ok(())
}

// Checkpoints seal the executable digest. The reference mode must run
// the serial driver inside this very executable, before initializing MPI.
#[path = "../../../crates/mhd-vector-pot/examples/m2c-c03-initial.rs"]
mod reference;

fn main() -> Result<()> {
    if std::env::args().nth(1).as_deref() == Some("--projected-initial-v1") {
        return reference::main();
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let mut args = std::env::args().skip(1);
    let threads = args
        .next()
        .and_then(|s| s.parse::<NonZeroUsize>().ok())
        .unwrap_or_else(|| world.abort(2));
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let layout = MpiLayout::new(&world, team, false).with_curve(Curve::PeanoHilbert);
    if let Err(e) = resume(&layout, &args.collect::<Vec<_>>()) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}
