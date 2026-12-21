//! Compare complete moving checkpoints, including a restart with pending
//! fluxes, across MPI layouts. Use the same executable for the serial run.
#[path = "adaptive/density.rs"]
mod density;
#[path = "../../../crates/mhd-vector-pot/examples/adaptive_mesh/fixture.rs"]
mod fixture;
#[path = "adaptive/gravity.rs"]
mod gravity;
#[path = "../../../crates/cosmology/examples/adaptive_gravity/joint.rs"]
mod joint;
use mhd_parallel::{RankTeam, layout::Layout, partition::Curve};
use mhd_vector_pot::moving3::{Result, local_steps::AdaptiveSteps3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{fs, io::Write, num::NonZeroUsize};

fn segment(layout: Option<&MpiLayout<'_>>, args: &[String]) -> Result<()> {
    if let Some(l) = layout {
        l.agree(args.join("\0").as_bytes())?;
    }
    let [source, stop, destination] = args else {
        return Err("expected new|PATH pending|end PATH".into());
    };
    if let Some(mode) = stop.strip_prefix("owner-density-") {
        return density::run(layout, source, mode, destination);
    }
    if matches!(
        stop.as_str(),
        "split" | "joint" | "owner-split" | "owner-joint"
    ) {
        return gravity::run(layout, source, stop, destination);
    }
    if !matches!(stop.as_str(), "pending" | "end") {
        return Err("unknown adaptive stop".into());
    }
    let key = "adaptive-mpi-v1/mixed/4/4";
    let mut run = if source == "new" {
        fixture::setup(4, "mixed", [0.; 3])?
    } else {
        let bytes = fs::read(source)?;
        let (run, meta) = AdaptiveSteps3::from_checkpoint(&bytes)?;
        if meta != key.as_bytes() || run.pending_cells() == 0 {
            return Err("wrong adaptive restart".into());
        }
        run
    };
    let mut events = 0;
    let mut min_pressure = f64::INFINITY;
    let mut max_gcl = 0_f64;
    let mut max_budget = 0_f64;
    let mut faces = 0;
    let mut edits = 0;
    while !run.is_finished() {
        if run.is_synchronized() {
            let window = (run.synchronized().time() / fixture::DT) as usize;
            let batch = fixture::edit(&mut run, window)?;
            if batch.len() != 1 || run.synchronized().cells().len() != 65 - window % 2 {
                return Err("wrong adaptive catalog".into());
            }
            edits += 1;
        }
        faces += run.synchronized().geometry().faces().len();
        let r = if let Some(l) = layout {
            run.advance_with_distributed_faces(l)?
        } else {
            run.advance()?
        };
        let e = r.event;
        events += 1;
        min_pressure = min_pressure.min(e.min_pressure);
        max_gcl = max_gcl.max(r.max_gcl);
        max_budget = e
            .budget
            .into_iter()
            .map(f64::abs)
            .fold(max_budget, f64::max);

        if !(e.min_density > 0.
            && e.min_pressure > 0.
            && r.max_gcl <= 1e-12
            && max_budget <= 1e-10
            && e.projection_residual <= 1e-9
            && events <= 16)
        {
            return Err("adaptive MPI diagnostic gate".into());
        }
        if stop == "pending" && run.pending_cells() > 0 {
            break;
        }
    }
    if events == 0
        || (stop == "pending") != (run.pending_cells() > 0)
        || (stop == "end") != run.is_finished()
    {
        return Err("adaptive segment did not reach requested stop".into());
    }
    let bytes = run.checkpoint_bytes(key.as_bytes())?;
    if let Some(l) = layout {
        l.agree(&bytes)?;
    }
    let rank = layout.map_or(0, |l| l.rank());
    if rank == 0 {
        fs::File::create_new(destination)?.write_all(&bytes)?;
    }
    if let Some(l) = layout {
        println!(
            "ADAPT {rank} {} {events} {} {} {} {min_pressure} {max_gcl} {max_budget} {faces} {edits}",
            l.ranks(),
            l.work.get(),
            l.bytes_received.get(),
            run.pending_cells()
        );
    }
    Ok(())
}

fn threaded<T: Send>(workers: usize, work: impl FnOnce() -> Result<T> + Send) -> Result<T> {
    mhd_parallel::with_threads(workers, || {
        if mhd_parallel::team_size() != workers {
            return Err("wrong local Rayon team size".into());
        }
        work()
    })?
}

// Distributed Lloyd iterations request direct peer plans. Face routing
// alone also works with the original collective transport.
fn sparse_geometry(mode: &str) -> bool {
    mode.strip_prefix("owner-density-")
        .is_some_and(|s| s.starts_with(density::LOCAL_GEOMETRY))
}

fn main() -> Result<()> {
    let mut args = std::env::args().skip(1);
    let kind = args.next().ok_or("expected serial or thread count")?;
    let args = args.collect::<Vec<_>>();
    if kind == "serial" {
        return segment(None, &args);
    }
    if let Some(size) = kind.strip_prefix("rayon-") {
        return threaded(size.parse()?, || segment(None, &args));
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let threads = kind
        .parse::<NonZeroUsize>()
        .unwrap_or_else(|_| world.abort(2));
    let team = RankTeam::new(threads).unwrap_or_else(|_| world.abort(2));
    let sparse = args.get(1).is_some_and(|s| sparse_geometry(s));
    let layout = MpiLayout::new(&world, team, sparse).with_curve(Curve::PeanoHilbert);
    let layout = if args.get(1).is_some_and(|s| s.starts_with("owner-")) {
        layout.with_peer_halos()
    } else {
        layout
    };
    if let Err(e) = segment(Some(&layout), &args) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn requested_rayon_team_is_active_inside_the_driver() -> Result<()> {
        for n in [1, 4] {
            let sizes = threaded(n, || {
                Ok(mhd_parallel::map(256, |_| mhd_parallel::team_size()))
            })?;
            assert_eq!(sizes, vec![n; 256]);
        }
        for n in [0, mhd_parallel::MAX_CLI_THREADS + 1] {
            assert!(threaded(n, || Ok(())).is_err());
        }
        Ok(())
    }
}

#[test]
fn only_local_geometry_requests_sparse_peer_plans() {
    assert!(sparse_geometry(
        "owner-density-local-slabs-live8-pair3-mixed-one"
    ));
    assert!(sparse_geometry(
        "owner-density-local-slabs-live8-pair3-fine-four"
    ));
    assert!(!sparse_geometry(
        "owner-density-slabs-live8-pair3-mixed-one"
    ));
    assert!(!sparse_geometry("owner-density-live8-pair3-fine-four"));
    assert!(!sparse_geometry("owner-gravity"));
}
