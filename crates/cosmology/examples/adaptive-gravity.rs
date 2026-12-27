//! Nonexpanding periodic PM diagnostic on changing 3D gas cells and live
//! collisionless sources. See benchmarks/m4/adaptation/GRAVITY.md.
#[path = "adaptive_gravity/contacts.rs"]
mod contacts;
#[path = "adaptive_gravity/entropy.rs"]
mod entropy;
#[path = "../../mhd-vector-pot/examples/adaptive_mesh/fixture.rs"]
mod fixture;
#[path = "adaptive_gravity/joint.rs"]
mod joint;
use cosmology::{ComovingParticle as Particle, ParticleMesh};
use joint::{Sources, catalog, checkpoint, initial, resume};
use mhd_core::dot;
use mhd_vector_pot::moving3::{PeriodicMhd3, Result};

#[path = "adaptive_gravity/remap.rs"]
mod remap;
#[path = "adaptive_gravity/stream.rs"]
mod stream;
#[path = "adaptive_gravity/volume.rs"]
mod volume;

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
            joint::edit(&mut gas, &mut sources, window)?;
        }
        snapshot("EDIT", &mesh, gas.synchronized(), &dm, sources.as_ref())?;
        let (report, work) =
            joint::advance(&mut gas, &mut dm, &mut sources, &mesh, mode == "off", None)?;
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
            "KDK 2 {mixed} {gcl:.17e} {projection:.17e} {hydro:.17e} {work:.17e} {residual:.17e}"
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
    if let [command, case, threads] = args.as_slice()
        && command == "entropy"
    {
        return moving_mesh::parallel::with_threads(threads.parse()?, || entropy::run(case))?;
    }
    if let [command, mode, side, method, threads] = args.as_slice()
        && command == "stream-volume"
    {
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            stream::run(mode, side.parse()?, method)
        })?;
    }
    if let [mode, side, motion, clocks, force, threads] = args.as_slice() {
        let subdivisions = match mode.as_str() {
            "induction-grid" => Some(1),
            "induction-grid-sub4" => Some(4),
            "induction-grid-sub8" => Some(8),
            "induction-grid-sub16" => Some(16),
            _ => None,
        };
        if let Some(subdivisions) = subdivisions {
            return moving_mesh::parallel::with_threads(threads.parse()?, || {
                contacts::induction::run_grid(side.parse()?, motion, clocks, force, subdivisions)
            })?;
        }
    }
    if let [mode, motion, clocks, force, threads] = args.as_slice()
        && mode == "induction"
    {
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            contacts::induction::run(motion, clocks, force)
        })?;
    }
    if let [case, mode, threads] = args.as_slice()
        && case == "contact"
    {
        return moving_mesh::parallel::with_threads(threads.parse()?, || contacts::run(mode))?;
    }
    let [mode, n, frame, threads] = args.as_slice() else {
        return Err("expected live method refinement threads or mode 4 rest|retained threads or mode PM_SIDE volume threads".into());
    };
    if mode == "blocks" {
        let refinement = frame.parse()?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            contacts::run_blocks(n, refinement)
        })?;
    }
    if mode == "smooth" {
        let refinement = frame.parse()?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            contacts::run_smooth(n, refinement)
        })?;
    }
    if matches!(mode.as_str(), "live" | "live-flow") {
        let refinement = frame.parse()?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            contacts::run_live(n, refinement, mode == "live-flow")
        })?;
    }
    if frame == "volume" {
        let side = n.parse()?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || volume::run(mode, side))?;
    }
    if matches!(
        frame.as_str(),
        "sites" | "balanced" | "transport" | "grid" | "work"
    ) {
        let side = n.parse()?;
        return moving_mesh::parallel::with_threads(threads.parse()?, || {
            remap::run(mode, side, frame)
        })?;
    }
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
