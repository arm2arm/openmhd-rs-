//! Same serial force and mixed-clock path with cached or rebuilt volume stencils.
//! See benchmarks/m4/adaptation/volume/stream/PROTOCOL.md.
use super::{Particle, ParticleMesh, Result, fixture, joint};
use cosmology::{EntityId, ParticleId, Vec3};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, ValidatedGeometry3, fit::SampleKey3,
};
use std::{f64::consts::TAU, fmt::Write, time::Instant};

const CAP: usize = 4096;

fn hex(bytes: [u8; 32]) -> String {
    let mut text = String::with_capacity(64);
    for b in bytes {
        write!(text, "{b:02x}").expect("writing to a string");
    }
    text
}

struct Trial {
    mesh: ParticleMesh,
    streamed: bool,
}

impl Trial {
    fn force(
        &self,
        g: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[Particle],
    ) -> Result<Vec<Vec3>> {
        let start = Instant::now();
        let (mut f, [nodes, entries, batches, peak, occupied, largest]) = if self.streamed {
            let (f, w) = self
                .mesh
                .stream_volume_forces(g, [0.; 3], masses, particles, 1., CAP)?;
            (
                f,
                [
                    w.nodes_per_pass,
                    w.entries_per_pass,
                    w.batches_per_pass,
                    w.peak_batch_nodes,
                    w.peak_batch_entries,
                    w.largest_row_nodes,
                ],
            )
        } else {
            let map = self.mesh.volume_cic(g, 16_000_000)?;
            let nodes = map.node_bound();
            let entries = map.rows().iter().map(Vec::len).sum();
            (
                map.forces(g, masses, particles, 1.)?,
                [nodes, entries, 1, nodes, entries, 0],
            )
        };
        let duration = start.elapsed().as_secs_f64();
        if f.gas.len() != masses.len() || f.particles.len() != particles.len() {
            return Err("target inventory changed".into());
        }
        f.gas.append(&mut f.particles);
        let mut net = [0.; 3];
        for (m, a) in masses
            .iter()
            .copied()
            .chain(particles.iter().map(Particle::mass))
            .zip(&f.gas)
        {
            for k in 0..3 {
                net[k] += m * a[k];
            }
        }
        if net.iter().any(|x| !x.is_finite()) {
            return Err("nonfinite net force".into());
        }
        let max = net.into_iter().map(f64::abs).fold(0., f64::max);
        let digest = hex(mhd_io::digest_rows(&[], &f.gas, |writer, acceleration| {
            writer.floats(acceleration);
        }));
        println!(
            "FORCE {} {} {nodes} {entries} {batches} {peak} {occupied} {largest} {max:.17e} {duration:.9} {digest}",
            masses.len(),
            particles.len()
        );
        Ok(f.gas)
    }

    fn live(&self, mode: &str) -> Result<()> {
        let mut gas = fixture::setup(4, mode, [0.; 3])?;
        let mut dm = joint::initial()?;
        for window in 0..4 {
            if mode != "fixed" {
                joint::edit(&mut gas, &mut None, window)?;
            }
            let (report, _) = joint::advance_using(
                &mut gas,
                &mut dm,
                &mut None,
                None,
                None,
                |state, catalog| {
                    let (gas, dm) = catalog.split_at(state.cells().len());
                    let mass: Vec<_> = gas.iter().map(Particle::mass).collect();
                    self.force(state.geometry(), &mass, dm)
                },
            )?;
            let mut gcl = 0_f64;
            let mut projection = 0_f64;
            for r in &report.events {
                gcl = gcl.max(r.max_gcl);
                projection = projection.max(r.event.projection_residual);
            }
            let residual = report.opening.work_residual.abs() + report.closing.work_residual.abs();
            let sim = gas.synchronized();
            let pressure = sim
                .primitives()
                .iter()
                .map(|q| q.pressure)
                .fold(f64::INFINITY, f64::min);
            let epoch = window + 1;
            let digest = hex(mhd_io::digest(&[&joint::checkpoint(
                &gas, &dm, None, epoch,
            )?]));
            println!(
                "STEP {epoch} {} {} {pressure:.17e} {gcl:.17e} {projection:.17e} {residual:.17e} {digest}",
                sim.time(),
                sim.cells().len()
            );
        }
        if !gas.is_finished() {
            return Err("unfinished streaming comparison".into());
        }
        Ok(())
    }

    fn product(&self, n: usize) -> Result<()> {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let count = n.pow(3);
        let mut sites = Vec::with_capacity(count);
        let mut dm = Vec::with_capacity(count);
        for i in 0..count {
            let index = [i % n, i / n % n, i / n / n];
            let position = index.map(|j| {
                let x = (j as f64 + 0.5) / n as f64;
                x + 0.13 * (TAU * x).sin() / n as f64
            });
            sites.push(Generator3 {
                id: SampleKey3::from_words(40, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            });
            dm.push(Particle::from_canonical_momentum(
                ParticleId::new(EntityId::new(98, i as u64)),
                4. / count as f64,
                index.map(|j| {
                    let x = (j as f64 + 0.25) / n as f64;
                    x - 0.04 * (TAU * x).sin()
                }),
                [0.; 3],
            )?);
        }
        let support = HalfSpaceOracle3::try_supported_product(domain, &sites)?
            .ok_or("lost Cartesian product")?;
        let g = support.geometry();
        let mass = g
            .cells()
            .iter()
            .map(|c| {
                let x = c.generator.position[0] + c.centroid_offset[0];
                c.volume * (1. + 0.18 * (TAU * x).sin())
            })
            .collect::<Vec<_>>();
        self.force(g, &mass, &dm)?;
        Ok(())
    }
}

pub(super) fn run(mode: &str, n: usize, method: &str) -> Result<()> {
    let side = match (mode, n) {
        ("mixed", 4 | 8 | 16) | ("fixed", 8) => n,
        ("product", 8 | 16 | 32) => n * 2,
        _ => return Err("unknown streamed gravity case".into()),
    };
    let streamed = match method {
        "cached" => false,
        "stream" => true,
        _ => return Err("use cached or stream".into()),
    };
    println!("STREAM_V1 {mode} {n} {method} {CAP}");
    let trial = Trial {
        mesh: ParticleMesh::new(side, 1.)?,
        streamed,
    };
    if mode == "product" {
        trial.product(n)?;
    } else {
        trial.live(mode)?;
    }
    // Read the Linux kernel high-water mark, including geometry and FFT work.
    let proc = std::fs::read_to_string("/proc/self/status")?;
    let kib = proc
        .lines()
        .find_map(|line| line.strip_prefix("VmHWM:"))
        .and_then(|v| v.trim().strip_suffix(" kB"))
        .ok_or("missing Linux high-water mark")?
        .parse::<usize>()?;
    println!("END {kib}");
    Ok(())
}
