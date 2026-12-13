//! Nonexpanding periodic PM diagnostic on changing 3D gas cells and live
//! collisionless sources. See benchmarks/m4/adaptation/GRAVITY.md.
#[path = "../../mhd-vector-pot/examples/adaptive_mesh/fixture.rs"]
mod fixture;
#[path = "adaptive_gravity/sources.rs"]
mod sources;
use sources::Sources;

use cosmology::{ComovingParticle as Particle, EntityId, ParticleId, ParticleMesh, Vec3};
use fixture::DT;
use mhd_core::dot;
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::moving3::{PeriodicMhd3, Result, local_steps::AdaptiveSteps3};
use std::f64::consts::TAU;

const N: usize = 64;

fn initial() -> Result<Vec<Particle>> {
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

fn catalog(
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
        let x = std::array::from_fn(|k| {
            (c.generator.position[k] + c.centroid_offset[k]).rem_euclid(1.)
        });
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

fn kick(p: Particle, g: Vec3, drift: bool) -> Result<(Particle, f64)> {
    let mut x = p.position();
    let v = p.canonical_momentum();
    let u = std::array::from_fn(|k| v[k] + 0.5 * DT * g[k]);
    if drift {
        for k in 0..3 {
            x[k] = (x[k] + DT * u[k]).rem_euclid(1.);
        }
    }
    let mean = std::array::from_fn(|k| 0.5 * (v[k] + u[k]));
    let work = p.mass() * 0.5 * DT * dot(g, mean);
    Ok((
        Particle::from_canonical_momentum(p.id(), p.mass(), x, u)?,
        work,
    ))
}

fn checkpoint(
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

fn resume(data: &[u8], window: usize) -> Result<(AdaptiveSteps3, Vec<Particle>, Option<Sources>)> {
    let (gas, bytes) = AdaptiveSteps3::from_checkpoint(data)?;
    let mut r = Decoder::new(&bytes);
    if r.bytes()? != b"joint-pm-v2"
        || r.usize()? != window
        || r.usize()? != N
        || !gas.is_synchronized()
        || gas.synchronized().time() != window as f64 * DT
    {
        return Err("wrong joint epoch".into());
    }
    let mut dm = Vec::with_capacity(N);
    for i in 0..N {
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

fn snapshot(
    label: &str,
    mesh: &ParticleMesh,
    gas: &PeriodicMhd3,
    dm: &[Particle],
    sources: Option<&Sources>,
) -> Result<()> {
    let energy = mesh.mesh_energy(&catalog(gas, dm, sources)?, 1.)?;
    let mut hydro = [0.; 5];
    let mut dark = [0.; 5];
    let mut mean = [0.; 3];
    let mut pressure = f64::INFINITY;
    for (i, c) in gas.cells().iter().enumerate() {
        for (total, u) in hydro.iter_mut().zip(c.conserved) {
            *total += u;
        }
        let q = gas.primitives()[i];
        for (a, b) in mean.iter_mut().zip(q.magnetic) {
            *a += b * gas.geometry().cells()[i].volume;
        }
        pressure = pressure.min(q.pressure);
    }
    for p in dm {
        let v = p.canonical_momentum();
        dark[0] += p.mass();
        for (a, b) in dark[1..4].iter_mut().zip(v) {
            *a += p.mass() * b;
        }
        dark[4] += 0.5 * p.mass() * dot(v, v);
    }
    print!("{label} {} {} {}", gas.time(), gas.cells().len(), dm.len());
    for x in hydro
        .into_iter()
        .chain(dark)
        .chain([energy.deposited, energy.pairs(), pressure])
        .chain(mean)
    {
        if !x.is_finite() {
            return Err("nonfinite joint diagnostic".into());
        }
        print!(" {x:.17e}");
    }
    println!();
    Ok(())
}

fn execute(mode: &str, retain: bool) -> Result<()> {
    let mesh = ParticleMesh::new(8, 1.)?;
    let mut gas = fixture::setup(4, mode, [0.; 3])?;
    let mut dm = initial()?;
    let mut sources = retain
        .then(|| Sources::new(gas.synchronized()))
        .transpose()?;
    snapshot("START", &mesh, gas.synchronized(), &dm, sources.as_ref())?;
    for window in 0..4 {
        if mode != "fixed" {
            let old = sources::before(gas.synchronized());
            let edits = fixture::edit(&mut gas, window)?;
            let [edit] = edits.as_slice() else {
                return Err("expected one gas edit".into());
            };
            if let Some(s) = &mut sources {
                s.update(&old, gas.synchronized(), edit)?;
            }
        }
        snapshot("EDIT", &mesh, gas.synchronized(), &dm, sources.as_ref())?;
        let mut next = sources.clone();
        let initial = sources::before(gas.synchronized());
        let mut trial = dm.clone();
        let mut calls = 0;
        let mut work = 0.;
        let report = gas.advance_kdk(DT, |sim| {
            if calls == 1 {
                if let Some(s) = &mut next {
                    s.drift(&initial, sim)?;
                }
            }
            let all = catalog(sim, &trial, next.as_ref())?;
            let mut field = if mode == "off" {
                vec![[0.; 3]; all.len()]
            } else {
                mesh.forces(&all, 1.)?
            };
            for (p, g) in trial.iter_mut().zip(field.drain(all.len() - N..)) {
                let (next, w) = kick(*p, g, calls == 0)?;
                work += w;
                *p = next;
            }
            calls += 1;
            match &next {
                Some(s) => s.gather(sim, &field),
                None => Ok(field),
            }
        })?;
        sources = next;
        dm = trial;
        let mut mixed = 0;
        let mut gcl = 0_f64;
        let mut projection = 0_f64;
        for r in &report.events {
            mixed += r.event.committed_mixed_faces;
            gcl = gcl.max(r.max_gcl);
            projection = projection.max(r.event.projection_residual);
        }
        let hydro = report.opening.work + report.closing.work;
        let residual = report.opening.work_residual + report.closing.work_residual;
        println!(
            "KDK {calls} {mixed} {gcl:.17e} {projection:.17e} {hydro:.17e} {work:.17e} {residual:.17e}"
        );
        snapshot("END", &mesh, gas.synchronized(), &dm, sources.as_ref())?;
        let saved = checkpoint(&gas, &dm, sources.as_ref(), window + 1)?;
        println!("HASH {:02x?}", mhd_io::digest(&[&saved]));
        if mode == "resume" && window == 1 {
            (gas, dm, sources) = resume(&saved, window + 1)?;
        }
    }
    if !gas.is_finished() {
        return Err("incomplete joint run".into());
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [mode, n, frame, threads] = args.as_slice() else {
        return Err("expected mode 4 rest|retained threads".into());
    };
    if !matches!(
        mode.as_str(),
        "fixed" | "mixed" | "resume" | "equal" | "off"
    ) || n != "4"
        || !matches!(frame.as_str(), "rest" | "retained")
    {
        return Err("unregistered joint run".into());
    }
    moving_mesh::parallel::with_threads(threads.parse()?, || execute(mode, frame == "retained"))?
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
        let (q, w) = kick(p, [0.25, -0.5, 1.], true)?;
        let (r, v) = kick(q, [0.25, -0.5, 1.], false)?;
        assert_eq!(r.position(), q.position());
        assert_ne!(p.position(), q.position());
        let u = r.canonical_momentum();
        assert_eq!(u, [0.25 * DT, -0.5 * DT, DT]);
        assert_eq!(w + v, 0.5 * r.mass() * dot(u, u));
        Ok(())
    }
}
