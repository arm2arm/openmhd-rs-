//! Fixed mass hysteresis with live volume-CIC gravity and three force bins.
#[path = "density/deposition.rs"]
mod deposition;
#[path = "density/probe.rs"]
mod probe;
#[path = "density/slab.rs"]
mod slab;
#[path = "density/timing.rs"]
mod timing;
use crate::{
    fixture::{self, DT},
    gravity, joint,
};
use cosmology::{ComovingParticle as Particle, ParticleMesh, Vec3, VolumeKickBins};
use deposition::{Law, Source};
use mhd_core::dot;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use mhd_parallel::layout::Layout;
use mhd_vector_pot::{
    moving3::{CellAction3, PeriodicMhd3, Result, local_steps::AdaptiveSteps3},
    operators3::independent_divergence,
};
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
use openmhd_mpi::transport::MpiLayout;
use std::{fs, io::Write};

const LOWER: f64 = 0.36 / 64.;
const UPPER: f64 = 1.45 / 64.;
const SUB: f64 = DT / 4.;
const LIMIT: usize = 1_000_000;

fn masses(s: &PeriodicMhd3) -> Vec<f64> {
    s.cells().iter().map(|u| u.conserved[0]).collect()
}

fn totals(s: &PeriodicMhd3, dm: &[Particle]) -> [f64; 5] {
    let mut total = [0.; 5];
    for u in s.cells() {
        for (sum, q) in total.iter_mut().zip(u.conserved) {
            *sum += q;
        }
    }
    for p in dm {
        let v = p.canonical_momentum();
        total[0] += p.mass();
        for (sum, x) in total[1..4].iter_mut().zip(v) {
            *sum += p.mass() * x;
        }
        total[4] += 0.5 * p.mass() * dot(v, v);
    }
    total
}

fn diagnostics(
    s: &PeriodicMhd3,
    dm: &[Particle],
    source: &Source<'_>,
    slabs: Option<&MpiLayout<'_>>,
) -> Result<[f64; 4]> {
    let g = s.geometry();
    let m = masses(s);
    let weights = source.weights(s, &m);
    let binding = if let Some(l) = slabs {
        // Match the source preparation decision before a collective solve.
        // Each live particle contributes on exactly one rank. Gas is still
        // replicated at the input, with deposition partitioned internally.
        l.agree(&[u8::from(weights.is_ok())])?;
        let local = &dm[cosmology::slab_range(dm.len(), l)];
        let (energy, _) = weights?.distributed_binding(l, g, &m, local, 1.)?;
        energy.binding()
    } else {
        let e = weights?.energy(g, &m, dm, 1.)?;
        e.deposited - e.particle_diagonal
    };
    let op = OperatorMesh3::from_validated(g)?;
    let fits = (0..s.cells().len())
        .map(|i| op.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&op, s.field(), &fits)?;
    let mut out = [binding, 0., 0., 0.];
    for (x, v) in out[1..]
        .iter_mut()
        .zip([div.cell_ls, div.face_mean, div.face_limited])
    {
        for z in v {
            if !z.is_finite() {
                return Err("nonfinite magnetic divergence".into());
            }
            *x = x.max(z.abs());
        }
    }
    if !out[0].is_finite() {
        return Err("nonfinite volume potential".into());
    }
    Ok(out)
}

fn save(gas: &AdaptiveSteps3, dm: &[Particle], index: usize, fine: bool) -> Result<Vec<u8>> {
    let mut w = Encoder::new();
    w.bytes(b"adaptive-volume-density-v1");
    w.boolean(fine);
    w.usize(index);
    w.bytes(&joint::checkpoint(gas, dm, None, index)?);
    Ok(seal(1, &w.finish()))
}

fn restore(saved: &[u8], fine: bool) -> Result<(usize, AdaptiveSteps3, Vec<Particle>)> {
    let mut r = Decoder::new(unseal(saved, 1)?);
    if r.bytes()? != b"adaptive-volume-density-v1" || r.boolean()? != fine {
        return Err("wrong gravity control".into());
    }
    let i = r.usize()?;
    if !matches!(i, 1 | 8) {
        return Err("unregistered restart boundary".into());
    }
    let (gas, dm, sites) = joint::resume(r.bytes()?, i)?;
    r.finish()?;
    if sites.is_some() || save(&gas, &dm, i, fine)? != saved {
        return Err("invalid density restart".into());
    }
    Ok((i, gas, dm))
}

