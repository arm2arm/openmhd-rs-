//! Cross-check PM rows against serial in small distributed fixtures. The
//! reference catalogue is built separately and is excluded from work counts.
use cosmology::{
    CicWindow, ComovingParticle, EntityId, Multipole, ParticleId, ParticleMesh, SlabWork, Vec3,
    slab_range,
};
use mhd_parallel::{RankTeam, layout::Layout, reduction::Reductions};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3,
};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{cell::Cell, error::Error, num::NonZeroUsize};

type Check<T> = Result<T, Box<dyn Error>>;

fn points(n: usize) -> Check<Vec<ComovingParticle>> {
    (0..n)
        .map(|i| {
            let k = i as f64;
            Ok(ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(73, i as u64)),
                (1. + k) / 37.,
                [1. - 0.03 * k, (1.3 * k).cos(), -0.09 * k],
                [0.; 3],
            )?)
        })
        .collect()
}

fn bits(a: &[Vec3], b: &[Vec3]) -> bool {
    a.len() == b.len()
        && a.iter()
            .zip(b)
            .all(|(x, y)| x.map(f64::to_bits) == y.map(f64::to_bits))
}

fn confirm(
    l: &MpiLayout<'_>,
    case: &str,
    n: usize,
    count: usize,
    w: SlabWork,
    same: bool,
) -> Check<()> {
    let v = [
        w.sources,
        w.deposited_nodes,
        w.spectral_nodes,
        w.inverse_nodes,
        w.fft_lines,
        usize::from(!same),
    ];
    let totals = l.sum_words(v.map(|x| x as i64));
    let cube = n.pow(3) as i64;
    if totals != [count as i64, cube, cube, cube, (12 * n * n) as i64, 0] {
        return Err(format!("PM comparison failed for {case}, N={n}, totals={totals:?}").into());
    }
    let peak = l.maxima([
        w.sources as f64,
        w.deposited_nodes as f64,
        w.spectral_nodes as f64,
        w.inverse_nodes as f64,
        w.sampled_nodes as f64,
    ]);
    if l.rank() == 0 {
        println!(
            "MATCH {case} {n} {count} {} {} {} {} {} {} {}",
            l.ranks(),
            peak[0],
            peak[1],
            peak[2],
            peak[3],
            peak[4],
            totals[4]
        );
    }
    Ok(())
}

fn dark(l: &MpiLayout<'_>) -> Check<()> {
    let p = points(29)?;
    let cut = slab_range(p.len(), l);
    for (name, side, model) in [
        ("cic", 5, ParticleMesh::new(5, 1.)?),
        ("cic", 8, ParticleMesh::new(8, 1.)?),
        (
            "gaussian",
            31,
            ParticleMesh::gaussian_split(31, 1., 0.005)?.with_octree(0.3, Multipole::Quadrupole)?,
        ),
        (
            "tsc",
            32,
            ParticleMesh::gaussian_split_tsc(32, 1., 0.005)?
                .with_octree(0.3, Multipole::Quadrupole)?,
        ),
    ] {
        let expected = if name == "cic" {
            model.forces(&p, 1.3)?
        } else {
            model.tree_long(&p, 1.3)?
        };
        let (a, w) = model.distributed_mesh_forces(l, &p[cut.clone()], 1.3)?;
        confirm(l, name, side, p.len(), w, bits(&a, &expected[cut.clone()]))?;
    }
    Ok(())
}

// Corrupt one received buffer on one rank. Every other rank receives
// genuine MPI results. No error injection in the library or MPI transport.
struct Damaged<'a> {
    layout: &'a MpiLayout<'a>,
    target: usize,
    call: Cell<usize>,
}
impl Layout for Damaged<'_> {
    fn rank(&self) -> usize {
        self.layout.rank()
    }
    fn ranks(&self) -> NonZeroUsize {
        self.layout.ranks()
    }
    fn agree(&self, key: &[u8]) -> Result<(), String> {
        self.layout.agree(key)
    }
    fn packets<F>(&self, _: &[usize], _: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        Err("PM slabs must not all-gather source rows".into())
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        let mut received = self.layout.peer_messages(out)?;
        let step = self.call.get();
        self.call.set(step + 1);
        if step == self.target && self.rank() == 1 {
            let first = received.iter_mut().find_map(|row| row.first_mut());
            *first.ok_or("no packet to damage")? ^= 1;
        }
        Ok(received)
    }
}
impl Reductions for Damaged<'_> {
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
        self.layout.sum_words(local)
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        self.layout.maxima(local)
    }
    fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
        self.layout.broadcast_row(owner, row)
    }
}

fn rejected(l: &MpiLayout<'_>, failed: bool) -> Check<()> {
    if l.sum_words([i64::from(failed)]) != [l.ranks().get() as i64] {
        return Err("uncoordinated PM failure".into());
    }
    Ok(())
}

