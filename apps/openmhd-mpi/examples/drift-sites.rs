//! Compare distributed endpoint search with the complete drift on the
//! same Peano-Hilbert cut, including idle ranks and periodic windings.
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use moving_mesh::three_d::{Boundary3, Domain3, GeneratorPath3, HalfSpaceOracle3, Image3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, time::Instant};
#[path = "geometry/fixture.rs"]
mod fixture;

fn run(world: &mpi::topology::SimpleCommunicator) -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [side, threads, mode] = args.as_slice() else {
        return Err(
            "expected side threads full|incident|idle|blocks[-idle|-scaled]|owned[-idle|-scaled]"
                .into(),
        );
    };
    let idle = matches!(mode.as_str(), "idle" | "blocks-idle" | "owned-idle");
    let local = matches!(mode.as_str(), "owned" | "owned-idle" | "owned-scaled");
    let grouped = local || matches!(mode.as_str(), "blocks" | "blocks-idle" | "blocks-scaled");
    let incident = match mode.as_str() {
        "full" => false,
        "incident" | "idle" => true,
        _ if grouped => true,
        _ => return Err("unknown support cut".into()),
    };
    let workers = threads.parse::<NonZeroUsize>().map_err(|e| e.to_string())?;
    let layout =
        MpiLayout::new(world, RankTeam::new(workers)?, true).with_curve(Curve::PeanoHilbert);
    layout.agree(args.join(" ").as_bytes())?;
    let n = side.parse::<usize>().map_err(|e| e.to_string())?;
    if !matches!(n, 2 | 4 | 8 | 16) {
        return Err("invalid size".into());
    }
    let width = if matches!(mode.as_str(), "blocks-scaled" | "owned-scaled") {
        [1.25, 1.5, 1.]
    } else {
        [1.; 3]
    };
    let mut sites = fixture::sites(n);
    for (i, g) in sites.iter_mut().enumerate() {
        for (x, length) in g.position.iter_mut().zip(width) {
            *x *= length;
        }
        g.winding = Image3([i as i64 % 3 - 1, -1, (i as i64 / 3) % 2]);
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width,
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
    let active =
        NonZeroUsize::new(layout.ranks().get() - usize::from(idle)).ok_or("no owner ranks")?;
    let map = Partition::with_curve(
        &load,
        domain.anchor,
        domain.width,
        active,
        layout.partition_curve(),
    )?;
    let owners = load
        .iter()
        .map(|s| map.owner(s.id))
        .collect::<Result<Vec<_>, _>>()?;
    let rank = layout.rank();
    let owned = owners.iter().filter(|&&r| r == rank).count();
    let team = Some(&layout.team);
    let path = {
        let (initial, _) = HalfSpaceOracle3::build_supported_owned_periodic(
            domain, &sites, &owners, &layout, team,
        )?;
        GeneratorPath3::new(initial.geometry())
    };
    // A one-box wrap and alternating shear retain one generator per bin.
    let w = sites
        .iter()
        .enumerate()
        .map(|(i, g)| {
            let d = 1. / (128. * n as f64);
            (g.id, [width[0] + if i % 2 == 0 { d } else { -d }, -d, 0.])
        })
        .collect();
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let (trial, cost, stored, paired) = if incident {
        // Stripe the independent flux jobs across active ranks so that
        // some third parties need moments without any polygon coordinates.
        let flux = |g: &moving_mesh::three_d::ValidatedGeometry3| {
            Ok((0..g.faces().len()).map(|j| j % active.get()).collect())
        };
        let (g, c, a) = if local {
            HalfSpaceOracle3::build_owner_incidence_drift_periodic(
                &path, &w, 1., &owners, &layout, team, &flux,
            )?
        } else if grouped {
            HalfSpaceOracle3::build_grouped_drift_periodic(
                &path, &w, 1., &owners, &layout, team, &flux,
            )?
        } else {
            HalfSpaceOracle3::build_flux_moment_drift_periodic(
                &path, &w, 1., &owners, &layout, team, flux,
            )?
        };
        (g, c, a.indexed_sites, Some(a))
    } else {
        let (g, c, n) = HalfSpaceOracle3::build_drift_supported_periodic(
            &path, &w, 1., &owners, false, &layout, team,
        )?;
        (g, c, n, None)
    };
    let ns = start.elapsed().as_nanos();
    let bytes = layout.bytes_received.get() - before;
    world.barrier();
    let before = layout.bytes_received.get();
    let start = Instant::now();
    let end = layout
        .team
        .install(|| path.endpoints(&w, 1.))
        .map_err(|e| e.to_string())?;
    let (control, full) = if incident {
        HalfSpaceOracle3::build_incident_supported_periodic(domain, &end, &owners, &layout, team)?
    } else {
        HalfSpaceOracle3::build_supported_owned_periodic(domain, &end, &owners, &layout, team)?
    };
    let other_ns = start.elapsed().as_nanos();
    let other_bytes = layout.bytes_received.get() - before;
    let a = trial.geometry();
    let b = control.geometry();
    if cost.owners != sites.len()
        || cost.owners != full.owners
        || !(owned..=sites.len()).contains(&stored)
        || (owned == 0 && stored != 0)
        || a.cells().len() != sites.len()
        || b.cells().len() != sites.len()
        || a.faces().len() != b.faces().len()
        || trial.support_ordinals() != control.support_ordinals()
        || trial.support_counts() != control.support_counts()
        || trial.support_ordinals().is_some() != incident
    {
        return Err("wrong periodic drift inventory".into());
    }
    if local {
        let residuals = |q: &moving_mesh::three_d::GeometryQuality3| {
            [
                q.relative_volume_closure,
                q.maximum_normal_closure,
                q.maximum_affine_closure,
                q.maximum_centroid_closure,
            ]
            .map(f64::to_bits)
        };
        if residuals(a.quality()) != residuals(b.quality()) {
            return Err("different shared closure residuals".into());
        }
    }
    for (i, (x, y)) in a.cells().iter().zip(b.cells()).enumerate() {
        let mut expected = y.clone();
        if local && owners[i] != rank {
            expected.incidences.clear();
        }
        if x.checked_incidences().is_ok() != (!local || owners[i] == rank)
            || format!("{x:?}") != format!("{expected:?}")
        {
            return Err(format!("different cell or incidences at {i}"));
        }
    }
    for (i, (x, y)) in a.faces().iter().zip(b.faces()).enumerate() {
        let resident = !incident
            || owners[y.left as usize] == rank
            || owners[y.right.ok_or("periodic face missing neighbour")? as usize] == rank;
        let tensor = resident || i % active.get() == rank;
        if !x.same_surface(y)
            || x.covariance().is_ok() != tensor
            || (tensor && !x.same_metrics(y))
            || x.checked_polygon().is_ok() != resident
            || trial
                .support_ordinals()
                .is_none_or(|rows| rows.binary_search(&i).is_ok())
                != resident
            || (!resident && !x.polygon.is_empty())
        {
            return Err(format!("different face metrics or polygon coverage at {i}"));
        }
        if resident {
            if format!("{x:?}") != format!("{y:?}") {
                return Err(format!("different local polygon at {i}"));
            }
            let left = a
                .face_ref(i)
                .and_then(|f| trial.vertex_supports(f))
                .map_err(|e| e.to_string())?;
            let right = b
                .face_ref(i)
                .and_then(|f| control.vertex_supports(f))
                .map_err(|e| e.to_string())?;
            if left != right {
                return Err(format!("different vertex supports at {i}"));
            }
        }
    }
    layout.agree(b"drift matched")?;
    let faces = a.faces().len();
    let (rows, vertices, planes) = trial.support_counts();
    if let Some(r) = paired {
        let produced = a
            .faces()
            .iter()
            .filter(|f| owners[f.left as usize] == rank)
            .count();
        if r.owned_cells != owned
            || r.incident_faces != rows
            || r.published_faces != produced
            || r.imported_clips > sites.len() - owned
            || (owned == 0 && (r.imported_clips > 0 || r.published_bytes > 0))
        {
            return Err("wrong local pairing totals".into());
        }
        if r.metric_blocks.is_some() != grouped {
            return Err("wrong periodic publication route".into());
        }
        if let Some([made, got, local_distances, remote]) = r.metric_blocks {
            // Derive the number of records independently from the Hilbert cut.
            let mut here = 0;
            let mut all = 0;
            for tile in owners.chunks(HalfSpaceOracle3::MAX_GENERATORS) {
                here += usize::from(tile.contains(&rank));
                all += tile.iter().collect::<std::collections::BTreeSet<_>>().len();
            }
            let per_cell = if local { 113 } else { 97 };
            if made != here
                || made + got != all
                || r.replayed_planes != faces
                || local_distances > produced
                || remote > faces - produced
                || r.published_bytes
                    != 192 * made + per_cell * owned + 41 * produced + 8 * local_distances
                || r.imported_bytes
                    != 192 * got
                        + per_cell * (sites.len() - owned)
                        + 41 * (faces - produced)
                        + 8 * remote
            {
                return Err("unmatched drift block inventory".into());
            }
            println!("BLOCKS {rank} {made} {got} {local_distances} {remote}");
        }
        if local {
            // Differentiate only the owner fans and the independently
            // assigned faces. Compare against rates using all right shifts.
            use moving_mesh::three_d::{PrescribedPolygonRates3, prescribed_motion_rates3};
            let ids = (0..sites.len())
                .filter(|&i| owners[i] == rank)
                .collect::<Vec<_>>();
            let jobs = (0..faces)
                .filter(|j| j % active.get() == rank)
                .collect::<Vec<_>>();
            let rates = layout
                .team
                .install(|| PrescribedPolygonRates3::build_owned(&trial, &w, &ids, &jobs))
                .map_err(|e| e.to_string())?;
            let reference = layout
                .team
                .install(|| prescribed_motion_rates3(b, &w, [0.; 3]))
                .map_err(|e| e.to_string())?;
            let candidate = rates.cells_and_faces();
            let mut third = 0;
            let mut measured = 0;
            for (j, f) in a.faces().iter().enumerate() {
                let mine = owners[f.left as usize] == rank
                    || owners[f.right.ok_or("missing right")? as usize] == rank;
                let found = a.face_ref(j).and_then(|face| candidate.face(face));
                let wanted = mine || j % active.get() == rank;
                if found.is_ok() != wanted {
                    return Err("wrong local motion inventory".into());
                }
                if let Ok(value) = found {
                    third += usize::from(!mine);
                    measured += 1;
                    let expect = b
                        .face_ref(j)
                        .and_then(|face| reference.face(face))
                        .map_err(|e| e.to_string())?;
                    if format!("{value:?}") != format!("{expect:?}") {
                        return Err("wrong assigned face motion".into());
                    }
                }
            }
            for i in ids {
                let value = a
                    .cell_ref(i)
                    .and_then(|cell| candidate.cell(cell))
                    .map_err(|e| e.to_string())?;
                let expect = b
                    .cell_ref(i)
                    .and_then(|cell| reference.cell(cell))
                    .map_err(|e| e.to_string())?;
                if format!("{value:?}") != format!("{expect:?}") {
                    return Err("wrong owner cell derivative".into());
                }
            }
            let [lists, sides, slots, width] = r.incidence_storage;
            if lists != owned
                || sides > slots
                || sides != a.cells().iter().map(|c| c.incidences.len()).sum::<usize>()
            {
                return Err("wrong resident incidence count".into());
            }
            println!("INCIDENCES {rank} {lists} {sides} {slots} {width} {measured} {third}");
        }
        let resident = a
            .faces()
            .iter()
            .filter(|x| x.checked_polygon().is_ok())
            .count();
        if resident != rows || resident != r.resident_polygons {
            return Err("nonincident polygon retained".into());
        }
        for (i, c) in a.cells().iter().enumerate() {
            let complete = !c.incidences.is_empty()
                && c.incidences
                    .iter()
                    .all(|v| !a.faces()[v.face as usize].polygon.is_empty());
            if a.oriented_faces(a.cell_ref(i).map_err(|e| e.to_string())?)
                .is_ok()
                != complete
            {
                return Err("partial surface exposed".into());
            }
        }
        println!(
            "POLYGONS {rank} {resident} {faces} {}",
            r.polygon_check_bytes
        );
        let [kept, sent, received, charge] = r.flux_moments.ok_or("no tensor routing")?;
        if kept != resident + received
            || kept != a.faces().iter().filter(|x| x.covariance().is_ok()).count()
        {
            return Err("unreported face covariance".into());
        }
        println!("TENSORS {rank} {kept} {sent} {received} {charge}");
        let [tiles, checked, reviews, proofs, acks, traffic] =
            r.clip_review.ok_or("missing clip reviews")?;
        println!("REVIEWS {rank} {tiles} {checked} {reviews} {proofs} {acks} {traffic}");
        println!(
            "PAIRED {rank} {} {} {} {} {} {} {} {}",
            r.imported_clips,
            r.certificate_bytes,
            r.moment_bytes,
            r.published_faces,
            r.published_bytes,
            r.imported_bytes,
            u8::from(r.wide_retry),
            r.local_clip_bytes
        );
    }
    println!(
        "DRIFT {mode} {n} {workers} {rank} {owned} {stored} {faces} {rows} {vertices} {planes} {bytes} {other_bytes} {ns} {other_ns}"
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
