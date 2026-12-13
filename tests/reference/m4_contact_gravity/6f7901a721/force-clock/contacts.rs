//! Two periodic PM windows. The first includes a certified contact and
//! the second restarts from the accepted gas and particle checkpoint.
#[path = "../../../mhd-vector-pot/examples/topology_clocks/fixture.rs"]
mod trajectory;

use super::{
    Particle, ParticleMesh, PeriodicMhd3, Result, catalog, checkpoint, initial, joint, snapshot,
};
use mhd_core::dot;
use mhd_vector_pot::{
    moving3::local_steps::{AdaptiveSteps3, MovingAdvance3},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{Vec3, fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::cell::RefCell;
use trajectory::{Audit, H, LIMITS};

// Independently predict the opening impulse and its mechanical work
// before replaying the hydrodynamic face history on each refinement.
fn kicked(s: &PeriodicMhd3, field: &[Vec3], h: f64) -> Vec<[f64; 5]> {
    s.cells()
        .iter()
        .zip(field)
        .map(|(c, g)| {
            let mut u = c.conserved;
            let dv = g.map(|a| a * h / 2.);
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
    n: usize,
    group: usize,
) -> Result<()> {
    let h = H / n as f64;
    let contact = index == 3 * n / 8;
    let active = [index % group == 0, (index + 1) % group == 0];
    let start = totals(gas.synchronized(), dm);
    let mut trial = dm.clone();
    let mut calls = 0;
    let mut reviews = 0;
    let mut work = 0.;
    let mut peak = [0_f64; 2];
    let histories = RefCell::new(std::array::from_fn::<_, 3, _>(|_| Audit::default()));
    let out = gas.advance_kdk_resolving_events(
        h,
        LIMITS,
        |s| {
            if calls >= 2 || s.time() != (index + calls) as f64 * h {
                return Err("wrong gravity clock".into());
            }
            let all = catalog(s, &trial, None)?;
            let field = if !active[calls] {
                vec![[0.; 3]; all.len()]
            } else {
                mesh.forces(&all, 1.)?
                    .into_iter()
                    .map(|g| g.map(|a| a * group as f64))
                    .collect()
            };
            let (fluid, dark) = field.split_at(s.cells().len());
            if dark.len() != trial.len() {
                return Err("incomplete particle force".into());
            }
            for (p, &g) in trial.iter_mut().zip(dark) {
                let (next, w) = joint::kick(*p, g, calls == 0, h)?;
                work += w;
                *p = next;
            }
            peak[calls] = fluid.iter().flatten().map(|g| g.abs()).fold(0., f64::max);
            if calls == 0 && contact {
                let prev = kicked(s, fluid, h);
                *histories.borrow_mut() = std::array::from_fn(|_| Audit::new(prev.clone()));
            }
            calls += 1;
            if calls == 2 && mode == "late" {
                return Err("injected closing force failure".into());
            }
            Ok(fluid.to_vec())
        },
        |level, step, s| {
            if !contact || step.clocks.is_none() || !(8..=10).contains(&level) {
                return Err("unexpected event or missing clocks".into());
            }
            histories.borrow_mut()[usize::from(level - 8)].observe(step, s, false, [0.; 3])
        },
        |report, s| {
            reviews += 1;
            if s.time() != (index + 1) as f64 * h || !report.within_candidate_tolerance {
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
        },
    );
    let report = match out {
        Err(err)
            if index == 0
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
        || peak.map(|p| p > 0.) != active
        || !gas.is_synchronized()
        || gas.synchronized().time() != (index + 1) as f64 * h
        || (contact
            && (reviews != 1 || !matches!(report.events.as_slice(), [MovingAdvance3::Topology(_)])))
        || (!contact && (reviews != 0 || report.events.is_empty()))
    {
        return Err("unexpected hydro or force staging".into());
    }
    let end = totals(gas.synchronized(), &trial);
    work += report.opening.work + report.closing.work;
    let residual: [f64; 5] =
        std::array::from_fn(|k| end[k] - start[k] - if k == 4 { work } else { 0. });
    if residual.iter().any(|x| !x.is_finite() || x.abs() > 1e-10) {
        return Err("joint mass, momentum or applied-work imbalance".into());
    }
    println!(
        "WINDOW {index} {calls} {reviews} {:.17e} {:.17e} {work:.17e} {residual:?}",
        peak[0], peak[1]
    );
    *dm = trial;
    Ok(())
}

fn carriers(s: &PeriodicMhd3, dm: &[Particle], mesh: &ParticleMesh) -> Result<()> {
    let list = catalog(s, dm, None)?;
    let forces = mesh.forces(&list, 1.)?;
    if forces.len() != 91 {
        return Err("wrong gravity carrier count".into());
    }
    for (i, (p, g)) in list.iter().zip(forces).enumerate() {
        let v = if i < 27 {
            let u = s.cells()[i].conserved;
            [u[1] / u[0], u[2] / u[0], u[3] / u[0]]
        } else {
            p.canonical_momentum()
        };
        println!(
            "SAMPLE {i} {:.17e} {:?} {:?} {:?}",
            p.mass(),
            p.position(),
            v,
            g
        );
    }
    Ok(())
}

pub(super) fn run(mode: &str) -> Result<()> {
    let get = |key| -> Result<usize> { Ok(std::env::var(key)?.parse()?) };
    let n = get("SUBDIV")?;
    let group = get("GROUP")?;
    let side = get("SIDE")?;
    if mode != "mixed" || ![1, 4, 8].contains(&n) || !group.is_power_of_two() || group > n {
        return Err("invalid measurement settings".into());
    }
    let h = H / n as f64;
    let mesh = ParticleMesh::new(side, 1.)?;
    let solver = trajectory::start("chain", "wave", [0.; 3])?.with_cell_step_caps(
        (0..27)
            .map(|i| if i % 3 == 1 { h / 2. } else { h })
            .collect(),
    )?;
    let mut gas = AdaptiveSteps3::new(solver, 8, 17)?;
    let mut dm = initial()?;
    snapshot("START", &mesh, gas.synchronized(), &dm, None)?;
    carriers(gas.synchronized(), &dm, &mesh)?;
    for index in 0..n {
        window(&mut gas, &mut dm, &mesh, mode, index, n, group)?;
        let label = if index + 1 == n { "CONTACT" } else { "INNER" };
        snapshot(label, &mesh, gas.synchronized(), &dm, None)?;
        carriers(gas.synchronized(), &dm, &mesh)?;
    }
    let saved = checkpoint(&gas, &dm, None, n)?;
    let (mut restart, mut copy, sources) = joint::resume_at(&saved, n, H)?;
    if sources.is_some() {
        return Err("unexpected remap sites".into());
    }
    for index in n..2 * n {
        window(&mut gas, &mut dm, &mesh, mode, index, n, group)?;
        window(&mut restart, &mut copy, &mesh, mode, index, n, group)?;
        if index + 1 != 2 * n {
            snapshot("INNER", &mesh, gas.synchronized(), &dm, None)?;
        }
        carriers(gas.synchronized(), &dm, &mesh)?;
    }
    let final_bytes = checkpoint(&gas, &dm, None, 2 * n)?;
    if !gas.is_finished()
        || !restart.is_finished()
        || final_bytes != checkpoint(&restart, &copy, None, 2 * n)?
    {
        return Err("joint contact restart differs".into());
    }
    let s = gas.synchronized();
    snapshot("END", &mesh, s, &dm, None)?;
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