fn gas_geometry(step: usize) -> Check<moving_mesh::three_d::ValidatedGeometry3> {
    let box3 = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..8)
        .map(|i| {
            let position = std::array::from_fn(|k| {
                let v = ((i >> k) & 1) as f64;
                (0.25
                    + 0.5 * v
                    + 0.031 * ((i * 23 + k * 101) as f64).cos()
                    + 0.007 * (step * i) as f64)
                    .rem_euclid(1.)
            });
            Generator3 {
                id: SampleKey3::from_words(40, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect();
    Ok(HalfSpaceOracle3::build(box3, &sites)?)
}

fn treepm_long(l: &MpiLayout<'_>) -> Check<()> {
    let g = gas_geometry(0)?;
    let p = points(3)?;
    let masses = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];
    let side = 32;
    let pm = ParticleMesh::gaussian_split(side, 1., 0.01)?;
    let map = pm.treepm_volume_long(&g, 300_000)?;
    let local = slab_range(p.len(), l);
    let slice = &p[local.clone()];
    if l.ranks().get() > 1 {
        // The long kernels are identical. The complementary short laws differ.
        let other = ParticleMesh::gaussian_split(side, 1., 0.02)?;
        let changed = other.treepm_volume_long(&g, 300_000)?;
        let wrong = if l.rank() == 1 { &changed } else { &map };
        rejected(
            l,
            wrong
                .distributed_forces(l, &g, &masses, slice, 1.3)
                .is_err(),
        )?;
        rejected(
            l,
            wrong
                .distributed_binding(l, &g, &masses, slice, 1.3)
                .is_err(),
        )?;
    }
    let want = map.forces(&g, &masses, &p, 1.3)?;
    let (got, work) = map.distributed_forces(l, &g, &masses, slice, 1.3)?;
    let equal = bits(&got.gas, &want.gas[slab_range(masses.len(), l)])
        && bits(&got.particles, &want.particles[local]);
    confirm(l, "treepm-long", side, masses.len() + p.len(), work, equal)?;
    binding(l, &g, &map, &p, masses, "treepm-long", side)?;
    held(l, &g, &map, &p, masses)
}

// Interrupt the second masked solve of an interior close after both
// levels have stored forces. The retry must not consume another tick.
fn held(
    l: &MpiLayout<'_>,
    geometry: &moving_mesh::three_d::ValidatedGeometry3,
    weights: &cosmology::VolumeCic<'_>,
    particles: &[ComovingParticle],
    masses: [f64; 8],
) -> Check<()> {
    use cosmology::VolumeKickBins;
    let levels = [0, 1, 2, 1, 0, 1, 0, 2];
    let bins = VolumeKickBins::new(geometry, &levels, particles, &[2, 0, 1])?;
    let cut = slab_range(masses.len(), l);
    let dark = slab_range(particles.len(), l);
    let count = cut.len() + dark.len();
    let inject = l.ranks().get() > 1;
    if inject {
        let mut bad = levels;
        if l.rank() == 1 {
            bad[0] = 1;
        }
        let wrong = VolumeKickBins::new(geometry, &bad, particles, &[2, 0, 1])?;
        rejected(
            l,
            wrong
                .slab_kicks(l)
                .evaluate(weights, geometry, &masses, particles, 1.3, 0)
                .is_err(),
        )?;
    }
    // Each masked solve has eight peer exchanges. Five solves precede
    // tick two. Corrupt the final response of the second solve there.
    let target = if inject { 7 * 8 - 1 } else { usize::MAX };
    let route = Damaged {
        layout: l,
        target,
        call: Cell::new(0),
    };
    let mut trial = bins.slab_kicks(&route);
    let mut serial = bins.held_kicks();
    let mut total = 0;
    for tick in 0..=bins.intervals() {
        let mut m = masses;
        m[0] += 0.01 * f64::from(tick);
        m[2] -= 0.01 * f64::from(tick);
        if inject && tick == 2 {
            let previous = trial.retained_rows();
            let bad = trial.evaluate(weights, geometry, &m, particles, 1.3, tick);
            rejected(
                l,
                bad.is_err() && trial.retained_rows() == previous && route.call.get() == target + 1,
            )?;
            let mut changed = particles.to_vec();
            if l.rank() == 1 {
                let p = &particles[0];
                changed[0] = ComovingParticle::from_canonical_momentum(
                    p.id(),
                    p.mass() * 2.,
                    p.position(),
                    p.canonical_momentum(),
                )?;
            }
            rejected(
                l,
                trial
                    .evaluate(weights, geometry, &m, &changed, 1.3, tick)
                    .is_err(),
            )?;
        }
        let expected = serial.evaluate(weights, geometry, &m, particles, 1.3, tick)?;
        let got = trial.evaluate(weights, geometry, &m, particles, 1.3, tick)?;
        total += got.solves;
        let ok = trial.retained_rows() <= 2 * count
            && got.solves == expected.solves
            && bits(&got.weighted.gas, &expected.weighted.gas[cut.clone()])
            && bits(
                &got.weighted.particles,
                &expected.weighted.particles[dark.clone()],
            );
        if l.sum_words([i64::from(!ok)]) != [0] {
            return Err("held slab forces differ".into());
        }
    }
    if total != 13 || l.sum_words([count as i64]) != [11] {
        return Err("held source or target census".into());
    }
    let peak = l.maxima([trial.retained_rows() as f64]);
    if l.rank() == 0 {
        println!(
            "HELD {} {total} {} {}",
            l.ranks(),
            peak[0],
            usize::from(inject) * 3
        );
    }
    Ok(())
}

// Retain the serial energy as an independent comparison. No shared FFT
// grid or serial potential is passed to the distributed diagnostic.
fn binding(
    l: &MpiLayout<'_>,
    geometry: &moving_mesh::three_d::ValidatedGeometry3,
    weights: &cosmology::VolumeCic<'_>,
    all: &[ComovingParticle],
    m: [f64; 8],
    case: &str,
    n: usize,
) -> Check<()> {
    let count = m.len() + all.len();
    let slice = &all[slab_range(all.len(), l)];
    let reference = weights.energy(geometry, &m, all, 1.3)?;
    let same = |e: cosmology::SlabBinding| {
        e.deposited.to_bits() == reference.deposited.to_bits()
            && e.particle_diagonal.to_bits() == reference.particle_diagonal.to_bits()
    };
    if case == "gas-only" {
        let huge = [2.0e153; 8];
        let serial_failed = weights.energy(geometry, &huge, &[], 1.3).is_err();
        let distributed_failed = weights
            .distributed_binding(l, geometry, &huge, &[], 1.3)
            .is_err();
        rejected(l, serial_failed && distributed_failed)?;
        if l.rank() == 0 {
            println!("OVERFLOW {n} unpaired");
        }
    }
    if case == "interlaced" && l.ranks().get() > 1 {
        for mass in [f64::NAN, 0.5] {
            let mut bad = m;
            if l.rank() == 1 {
                bad[2] = mass;
            }
            rejected(
                l,
                weights
                    .distributed_binding(l, geometry, &bad, slice, 1.3)
                    .is_err(),
            )?;
        }
        // Two deposit phases, the forward transpose, the return of
        // scalar contributions and the inverse self kernel.
        for target in 0..5 {
            let fault = Damaged {
                layout: l,
                target,
                call: Cell::new(0),
            };
            let failed = weights
                .distributed_binding(&fault, geometry, &m, slice, 1.3)
                .is_err();
            rejected(l, failed && fault.call.get() == target + 1)?;
            let (e, _) = weights.distributed_binding(l, geometry, &m, slice, 1.3)?;
            if l.sum_words([i64::from(!same(e))]) != [0] {
                return Err("PM binding retry changed energy".into());
            }
        }
        if l.rank() == 0 {
            println!("REJECTBIND {n} 2 5 5");
        }
    }
    let before = l.bytes_received.get();
    let start = std::time::Instant::now();
    let (e, w) = weights.distributed_binding(l, geometry, &m, slice, 1.3)?;
    let elapsed = start.elapsed().as_secs_f64();
    let rx = l.bytes_received.get() - before;
    let global = l.sum_words([
        w.sources as i64,
        w.deposited_nodes as i64,
        w.spectral_nodes as i64,
        w.inverse_nodes as i64,
        w.fft_lines as i64,
        i64::from(!same(e) || w.sampled_nodes != n.min(5).pow(3)),
        rx as i64,
    ]);
    let cube = n.pow(3) as i64;
    if global[..6] != [count as i64, cube, cube, cube, (6 * n * n) as i64, 0] {
        return Err(format!("PM binding mismatch for {case} at {n}, {global:?}").into());
    }
    let peak = l.maxima([w.deposited_nodes as f64, w.spectral_nodes as f64, elapsed]);
    if l.rank() == 0 {
        println!(
            "BIND {case} {n} {count} {} {:016x} {:016x} {} {} {} {} {} {}",
            l.ranks(),
            e.deposited.to_bits(),
            e.particle_diagonal.to_bits(),
            peak[0],
            peak[1],
            w.sampled_nodes,
            global[4],
            global[6],
            peak[2]
        );
    }
    Ok(())
}

fn gas(l: &MpiLayout<'_>, check_clocks: bool, check_binding: bool) -> Check<()> {
    let p = points(3)?;
    let local = slab_range(p.len(), l);
    let m = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];
    let own = slab_range(m.len(), l);
    for (step, side) in [5, 8].into_iter().enumerate() {
        let geometry = gas_geometry(step)?;
        let pm = ParticleMesh::new(side, 1.)?;
        for name in ["volume", "compensated", "interlaced", "gas-only"] {
            let map = pm.volume_cic_at(&geometry, [0.012, 0.34, -0.05], 100_000)?;
            let k = (side - 1) / 2;
            let map = match name {
                "volume" => map,
                "compensated" => map.with_band(k, CicWindow::Compensated)?,
                _ => map.with_interlaced_band(k)?,
            };
            let (all, slice, range) = if name == "gas-only" {
                (&p[..0], &p[..0], 0..0)
            } else {
                (&p[..], &p[local.clone()], local.clone())
            };
            if check_binding {
                binding(l, &geometry, &map, all, m, name, side)?;
            }
            if name == "interlaced" && check_clocks {
                held(l, &geometry, &map, all, m)?;
            }
            let expected = map.forces(&geometry, &m, all, 1.3)?;
            let matches = |a: &cosmology::VolumeForces| {
                bits(&a.gas, &expected.gas[own.clone()])
                    && bits(&a.particles, &expected.particles[range.clone()])
            };
            if name == "interlaced" && step == 0 && l.ranks().get() > 1 {
                let mut bad = m;
                if l.rank() == 1 {
                    bad[2] = f64::NAN;
                }
                rejected(
                    l,
                    map.distributed_forces(l, &geometry, &bad, slice, 1.3)
                        .is_err(),
                )?;
                if l.rank() == 1 {
                    bad[2] = 1.;
                }
                rejected(
                    l,
                    map.distributed_forces(l, &geometry, &bad, slice, 1.3)
                        .is_err(),
                )?;
                for target in 0..8 {
                    let fault = Damaged {
                        layout: l,
                        target,
                        call: Cell::new(0),
                    };
                    let failed = map
                        .distributed_forces(&fault, &geometry, &m, slice, 1.3)
                        .is_err();
                    rejected(l, failed && fault.call.get() == target + 1)?;
                    let (a, _) = map.distributed_forces(l, &geometry, &m, slice, 1.3)?;
                    if l.sum_words([i64::from(!matches(&a))]) != [0] {
                        return Err("PM retry changed field".into());
                    }
                }
                if l.rank() == 0 {
                    println!("REJECT 2 8 8");
                }
            }
            let (actual, w) = map.distributed_forces(l, &geometry, &m, slice, 1.3)?;
            confirm(l, name, side, m.len() + all.len(), w, matches(&actual))?;
        }
    }
    Ok(())
}

fn selected_mode(args: &[String]) -> Option<&str> {
    match args {
        [] => Some(""),
        [s] if matches!(s.as_str(), "--treepm-long" | "--held" | "--binding") => Some(s),
        _ => None,
    }
}

#[test]
fn one_diagnostic_at_a_time() {
    assert_eq!(selected_mode(&[]), Some(""));
    for mode in ["--treepm-long", "--binding", "--held"] {
        assert_eq!(selected_mode(&[mode.into()]), Some(mode));
        assert_eq!(selected_mode(&[mode.into(), "--binding".into()]), None);
    }
    assert_eq!(selected_mode(&["".into()]), None);
    assert_eq!(selected_mode(&["--unknown".into()]), None);
}

fn run(l: &MpiLayout<'_>, threads: usize) -> Check<()> {
    l.agree(&threads.to_le_bytes())?;
    if l.with_local_team(mhd_parallel::team_size)? != threads {
        return Err("inactive PM team".into());
    }
    let args: Vec<_> = std::env::args().skip(2).collect();
    let mode = selected_mode(&args);
    l.agree(mode.unwrap_or("invalid").as_bytes())?;
    match mode {
        Some("--treepm-long") => treepm_long(l)?,
        Some(choice) => {
            dark(l)?;
            gas(l, choice == "--held", choice == "--binding")?;
        }
        None => return Err("expected at most one of --held, --binding or --treepm-long".into()),
    }
    if l.rank() == 0 {
        println!("PASS {} {threads}", l.ranks());
    }
    Ok(())
}

fn main() {
    let (u, t) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = u.world();
    if t < Threading::Funneled {
        world.abort(2);
    }
    let n = std::env::args()
        .nth(1)
        .and_then(|v| v.parse::<NonZeroUsize>().ok())
        .unwrap_or_else(|| world.abort(2));
    let pool = RankTeam::new(n).unwrap_or_else(|_| world.abort(2));
    let layout = MpiLayout::new(&world, pool, false);
    if let Err(e) = run(&layout, n.get()) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
}
