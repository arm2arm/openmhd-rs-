//! Shared serial and MPI control for periodic PM on adaptive gas.
#[path = "sources.rs"]
mod sources;
pub use sources::Sources;

use crate::fixture::{self, DT};
use cosmology::{ComovingParticle as Particle, EntityId, ParticleId, ParticleMesh, Vec3};
use mhd_core::dot;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::moving3::local_steps::{MovingKdk3, MovingTransfers3};
use mhd_vector_pot::moving3::{PeriodicMhd3, Result, local_steps::AdaptiveSteps3};
use moving_mesh::parallel::layout::Exchange;
use std::f64::consts::TAU;

const N: usize = 64;

fn wrap_unit(x: f64) -> f64 {
    // At a periodic node a negative roundoff displacement can produce
    // exactly one. Use the same half-open box as the PM interpolation.
    let y = x.rem_euclid(1.);
    if y == 1. { 0. } else { y }
}

pub fn initial() -> Result<Vec<Particle>> {
    (0..N)
        .map(|i| {
            let p = [i % 4, (i / 4) % 4, i / 16].map(|j| (j as f64 + 0.25) / 4.);
            let position = std::array::from_fn(|k| p[k] - 0.04 * (TAU * p[k]).sin());
            Ok(Particle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i as u64)),
                4. / N as f64,
                position,
                [0.; 3],
            )?)
        })
        .collect()
}

pub fn catalog(
    gas: &PeriodicMhd3,
    dm: &[Particle],
    sources: Option<&Sources>,
) -> Result<Vec<Particle>> {
    if let Some(map) = sources {
        let mut list = map.particles(gas)?;
        list.extend_from_slice(dm);
        return Ok(list);
    }
    let mut list = Vec::with_capacity(gas.cells().len() + dm.len());
    for (c, s) in gas.geometry().cells().iter().zip(gas.cells()) {
        let x = std::array::from_fn(|k| wrap_unit(c.generator.position[k] + c.centroid_offset[k]));
        list.push(Particle::from_canonical_momentum(
            ParticleId::new(c.generator.id.entity()),
            s.conserved[0],
            x,
            [0.; 3],
        )?);
    }
    list.extend_from_slice(dm);
    Ok(list)
}

pub(super) fn kick(p: Particle, g: Vec3, drift: bool, dt: f64) -> Result<(Particle, f64)> {
    let mut x = p.position();
    let v = p.canonical_momentum();
    let u = std::array::from_fn(|k| v[k] + 0.5 * dt * g[k]);
    if drift {
        for k in 0..3 {
            x[k] = wrap_unit(x[k] + dt * u[k]);
        }
    }
    let mean = std::array::from_fn(|k| 0.5 * (v[k] + u[k]));
    let work = p.mass() * 0.5 * dt * dot(g, mean);
    Ok((
        Particle::from_canonical_momentum(p.id(), p.mass(), x, u)?,
        work,
    ))
}

#[test]
fn kick_keeps_roundoff_drifts_inside_the_periodic_box() -> Result<()> {
    let v = [-f64::EPSILON / 8., -0.125, 0.25];
    let p = Particle::from_canonical_momentum(
        ParticleId::new(EntityId::new(98, 0)),
        1.,
        [0., 0., 0.875],
        v,
    )?;
    let (after, work) = kick(p, [0.; 3], true, 1.)?;
    assert_eq!(after.position(), [0., 0.875, 0.125]);
    assert_eq!(after.canonical_momentum(), v);
    assert_eq!(work, 0.);
    Ok(())
}

pub fn checkpoint(
    gas: &AdaptiveSteps3,
    dm: &[Particle],
    sources: Option<&Sources>,
    window: usize,
) -> Result<Vec<u8>> {
    let mut w = Encoder::new();
    w.bytes(b"joint-pm-v2");
    w.usize(window);
    w.usize(dm.len());
    for p in dm {
        w.u64(p.id().entity().namespace());
        w.u64(p.id().entity().counter());
        w.float(p.mass());
        w.floats(&p.position());
        w.floats(&p.canonical_momentum());
    }
    w.boolean(sources.is_some());
    if let Some(s) = sources {
        s.encode(&mut w);
    }
    gas.checkpoint_bytes(&w.finish())
}

