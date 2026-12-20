//! Adaptive MHD plus live collisionless matter. MPI partitions gas faces
//! or routes the mixed gas ledger to Peano-Hilbert owners. The force,
//! synchronized edits, source weights and particle state are replicated.
use crate::{fixture, joint};
use cosmology::ParticleMesh;
use mhd_parallel::layout::{Exchange, Layout};
use mhd_vector_pot::moving3::{Result, local_steps::MovingKdk3};
use openmhd_mpi::transport::MpiLayout;
use std::{fs, io::Write};

pub fn run(
    layout: Option<&MpiLayout<'_>>,
    source: &str,
    stop: &str,
    destination: &str,
) -> Result<()> {
    let owners = stop.starts_with("owner-");
    let stop = stop.strip_prefix("owner-").unwrap_or(stop);
    let (begin, mut gas, mut dm, mut sites) = if source == "new" {
        let gas = fixture::setup(4, "mixed", [0.; 3])?;
        let sites = joint::Sources::new(gas.synchronized())?;
        (0, gas, joint::initial()?, Some(sites))
    } else {
        let (gas, dm, sites) = joint::resume(&fs::read(source)?, 1)?;
        if stop != "joint" || sites.is_none() || gas.synchronized().cells().len() != 65 {
            return Err("expected the joint checkpoint after insertion".into());
        }
        (1, gas, dm, sites)
    };
    let end = if stop == "split" { 1 } else { 4 };
    let rank = layout.map_or(0, |l| l.rank());
    let mesh = ParticleMesh::new(8, 1.)?;
    if let Some(l) = layout {
        let initial = joint::checkpoint(&gas, &dm, sites.as_ref(), begin)?;
        l.agree(&initial)?;
        if l.ranks().get() > 1 {
            // Drop one opening force on purpose. Even that rank must join
            // the rejection collective. No rank may start a face sweep.
            let rejected = gas.advance_kdk_with_distributed_faces(fixture::DT, l, |s| {
                if rank == 1 {
                    return Err("deliberately missing rank force".into());
                }
                Ok(vec![[0.; 3]; s.cells().len()])
            });
            if rejected.is_ok()
                || l.work.get() != 0
                || initial != joint::checkpoint(&gas, &dm, sites.as_ref(), begin)?
            {
                return Err("rank-local force failure escaped rollback".into());
            }
            if owners {
                let mut evaluations = 0;
                let rejected = joint::advance_through(
                    &mut gas,
                    &mut dm,
                    &mut sites,
                    |_, all| Ok(mesh.forces(all, 1.)?),
                    |gas, force| {
                        gas.advance_kdk_with_owners(fixture::DT, l, true, |s| {
                            evaluations += 1;
                            let field = force(s)?;
                            if rank == 1 && evaluations == 2 {
                                return Err("declined closing force after migration".into());
                            }
                            Ok(field)
                        })
                    },
                );
                if evaluations != 2
                    || rejected.is_ok()
                    || initial != joint::checkpoint(&gas, &dm, sites.as_ref(), begin)?
                {
                    return Err("late rejection did not restore the joint parent".into());
                }
                println!("ROLLBACK {rank} {begin} {evaluations}");
            }
        }
    }
    let mut faces = 0;
    let mut events = 0;
    let mut pressure = f64::INFINITY;
    let mut gcl = 0_f64;
    let mut budget = 0_f64;
    for window in begin..end {
        let potential = |gas: &mhd_vector_pot::moving3::PeriodicMhd3,
                         dark: &[_],
                         s: Option<&joint::Sources>|
         -> Result<cosmology::MeshEnergy> {
            let all = joint::catalog(gas, dark, s)?;
            Ok(mesh.mesh_energy(&all, 1.)?)
        };
        let old = potential(gas.synchronized(), &dm, sites.as_ref())?;
        joint::edit(&mut gas, &mut sites, window)?;
        let current = potential(gas.synchronized(), &dm, sites.as_ref())?;
        if gas.synchronized().cells().len() != 65 - window % 2
            || (old.deposited - current.deposited).abs() > 1e-12
            || (old.pairs() - current.pairs()).abs() > 1e-12
        {
            return Err("joint edit gate".into());
        }
        let count = gas.synchronized().geometry().faces().len();
        let (report, work) = if let Some(l) = layout.filter(|_| owners) {
            let (r, work) = joint::advance_through(
                &mut gas,
                &mut dm,
                &mut sites,
                |_, all| Ok(mesh.forces(all, 1.)?),
                |gas, force| gas.advance_kdk_with_owners(fixture::DT, l, true, force),
            )?;
            if r.events.iter().filter(|e| e.migration.is_some()).count() != 1 {
                return Err("expected one adaptive owner exchange".into());
            }
            for row in &r.events {
                let m = row.migration.unwrap_or_default();
                println!(
                    "OWNER {rank} {window} {} {} {} {} {} {} {} {}",
                    row.tick.event.tick,
                    row.tick.event.committed_cells,
                    row.local_commits,
                    row.local_pending,
                    usize::from(row.migration.is_some()),
                    m.sent,
                    m.sent_pending,
                    m.received
                );
            }
            (
                MovingKdk3 {
                    opening: r.opening,
                    closing: r.closing,
                    events: r.events.into_iter().map(|r| r.tick).collect(),
                },
                work,
            )
        } else {
            joint::advance(
                &mut gas,
                &mut dm,
                &mut sites,
                &mesh,
                false,
                layout.map(|l| l as &dyn Exchange),
            )?
        };
        let residual = report.opening.work_residual + report.closing.work_residual;
        if report.events.len() != 4
            || !(work.is_finite() && work > 0. && residual <= 1e-10)
            || gas.pending_cells() != 0
        {
            return Err("joint mechanical work or clock gate".into());
        }
        budget = budget.max(residual);
        for r in report.events {
            events += 1;
            faces += count;
            let e = r.event;
            pressure = pressure.min(e.min_pressure);
            gcl = gcl.max(r.max_gcl);
            budget = e.budget.into_iter().map(f64::abs).fold(budget, f64::max);
            if !(e.min_density > 0.
                && e.min_pressure > 0.
                && r.max_gcl <= 1e-12
                && budget <= 1e-10
                && e.projection_residual <= 1e-9)
            {
                return Err("joint hydro gate".into());
            }
        }
        if let Some(l) = layout {
            l.agree(&joint::checkpoint(&gas, &dm, sites.as_ref(), window + 1)?)?;
        }
    }
    let bytes = joint::checkpoint(&gas, &dm, sites.as_ref(), end)?;
    if rank == 0 {
        fs::File::create_new(destination)?.write_all(&bytes)?;
    }
    if let Some(l) = layout {
        println!(
            "JOINT {rank} {} {events} {} {} {} {pressure} {gcl} {budget} {faces} {}",
            l.ranks(),
            l.work.get(),
            l.bytes_received.get(),
            gas.synchronized().cells().len(),
            end - begin
        );
    }
    Ok(())
}
