//! Compare each local trajectory certificate with the full periodic index.
//! The complete fixture and reference below are confined to this comparison.
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Image3,
    kinetic::contact::{KineticPeriodicIndex3, OwnedKineticIndex3},
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, time::Instant};
#[path = "geometry/fixture.rs"]
mod fixture;

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [kind, side, threads] = args.as_slice() else {
        return Err("expected irregular|idle side threads".into());
    };
    let workers = threads.parse::<NonZeroUsize>().map_err(|e| e.to_string())?;
    let layout =
        MpiLayout::new(world, RankTeam::new(workers)?, true).with_curve(Curve::PeanoHilbert);
    layout.agree(args.join(" ").as_bytes())?;
    let n = side.parse::<usize>().map_err(|e| e.to_string())?;
    if !(kind == "irregular" && matches!(n, 4 | 8 | 16 | 32)
        || kind == "idle" && layout.ranks().get() >= 3 && n == 8)
    {
        return Err("invalid trajectory fixture".into());
    }
    let mut sites = fixture::sites(n);
    for (i, g) in sites.iter_mut().enumerate() {
        g.winding = Image3([i as i64 % 3 - 1, -1, (i as i64 / 3) % 2]);
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let load: Vec<_> = sites
        .iter()
        .map(|g| Site {
            id: g.id.entity(),
            position: g.position,
            weight: 1,
        })
        .collect();
    let map = Partition::with_curve(
        &load,
        domain.anchor,
        domain.width,
        layout.ranks(),
        layout.partition_curve(),
    )?;
    let owners = if kind == "idle" {
        (0..sites.len()).map(|i| usize::from(i != 0)).collect()
    } else {
        load.iter()
            .map(|s| map.owner(s.id))
            .collect::<Result<Vec<_>, _>>()?
    };
    let rank = layout.rank();
    let dir: Vec<_> = sites.iter().zip(&owners).map(|(g, &r)| (g.id, r)).collect();

    // Include a common drift across the seam and small relative speeds.
    let dt = 1. / 128.;
    let speeds: std::collections::BTreeMap<_, _> = sites
        .iter()
        .map(|g| {
            let [x, y, z] = g.position;
            (g.id, [8. + y / 32., -4. + z / 32., x / 64.])
        })
        .collect();
    let local: Vec<_> = sites
        .iter()
        .zip(&owners)
        .filter_map(|(&g, &r)| (r == rank).then_some((g, speeds[&g.id])))
        .collect();
    let epoch = mhd_io::digest(&[b"trajectory-check-v1", args.join(" ").as_bytes()]);
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let patch = OwnedKineticIndex3::discover(
        domain,
        epoch,
        &dir,
        &local,
        speeds[&sites[0].id],
        dt,
        &layout,
    )?;
    let ns = start.elapsed().as_nanos();
    let bytes = layout.bytes_received.get() - before;
    let retained = patch.retained();
    if retained < local.len() || retained > sites.len() || local.is_empty() && retained != 0 {
        return Err("unmatched trajectory patch size".into());
    }
    let reference =
        KineticPeriodicIndex3::new(domain, &sites, &speeds, dt).map_err(|e| e.to_string())?;
    let verdicts = layout.team.install(|| {
        mhd_parallel::try_map(local.len(), |i| {
            let id = local[i].0.id;
            let actual = patch
                .certify_tight_path(id, 100_000)
                .map_err(|e| e.to_string())?;
            let expected = reference
                .certify_tight_path(id, 100_000)
                .map_err(|e| e.to_string())?;
            if actual != expected {
                return Err(format!(
                    "trajectory verdict or candidate count changed for {:?}",
                    id
                ));
            }
            Ok(actual)
        })
    })?;
    let events = verdicts.iter().filter(|row| !row.0).count();
    let broad: usize = verdicts.iter().map(|row| row.1[0]).sum();
    let tight: usize = verdicts.iter().map(|row| row.1[1]).sum();
    layout.agree(b"motion patch verified")?;
    println!(
        "PATCH {kind} {n} {workers} {rank} {} {retained} {events} {broad} {tight} {bytes} {ns}",
        local.len()
    );
    Ok(())
}

fn main() {
    let (u, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = u.world();
    if support < Threading::Funneled {
        world.abort(2)
    }
    if let Err(e) = run(&world) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1)
    }
}
