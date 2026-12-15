//! Compare an owner-only supported periodic catalogue to a complete rebuild.
//! The complete control is constructed only after timing and measuring the patch.
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, LloydCensus3,
    LocalSupportedGeometry3, SupportedGeometry3,
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{collections::BTreeMap, num::NonZeroUsize, time::Instant};
#[path = "geometry/fixture.rs"]
mod fixture;
#[path = "geometry/motion.rs"]
mod motion;
#[path = "geometry/sweep.rs"]
mod sweep;

fn compare(
    patch: &LocalSupportedGeometry3,
    full: &SupportedGeometry3,
    owners: &[usize],
    rank: usize,
) -> Result<usize, String> {
    let g = full.geometry();
    if patch.domain() != g.domain()
        || patch.is_cartesian_product() != full.is_cartesian_product()
        || patch
            .owned_cells()
            .map(|(i, _)| i)
            .ne((0..owners.len()).filter(|&i| owners[i] == rank))
    {
        return Err("wrong local domain or owner inventory".into());
    }
    let mut support_count = 0;
    let mut selected = BTreeMap::new();
    for (i, f) in g.faces().iter().enumerate() {
        let right = f.right.ok_or("boundary in periodic reference")? as usize;
        if owners[f.left as usize] != rank && owners[right] != rank {
            continue;
        }
        let j = selected.len();
        selected.insert(i as u32, j as u32);
        let got = patch.faces().get(j).ok_or("missing incident face")?;
        // At fixed toolchain, Debug includes every binary64 field with
        // round-trip precision, signed zeros and the private local fan.
        if format!("{got:?}") != format!("{f:?}") {
            return Err(format!("different incident face {i}"));
        }
        let handle = g.face_ref(i).map_err(|e| e.to_string())?;
        let expected = full.vertex_supports(handle).map_err(|e| e.to_string())?;
        let planes = patch.vertex_supports(j).map_err(|e| e.to_string())?;
        if expected != planes
            || planes.len() != f.polygon.len()
            || planes.iter().any(|p| p.len() < 3)
        {
            return Err(format!(
                "different or incomplete vertex supports at face {i}"
            ));
        }
        support_count += planes.iter().map(Vec::len).sum::<usize>();
    }
    if selected.len() != patch.faces().len() {
        return Err("unexpected incident faces".into());
    }
    for (i, c) in patch.owned_cells() {
        let mut expected = g.cells()[i].clone();
        for row in &mut expected.incidences {
            row.face = *selected.get(&row.face).ok_or("missing incidence")?;
        }
        if format!("{c:?}") != format!("{expected:?}") {
            return Err(format!("different cell {i}"));
        }
    }
    Ok(support_count)
}

