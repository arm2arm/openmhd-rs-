//! Follows dark matter on several ranks and records who owns each particle.
//!
//!     owner-map RANKS START.bin OUT.bin
//!
//! Ranks are threads of this process that exchange messages as MPI ranks do.
//! START.bin holds x, y, z and the canonical momentum of each particle as f64
//! in a box of length 2, see `benchmarks/cosmology/treepm/owner-map/start.py`.
//! OUT.bin holds 73 frames from a = 0.1 to 1: a, the finest substeps of the last
//! step and the work of each rank in it as f64. Then follow, for each particle,
//! x, y, z, the owner and the work of its last walk on each of 8 levels as f32.
#[path = "../tests/rank_owned_treepm/threads.rs"]
#[allow(dead_code)]
mod threads;

use cosmology::{
    ComovingParticle, DistributedTreePm, EntityId, FlatLambdaCdm, Multipole, ParticleId,
    ParticleMesh, TreePmBalance,
};
use mhd_parallel::layout::Layout;
use std::io::Write;

const FRAMES: usize = 72;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [ranks, start, out] = &args[..] else {
        return Err("usage: owner-map RANKS START.bin OUT.bin".into());
    };
    let ranks: usize = ranks.parse()?;
    let values: Vec<f64> = std::fs::read(start)?
        .as_chunks::<8>()
        .0
        .iter()
        .map(|c| f64::from_le_bytes(*c))
        .collect();
    let universe = || FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let count = values.len() / 6;
    let mass = universe().mean_density_today() * 8.0 / count as f64;
    let parts = threads::run(ranks, 1, |layout| {
        let mine = (layout.rank()..count).step_by(ranks);
        let particles = mine
            .map(|i| {
                let v = &values[6 * i..6 * i + 6];
                let id = ParticleId::new(EntityId::new(1, i as u64));
                let (x, u) = ([v[0], v[1], v[2]], [v[3], v[4], v[5]]);
                ComovingParticle::from_canonical_momentum(id, mass, x, u).unwrap()
            })
            .collect();
        let mesh = ParticleMesh::gaussian_split_tsc(64, 2.0, 0.004)
            .and_then(|m| m.with_octree(0.5, Multipole::Quadrupole))
            .unwrap();
        // Counted work, so that the borders do not depend on this computer.
        let rule = TreePmBalance::Counted;
        let mut state =
            DistributedTreePm::with_balance(layout, universe(), mesh, 0.1, particles, rule)
                .unwrap();
        let mut frames = Vec::new();
        let mut finest = 1;
        for frame in 0..=FRAMES {
            if frame > 0 {
                let end = 0.1 * 10f64.powf(frame as f64 / FRAMES as f64);
                let report = state.block_step_to(end.min(1.0), 0.025, 6).unwrap();
                finest = report.finest_intervals;
            }
            let rows: Vec<_> = state
                .particles()
                .zip(state.works())
                .map(|(p, work)| (p.id().entity().counter() as usize, p.position(), work))
                .collect();
            let cost = state.load().unwrap().cost;
            frames.push((state.scale_factor(), finest, cost, rows));
        }
        frames
    });
    let mut file = std::io::BufWriter::new(std::fs::File::create(out)?);
    for frame in 0..=FRAMES {
        file.write_all(&parts[0][frame].0.to_le_bytes())?;
        file.write_all(&f64::from(parts[0][frame].1).to_le_bytes())?;
        for part in &parts {
            file.write_all(&(part[frame].2 as f64).to_le_bytes())?;
        }
        let mut table = vec![[f32::NAN; 12]; count];
        for (rank, part) in parts.iter().enumerate() {
            for &(i, x, work) in &part[frame].3 {
                let row = &mut table[i];
                for (to, from) in row
                    .iter_mut()
                    .zip(x.iter().chain([&(rank as f64)]).chain(&work))
                {
                    *to = *from as f32;
                }
            }
        }
        if table.iter().any(|row| row[3].is_nan()) {
            return Err("a particle has no owner".into());
        }
        for value in table.iter().flatten() {
            file.write_all(&value.to_le_bytes())?;
        }
    }
    Ok(file.flush()?)
}