pub fn resume(
    data: &[u8],
    window: usize,
) -> Result<(AdaptiveSteps3, Vec<Particle>, Option<Sources>)> {
    resume_at(data, window, window as f64 * DT)
}

pub(super) fn resume_at(
    data: &[u8],
    window: usize,
    time: f64,
) -> Result<(AdaptiveSteps3, Vec<Particle>, Option<Sources>)> {
    resume_with_count(data, window, time, N)
}

/// The caller supplies the particle count from the registered initial state.
/// A potentially corrupt checkpoint must never set its own allocation limit.
pub(super) fn resume_with_count(
    data: &[u8],
    window: usize,
    time: f64,
    count: usize,
) -> Result<(AdaptiveSteps3, Vec<Particle>, Option<Sources>)> {
    let (gas, bytes) = AdaptiveSteps3::from_checkpoint(data)?;
    let mut r = Decoder::new(&bytes);
    if r.bytes()? != b"joint-pm-v2"
        || r.usize()? != window
        || r.usize()? != count
        || !gas.is_synchronized()
        || gas.synchronized().time() != time
    {
        return Err("wrong joint epoch".into());
    }
    let mut dm = Vec::with_capacity(count);
    for i in 0..count {
        let id = EntityId::new(r.u64()?, r.u64()?);
        if id != EntityId::new(98, i as u64) {
            return Err("unexpected particle identity".into());
        }
        dm.push(Particle::from_canonical_momentum(
            ParticleId::new(id),
            r.float()?,
            r.floats()?,
            r.floats()?,
        )?);
    }
    let sources = if r.boolean()? {
        Some(Sources::decode(&mut r, gas.synchronized())?)
    } else {
        None
    };
    r.finish()?;
    if checkpoint(&gas, &dm, sources.as_ref(), window)? != data {
        return Err("joint restart differs".into());
    }
    Ok((gas, dm, sources))
}

pub fn edit(gas: &mut AdaptiveSteps3, sources: &mut Option<Sources>, window: usize) -> Result<()> {
    let old = sources::before(gas.synchronized());
    let edits = fixture::edit(gas, window)?;
    let [edit] = edits.as_slice() else {
        return Err("expected one gas edit".into());
    };
    if let Some(s) = sources {
        s.update(&old, gas.synchronized(), edit)?;
    }

    Ok(())
}

pub fn advance(
    gas: &mut AdaptiveSteps3,
    dm: &mut Vec<Particle>,
    sources: &mut Option<Sources>,
    mesh: &ParticleMesh,
    disabled: bool,
    layout: Option<&dyn Exchange>,
) -> Result<(MovingKdk3, f64)> {
    advance_using(gas, dm, sources, layout, None, |_, all| {
        if disabled {
            Ok(vec![[0.; 3]; all.len()])
        } else {
            Ok(mesh.forces(all, 1.)?)
        }
    })
}

/// Keep the particle trial private for all choices of gas quadrature.
pub fn advance_using(
    gas: &mut AdaptiveSteps3,
    dm: &mut Vec<Particle>,
    sources: &mut Option<Sources>,
    layout: Option<&dyn Exchange>,
    transfers: Option<&mut MovingTransfers3>,
    evaluate: impl Fn(&PeriodicMhd3, &[Particle]) -> Result<Vec<Vec3>>,
) -> Result<(MovingKdk3, f64)> {
    advance_through(gas, dm, sources, evaluate, |gas, force| {
        match (layout, transfers) {
            (Some(_), Some(_)) => Err("diagnostic requires serial face ownership".into()),
            (Some(l), None) => gas.advance_kdk_with_distributed_faces(DT, l, force),
            (None, None) => gas.advance_kdk(DT, force),
            (None, Some(out)) => {
                let (report, book) = gas.advance_kdk_with_transfers(DT, force)?;
                *out = book;
                Ok(report)
            }
        }
    })
}

type Force<'a> = dyn FnMut(&PeriodicMhd3) -> Result<Vec<Vec3>> + 'a;

