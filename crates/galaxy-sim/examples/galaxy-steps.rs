//! Time of the steps from a saved state, and the digest of the last state.
//!
//! `galaxy-steps STATE LEVEL STEPS [barred] [--sfr] [--wind-fraction F --wind-loading ETA]`
//!
//! `STATE` is a `restart.bin` of `galaxy` and `LEVEL` the one of that run.
//! Pass the same wind options as in the original run. For a barred disk
//! supply `barred` so the target stellar mass matches its lighter gas disk.

#[path = "galaxy/options.rs"]
mod options;

use galaxy_sim::{
    models::Galaxy,
    system::{Stars, System},
};
use mhd_parallel::peers::{Peers, scope};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    error::Error,
    sync::{Arc, Mutex},
    time::Instant,
};

/// One process that takes the times of its kernels.
#[derive(Default)]
struct Alone(Mutex<BTreeMap<&'static str, f64>>);

impl Peers for Alone {
    fn rank(&self) -> usize {
        0
    }
    fn size(&self) -> usize {
        1
    }
    fn exchange(&self, out: Vec<Vec<f64>>, _: &[usize]) -> Result<Vec<Vec<f64>>, String> {
        Ok(out)
    }
    fn record(&self, kernel: &'static str, seconds: f64) {
        if let Ok(mut times) = self.0.lock() {
            *times.entry(kernel).or_default() += seconds;
        }
    }
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let alone = Arc::new(Alone::default());
    let peers: Arc<dyn Peers> = alone.clone();
    scope(peers, || run(&args))?;
    if let Ok(times) = alone.0.lock() {
        for (kernel, seconds) in times.iter() {
            println!("TIME {seconds:.3} {kernel}");
        }
    }
    Ok(())
}

pub fn run(args: &[String]) -> Result<(), Box<dyn Error>> {
    let options = options::parse(args)?;
    let Some(([state, level, steps], kind)) = options.positional.split_first_chunk() else {
        return Err(
            "usage: galaxy-steps STATE LEVEL STEPS [barred] [--sfr] [--wind-fraction F --wind-loading ETA]"
                .into(),
        );
    };
    let galaxy = match kind {
        [] => Galaxy::default(),
        [name] if name == "barred" => Galaxy::barred(),
        _ => return Err("expected barred after STEPS".into()),
    };
    let (level, steps): (u32, usize) = (level.parse()?, steps.parse()?);
    let cell_mass = galaxy.gas_mass / (20_000 * 4_usize.pow(level - 1)) as f64;
    let stars = Stars::with_wind(
        *b"openmhd-rs galaxy 24 December 26",
        cell_mass,
        options.wind,
    )?;
    let mut system = System::from_bytes(&std::fs::read(state)?, Some(stars))?;
    println!(
        "cells {} bodies {}",
        system.gas.len(),
        system.bodies().len()
    );
    // As a run does at fixed steps.
    system.sort()?;
    let clock = Instant::now();
    for _ in 0..steps {
        system.step(f64::INFINITY)?;
    }
    let seconds = clock.elapsed().as_secs_f64() / steps as f64;
    system.unite()?;
    let digest = Sha256::digest(system.to_bytes());
    println!("time {:.17e} seconds per step {seconds:.4}", system.time);
    println!("energy {:.12e}", system.totals().energy());
    if options.sfr || options.wind.is_some() {
        println!("sfr_instant_msun_yr {:.17e}", system.sfr_msun_per_year());
        println!("wind {:?}", system.wind_budget());
    }
    println!("digest {digest:x}");
    Ok(())
}