// Project a common comparison fixture to the local input. No remote
// coordinate or winding crosses the builder interface.
fn distributed(
    domain: Domain3,
    sites: &[Generator3],
    owners: &[usize],
    layout: &MpiLayout<'_>,
    stage: &str,
    narrow: bool,
) -> Result<(LocalSupportedGeometry3, LloydCensus3), String> {
    let rank = layout.rank();
    let mut directory = Vec::with_capacity(sites.len());
    let mut local = Vec::new();
    for (&g, &r) in sites.iter().zip(owners) {
        directory.push((g.id, r));
        if r == rank {
            local.push(g);
        }
    }
    let epoch = mhd_io::digest(&[b"local sweep fixture", stage.as_bytes()]);
    let before = layout.bytes_received.get();
    let (patch, cost, stored) = if narrow {
        let (patch, cost, stored, retried) = HalfSpaceOracle3::build_narrow_supported_periodic(
            domain,
            epoch,
            &directory,
            &local,
            layout,
            Some(&layout.team),
        )?;
        let bytes = layout.bytes_received.get() - before;
        println!(
            "NARROW {stage} {rank} {stored} {} {bytes}",
            u8::from(retried)
        );
        if stage == "start" && retried {
            return Err("unnecessary retry on jittered grid".into());
        }
        (patch, cost, stored)
    } else {
        HalfSpaceOracle3::build_distributed_supported_periodic(
            domain,
            epoch,
            &directory,
            &local,
            layout,
            Some(&layout.team),
        )?
    };
    if cost.local_cells != local.len()
        || stored > sites.len()
        || stored < local.len() + cost.imported
        || (local.is_empty() && stored != 0)
    {
        return Err("wrong local clipping inventory".into());
    }
    println!("RESIDENT {stage} {rank} {stored} {}", cost.imported);
    Ok((patch, cost))
}

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let narrow = args.last().is_some_and(|s| s == "narrow-sweeps");
    let local_sites = narrow || args.last().is_some_and(|s| s == "distributed-sweeps");
    let sweeps = local_sites || args.last().is_some_and(|s| s == "sweeps");
    let rates = sweeps || args.last().is_some_and(|s| s == "rates");
    let [kind, side, threads] = &args[..args.len() - usize::from(rates)] else {
        return Err(
            "expected irregular|product side workers [rates|sweeps|distributed-sweeps|narrow-sweeps]".into(),
        );
    };
    let workers = threads.parse::<NonZeroUsize>().map_err(|e| e.to_string())?;
    let layout =
        MpiLayout::new(world, RankTeam::new(workers)?, true).with_curve(Curve::PeanoHilbert);
    let layout = if rates {
        layout.with_peer_halos()
    } else {
        layout
    };
    layout.agree(args.join(" ").as_bytes())?;
    let n = side.parse::<usize>().map_err(|e| e.to_string())?;
    if !matches!(n, 1 | 2 | 4 | 8 | 16)
        || !matches!(kind.as_str(), "irregular" | "product")
        || (kind == "irregular" && n == 1)
        || (local_sites && kind != "irregular")
    {
        return Err("invalid geometry case".into());
    }
    let mut sites = fixture::sites(n);
    for (i, site) in sites.iter_mut().enumerate() {
        if kind == "product" {
            site.position = [i % n, (i / n) % n, i / (n * n)].map(|j| (j as f64 + 0.5) / n as f64);
        }
        site.winding = Image3([i as i64 % 3 - 1, -1, (i as i64 / 3) % 2]);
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
    let team = Some(&layout.team);
    world.barrier();
    let start = Instant::now();
    let (patch, counts) = if local_sites {
        distributed(domain, &sites, &owners, &layout, "start", narrow)?
    } else {
        HalfSpaceOracle3::build_local_supported_periodic(domain, &sites, &owners, &layout, team)?
    };
    let elapsed = start.elapsed().as_nanos();
    let received = layout.bytes_received.get();
    let clips = layout.work.get();
    world.barrier();
    let start = Instant::now();
    let (full, _) =
        HalfSpaceOracle3::build_supported_owned_periodic(domain, &sites, &owners, &layout, team)?;
    let full_elapsed = start.elapsed().as_nanos();
    let control = layout.bytes_received.get() - received;
    let supports = compare(&patch, &full, &owners, rank)?;
    if patch.is_cartesian_product() != (kind == "product")
        || counts.global_cells != sites.len()
        || counts.global_faces != full.geometry().faces().len()
        || counts.local_cells != patch.owned_cells().len()
        || counts.incident_faces != patch.faces().len()
        || clips
            != if kind == "product" {
                0
            } else {
                // One directory announcement for the initial jittered grid.
                let votes = if narrow && layout.ranks().get() > 1 {
                    sites.len().div_ceil(HalfSpaceOracle3::MAX_GENERATORS) as u64
                } else {
                    0
                };
                counts.local_cells as u64 + u64::from(local_sites) + votes
            }
    {
        return Err("work, cell or face count mismatch".into());
    }
    if rates {
        motion::check(&patch, full.geometry(), &owners, &layout)?;
    }
    if sweeps {
        sweep::check(
            &patch,
            full.geometry(),
            &owners,
            &layout,
            n,
            local_sites,
            narrow,
        )?;
    }
    layout.agree(b"checked local supported geometry")?;
    println!(
        "PATCH {kind} {n} {workers} {rank} {} {} {} {supports} {} {} {} {received} {control} {elapsed} {full_elapsed}",
        counts.local_cells,
        counts.incident_faces,
        counts.global_faces,
        counts.imported,
        counts.moment_bytes,
        counts.received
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
