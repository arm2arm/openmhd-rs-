//! Cross the 512-cell exact clipping tile boundary on a periodic jittered
//! cloud. Compare the complete supported geometry with the independent
//! indexed oracle built by the same executable.
use galaxy_types::{CellId, EntityId};
use mhd_io::digest;
use mhd_parallel::{
    RankTeam,
    layout::Layout,
    partition::{Curve, Partition, Site},
};
use mhd_vector_pot::moving3::Result;
use moving_mesh::three_d::*;
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{num::NonZeroUsize, time::Instant};

fn sites() -> Vec<Generator3> {
    let mut seed = 11602_u64;
    (0..8 * 8 * 9)
        .map(|i| {
            let at = [i % 8, i / 8 % 8, i / 64];
            let position = std::array::from_fn(|k| {
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
                let delta = ((seed >> 48) as f64 - 32768.) / 524288.;
                (at[k] as f64 + 0.5 + delta) / if k == 2 { 9. } else { 8. }
            });
            Generator3 {
                id: CellId::new(EntityId::new(54, i)),
                position,
                winding: Image3([i64::from(at[0] == 0), 0, -1]),
            }
        })
        .collect()
}

fn fingerprint(epoch: &SupportedGeometry3) -> Result<[u8; 32]> {
    // Include every published field except the process-local epoch handle.
    // Debug uses round-trip binary64. Compare within this pinned build only.
    let g = epoch.geometry();
    let mut hash = digest(&[format!("{:?} {:?}", g.domain(), g.quality()).as_bytes()]);
    for c in g.cells() {
        hash = digest(&[&hash, format!("{c:?}").as_bytes()]);
    }
    for (j, f) in g.faces().iter().enumerate() {
        let planes = epoch.vertex_supports(g.face_ref(j)?)?;
        hash = digest(&[&hash, format!("{f:?} {planes:?}").as_bytes()]);
    }
    Ok(hash)
}

fn run(layout: Option<&MpiLayout<'_>>) -> Result<()> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = sites();
    let mut here = sites.len();
    let start = Instant::now();
    let (epoch, census) = if let Some(l) = layout {
        let jobs = sites
            .iter()
            .map(|g| Site {
                id: g.id.entity(),
                position: g.position,
                weight: if g.position[0] < 0.5 { 2 } else { 1 },
            })
            .collect::<Vec<_>>();
        let cut = Partition::with_curve(
            &jobs,
            domain.anchor,
            domain.width,
            l.ranks(),
            Curve::PeanoHilbert,
        )?;
        let owners = jobs
            .iter()
            .map(|s| cut.owner(s.id))
            .collect::<std::result::Result<Vec<_>, _>>()?;
        here = owners.iter().filter(|&&r| r == l.rank()).count();
        HalfSpaceOracle3::build_supported_owned_periodic(domain, &sites, &owners, l, Some(&l.team))?
    } else {
        (
            HalfSpaceOracle3::build_supported_indexed_periodic(domain, &sites)?,
            ClipCensus3::default(),
        )
    };
    let seconds = start.elapsed().as_secs_f64();
    let g = epoch.geometry();
    let q = g.quality();
    let hash = fingerprint(&epoch)?;
    if let Some(l) = layout {
        l.agree(&hash)?;
        if l.work.get() != here as u64
            || census.owners != sites.len()
            || census.retained_planes >= census.candidate_planes
        {
            return Err("unexpected indexed clipping work".into());
        }
    }
    if epoch.is_cartesian_product()
        || g.cells().len() != sites.len()
        || q.relative_volume_closure > 1e-10
    {
        return Err("unexpected indexed geometry".into());
    }
    use std::fmt::Write;
    let mut hex = String::new();
    for x in hash {
        write!(hex, "{x:02x}")?;
    }
    println!(
        "INDEX {} {here} {} {} {} {} {} {} {} {} {:.17e} {seconds:.9} {hex}",
        layout.map_or(0, Layout::rank),
        g.cells().len(),
        g.faces().len(),
        q.predicate_operations,
        q.certified_contact_planes,
        census.candidate_planes,
        census.retained_planes,
        census.bytes,
        layout.map_or(0, |l| l.bytes_received.get()),
        q.relative_volume_closure
    );
    Ok(())
}

fn main() -> Result<()> {
    let mode = std::env::args().nth(1).ok_or("serial or worker count")?;
    if mode == "serial" {
        return run(None);
    }
    let workers = mode.parse::<NonZeroUsize>()?;
    let (u, level) = mpi::initialize_with_threading(Threading::Funneled).ok_or("MPI init")?;
    let world = u.world();
    if level < Threading::Funneled {
        world.abort(2);
    }
    let team = RankTeam::new(workers).unwrap_or_else(|_| world.abort(2));
    let layout = MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert);
    if let Err(e) = run(Some(&layout)) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}
