//! Volume-based gas assignment on a changing regularized mesh.
//! See benchmarks/m4/adaptation/volume/PLAN.md.
use super::{Particle, ParticleMesh, PeriodicMhd3, Result, fixture, joint};
use mhd_vector_pot::operators3::independent_divergence;
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::io::{BufWriter, Write};

pub(super) const NODE_LIMIT: usize = 1_000_000;

fn pack(side: usize, mode: &str, state: &[u8]) -> Vec<u8> {
    let mut w = mhd_io::Encoder::new();
    w.bytes(b"volume-cic");
    w.usize(side);
    w.string(if mode == "resume" { "mixed" } else { mode });
    w.bytes(state);
    mhd_io::seal(1, &w.finish())
}

fn unpack(saved: &[u8], side: usize) -> Result<&[u8]> {
    let mut r = mhd_io::Decoder::new(mhd_io::unseal(saved, 1)?);
    if r.bytes()? != b"volume-cic" || r.usize()? != side || r.string()? != "mixed" {
        return Err("incompatible PM restart".into());
    }
    let state = r.bytes()?;
    r.finish()?;
    Ok(state)
}

#[test]
fn restart_checks_the_grid_and_source_law() {
    let mut saved = pack(8, "mixed", b"data");
    assert_eq!(unpack(&saved, 8).unwrap(), b"data");
    assert!(unpack(&saved, 16).is_err());
    assert!(unpack(&pack(8, "off", b"data"), 8).is_err());
    saved[42] ^= 1;
    assert!(unpack(&saved, 8).is_err());
}

pub(super) fn masses(s: &PeriodicMhd3) -> Vec<f64> {
    s.cells().iter().map(|u| u.conserved[0]).collect()
}

pub(super) fn accelerations(
    mesh: &ParticleMesh,
    s: &PeriodicMhd3,
    all: &[Particle],
) -> Result<Vec<cosmology::Vec3>> {
    // Use the common mass order. The spatial stencil comes wholly
    // from the polyhedra, independent of the centroid positions.
    let (cells, particles) = all.split_at(s.cells().len());
    let mass = cells.iter().map(Particle::mass).collect::<Vec<_>>();
    let g = s.geometry();
    let assignment = mesh.volume_cic(g, NODE_LIMIT)?;
    let mut field = assignment.forces(g, &mass, particles, 1.)?;
    field.gas.append(&mut field.particles);
    Ok(field.gas)
}

pub(super) fn snapshot(
    out: &mut impl Write,
    label: &str,
    mesh: &ParticleMesh,
    gas: &PeriodicMhd3,
    dm: &[Particle],
) -> Result<()> {
    snapshot_at(out, label, mesh, gas, dm, [0.; 3])
}

pub(super) fn snapshot_at(
    out: &mut impl Write,
    label: &str,
    mesh: &ParticleMesh,
    gas: &PeriodicMhd3,
    dm: &[Particle],
    origin: cosmology::Vec3,
) -> Result<()> {
    let g = gas.geometry();
    let assignment = mesh.volume_cic_at(g, origin, NODE_LIMIT)?;
    let mass = masses(gas);
    let e = assignment.energy(g, &mass, dm, 1.)?;
    let f = assignment.forces(g, &mass, dm, 1.)?;
    let operators = OperatorMesh3::from_validated(g)?;
    let fits = (0..mass.len())
        .map(|i| operators.fit(i, FitOrder3::Linear))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    let div = independent_divergence(&operators, gas.field(), &fits)?;
    writeln!(
        out,
        "FRAME {label} {} {} {} {} {} {} {}",
        gas.time(),
        mesh.cells_per_axis(),
        mass.len(),
        dm.len(),
        assignment.node_bound(),
        e.deposited,
        e.particle_diagonal
    )?;
    for (i, c) in g.cells().iter().enumerate() {
        let q = gas.primitives()[i];
        let id = g.cell_ref(i)?;
        write!(
            out,
            "GAS {} {} {}",
            c.generator.id.entity(),
            c.incidences.len(),
            assignment.rows()[i].len()
        )?;
        for x in c
            .generator
            .position
            .into_iter()
            .chain(c.centroid_offset)
            .chain([c.volume, q.pressure])
            .chain(gas.cells()[i].conserved)
            .chain(q.magnetic)
            .chain([div.cell_ls[i], div.face_mean[i], div.face_limited[i]])
            .chain(f.gas[i])
            .chain([e.gas_potential[i]])
        {
            if !x.is_finite() {
                return Err("nonfinite gas record".into());
            }
            write!(out, " {x}")?;
        }
        writeln!(out)?;
        write!(out, "ROW")?;
        for (j, w) in &assignment.rows()[i] {
            write!(out, " {j} {w}")?;
        }
        writeln!(out)?;
        // An independent volume integral can use the tetrahedra between
        // this generator and the oriented triangles of each face.
        for face in g.oriented_faces(id)? {
            write!(out, "FACE")?;
            for v in face.vertices().flatten() {
                write!(out, " {v}")?;
            }
            writeln!(out)?;
        }
    }
    for (i, p) in dm.iter().enumerate() {
        write!(out, "DM {} {}", p.id().entity(), p.mass())?;
        for v in p
            .position()
            .into_iter()
            .chain(p.canonical_momentum())
            .chain(f.particles[i])
            .chain([e.particle_potential[i]])
        {
            if !v.is_finite() {
                return Err("nonfinite particle record".into());
            }
            write!(out, " {v}")?;
        }
        writeln!(out)?;
    }
    Ok(())
}

pub(super) fn run(mode: &str, side: usize) -> Result<()> {
    if !matches!(
        (mode, side),
        ("mixed", 4 | 8 | 16) | ("equal" | "fixed" | "resume" | "off", 8)
    ) {
        return Err("unregistered volume run".into());
    }
    let mesh = ParticleMesh::new(side, 1.)?;
    let mut gas = fixture::setup(4, mode, [0.; 3])?;
    let mut dm = joint::initial()?;
    let mut out = BufWriter::new(std::io::stdout().lock());
    snapshot(&mut out, "START", &mesh, gas.synchronized(), &dm)?;
    for window in 0..4 {
        if mode != "fixed" {
            joint::edit(&mut gas, &mut None, window)?;
        }
        snapshot(&mut out, "EDIT", &mesh, gas.synchronized(), &dm)?;
        let (report, work) =
            joint::advance_using(&mut gas, &mut dm, &mut None, None, None, |s, all| {
                if mode == "off" {
                    return Ok(vec![[0.; 3]; all.len()]);
                }
                accelerations(&mesh, s, all)
            })?;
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
        writeln!(
            out,
            "KDK {} {mixed} {gcl} {projection} {hydro} {work} {residual}",
            report.events.len()
        )?;
        snapshot(&mut out, "END", &mesh, gas.synchronized(), &dm)?;
        let saved = pack(side, mode, &joint::checkpoint(&gas, &dm, None, window + 1)?);
        writeln!(out, "HASH {:02x?}", mhd_io::digest(&[&saved]))?;
        if mode == "resume" && window == 1 {
            let (restored, particles, sources) = joint::resume(unpack(&saved, side)?, window + 1)?;
            if sources.is_some() {
                return Err("unexpected retained sites".into());
            }
            gas = restored;
            dm = particles;
        }
    }
    if !gas.is_finished() {
        return Err("unfinished gravity comparison".into());
    }
    out.flush()?;
    Ok(())
}
