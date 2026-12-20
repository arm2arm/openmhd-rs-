//! Read-only measurements at a synchronized closing state. Do not feed the
//! uncorrected reference force back into the held-pair integration.
use super::{Particle, ParticleMesh, PeriodicMhd3, Result, Source, Vec3, masses};
use cosmology::{CicWindow, VolumeCic};
use std::io::Write;

fn vector(out: &mut impl Write, [x, y, z]: Vec3) -> Result<()> {
    write!(out, " {x:.17e} {y:.17e} {z:.17e}")?;
    Ok(())
}

pub(super) fn record(
    out: &mut impl Write,
    mesh: &ParticleMesh,
    source: &Source<'_>,
    state: &PeriodicMhd3,
    particles: &[Particle],
    index: usize,
    bands: bool,
) -> Result<()> {
    let g = state.geometry();
    let m = masses(state);
    let side = mesh.cells_per_axis();
    let n = particles.len();
    let count = m.len();
    writeln!(
        out,
        "FRAME {index} {side} {count} {n} {:.17e}",
        state.time()
    )?;
    for (i, (c, mass)) in g.cells().iter().zip(&m).enumerate() {
        let id = c.generator.id.entity();
        write!(
            out,
            "GAS {i} {} {} {mass:.17e}",
            id.namespace(),
            id.counter()
        )?;
        vector(out, c.generator.position)?;
        writeln!(out, " {:.17e}", c.volume)?;
    }
    for (i, p) in particles.iter().enumerate() {
        let id = p.id().entity();
        let mass = p.mass();
        write!(
            out,
            "DM {i} {} {} {mass:.17e}",
            id.namespace(),
            id.counter()
        )?;
        vector(out, p.position())?;
        writeln!(out)?;
    }
    let mut sample = |name: &str, mut map: VolumeCic<'_>| -> Result<()> {
        let field = map.forces(g, &m, particles, 1.)?;
        if map.rows().len() != count || field.gas.len() != count || field.particles.len() != n {
            return Err("missing gravity sample".into());
        }
        writeln!(out, "LAW {name}")?;
        for (i, row) in map.rows().iter().enumerate() {
            write!(out, "WEIGHT {i} {}", row.len())?;
            for (node, weight) in row {
                write!(out, " {node} {weight:.17e}")?;
            }
            writeln!(out)?;
        }
        for (i, &v) in field.gas.iter().chain(&field.particles).enumerate() {
            write!(out, "ACC {i}")?;
            vector(out, v)?;
            writeln!(out)?;
        }
        if let Some((limit, _)) = map.band() {
            let e = map.energy(g, &m, particles, 1.)?;
            writeln!(
                out,
                "POT {index} {name} {limit} {} {:.17e} {:.17e}",
                map.interlaces_particles(),
                e.deposited,
                e.particle_diagonal
            )?;
            for (i, p) in e
                .gas_potential
                .iter()
                .chain(&e.particle_potential)
                .enumerate()
            {
                writeln!(out, "PHI {i} {p:.17e}")?;
            }
        }
        if bands {
            let interior = (side - 1) / 2;
            for k in [1, interior]
                .into_iter()
                .take(if interior == 1 { 1 } else { 2 })
            {
                for window in [CicWindow::Raw, CicWindow::Compensated] {
                    map = map.with_band(k, window)?;
                    let a = map.forces(g, &m, particles, 1.)?;
                    let energy = map.energy(g, &m, particles, 1.)?;
                    writeln!(
                        out,
                        "BAND {index} {name} {k} {window:?} {:.17e} {:.17e}",
                        energy.deposited, energy.particle_diagonal
                    )?;
                    let forces = a.gas.iter().chain(&a.particles);
                    let phi = energy
                        .gas_potential
                        .iter()
                        .chain(&energy.particle_potential);
                    for (i, (&f, p)) in forces.zip(phi).enumerate() {
                        write!(out, "MODE {i}")?;
                        vector(out, f)?;
                        writeln!(out, " {p:.17e}")?;
                    }
                }
            }
        }
        Ok(())
    };
    sample("volume", source.reference(state)?)?;
    sample("transport", source.weights(state, &m)?)?;
    writeln!(out, "END {index}")?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{density::deposition::Law, fixture, joint};

    #[test]
    fn measuring_keeps_checkpoint_bytes_and_both_laws() -> Result<()> {
        let mesh = ParticleMesh::new(4, 1.)?;
        let law = Law::Transport;
        let mut gas = fixture::setup_with_cap(4, law.fixture(), [0.; 3], super::super::SUB)?;
        let mut source = Source::new(&mesh, law, gas.synchronized())?;
        let dm = joint::initial()?;
        source.edit(&mut gas, 0)?;
        let before = source.checkpoint(&gas, &dm, 0, false)?;
        let mut bytes = vec![];
        record(
            &mut bytes,
            &mesh,
            &source,
            gas.synchronized(),
            &dm,
            0,
            false,
        )?;
        let mut bands = vec![];
        record(&mut bands, &mesh, &source, gas.synchronized(), &dm, 0, true)?;
        let lines = std::str::from_utf8(&bands)?;
        assert_eq!(lines.matches("BAND ").count(), 4);
        assert_eq!(lines.matches("MODE ").count(), 4 * (63 + 64));
        let ordinary = lines
            .lines()
            .filter(|l| !l.starts_with("BAND ") && !l.starts_with("MODE "));
        assert!(ordinary.eq(std::str::from_utf8(&bytes)?.lines()));
        assert_eq!(before, source.checkpoint(&gas, &dm, 0, false)?);
        let text = std::str::from_utf8(&bytes)?;
        assert!(text.starts_with("FRAME 0 4 63 64 "));
        assert_eq!(text.matches("LAW volume\n").count(), 1);
        assert_eq!(text.matches("LAW transport\n").count(), 1);
        assert_eq!(text.matches("WEIGHT ").count(), 126);
        assert_eq!(text.matches("ACC ").count(), 254);
        assert!(text.ends_with("END 0\n"));
        Ok(())
    }
}
