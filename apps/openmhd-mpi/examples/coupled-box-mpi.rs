//! Shared-clock C2 comparison. Partition the two Heun face sweeps and the
//! reciprocal short-range work. The PM calculation runs once on rank zero.
//! The complete hydro state, particles and geometry remain on each rank.
#[path = "../../../crates/cosmology/examples/coupled/mod.rs"]
mod coupled;

use cosmology::{ComovingParticle, ParticleMesh};
use coupled::{Execution, Field, Setup, State};
use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{PeriodicMhd3, Result, StepReport3};
use mpi::{Threading, collective::SystemOperation, topology::SimpleCommunicator, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{cell::Cell, num::NonZeroUsize, time::Instant};

struct Distributed<'a> {
    world: &'a SimpleCommunicator,
    layout: MpiLayout<'a>,
    pairs: Cell<u64>,
    evaluations: Cell<usize>,
}

impl Execution for Distributed<'_> {
    fn primary(&self) -> bool {
        self.layout.rank() == 0
    }
    fn agree(&self, bytes: &[u8]) -> Result<()> {
        self.layout.agree(bytes)?;
        Ok(())
    }
    fn hydro(&self, gas: &mut PeriodicMhd3, dt: f64) -> Result<StepReport3> {
        gas.step_with_distributed_faces(dt, &self.layout)
    }
    fn field(&self, mesh: &ParticleMesh, list: &[ComovingParticle]) -> Result<Field> {
        let rank = self.layout.rank();
        let short = mesh.tree_share(list, 1., rank, self.layout.ranks())?;
        self.pairs.set(self.pairs.get() + short.covered_pairs);
        self.evaluations.set(self.evaluations.get() + 1);
        let counts = [short.covered_pairs, short.accepted_groups];
        let mut totals = [0_u64; 2];
        // Three scalars followed by an acceleration and potential per carrier.
        // PM values enter the reduction exactly once, including self subtraction.
        let mut local = Vec::with_capacity(3 + 4 * list.len());
        local.extend([short.energy, 0., 0.]);
        for (u, p) in short.acceleration.into_iter().zip(short.potential) {
            local.extend(u);
            local.push(p);
        }
        if self.primary() {
            let (long, energy) = self.layout.team.install(|| -> Result<_> {
                Ok((mesh.tree_long(list, 1.)?, mesh.mesh_energy(list, 1.)?))
            })?;
            local[1] = energy.pairs();
            local[2] = energy.diagonal;
            for ((row, acc), phi) in local[3..]
                .as_chunks_mut::<4>()
                .0
                .iter_mut()
                .zip(long)
                .zip(energy.potential)
            {
                for (v, x) in row.iter_mut().zip(acc) {
                    *v += x;
                }
                row[3] += phi;
            }
        }
        let mut sum = vec![0_f64; local.len()];
        self.world
            .all_reduce_into(&counts[..], &mut totals[..], SystemOperation::sum());
        self.world
            .all_reduce_into(&local[..], &mut sum[..], SystemOperation::sum());
        if !sum.iter().all(|v| v.is_finite()) {
            return Err("nonfinite joint force reduction".into());
        }
        let (force, potential) = sum[3..]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|p| ([p[0], p[1], p[2]], p[3]))
            .unzip();
        Ok(Field {
            force,
            potential,
            tree: sum[0],
            layer_faces: None,
            mesh: sum[1],
            self_term: sum[2],
            pair_count: totals[0],
            groups: totals[1],
        })
    }
}

// Compare every carrier, not just totals or selected density modes.
// Integral differences use the reference cell mass in unit box coordinates.
fn compare(args: &[String]) -> Result<()> {
    let (setup, tail) = Setup::parse(args)?;
    let [base, other] = tail else {
        return Err("expected two accepted checkpoint paths".into());
    };
    let x = State::restore(setup, &std::fs::read(base)?)?;
    let y = State::restore(setup, &std::fs::read(other)?)?;
    if x.step != y.step || x.gas.time() != y.gas.time() {
        return Err("checkpoint times differ".into());
    }
    let mut gas = 0_f64;
    let mut dm = 0_f64;
    for (a, b) in x.gas.cells().iter().zip(y.gas.cells()) {
        if a.phi != b.phi || a.potential != b.potential {
            return Err("nonzero magnetic difference".into());
        }
        for (u, v) in a.conserved.iter().zip(b.conserved) {
            gas = gas.max((u - v).abs() / a.conserved[0]);
        }
    }
    for (a, b) in x.dm.iter().zip(&y.dm) {
        if a.mass() != b.mass() || a.id() != b.id() {
            return Err("particle identities differ".into());
        }
        for (u, v) in a.position().iter().zip(b.position()) {
            let d = u - v;
            dm = dm.max((d - d.round()).abs());
        }
        for (u, v) in a.canonical_momentum().iter().zip(b.canonical_momentum()) {
            dm = dm.max((u - v).abs());
        }
    }
    println!("COMPARE {} {gas:.17e} {dm:.17e}", x.step);
    if gas > 1e-10 || dm > 1e-10 {
        return Err("cross-layout endpoint difference".into());
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("serial") => return coupled::run(&args[1..], &coupled::Serial),
        Some("compare") => return compare(&args[1..]),
        _ => (),
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let threads = args
        .first()
        .and_then(|n| n.parse::<NonZeroUsize>().ok())
        .unwrap_or_else(|| world.abort(2));
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let context = Distributed {
        world: &world,
        layout: MpiLayout::new(&world, team, false).with_curve(Curve::PeanoHilbert),
        pairs: Cell::new(0),
        evaluations: Cell::new(0),
    };
    let start = Instant::now();
    if let Err(e) = coupled::run(&args[1..], &context) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    eprintln!(
        "COUPLED {} {} {} {} {} {} {} {:.9}",
        world.rank(),
        world.size(),
        threads,
        context.layout.work.get(),
        context.pairs.get(),
        context.evaluations.get(),
        context.layout.bytes_received.get(),
        start.elapsed().as_secs_f64()
    );
    Ok(())
}
