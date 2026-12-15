//! Compare distributed site discovery to the cells and vertex contacts
//! of the existing supported periodic clipper. Only the search is timed.
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{Boundary3, Domain3, HalfSpaceOracle3, Image3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{collections::BTreeSet, num::NonZeroUsize, time::Instant};
#[path = "geometry/fixture.rs"]
mod fixture;

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [kind, side, threads] = args.as_slice() else {
        return Err("expected product|irregular side threads".into());
    };
    let workers = threads.parse::<NonZeroUsize>().map_err(|e| e.to_string())?;
    let layout =
        MpiLayout::new(world, RankTeam::new(workers)?, true).with_curve(Curve::PeanoHilbert);
    layout.agree(args.join(" ").as_bytes())?;
    let n = side.parse::<usize>().map_err(|e| e.to_string())?;
    if !matches!(n, 1 | 2 | 4 | 8 | 16 | 32 | 64)
        || !matches!(kind.as_str(), "product" | "irregular")
        || (kind == "irregular" && !matches!(n, 4 | 8 | 16))
    {
        return Err("invalid discovery case".into());
    }
    let mut sites = fixture::sites(n);
    for (i, g) in sites.iter_mut().enumerate() {
        if kind == "product" {
            g.position = [i % n, (i / n) % n, i / n / n].map(|j| (j as f64 + 0.5) / n as f64)
        }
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
    let owners = load
        .iter()
        .map(|s| map.owner(s.id))
        .collect::<Result<Vec<_>, _>>()?;
    let rank = layout.rank();
    let dir: Vec<_> = sites.iter().zip(&owners).map(|(g, &r)| (g.id, r)).collect();
    let local: Vec<_> = sites
        .iter()
        .zip(&owners)
        .filter_map(|(&g, &r)| (r == rank).then_some(g))
        .collect();
    let epoch = mhd_io::digest(&[b"static cover", &(n as u64).to_le_bytes(), kind.as_bytes()]);
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let patch = HalfSpaceOracle3::discover_periodic_sites(domain, epoch, &dir, &local, &layout)?;
    let ns = start.elapsed().as_nanos();
    let bytes = layout.bytes_received.get() - before;
    world.barrier();
    let (reference, _) = HalfSpaceOracle3::build_local_supported_periodic(
        domain,
        &sites,
        &owners,
        &layout,
        Some(&layout.team),
    )?;
    let mut required: BTreeSet<_> = reference.owned_cells().map(|(i, _)| i).collect();
    let mut contacts = 0;
    for (j, f) in reference.faces().iter().enumerate() {
        required.insert(f.left as usize);
        required.insert(f.right.ok_or("periodic boundary face")? as usize);
        for vertex in reference.vertex_supports(j).map_err(|e| e.to_string())? {
            for p in vertex {
                contacts += 1;
                required.insert(p.neighbour as usize);
            }
        }
    }
    let mut present = BTreeSet::new();
    for &(i, g) in patch.sites() {
        if sites.get(i) != Some(&g)
            || sites[i].position.map(f64::to_bits) != g.position.map(f64::to_bits)
            || !present.insert(i)
        {
            return Err("wrong periodic generator".into());
        }
    }
    if !required.is_subset(&present)
        || (local.is_empty() && !present.is_empty())
        || patch.sites().windows(2).any(|p| p[0].0 >= p[1].0)
    {
        return Err("incomplete or misordered periodic discovery".into());
    }
    layout.agree(b"checked discovery")?;
    println!(
        "SITES {kind} {n} {workers} {rank} {} {} {} {} {} {} {contacts} {bytes} {ns}",
        local.len(),
        present.len(),
        required.len(),
        patch.bins_per_axis(),
        patch.directory_rounds(),
        reference.faces().len()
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
