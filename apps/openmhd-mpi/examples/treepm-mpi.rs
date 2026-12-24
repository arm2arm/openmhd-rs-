//! Static 3D TreePM check. The mutual tree work is shared. The slabs mode
//! distributes the PM mesh too. The upstream tree catalogue stays common.
use cosmology::{ComovingParticle, EntityId, Multipole, ParticleId, ParticleMesh, Vec3};
use mhd_io::digest;
use mhd_parallel::RankTeam;
use mpi::{
    Threading, collective::SystemOperation, datatype::PartitionMut, topology::SimpleCommunicator,
    traits::*,
};
use openmhd_mpi::transport::MpiLayout;
use std::{
    error::Error,
    f64::consts::TAU,
    fs::File,
    io::{BufWriter, Write},
    num::NonZeroUsize,
    time::Instant,
};
type Result<T> = std::result::Result<T, Box<dyn Error>>;
const LENGTH: f64 = 50.;
const G: f64 = 1.;
const THETA: f64 = 0.3;
const EPS: f64 = 0.02;

fn catalog(n: usize) -> Result<Vec<ComovingParticle>> {
    let count = n.pow(3);
    let mass = 3. * 0.3 * LENGTH.powi(3) / (8. * std::f64::consts::PI * G * count as f64);
    (0..count)
        .map(|i| {
            let p = [i % n, i / n % n, i / n / n].map(|j| {
                let u = (j as f64 + 0.5) / n as f64;
                LENGTH * (u - 0.72 * (TAU * u).sin() / TAU)
            });
            Ok(ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, i as u64)),
                mass,
                p,
                [0.; 3],
            )?)
        })
        .collect()
}

fn agree(world: &SimpleCommunicator, bytes: &[u8]) -> Result<[u8; 32]> {
    let h = digest(&[bytes]);
    let mut hashes = vec![0u8; 32 * world.size() as usize];
    world.all_gather_into(&h[..], &mut hashes[..]);
    if hashes.as_chunks::<32>().0.iter().any(|x| *x != h) {
        return Err("inconsistent MPI input".into());
    }
    Ok(h)
}

/// Only the file writer needs all particle accelerations. No FFT plane
/// crosses the communicator here. The static driver caps the count at 64³.
fn slab_long(
    world: &SimpleCommunicator,
    layout: &MpiLayout<'_>,
    mesh: &ParticleMesh,
    catalog: &[ComovingParticle],
    iteration: usize,
) -> Result<Option<Vec<Vec3>>> {
    let rank = world.rank();
    let range = cosmology::slab_range(catalog.len(), layout);
    let before = layout.bytes_received.get();
    let (a, w) = mesh.distributed_mesh_forces(layout, &catalog[range], G)?;
    let received = layout.bytes_received.get() - before;
    let root = world.process_at_rank(0);
    let mut counts = vec![0i32; world.size() as usize];
    world.all_gather_into(&i32::try_from(3 * a.len())?, &mut counts[..]);
    let mut end = 0;
    let offsets: Vec<_> = counts
        .iter()
        .map(|n| {
            let old = end;
            end += *n;
            old
        })
        .collect();
    if end as usize != 3 * catalog.len() {
        return Err("incomplete PM target slices".into());
    }
    let gathered = if rank == 0 {
        let mut values = vec![[0.; 3]; catalog.len()];
        let mut out = PartitionMut::new(values.as_flattened_mut(), &counts[..], &offsets[..]);
        root.gather_varcount_into_root(a.as_flattened(), &mut out);
        Some(values)
    } else {
        root.gather_varcount_into(a.as_flattened());
        None
    };
    eprintln!(
        "slab rank={rank} index={iteration} rows={} deposited={} spectral={} inverse={} samples={} lines={} received={received}",
        w.sources,
        w.deposited_nodes,
        w.spectral_nodes,
        w.inverse_nodes,
        w.sampled_nodes,
        w.fft_lines
    );
    Ok(gathered)
}

