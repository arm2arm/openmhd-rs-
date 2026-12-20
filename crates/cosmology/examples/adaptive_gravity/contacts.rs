//! Two periodic PM windows. The first includes a certified contact and
//! the second restarts from the accepted gas and particle checkpoint.
#[path = "contacts/blocks.rs"]
mod blocks;
pub(super) use blocks::run_blocks;
#[path = "contacts/flow.rs"]
mod flow;
#[path = "contacts/induction.rs"]
pub(super) mod induction;
#[path = "contacts/live.rs"]
mod live;
#[path = "contacts/smooth.rs"]
mod smooth;
#[path = "../../../mhd-vector-pot/examples/topology_clocks/fixture.rs"]
mod trajectory;
pub(super) use live::{run_live, run_smooth};

use super::{
    Particle, ParticleMesh, PeriodicMhd3, Result, catalog, checkpoint, initial, joint, snapshot,
    volume,
};
use mhd_core::dot;
use mhd_vector_pot::{
    moving3::{
        event::{EventRefinementReport3, EventStep3},
        local_steps::{AdaptiveSteps3, MovingAdvance3},
    },
    operators3::independent_divergence,
};
use moving_mesh::three_d::{Vec3, fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::cell::RefCell;
use trajectory::{Audit, H, LIMITS};

// Independently predict the opening impulse and its mechanical work
// before replaying the hydrodynamic face history on each refinement.
fn kicked(s: &PeriodicMhd3, field: &[Vec3], dt: f64) -> Vec<[f64; 5]> {
    s.cells()
        .iter()
        .zip(field)
        .map(|(c, g)| {
            let mut u = c.conserved;
            let dv = g.map(|a| a * dt / 2.);
            u[4] += dot([u[1], u[2], u[3]], dv) + 0.5 * u[0] * dot(dv, dv);
            for k in 0..3 {
                u[k + 1] += u[0] * dv[k];
            }
            u
        })
        .collect()
}

fn totals(s: &PeriodicMhd3, dm: &[Particle]) -> [f64; 5] {
    let mut total = [0.; 5];
    for c in s.cells() {
        for (sum, v) in total.iter_mut().zip(c.conserved) {
            *sum += v;
        }
    }
    for p in dm {
        let v = p.canonical_momentum();
        total[0] += p.mass();
        for k in 0..3 {
            total[k + 1] += p.mass() * v[k];
        }
        total[4] += 0.5 * p.mass() * dot(v, v);
    }
    total
}

fn window(
    gas: &mut AdaptiveSteps3,
    dm: &mut Vec<Particle>,
    mesh: &ParticleMesh,
    mode: &str,
    index: usize,
    live: Option<&live::Gravity>,
) -> Result<()> {
    let dt = live.map_or(H, live::Gravity::dt);
    let contact = Some(index) == live.map_or(Some(0), live::Gravity::contact_index);
    let start = totals(gas.synchronized(), dm);
    let mut trial = dm.clone();
    let mut calls = 0;
    let mut reviews = 0;
    let mut work = 0.;
    let mut peak = [0_f64; 2];
    let histories = RefCell::new(std::array::from_fn::<_, 3, _>(|_| Audit::default()));
    let mut flows = live
        .filter(|law| law.flows)
        .map(|_| flow::Record::new(gas.synchronized()));
    let force = |s: &PeriodicMhd3| -> Result<Vec<Vec3>> {
        if calls >= 2 || s.time() != (index + calls) as f64 * dt {
            return Err("wrong gravity clock".into());
        }
        let all = catalog(s, &trial, None)?;
        let field = if let Some(law) = live {
            law.evaluate(mesh, s, &trial, index, calls)?
        } else if mode == "off" {
            vec![[0.; 3]; all.len()]
        } else if mode == "probe-volume" {
            volume::accelerations(mesh, s, &all)?
        } else {
            mesh.forces(&all, 1.)?
        };
        let (fluid, dark) = field.split_at(s.cells().len());
        if dark.len() != trial.len() {
            return Err("incomplete particle force".into());
        }
        for (p, &g) in trial.iter_mut().zip(dark) {
            let (next, w) = joint::kick(*p, g, calls == 0, dt)?;
            work += w;
            *p = next;
        }
        peak[calls] = fluid.iter().flatten().map(|g| g.abs()).fold(0., f64::max);
        if calls == 0 && contact {
            let prev = kicked(s, fluid, dt);
            *histories.borrow_mut() = std::array::from_fn(|_| Audit::new(prev.clone()));
        }
        calls += 1;
        if calls == 2 && mode == "late" {
            return Err("injected closing force failure".into());
        }
        Ok(fluid.to_vec())
    };
    let record = |level: u8, step: &EventStep3, s: &PeriodicMhd3| -> Result<()> {
        if !contact || step.clocks.is_none() || !(8..=10).contains(&level) {
            return Err("unexpected event or missing clocks".into());
        }
        if let Some(trace) = &mut flows {
            trace.observe(level, step);
        }
        histories.borrow_mut()[usize::from(level - 8)].observe(step, s, false, [0.; 3])
    };
    let review = |report: &EventRefinementReport3, s: &PeriodicMhd3| -> Result<()> {
        reviews += 1;
        if s.time() != (index + 1) as f64 * dt || !report.within_candidate_tolerance {
            return Err("incorrect event endpoint".into());
        }
        for (a, b) in histories.borrow().iter().zip(&report.branches) {
            let matched = if mode == "equal" {
                a.mixed == 0 && a.deferred == 0 && a.commits == 27 * a.intervals
            } else {
                a.mixed > 0 && a.deferred_contacts > 0 && a.commits < 27 * a.intervals
            };
            if !matched
                || a.births == 0
                || a.deaths == 0
                || a.intervals != b.intervals
                || a.pending.iter().any(|r| *r != [0.; 5])
            {
                return Err("incomplete changing-contact history".into());
            }
            println!(
                "HISTORY {} {} {} {} {} {} {} {:.17e} {:.17e}",
                b.level,
                a.intervals,
                a.births,
                a.deaths,
                a.mixed,
                a.deferred_contacts,
                a.commits,
                a.max_error,
                b.max_gcl_residual
            );
        }
        if mode == "reject" {
            return Err("injected contact rejection".into());
        }
        Ok(())
    };
    let out = if live.is_some_and(|law| law.flows) {
        gas.advance_kdk_with_event_transfers(dt, LIMITS, force, record, review)
            .map(|(r, book)| (r, Some(book)))
    } else {
        gas.advance_kdk_resolving_events(dt, LIMITS, force, record, review)
            .map(|r| (r, None))
    };
    let (report, book) = match out {
        Err(err)
            if contact
                && reviews == 1
                && ((mode == "reject"
                    && calls == 1
                    && err.to_string() == "injected contact rejection")
                    || (mode == "late"
                        && calls == 2
                        && err.to_string() == "injected closing force failure")) =>
        {
            println!("ROLLBACK {mode} {calls} {reviews}");
            return Ok(());
        }
        other => other?,
    };
    if calls != 2
        || (mode != "off" && peak.contains(&0.))
        || !gas.is_synchronized()
        || gas.synchronized().time() != (index + 1) as f64 * dt
        || (contact
            && (reviews != 1 || !matches!(report.events.as_slice(), [MovingAdvance3::Topology(_)])))
        || (!contact && (reviews != 0 || report.events.is_empty()))
    {
        return Err("unexpected hydro or force staging".into());
    }
    if let Some(case) = live.and_then(|law| law.smooth) {
        let ticks = case.ticks_per_path();
        if case
            .windows
            .is_some_and(|w| report.events.len() != ticks * w)
        {
            return Err("wrong number of mixed hydro windows".into());
        }
        let mut mixed = 0;
        let mut gcl = 0_f64;
        for (j, event) in report.events.iter().enumerate() {
            let MovingAdvance3::Tick(tick) = event else {
                return Err("unplanned transition in smooth control".into());
            };
            if case.windows.is_some() {
                let e = &tick.event;
                let n = case.gas_side.pow(3);
                let phase = j % 4 + 1;
                let counts = match phase {
                    // Plane motion samples both transverse faces at
                    // the finest cadence, even between two slow cells.
                    2 if case.planes() => (n / 2, 3 * n, n),
                    2 => (n / 2, 2 * n, n),
                    4 => (n, 3 * n, n),
                    _ => (0, 0, 0),
                };
                let path_tick = j % ticks + 1;
                let bins = if case.hold {
                    [0, n / 2, n / 2, 0]
                } else {
                    [n / 2, n / 2, 0, 0]
                };
                if e.synchronized != (path_tick == ticks)
                    || (tick.restaging_solves != 0) != (case.planes() && path_tick == 1)
                    || e.cells_per_bin != bins
                    || e.time != dt * (index as f64 + (j + 1) as f64 / report.events.len() as f64)
                    || e.tick * ticks as u32 != e.ticks * path_tick as u32
                    || (
                        e.committed_cells,
                        e.committed_faces,
                        e.committed_mixed_faces,
                    ) != counts
                {
                    return Err("unexpected subcycled cell or face clocks".into());
                }
            }
            mixed += tick.event.committed_mixed_faces;
            if !tick.max_gcl.is_finite() || tick.max_gcl > 1e-10 {
                return Err("smooth geometric closure".into());
            }
            gcl = gcl.max(tick.max_gcl);
        }
        if mixed == 0 {
            return Err("missing mixed clock exchange".into());
        }
        println!("SMOOTH {index} {} {mixed} {gcl:.17e}", report.events.len());
    }
    let end = totals(gas.synchronized(), &trial);
    work += report.opening.work + report.closing.work;
    let residual: [f64; 5] =
        std::array::from_fn(|k| end[k] - start[k] - if k == 4 { work } else { 0. });
    if residual.iter().any(|x| !x.is_finite() || x.abs() > 1e-10) {
        return Err("joint mass, momentum or applied-work imbalance".into());
    }
    if let Some(trace) = flows {
        trace.publish(
            index,
            gas.synchronized(),
            &report.events,
            book.ok_or("lost transfer record")?,
        )?;
    }
    println!(
        "WINDOW {index} {calls} {reviews} {:.17e} {:.17e} {work:.17e} {residual:?}",
        peak[0], peak[1]
    );
    *dm = trial;
    Ok(())
}

pub(super) fn run(mode: &str) -> Result<()> {
    if !matches!(
        mode,
        "off" | "equal" | "mixed" | "reject" | "late" | "probe-centroid" | "probe-volume"
    ) {
        return Err("unknown contact mode".into());
    }
    let mesh = ParticleMesh::new(8, 1.)?;
    let mut solver = trajectory::start("chain", "wave", [0.; 3])?;
    if mode == "equal" {
        solver = solver.with_cell_step_caps(vec![H; 27])?;
    }
    let mut gas = AdaptiveSteps3::new(solver, 8, 17)?;
    let mut dm = initial()?;
    // Evaluate both potential definitions on both trajectories. Keep the
    // historical centroid records, including the original contact controls.
    let measure = |label: &str, s: &PeriodicMhd3, particles: &[Particle]| -> Result<()> {
        snapshot(label, &mesh, s, particles, None)?;
        if matches!(mode, "probe-centroid" | "probe-volume") {
            volume::snapshot(&mut std::io::stdout().lock(), label, &mesh, s, particles)?;
            println!("END_VOLUME");
        }
        Ok(())
    };
    let parent = checkpoint(&gas, &dm, None, 0)?;
    measure("START", gas.synchronized(), &dm)?;
    window(&mut gas, &mut dm, &mesh, mode, 0, None)?;
    if matches!(mode, "reject" | "late") {
        if checkpoint(&gas, &dm, None, 0)? != parent {
            return Err("failed event leaked into the parent".into());
        }
        println!("UNCHANGED");
        return Ok(());
    }
    let saved = checkpoint(&gas, &dm, None, 1)?;
    measure("CONTACT", gas.synchronized(), &dm)?;
    let (mut restart, mut copy, sources) = joint::resume_at(&saved, 1, H)?;
    if sources.is_some() {
        return Err("unexpected remap sites".into());
    }
    window(&mut gas, &mut dm, &mesh, mode, 1, None)?;
    window(&mut restart, &mut copy, &mesh, mode, 1, None)?;
    let final_bytes = checkpoint(&gas, &dm, None, 2)?;
    if !gas.is_finished()
        || !restart.is_finished()
        || final_bytes != checkpoint(&restart, &copy, None, 2)?
    {
        return Err("joint contact restart differs".into());
    }
    let s = gas.synchronized();
    measure("END", s, &dm)?;
    let geometry = OperatorMesh3::from_validated(s.geometry())?;
    let fits = (0..s.cells().len())
        .map(|i| geometry.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&geometry, s.field(), &fits)?;
    for (i, c) in s.cells().iter().enumerate() {
        println!(
            "CELL {i} {:?} {:?} {} {:?} {} {} {}",
            c.conserved,
            c.potential,
            c.phi,
            s.field()[i],
            div.cell_ls[i],
            div.face_mean[i],
            div.face_limited[i]
        );
    }
    for (i, p) in dm.iter().enumerate() {
        println!("DM {i} {:?} {:?}", p.position(), p.canonical_momentum());
    }
    println!("RESTART {:02x?}", mhd_io::digest(&[&final_bytes]));
    Ok(())
}