/// One private trial for DM and source weights across all gas ownership
/// modes. The gas integrator must execute both kicks atomically.
pub fn advance_through<R>(
    gas: &mut AdaptiveSteps3,
    dm: &mut Vec<Particle>,
    sources: &mut Option<Sources>,
    evaluate: impl Fn(&PeriodicMhd3, &[Particle]) -> Result<Vec<Vec3>>,
    integrate: impl FnOnce(&mut AdaptiveSteps3, &mut Force<'_>) -> Result<R>,
) -> Result<(R, f64)> {
    if dm.len() != N {
        return Err("wrong number of dark matter particles".into());
    }
    let mut next = sources.clone();
    let initial = sources::before(gas.synchronized());
    let mut trial = dm.clone();
    let mut calls = 0;
    let mut work = 0.;
    let mut force = |sim: &PeriodicMhd3| -> Result<Vec<Vec3>> {
        if calls == 1 {
            if let Some(s) = &mut next {
                s.drift(&initial, sim)?;
            }
        }
        let all = catalog(sim, &trial, next.as_ref())?;
        let mut field = evaluate(sim, &all)?;
        if field.len() != all.len() {
            return Err("incomplete joint force".into());
        }
        for (p, g) in trial.iter_mut().zip(field.drain(all.len() - N..)) {
            let (next, w) = kick(*p, g, calls == 0, DT)?;
            work += w;
            *p = next;
        }
        if !work.is_finite() {
            return Err("nonfinite particle work".into());
        }
        calls += 1;
        match &next {
            Some(s) => s.gather(sim, &field),
            None => Ok(field),
        }
    };
    let report = integrate(gas, &mut force)?;
    if calls != 2 {
        return Err("invalid gravity stages".into());
    }
    *sources = next;
    *dm = trial;
    Ok((report, work))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn deposit_and_gather_are_transposes_across_two_edits() -> Result<()> {
        let mut gas = fixture::setup(4, "mixed", [0.; 3])?;
        let mut map = Sources::new(gas.synchronized())?;
        let initial = map.particles(gas.synchronized())?;
        let force = (0..N)
            .map(|i| [i as f64 / 31., -0.5, (i as f64).cos()])
            .collect::<Vec<_>>();
        for i in 0..2 {
            let old = sources::before(gas.synchronized());
            let edits = fixture::edit(&mut gas, i)?;
            let s = gas.synchronized();
            map.update(&old, s, &edits[0])?;
            let particles = map.particles(s)?;
            let field = map.gather(s, &force)?;
            for (p, q) in initial.iter().zip(&particles) {
                assert_eq!(p.position(), q.position());
                assert!((p.mass() - q.mass()).abs() < 1e-14);
            }
            for k in 0..3 {
                let a = particles
                    .iter()
                    .zip(&force)
                    .map(|(p, g)| p.mass() * g[k])
                    .sum::<f64>();
                let b = s
                    .cells()
                    .iter()
                    .zip(&field)
                    .map(|(p, g)| p.conserved[0] * g[k])
                    .sum::<f64>();
                assert!((a - b).abs() < 1e-13);
            }
            let mut w = Encoder::new();
            map.encode(&mut w);
            let bytes = w.finish();
            let mut r = Decoder::new(&bytes);
            map = Sources::decode(&mut r, s)?;
            r.finish()?;
            assert_eq!(particles, map.particles(s)?);
        }
        Ok(())
    }

    #[test]
    fn opening_drifts_once_and_both_impulses_do_work() -> Result<()> {
        let p = initial()?[0];
        let (q, w) = kick(p, [0.25, -0.5, 1.], true, DT)?;
        let (r, v) = kick(q, [0.25, -0.5, 1.], false, DT)?;
        assert_eq!(r.position(), q.position());
        assert_ne!(p.position(), q.position());
        let u = r.canonical_momentum();
        assert_eq!(u, [0.25 * DT, -0.5 * DT, DT]);
        assert_eq!(w + v, 0.5 * r.mass() * dot(u, u));
        Ok(())
    }
}