fn run(world: &SimpleCommunicator) -> Result<()> {
    let setup = Instant::now();
    let args: Vec<String> = std::env::args().skip(1).collect();
    agree(world, args.join("\0").as_bytes())?;
    let (side, mode, iterations) = match args.as_slice() {
        [side, mode] => (side, mode, 1),
        [side, mode, option, count] if option == "--repeat" => {
            (side, mode, count.parse::<usize>()?)
        }
        _ => {
            return Err(
                "expected 16|64 reference|distributed|distributed-overlap|paired|slabs|slab-paired [--repeat N]"
                    .into(),
            );
        }
    };
    if !(1..=16).contains(&iterations) {
        return Err("repeat count must be between 1 and 16".into());
    }
    let n: usize = side.parse()?;
    if !matches!(n, 16 | 64) {
        return Err("unsupported particle lattice".into());
    }
    let ranks = NonZeroUsize::new(world.size() as usize).ok_or("empty MPI world")?;
    let rank = world.rank() as usize;
    let reference = match mode.as_str() {
        "reference" if ranks.get() == 1 => true,
        "distributed" | "distributed-overlap" | "slabs" => false,
        "paired" | "slab-paired" if iterations == 8 && ranks.get() > 1 => false,
        _ => return Err("expected one rank for reference or distributed mode".into()),
    };
    let args_time = setup.elapsed().as_secs_f64();
    let setup = Instant::now();
    let p = catalog(n)?;
    let pm = 2 * n;
    let mesh = ParticleMesh::gaussian_split_tsc(pm, LENGTH, EPS)?
        .with_octree(THETA, Multipole::Quadrupole)?;
    let layout = MpiLayout::new(world, RankTeam::new(NonZeroUsize::MIN)?, false);
    let mut inputs = Vec::with_capacity(p.len() * 32);
    for v in &p {
        for x in v.position().into_iter().chain([v.mass()]) {
            inputs.extend(x.to_le_bytes());
        }
    }
    let initial = agree(world, &inputs)?;
    drop(inputs);
    let prepare = setup.elapsed().as_secs_f64();
    if iterations > 1 {
        eprintln!("setup rank={rank} agree={args_time} prepare={prepare}");
        world.barrier();
    }
    for iteration in 0..iterations {
        // Within one launch compare both schedules four times each, with
        // balanced positions in the sequence. No additional worker threads.
        let overlap = mode == "distributed-overlap"
            || (mode == "paired" && matches!(iteration, 1 | 2 | 4 | 7));
        let slabs =
            mode == "slabs" || (mode == "slab-paired" && matches!(iteration, 1 | 2 | 4 | 7));
        let start = Instant::now();
        let part = if reference {
            mesh.tree_short(&p, G)?
        } else {
            mesh.tree_share(&p, G, rank, ranks)?
        };
        let short = start.elapsed().as_secs_f64();
        let counts = [part.exact_pairs, part.covered_pairs, part.accepted_groups];
        let mut summed = [0u64; 3];
        let mut local = Vec::with_capacity(4 * p.len() + 1);
        for (a, phi) in part.acceleration.into_iter().zip(part.potential) {
            local.extend(a);
            local.push(phi);
        }
        local.push(part.energy);
        let mut reduced = vec![0.; local.len()];
        let mut fft = 0.;
        let early = if rank == 0 && overlap {
            let t = Instant::now();
            let field = mesh.tree_long(&p, G)?;
            fft = t.elapsed().as_secs_f64();
            Some(field)
        } else {
            None
        };
        let t = Instant::now();
        world.all_reduce_into(&counts[..], &mut summed[..], SystemOperation::sum());
        world.all_reduce_into(&local[..], &mut reduced[..], SystemOperation::sum());
        let exchange = t.elapsed().as_secs_f64();
        eprintln!(
            "tree rank={rank} exact={} pairs={} groups={} short={short} exchange={exchange}",
            counts[0], counts[1], counts[2]
        );
        let after_reduce = start.elapsed().as_secs_f64();
        let early = if slabs {
            let t = Instant::now();
            let result = slab_long(world, &layout, &mesh, &p, iteration)?;
            fft = t.elapsed().as_secs_f64();
            result
        } else {
            early
        };
        let mut output = 0.;
        if rank == 0 {
            let long = if let Some(field) = early {
                field
            } else {
                let t = Instant::now();
                let field = mesh.tree_long(&p, G)?;
                fft = t.elapsed().as_secs_f64();
                field
            };
            let write = Instant::now();
            let energy = reduced.pop().ok_or("empty reduction")?;
            let path = if iteration == 0 {
                "field.bin".to_owned()
            } else {
                format!("field-{iteration}.bin")
            };
            let mut out = BufWriter::new(File::create_new(path)?);
            let mut net = [0.; 3];
            let mut magnitude = 0.;
            let mut potential_energy = 0.;
            for ((target, a), v) in p.iter().zip(long).zip(reduced.as_chunks::<4>().0) {
                let total: Vec3 = std::array::from_fn(|k| a[k] + v[k]);
                for (m, x) in net.iter_mut().zip(total) {
                    *m += target.mass() * x;
                }
                magnitude += target.mass() * mhd_core::dot(total, total).sqrt();
                potential_energy += 0.5 * target.mass() * v[3];
                for x in v.iter().copied().chain(total) {
                    if !x.is_finite() {
                        return Err("nonfinite force".into());
                    }
                    out.write_all(&x.to_le_bytes())?;
                }
            }
            out.flush()?;
            drop(out);
            output = write.elapsed().as_secs_f64();
            let momentum = mhd_core::dot(net, net).sqrt() / magnitude;
            let closure = (potential_energy / energy - 1.).abs();
            if !(momentum < 1e-10 && closure < 1e-10) {
                return Err("force or potential closure".into());
            }
            use std::fmt::Write as _;
            let mut hash = String::with_capacity(2 * initial.len());
            for byte in initial {
                write!(hash, "{byte:02x}")?;
            }
            println!(
                "side={n} mesh={pm} particles={} ranks={ranks} input={hash} exact={} pairs={} groups={} energy={energy} momentum={momentum} closure={closure} fft={fft}",
                p.len(),
                summed[0],
                summed[1],
                summed[2]
            );
        }
        if iterations > 1 {
            let before = start.elapsed().as_secs_f64();
            world.barrier();
            let total = start.elapsed().as_secs_f64();
            eprintln!(
                "iteration rank={rank} index={iteration} overlap={overlap} reduce_done={after_reduce} fft={fft} output={output} before_barrier={before} total={total}"
            );
        }
    }
    Ok(())
}

fn main() {
    let start = Instant::now();
    let (universe, level) =
        mpi::initialize_with_threading(Threading::Funneled).expect("MPI initialization");
    let world = universe.world();
    if level < Threading::Funneled {
        world.abort(2);
    }
    let rank = world.rank();
    let initialize = start.elapsed().as_secs_f64();
    if let Err(e) = run(&world) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
    let end = Instant::now();
    drop(world);
    drop(universe);
    let finish = end.elapsed().as_secs_f64();
    let elapsed = start.elapsed().as_secs_f64();
    if std::env::args().any(|s| s == "--repeat") {
        eprintln!("runtime rank={rank} init={initialize} finalize={finish} elapsed={elapsed}");
    }
}
