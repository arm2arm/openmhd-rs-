//! Exercise local-coordinate clipping and compare with the existing
//! complete-catalogue builder. Time both paths before the exact replay.
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{Boundary3, Domain3, HalfSpaceOracle3, Image3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, time::Instant};
#[path = "geometry/fixture.rs"]
mod fixture;

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let narrow = args.last().is_some_and(|s| s == "narrow");
    let [kind, side, threads] = &args[..args.len() - usize::from(narrow)] else {
        return Err("expected irregular side threads [narrow] or retry 8 threads narrow".into());
    };
    let workers = threads.parse::<NonZeroUsize>().map_err(|e| e.to_string())?;
    let layout =
        MpiLayout::new(world, RankTeam::new(workers)?, true).with_curve(Curve::PeanoHilbert);
    layout.agree(args.join(" ").as_bytes())?;
    let n = side.parse::<usize>().map_err(|e| e.to_string())?;
    let retry = kind == "retry";
    if !(kind == "irregular" && matches!(n, 2 | 4 | 8 | 16 | 32)
        || retry && narrow && n == 8 && layout.ranks().get() >= 2)
    {
        return Err("invalid clipping comparison".into());
    }
    let mut sites = fixture::sites(n);
    for (i, g) in sites.iter_mut().enumerate() {
        // In units of one bin, sites 0, 2 and 4 share the y,z
        // coordinates 27/32. The two gaps along x are 27/16.
        // Leave both midpoint balls empty. Site 4 supports the clip
        // of site 2, outside the 2R halo of site 0 (bin gap 3).
        if retry {
            let [x, y, z] = [i % n, (i / n) % n, i / n / n];
            let mut q = [x, y, z].map(|j| j as f64 + 0.5);
            if matches!(x, 1 | 3) {
                if y == 0 {
                    q[1] = 3. / 16.;
                }
                if z == 0 {
                    q[2] = 3. / 16.;
                }
            }
            if matches!(i, 0 | 2 | 4) {
                q = [
                    match i {
                        0 => 13. / 16.,
                        2 => 2.5,
                        _ => 4. + 3. / 16.,
                    },
                    27. / 32.,
                    27. / 32.,
                ];
            }
            g.position = q.map(|v| v / n as f64);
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
    let owners = if retry {
        (0..sites.len()).map(|i| usize::from(i != 0)).collect()
    } else {
        load.iter()
            .map(|s| map.owner(s.id))
            .collect::<Result<Vec<_>, _>>()?
    };
    let rank = layout.rank();
    let dir: Vec<_> = sites.iter().zip(&owners).map(|(g, &r)| (g.id, r)).collect();
    let local: Vec<_> = sites
        .iter()
        .zip(&owners)
        .filter_map(|(&g, &r)| (r == rank).then_some(g))
        .collect();
    let epoch = mhd_io::digest(&[b"paired clips", &(n as u64).to_le_bytes(), kind.as_bytes()]);
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let (candidate, cost, stored, retried) = if narrow {
        HalfSpaceOracle3::build_narrow_supported_periodic(
            domain,
            epoch,
            &dir,
            &local,
            &layout,
            Some(&layout.team),
        )?
    } else {
        let (geometry, cost, stored) = HalfSpaceOracle3::build_distributed_supported_periodic(
            domain,
            epoch,
            &dir,
            &local,
            &layout,
            Some(&layout.team),
        )?;
        (geometry, cost, stored, false)
    };
    let ns = start.elapsed().as_nanos();
    let bytes = layout.bytes_received.get() - before;
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let (reference, control) = HalfSpaceOracle3::build_local_supported_periodic(
        domain,
        &sites,
        &owners,
        &layout,
        Some(&layout.team),
    )?;
    let reference_ns = start.elapsed().as_nanos();
    let reference_bytes = layout.bytes_received.get() - before;
    if stored < local.len()
        || stored > sites.len()
        || (local.is_empty() && stored != 0)
        || reference.domain() != candidate.domain()
        || reference.is_cartesian_product()
        || candidate.owned_cells().len() != reference.owned_cells().len()
        || candidate.faces().len() != reference.faces().len()
        || cost.imported != control.imported
        || cost.global_faces != control.global_faces
        || cost.local_cells != local.len()
        || cost.global_cells != sites.len()
        || cost.incident_faces != reference.faces().len()
    {
        return Err("wrong periodic clip inventory".into());
    }
    // The full Debug representation round-trips every finite binary64
    // field, including signed zeros and the private local fan.
    for ((i, a), (j, b)) in candidate.owned_cells().zip(reference.owned_cells()) {
        if i != j || format!("{a:?}") != format!("{b:?}") {
            return Err(format!("different cell or incidences at {i}"));
        }
    }
    let mut contacts = 0;
    for (i, (a, b)) in candidate.faces().iter().zip(reference.faces()).enumerate() {
        let planes = candidate.vertex_supports(i).map_err(|e| e.to_string())?;
        if format!("{a:?}") != format!("{b:?}")
            || planes != reference.vertex_supports(i).map_err(|e| e.to_string())?
        {
            return Err(format!("different polygon or support at {i}"));
        }
        contacts += planes.iter().map(Vec::len).sum::<usize>();
    }
    if retry && !retried {
        return Err("expected the remote active site to trigger a collective retry".into());
    }
    layout.agree(b"paired clips matched")?;
    if narrow {
        println!("NARROW start {rank} {stored} {} {bytes}", u8::from(retried));
    }
    println!(
        "CLIPS {kind} {n} {workers} {rank} {} {stored} {} {} {} {contacts} {bytes} {ns} {reference_bytes} {reference_ns}",
        local.len(),
        cost.global_faces,
        cost.incident_faces,
        cost.imported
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
