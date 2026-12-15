//! Two-node comparison of the two irregular predictive geometry paths.
use mhd_io::{Encoder, digest};
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, HalfSpaceOracle3, LloydCentroids3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{fmt::Write, num::NonZeroUsize, time::Instant};

#[path = "geometry/fixture.rs"]
mod fixture;

fn peak() -> Result<usize, String> {
    let text = std::fs::read_to_string("/proc/self/status").map_err(|e| e.to_string())?;
    text.lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .and_then(|s| s.trim().strip_suffix(" kB"))
        .and_then(|s| s.trim().parse().ok())
        .ok_or_else(|| "VmHWM unavailable".into())
}

fn check(rows: &LloydCentroids3, expected: &[Generator3]) -> Result<[u8; 32], String> {
    if rows.rows().len() != expected.len() {
        return Err("wrong moment count".into());
    }
    let mut e = Encoder::new();
    for ((site, delta), g) in rows.rows().iter().zip(expected) {
        if site != g || !delta.iter().all(|v| v.is_finite()) {
            return Err("wrong moment identity or value".into());
        }
        e.u64(site.id.entity().namespace());
        e.u64(site.id.entity().counter());
        e.floats(&site.position);
        for w in site.winding.0 {
            e.u64(w as u64)
        }
        e.floats(delta);
    }
    Ok(digest(&[&e.finish()]))
}

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let layout = MpiLayout::new(world, RankTeam::new(NonZeroUsize::MIN)?, true)
        .with_curve(Curve::PeanoHilbert);
    let args: Vec<_> = std::env::args().skip(1).collect();
    layout.agree(args.join(" ").as_bytes())?;
    let [mode, side] = args.as_slice() else {
        return Err("expected compact|local|prefetch 8|16".into());
    };
    let n = match side.as_str() {
        "8" => 8,
        "16" => 16,
        _ => return Err("invalid size".into()),
    };
    let sites = fixture::sites(n);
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
    let owners = load
        .iter()
        .map(|s| map.owner(s.id))
        .collect::<Result<Vec<_>, _>>()?;
    let rank = layout.rank();
    let owned = owners.iter().filter(|&&r| r == rank).count();
    let team = Some(&layout.team);
    world.barrier();
    let start = Instant::now();
    let (rows, cells, faces, total, imported, body, peer) = match mode.as_str() {
        "compact" => {
            let (g, cost) =
                HalfSpaceOracle3::predict_owned_periodic(domain, &sites, &owners, &layout, team)?;
            (
                LloydCentroids3::from(&g),
                g.cells().len(),
                g.faces().len(),
                g.faces().len(),
                0,
                cost.bytes,
                0,
            )
        }
        "local" | "prefetch" => {
            use moving_mesh::three_d::LloydSchedule3;
            let schedule = if mode == "local" {
                LloydSchedule3::InOrder
            } else {
                LloydSchedule3::Prefetch
            };
            let (rows, c) = HalfSpaceOracle3::predict_local_scheduled(
                domain, &sites, &owners, rank, &layout, team, schedule,
            )?;
            (
                rows,
                c.local_cells,
                c.incident_faces,
                c.global_faces,
                c.imported,
                c.moment_bytes,
                c.received,
            )
        }
        _ => return Err("invalid mode".into()),
    };
    let elapsed = start.elapsed().as_nanos();
    let rss = peak()?;
    let hash = check(&rows, &sites)?;
    layout.agree(&hash)?;
    let mut key = String::new();
    for x in hash {
        write!(&mut key, "{x:02x}").unwrap()
    }
    let bytes = layout.bytes_received.get();
    let counts = owners
        .chunks(HalfSpaceOracle3::MAX_GENERATORS)
        .map(|tile| tile.iter().filter(|&&r| r == rank).count().to_string())
        .collect::<Vec<_>>()
        .join(" ");
    let calculated = layout.work.get();
    println!("TILES {rank} {calculated} {counts}");
    println!(
        "GEOMETRY {mode} {n} {rank} {owned} {cells} {faces} {total} {imported} {body} {peer} {bytes} {elapsed} {rss} {key}"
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
