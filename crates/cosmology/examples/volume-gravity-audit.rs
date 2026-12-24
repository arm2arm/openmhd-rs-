//! Source-resolved gravity at the archived chain's nine possible kick epochs.
//! Each input row is epoch, 27 gas masses, then 64 particle (mass,x,y,z) records.
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh, Vec3};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, ValidatedGeometry3, fit::SampleKey3,
};
use std::io::{self, BufRead, Write};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;

fn geometry(epoch: usize) -> Result<ValidatedGeometry3> {
    // Independent reconstruction of the prescribed "chain" from topology_clocks/fixture.rs.
    // Positions, speed and times are dyadic. No evolution or interpolation is used.
    if epoch > 8 {
        return Err("invalid gravity epoch".into());
    }
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..27)
        .map(|i| {
            let mut position = [i % 3, i / 3 % 3, i / 9].map(|j| [0.125, 0.4375, 0.8125][j]);
            if i == 13 {
                position[0] += (epoch as f64 / 4. - (0.375 + 1. / 2048.)) / 2048.;
            }
            Generator3 {
                position,
                winding: Image3::ZERO,
                id: SampleKey3::from_words(7, i as u64, Image3::ZERO).owner,
            }
        })
        .collect::<Vec<_>>();
    Ok(HalfSpaceOracle3::build(domain, &sites)?)
}

fn field(out: &mut impl Write, a: Vec3, b: Vec3) -> io::Result<()> {
    for v in a.into_iter().chain(b) {
        write!(out, " {v:.17e}")?;
    }
    Ok(())
}

fn evaluate(mesh: &ParticleMesh, row: &str, out: &mut impl Write) -> Result<()> {
    let mut fields = row.split_whitespace();
    let epoch = fields.next().ok_or("missing epoch")?.parse()?;
    let v = fields
        .map(str::parse::<f64>)
        .collect::<std::result::Result<Vec<_>, _>>()?;
    if v.len() != 27 + 64 * 4 || v.iter().any(|x| !x.is_finite()) {
        return Err("expected a complete finite catalogue".into());
    }
    let (gas, particles) = v.split_at(27);
    let dm = particles
        .as_chunks::<4>()
        .0
        .iter()
        .enumerate()
        .map(|(i, p)| -> Result<_> {
            if p[1..].iter().any(|x| !(0. ..1.).contains(x)) {
                return Err("expected canonical point".into());
            }
            Ok(ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i as u64)),
                p[0],
                [p[1], p[2], p[3]],
                [0.; 3],
            )?)
        })
        .collect::<Result<Vec<_>>>()?;
    let g = geometry(epoch)?;
    let rows = mesh.volume_cic(&g, 1_000_000)?;
    let q = rows.interactions(&g, gas, &dm, 1.)?;
    writeln!(
        out,
        "ENERGY {epoch} {:.17e} {:.17e} {:.17e}",
        q.gas_self, q.gas_particle, q.particle_pairs
    )?;
    for (i, c) in g.cells().iter().enumerate() {
        if c.generator.id.entity() != EntityId::new(7, i as u64) {
            return Err("unexpected cell order".into());
        }
        write!(out, "CELL {i} {:.17e}", c.volume)?;
        field(out, q.from_gas.gas[i], q.from_particles.gas[i])?;
        for (j, w) in &rows.rows()[i] {
            write!(out, " {j} {w:.17e}")?;
        }
        writeln!(out)?;
    }
    for i in 0..dm.len() {
        write!(out, "DM {i}")?;
        field(out, q.from_gas.particles[i], q.from_particles.particles[i])?;
        writeln!(out)?;
    }
    Ok(())
}

fn main() -> Result<()> {
    let workers: usize = std::env::args().nth(1).ok_or("missing threads")?.parse()?;
    moving_mesh::parallel::with_threads(workers, || -> Result<()> {
        let mesh = ParticleMesh::new(8, 1.)?;
        let mut out = io::BufWriter::new(io::stdout().lock());
        let mut count = 0;
        for row in io::stdin().lock().lines() {
            evaluate(&mesh, &row?, &mut out)?;
            count += 1;
        }
        if count == 0 {
            return Err("missing evaluation".into());
        }
        out.flush()?;
        Ok(())
    })?
}
