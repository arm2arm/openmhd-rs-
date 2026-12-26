//! Short wind accounting and rank-changing restart control. Run with
//! `mpiexec -n R galaxy-wind-check END_STEP OUTPUT [INPUT]`. Compare the
//! output bytes to an uninterrupted run of the same executable.
//!
//! The deliberately large loading makes kicks affordable in several short
//! steps. The weak gravity and walls isolate the source budget. Each side
//! has 13 cells so that all three ranks can own gas. No magnetic field.

use galaxy_sim::{
    gas::{Gas, Motion, Primitive},
    system::{ENERGY, LENGTH, MASS, Settings, Stars, System, wind::Wind},
    vector::norm,
    voronoi::Domain,
};
use mpi::{Threading, traits::*};
use sha2::{Digest, Sha256};
use std::{error::Error, fs, path::Path};

fn initial(stars: Stars) -> Result<System, Box<dyn Error>> {
    let n: usize = 13;
    let rho = 10.0 * stars.threshold() * LENGTH.powi(3) / MASS;
    let sites = (0..n.pow(3))
        .map(|i| [i % n, i / n % n, i / (n * n)].map(|k| k as f64 + 0.5))
        .collect();
    let gamma = 5.0 / 3.0;
    let mut gas = Gas::new(
        Domain::cube(n as f64, false),
        gamma,
        Motion::Flow,
        sites,
        |_| Primitive {
            density: rho,
            velocity: [0.0; 3],
            pressure: (gamma - 1.0) * rho * 6000.0,
            tracers: [0.001, 0.5, 0.0, 0.0],
        },
    )?;
    gas.floor = stars.floor();
    let settings = Settings {
        gravity: 1e-15,
        softening: 0.1,
        opening: 0.5,
        lanes: 8,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 1e-4,
        cell_mass: 0.0,
        largest_volume: 100.0,
    };
    Ok(System::new(settings, Some(stars), gas, Vec::new())?)
}

fn run(rank: i32) -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args().skip(1);
    let end: u64 = args.next().ok_or("missing step")?.parse()?;
    let output = args.next().ok_or("missing output")?;
    let wind = Wind::new(0.1, 1e4)?;
    let stars = Stars::with_wind([7; 32], 1.0, Some(wind))?;
    let mut state = if let Some(input) = args.next() {
        let bytes = fs::read(input)?;
        let restored = System::from_bytes(&bytes, Some(stars))?;
        if restored.to_bytes() != bytes {
            return Err("restart changed state".into());
        }
        restored
    } else {
        initial(stars)?
    };
    if end <= state.steps || args.next().is_some() {
        return Err("expected a future end step, output and optional input".into());
    }
    loop {
        state.unite()?;
        let bytes = state.to_bytes();
        let digest = Sha256::digest(&bytes);
        if !mhd_parallel::peers::alike(&digest.iter().map(|&x| f64::from(x)).collect::<Vec<_>>()) {
            return Err("ranks disagree on the checkpoint".into());
        }
        if rank == 0 {
            let t = state.totals();
            let b = state.wind_budget().ok_or("missing wind")?;
            let l = state.ledger;
            println!(
                "ROW {} {digest:x} {} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {}",
                state.steps,
                b.launched.events,
                b.launched.launched_kg,
                b.credited_j,
                b.pending_j,
                b.launched.spent_j,
                l.expected * MASS,
                l.drawn * MASS,
                t.energy() * ENERGY,
                l.exchanged * ENERGY,
                state.gas.added * ENERGY,
                t.gas + t.bodies,
                t.metals - l.metals,
                norm(t.momentum),
                l.refused,
            );
        }
        if state.steps == end {
            if rank == 0 {
                state.save(Path::new(&output))?;
            }
            return Ok(());
        }
        state.step(f64::INFINITY)?;
    }
}

fn main() {
    let (universe, provided) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if provided < Threading::Funneled {
        world.abort(2);
    }
    let result = openmhd_mpi::peers::run_here(&world, || run(world.rank()));
    if let Err(error) = result {
        eprintln!("rank {}: {error}", world.rank());
        world.abort(1);
    }
}
