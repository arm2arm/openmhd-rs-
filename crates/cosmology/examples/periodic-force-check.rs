//! Small frozen-path point-force comparison. Read one catalogue per line,
//! with one mass and three coordinates per particle, in a periodic unit cube.
use cosmology::{
    ComovingParticle as Particle, EntityId, Multipole, ParticleId, ParticleMesh, Vec3,
};
#[path = "adaptive_gravity/point.rs"]
mod point;
use mhd_vector_pot::moving3::Result;
use point::{EPS, reference};
use std::io::{self, BufRead, Write};

fn parse(line: &str) -> Result<Vec<Particle>> {
    let v: Vec<f64> = line
        .split_whitespace()
        .map(str::parse)
        .collect::<std::result::Result<_, _>>()?;
    if !matches!(v.len(), 8 | 256) {
        return Err("expected two or 64 points".into());
    }
    v.as_chunks::<4>()
        .0
        .iter()
        .enumerate()
        .map(|(i, a)| {
            let x = [a[1], a[2], a[3]];
            if x.iter().any(|u| !(0. ..1.).contains(u)) {
                return Err("expected a canonical coordinate".into());
            }
            Ok(Particle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i as u64)),
                a[0],
                x,
                [0.; 3],
            )?)
        })
        .collect()
}

fn emit(
    out: &mut impl Write,
    name: &str,
    points: &[Particle],
    energy: f64,
    field: &[Vec3],
) -> Result<()> {
    if !energy.is_finite()
        || field.len() != points.len()
        || field.iter().flatten().any(|x| !x.is_finite())
    {
        return Err("invalid periodic force record".into());
    }
    for k in 0..3 {
        let sum: f64 = points.iter().zip(field).map(|(p, g)| p.mass() * g[k]).sum();
        if sum.abs() > 1e-10 {
            return Err("nonreciprocal force".into());
        }
    }
    write!(out, "{name} {energy:.17e}")?;
    for g in field.iter().flatten() {
        write!(out, " {g:.17e}")?;
    }
    writeln!(out)?;
    Ok(())
}

fn main() -> Result<()> {
    let n: usize = std::env::args()
        .nth(1)
        .ok_or("missing mesh size")?
        .parse()?;
    if !matches!(n, 8 | 16 | 32 | 64) {
        return Err("unexpected resolution".into());
    }
    let raw = ParticleMesh::new(n, 1.)?;
    let mut meshes = Vec::new();
    if n >= 32 {
        for (tag, mesh) in [
            ("tree_cic", ParticleMesh::gaussian_split(n, 1., EPS)?),
            ("tree_tsc", ParticleMesh::gaussian_split_tsc(n, 1., EPS)?),
        ] {
            meshes.push((tag, mesh.with_octree(0., Multipole::Quadrupole)?));
        }
    }
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let points = parse(&line?)?;
        let (energy, g) = reference(&points)?;
        emit(&mut out, "point", &points, energy, &g)?;
        emit(
            &mut out,
            "cic",
            &points,
            raw.mesh_energy(&points, 1.)?.pairs(),
            &raw.forces(&points, 1.)?,
        )?;
        for (tag, mesh) in &meshes {
            let short = mesh.tree_short(&points, 1.)?;
            if short.accepted_groups != 0 {
                return Err("fully opened tree accepted a group".into());
            }
            let energy = mesh.mesh_energy(&points, 1.)?.pairs() + short.energy;
            emit(&mut out, tag, &points, energy, &mesh.forces(&points, 1.)?)?;
        }
    }
    out.flush()?;
    Ok(())
}