pub(super) const LOCAL_GEOMETRY: &str = "local-slabs-";

#[derive(Clone, Copy, PartialEq)]
enum Route {
    SharedGravity,
    Slabs,
    LocalGeometry,
}

fn block(
    layout: Option<&MpiLayout<'_>>,
    source: &Source<'_>,
    route: Route,
    index: usize,
    fine: bool,
    gas: &mut AdaptiveSteps3,
    dm: &mut Vec<Particle>,
) -> Result<([f64; 5], f64)> {
    let level = |id: u64| if fine { 2 } else { (id % 3) as u8 };
    let g = gas.synchronized().geometry();
    let fluid = g
        .cells()
        .iter()
        .map(|c| level(c.generator.id.entity().counter()))
        .collect::<Vec<_>>();
    let dark = dm
        .iter()
        .map(|p| level(p.id().entity().counter()))
        .collect::<Vec<_>>();
    let bins = VolumeKickBins::new(g, &fluid, dm, &dark)?;
    if bins.intervals() != 4
        || (!fine && (0..=2).any(|k| !fluid.contains(&k) || !dark.contains(&k)))
    {
        return Err("missing gravity level".into());
    }
    let mut history = bins.held_kicks();
    let mut slabs = layout
        .filter(|_| route != Route::SharedGravity)
        .map(|l| (l, bins.slab_kicks(l)));
    let start = totals(gas.synchronized(), dm);
    let mut trial = dm.clone();
    let mut calls = 0;
    let mut dark_work = 0.;
    let mut max_force_defect = 0_f64;
    let force = |s: &PeriodicMhd3, i: u32| -> Result<Vec<Vec3>> {
        let on_time = i == calls && s.time() == index as f64 * DT + f64::from(i) * SUB;
        let g = s.geometry();
        let m = masses(s);
        let weights = source.weights(s, &m);
        if let Some((l, _)) = &slabs {
            l.agree(&[u8::from(on_time), u8::from(weights.is_ok())])?;
        }
        if !on_time {
            return Err("missed gravity sample".into());
        }
        let weights = weights?;
        let field = if let Some((l, distributed)) = &mut slabs {
            let before = l.bytes_received.get();
            let kick = distributed.evaluate(&weights, g, &m, &trial, 1., i)?;
            let solves = kick.solves;
            let targets = kick.weighted.gas.len() + kick.weighted.particles.len();
            let traffic = l.bytes_received.get() - before;
            let all = slab::assemble(l, index, i, m.len(), trial.len(), kick)?;
            eprintln!(
                "KICK {} {index} {i} {solves} {targets} {} {traffic} {}",
                l.rank(),
                distributed.retained_rows(),
                l.bytes_received.get() - before - traffic
            );
            all
        } else {
            history.evaluate(&weights, g, &m, &trial, 1., i)?.weighted
        };
        if field.gas.len() != m.len() || field.particles.len() != trial.len() {
            return Err("incomplete PM field".into());
        }
        let mut defect = [0.; 3];
        for (mass, a) in m
            .into_iter()
            .chain(trial.iter().map(Particle::mass))
            .zip(field.gas.iter().chain(&field.particles))
        {
            for k in 0..3 {
                defect[k] += mass * a[k];
            }
        }
        if defect.iter().any(|x| !x.is_finite() || x.abs() > 1e-10) {
            return Err("nonreciprocal volume force".into());
        }
        max_force_defect = defect
            .into_iter()
            .map(f64::abs)
            .fold(max_force_defect, f64::max);
        for (p, a) in trial.iter_mut().zip(field.particles) {
            for drift in [false, true] {
                if (!drift && i == 0) || (drift && i == 4) {
                    continue;
                }
                let (next, w) = joint::kick(*p, a, drift, SUB)?;
                *p = next;
                dark_work += w;
            }
        }
        calls += 1;
        Ok(field.gas)
    };
    let reports = if let Some(l) = layout {
        let ticks = if route == Route::LocalGeometry {
            gas.advance_kdk_block_with_local_geometry(DT, 2, l, true, force)?
        } else {
            gas.advance_kdk_block_with_owners(DT, 2, l, true, force)?
        };
        ticks
            .into_iter()
            .enumerate()
            .map(|(j, r)| gravity::unpack(l.rank(), index * 4 + j, r))
            .collect::<Result<Vec<_>>>()?
    } else {
        gas.advance_kdk_block(DT, 2, force)?
    };
    if calls != 5
        || reports.len() != 4
        || !gas.is_synchronized()
        || gas.synchronized().time() != (index + 1) as f64 * DT
    {
        return Err("incomplete gravity block".into());
    }
    let mut gas_work = 0.;
    let mut pressure = f64::INFINITY;
    let mut gcl = 0_f64;
    let mut mixed = 0;
    for r in reports {
        if r.events.len() != 4 {
            return Err("incomplete gas clock".into());
        }
        gas_work += r.opening.work + r.closing.work;
        for t in r.events {
            let e = t.event;
            if !(e.min_density > 0.
                && e.min_pressure > 0.
                && e.rejected_trials == 0
                && e.projection_residual <= 1e-9
                && t.max_gcl <= 1e-12)
            {
                return Err("invalid moving gas step".into());
            }
            pressure = pressure.min(e.min_pressure);
            mixed += e.committed_mixed_faces;
            gcl = gcl.max(t.max_gcl);
        }
    }
    let end = totals(gas.synchronized(), &trial);
    let residual = end[4] - start[4] - gas_work - dark_work;
    if mixed == 0
        || !residual.is_finite()
        || residual.abs() > 1e-10
        || (0..4).any(|k| !(end[k] - start[k]).is_finite() || (end[k] - start[k]).abs() > 1e-10)
    {
        return Err("joint mechanical budget".into());
    }
    *dm = trial;
    Ok((
        [gas_work, dark_work, residual, pressure, gcl],
        max_force_defect,
    ))
}

pub fn run(layout: Option<&MpiLayout<'_>>, source: &str, mode: &str, dest: &str) -> Result<()> {
    if mode == "timing" && layout.is_none() {
        return timing::run(source, dest);
    }
    let (route, mode) = if let Some(name) = mode.strip_prefix(LOCAL_GEOMETRY) {
        (Route::LocalGeometry, name)
    } else if let Some(name) = mode.strip_prefix("slabs-") {
        (Route::Slabs, name)
    } else {
        (Route::SharedGravity, mode)
    };
    if route != Route::SharedGravity && layout.is_none() {
        return Err("slab kicks need an MPI layout".into());
    }
    let bands = mode.strip_prefix("bands-");
    let probe = bands.or_else(|| mode.strip_prefix("probe-"));
    let mode = probe.unwrap_or(mode);
    let (law, side, mode) = Law::parse(mode);
    if probe.is_some()
        && (layout.is_some() || !law.fitted() || (bands.is_some() && law != Law::Transport))
    {
        return Err("use a serial transported trajectory for the force probe".into());
    }
    let (schedule, limit) = mode.split_once('-').ok_or("expected schedule and stop")?;
    let fine = match schedule {
        "fine" => true,
        "mixed" => false,
        _ => return Err("unknown force schedule".into()),
    };
    let end = match limit {
        "one" => 1,
        "four" if matches!(law, Law::Band { .. }) => 4,
        "half" => 8,
        "end" => 16,
        _ => return Err("unknown density stop".into()),
    };
    let mesh = ParticleMesh::new(side, 1.)?;
    let (begin, mut gas, mut dm, mut pm) = if source == "new" {
        let gas = fixture::setup_with_cap(4, law.fixture(), [0.; 3], SUB)?;
        let pm = Source::new(&mesh, law, gas.synchronized())?;
        (0, gas, joint::initial()?, pm)
    } else {
        Source::resume(&mesh, law, &fs::read(source)?, fine)?
    };
    if begin >= end {
        return Err("empty density segment".into());
    }
    let root = layout.is_none_or(|l| l.rank() == 0);
    let mut bytes = pm.checkpoint(&gas, &dm, begin, fine)?;
    if let Some(l) = layout {
        l.agree(&digest(&[&bytes]))?;
    }
    let energy_slabs = layout.filter(|_| route != Route::SharedGravity);
    let mut previous = diagnostics(gas.synchronized(), &dm, &pm, energy_slabs)?;
    for index in begin..end {
        let start = totals(gas.synchronized(), &dm);
        let before = masses(gas.synchronized());
        let min = before.iter().copied().fold(f64::INFINITY, f64::min);
        let max = before.iter().copied().fold(0., f64::max);
        let expected = if min < LOWER {
            CellAction3::Merge
        } else if max > UPPER {
            CellAction3::Split
        } else {
            CellAction3::Keep
        };
        let (edits, fit) = pm.edit(&mut gas, index)?;
        let action = edits.first().map_or(CellAction3::Keep, |e| e.action);
        if action != expected || edits.len() > 1 {
            return Err("wrong mass decision".into());
        }
        let post = totals(gas.synchronized(), &dm);
        if (0..5).any(|k| !post[k].is_finite() || (post[k] - start[k]).abs() > 1e-10) {
            return Err("edit altered joint totals".into());
        }
        if let Some(l) = energy_slabs {
            // The after-edit energy is a collective only when there was an edit.
            l.agree(&[u8::from(edits.is_empty())])?;
        }
        let after = if edits.is_empty() {
            previous
        } else {
            diagnostics(gas.synchronized(), &dm, &pm, energy_slabs)?
        };
        let (work, defect) = block(layout, &pm, route, index, fine, &mut gas, &mut dm)?;
        let next = diagnostics(gas.synchronized(), &dm, &pm, energy_slabs)?;
        bytes = pm.checkpoint(&gas, &dm, index + 1, fine)?;
        if let Some(l) = layout {
            l.agree(&digest(&[&bytes]))?;
        }
        if root {
            if probe.is_some() {
                let mut out = std::io::stdout().lock();
                probe::record(
                    &mut out,
                    &mesh,
                    &pm,
                    gas.synchronized(),
                    &dm,
                    index,
                    bands.is_some(),
                )?;
            }
            if law.fitted() {
                let [ag, ad] = pm.comparison(gas.synchronized(), &dm)?;
                println!(
                    "FIT {index} {side} {} {:.17e} {defect:.17e} {ag:.17e} {ad:.17e}",
                    fit.iterations, fit.residual
                );
            }
            let target = edits
                .first()
                .map_or("-".to_owned(), |e| e.target.entity().to_string());
            let site = edits
                .first()
                .map_or("-".to_owned(), |e| e.site.id.entity().to_string());
            let mut line = format!(
                "DENSITY {index} {action:?} {target} {site} {}",
                gas.synchronized().cells().len()
            );
            for v in [
                min,
                max,
                start[4],
                post[4],
                totals(gas.synchronized(), &dm)[4],
            ]
            .into_iter()
            .chain(previous)
            .chain(after)
            .chain(next)
            .chain(work)
            {
                line.push_str(&format!(" {v:.17e}"));
            }
            println!("{line}");
        }
        previous = next;
    }
    if gas.is_finished() != (end == 16) {
        return Err("wrong gravity endpoint".into());
    }
    if root {
        fs::File::create_new(dest)?.write_all(&bytes)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn density_restart_binds_force_rule_and_epoch() -> Result<()> {
        let gas = fixture::setup_with_cap(4, "nonlinear", [0.; 3], SUB)?;
        let dm = joint::initial()?;
        let initial = save(&gas, &dm, 0, false)?;
        assert!(restore(&initial, false).is_err());
        let wrong = save(&gas, &dm, 1, false)?;
        assert!(restore(&wrong, true).is_err());
        assert!(restore(&wrong, false).is_err());
        Ok(())
    }
}
