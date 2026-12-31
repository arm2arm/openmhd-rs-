//! Checks A to C of benchmarks/cosmology/treepm/distributed/PROTOCOL.md.
mod single_pass;
mod threads;
use cosmology::{
    ComovingParticle, ComovingSystem, DistributedTreePm, EntityId, FlatLambdaCdm, Multipole,
    ParticleId, ParticleMesh, TreePmBalance, Vec3,
};
use mhd_parallel::reduction::Reductions;
use std::collections::BTreeMap;
use threads::run;

const LENGTH: f64 = 2.;

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(1., 0.3, 1.).unwrap()
}

fn mesh(side: usize, theta: f64) -> ParticleMesh {
    ParticleMesh::gaussian_split_tsc(side, LENGTH, 0.01)
        .unwrap()
        .with_octree(theta, Multipole::Quadrupole)
        .unwrap()
}

struct Random(u64);
impl Random {
    fn unit(&mut self) -> f64 {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        (z ^ (z >> 31)) as f64 / u64::MAX as f64
    }
}

fn catalogue(kind: &str, n: usize) -> Vec<ComovingParticle> {
    let mut random = Random(n as u64);
    let total = background().mean_density_today() * LENGTH.powi(3);
    let weight = |i: usize| 1. + 0.5 * (i % 3) as f64;
    let sum: f64 = (0..n).map(weight).sum();
    (0..n)
        .map(|i| {
            let u: Vec3 = std::array::from_fn(|_| random.unit());
            let position = match kind {
                "uniform" => u.map(|x| LENGTH * x),
                // Two dense clouds on the box corner and one off-center.
                "clustered" if i % 4 != 0 => {
                    let center = if i % 2 == 0 {
                        [0., 0., 1.99]
                    } else {
                        [1.3, 0.7, 0.4]
                    };
                    let radius = 0.12 * random.unit().powi(2);
                    std::array::from_fn(|k| center[k] + radius * (2. * u[k] - 1.))
                }
                "coincident" if i % 3 != 0 => [1.25, 0.5, 0.],
                _ => u.map(|x| LENGTH * x),
            };
            let momentum = std::array::from_fn(|_| 0.02 * (random.unit() - 0.5));
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(3, (i * 7919 % 1_000_003) as u64)),
                total * weight(i) / sum,
                position,
                momentum,
            )
            .unwrap()
        })
        .collect()
}

fn slice(p: &[ComovingParticle], rank: usize, ranks: usize) -> Vec<ComovingParticle> {
    // Interleaved and unequal on purpose: no spatial order in the input.
    p.iter()
        .enumerate()
        .filter(|(i, _)| (i * i) % ranks == rank)
        .map(|(_, &p)| p)
        .collect()
}

fn norm(a: Vec3) -> f64 {
    a.iter().map(|x| x * x).sum::<f64>().sqrt()
}

fn difference(a: Vec3, b: Vec3) -> f64 {
    norm(std::array::from_fn(|k| a[k] - b[k]))
}

type Rows = BTreeMap<ParticleId, (ComovingParticle, Vec3)>;

fn bits(rows: &Rows) -> Vec<[u64; 9]> {
    rows.values()
        .map(|(p, f)| {
            let x = [p.position(), p.canonical_momentum(), *f];
            std::array::from_fn(|i| x[i / 3][i % 3].to_bits())
        })
        .collect()
}

#[test]
fn one_walk_finds_the_forces_and_the_potential() {
    let p = catalogue("clustered", 1500);
    for ranks in [1, 3] {
        run(ranks, 1, |l| {
            let local = || slice(&p, l_rank(l), ranks);
            let mesh = || mesh(64, 0.4);
            let bits = |s: &DistributedTreePm<'_, _>| {
                let forces: Vec<_> = s
                    .forces()
                    .unwrap()
                    .iter()
                    .map(|f| f.map(f64::to_bits))
                    .collect();
                let level: Vec<_> = s
                    .short_potential()
                    .unwrap()
                    .iter()
                    .map(|x| x.to_bits())
                    .collect();
                (forces, level)
            };
            let plain = DistributedTreePm::new(l, background(), mesh(), 0.5, local()).unwrap();
            let both =
                DistributedTreePm::weighed(l, background(), mesh(), 0.5, local(), None).unwrap();
            let rows = |s: &DistributedTreePm<'_, _>| {
                let (forces, level) = bits(s);
                let ids = s.particles().map(|p| p.id());
                ids.zip(forces.into_iter().zip(level))
                    .collect::<BTreeMap<_, _>>()
            };
            // Another measured balance may move particles between ranks.
            let share = |rows: &BTreeMap<ParticleId, ([u64; 3], u64)>| {
                let mut words = vec![0_i64; 4 * p.len()];
                for (i, p) in p.iter().enumerate() {
                    if let Some((force, level)) = rows.get(&p.id()) {
                        for k in 0..3 {
                            words[4 * i + k] = force[k] as i64;
                        }
                        words[4 * i + 3] = *level as i64;
                    }
                }
                l.sum_slice(&mut words);
                words
            };
            assert_eq!(share(&rows(&plain)), share(&rows(&both)));
        });
    }
}

#[test]
fn force_and_pair_sets_equal_the_serial_mutual_walk() {
    for (kind, n, side, theta) in [
        ("uniform", 1500, 64, 0.5),
        ("clustered", 2000, 64, 0.5),
        ("clustered", 900, 32, 0.),
        ("coincident", 400, 32, 0.4),
        ("uniform", 7, 32, 0.4),
    ] {
        let p = catalogue(kind, n);
        let m = mesh(side, theta);
        let short = m.tree_short(&p, 1.).unwrap();
        let long = m.tree_long(&p, 1.).unwrap();
        let rows = run(3, 1, |l| {
            let local = slice(&p, l_rank(l), 3);
            let s = DistributedTreePm::new(l, background(), mesh(side, theta), 0.5, local).unwrap();
            let (accel, counts) = s.short_forces().unwrap();
            let own: Vec<_> = s
                .particles()
                .zip(accel.iter().zip(s.forces().unwrap()))
                .zip(s.short_potential().unwrap())
                .map(|((p, (&a, f)), phi)| (*p, a, f, phi))
                .collect();
            assert_eq!(s.global_count(), n as u64);
            (own, counts, s.load().unwrap())
        });
        for (_, counts, _) in &rows {
            assert_eq!(
                *counts,
                [
                    short.exact_pairs,
                    short.accepted_groups,
                    short.covered_pairs
                ],
                "{kind} {n}"
            );
        }
        let index: BTreeMap<_, _> = p.iter().enumerate().map(|(i, p)| (p.id(), i)).collect();
        let largest = short
            .acceleration
            .iter()
            .map(|&a| norm(a))
            .fold(0., f64::max);
        let mut seen = 0;
        let (mut energy, mut net, mut scale) = (0., [0.; 3], 0.);
        for (p, a, f, phi) in rows.iter().flat_map(|r| &r.0) {
            let i = index[&p.id()];
            let total = std::array::from_fn(|k| short.acceleration[i][k] + long[i][k]);
            assert!(difference(*a, short.acceleration[i]) <= 1e-10 * largest);
            assert!(difference(*f, total) <= 1e-10 * largest.max(norm(total)));
            assert!((phi - short.potential[i]).abs() <= 1e-10 * short.potential[i].abs().max(1.));
            energy += 0.5 * p.mass() * phi;
            for k in 0..3 {
                net[k] += p.mass() * a[k];
                scale += (p.mass() * a[k]).abs();
            }
            seen += 1;
        }
        assert_eq!(seen, n);
        assert!((energy - short.energy).abs() <= 1e-10 * short.energy.abs().max(1.));
        assert!(norm(net) <= 1e-10 * scale);
        if kind == "clustered" && side == 64 {
            assert!(short.accepted_groups > 0);
            assert!(rows.iter().all(|r| r.2.particles > 0));
        }
    }
}

fn l_rank(l: &threads::ThreadLayout<'_>) -> usize {
    mhd_parallel::layout::Layout::rank(l)
}

const EPOCHS: [f64; 3] = [0.51, 0.515, 0.53];

fn evolve(
    p: &[ComovingParticle],
    ranks: usize,
    workers: usize,
    balance: TreePmBalance,
) -> (Rows, Vec<Vec<usize>>) {
    let parts = run(ranks, workers, |l| {
        let local = slice(p, l_rank(l), ranks);
        let mesh = mesh(32, 0.5);
        let s = DistributedTreePm::with_balance(l, background(), mesh, 0.5, local, balance);
        let mut s = s.unwrap();
        let mut bins = Vec::new();
        for (i, end) in EPOCHS.into_iter().enumerate() {
            if i == 1 {
                s.step_to(end).unwrap();
            } else {
                bins.push(s.block_step_to(end, 0.02, 8).unwrap());
            }
        }
        assert!(s.step_to(0.4).is_err());
        assert_eq!(s.scale_factor(), EPOCHS[2]);
        let rows: Vec<_> = s.particles().copied().zip(s.forces().unwrap()).collect();
        (rows, bins)
    });
    let bins = parts[0].1.clone();
    assert!(parts.iter().all(|r| r.1 == bins));
    let rows = parts
        .into_iter()
        .flat_map(|r| r.0)
        .map(|(p, f)| (p.id(), (p, f)))
        .collect();
    (
        rows,
        bins.into_iter().map(|b| b.particles_per_bin).collect(),
    )
}

#[test]
fn block_and_shared_steps_follow_the_serial_trajectory() {
    let p = catalogue("clustered", 600);
    let mut serial = ComovingSystem::new(background(), mesh(32, 0.5), 0.5, p.clone()).unwrap();
    let mut populations = Vec::new();
    for (i, end) in EPOCHS.into_iter().enumerate() {
        if i == 1 {
            serial.step_to(end).unwrap();
        } else {
            let report = serial.block_step_to(end, 0.02, 8).unwrap();
            populations.push(report.particles_per_bin);
        }
    }
    // The case must exercise several pair clocks.
    assert!(
        populations
            .iter()
            .all(|b| b.iter().filter(|&&n| n > 0).count() > 1)
    );
    let (rows, bins) = evolve(&p, 3, 1, TreePmBalance::Measured);
    assert_eq!(bins, populations);
    assert_eq!(rows.len(), p.len());
    let largest = |f: &dyn Fn(&ComovingParticle) -> Vec3| {
        serial
            .particles()
            .iter()
            .map(|p| norm(f(p)))
            .fold(0., f64::max)
    };
    let q_scale = largest(&|p| p.canonical_momentum());
    for q in serial.particles() {
        let (p, _) = &rows[&q.id()];
        let d: Vec3 = std::array::from_fn(|k| {
            let d = p.position()[k] - q.position()[k];
            d - LENGTH * (d / LENGTH).round()
        });
        assert!(norm(d) < 1e-10 * LENGTH);
        assert!(difference(p.canonical_momentum(), q.canonical_momentum()) < 1e-10 * q_scale);
    }
}

#[test]
fn trajectories_keep_every_bit_for_any_rank_and_worker_count() {
    let p = catalogue("clustered", 600);
    let (measured, counted) = (TreePmBalance::Measured, TreePmBalance::Counted);
    let (reference, bins) = evolve(&p, 1, 1, measured);
    let reference = bits(&reference);
    for (ranks, workers) in [(1, 4), (2, 1), (3, 2), (5, 1), (8, 1)] {
        // Counted gives every kind of substep its own boundaries, even here.
        for balance in [measured, counted] {
            let (rows, other) = evolve(&p, ranks, workers, balance);
            assert_eq!(bins, other);
            assert!(
                bits(&rows) == reference,
                "{ranks} ranks, {workers} workers, {balance:?}"
            );
        }
    }
    // More ranks than cells leaves some ranks without particles.
    let few = catalogue("uniform", 9);
    assert!(bits(&evolve(&few, 1, 1, counted).0) == bits(&evolve(&few, 5, 1, counted).0));
}

#[test]
fn ranks_hold_only_their_part_and_its_neighbourhood() {
    // The cutoff is 12 of 128 mesh cells. Each of 8 ranks owns about one
    // octant, and the import stays within the cutoff and one cell of it.
    // Counted work repeats exactly. Measured time depends on other programs.
    let n = 20_000;
    let p = catalogue("uniform", n);
    let loads = run(8, 1, |l| {
        let local = slice(&p, l_rank(l), 8);
        let counted = TreePmBalance::Counted;
        let s =
            DistributedTreePm::with_balance(l, background(), mesh(128, 0.5), 0.5, local, counted);
        s.unwrap().load().unwrap()
    });
    assert_eq!(loads.iter().map(|l| l.particles).sum::<usize>(), n);
    assert_eq!(
        loads.iter().map(|l| l.imported).sum::<usize>(),
        loads.iter().map(|l| l.exported).sum::<usize>()
    );
    for l in &loads {
        assert!(l.particles.abs_diff(n / 8) < n / 40, "{l:?}");
        assert!(l.particles + l.imported < 6 * n / 10, "{l:?}");
    }
    let largest = loads.iter().map(|l| l.cost).max().unwrap() as f64;
    let mean = loads.iter().map(|l| l.cost).sum::<u64>() as f64 / 8.;
    assert!(largest < 1.05 * mean, "{largest} {mean}");
}

#[test]
fn measured_and_counted_boundaries_give_the_same_forces() {
    let p = catalogue("clustered", 6_000);
    let forces = |balance| {
        let rows = run(4, 1, |l| {
            let local = slice(&p, l_rank(l), 4);
            let mesh = mesh(64, 0.5);
            let s = DistributedTreePm::with_balance(l, background(), mesh, 0.5, local, balance);
            let s = s.unwrap();
            let forces = s.forces().unwrap();
            let ids = s.particles().map(|p| p.id());
            ids.zip(forces.into_iter().map(|f| f.map(f64::to_bits)))
                .collect::<Vec<_>>()
        });
        rows.into_iter().flatten().collect::<BTreeMap<_, _>>()
    };
    let counted = forces(TreePmBalance::Counted);
    assert_eq!(counted.len(), p.len());
    assert!(counted == forces(TreePmBalance::Measured));
}

#[test]
fn bad_catalogues_are_rejected_on_every_rank() {
    let p = catalogue("uniform", 60);
    let attempt = |p: &[ComovingParticle], side: usize| {
        let out = run(3, 1, |l| {
            let local = slice(p, l_rank(l), 3);
            DistributedTreePm::new(l, background(), mesh(side, 0.5), 0.5, local).is_ok()
        });
        assert!(out.iter().all(|&ok| ok == out[0]));
        out[0]
    };
    assert!(attempt(&p, 32));
    assert!(!attempt(&p[1..], 32));
    let mut twice = p.clone();
    twice[1] = twice[4];
    assert!(!attempt(&twice, 32));
    assert!(!attempt(&[], 32));
    let out = run(1, 1, |l| {
        let plain = ParticleMesh::gaussian_split_tsc(32, LENGTH, 0.01).unwrap();
        DistributedTreePm::new(l, background(), plain, 0.5, p.clone()).is_ok()
    });
    assert_eq!(out, [false]);
}

mod active;

#[test]
fn active_imports_mixed_clocks() {
    use active::{Step::*, trajectory};
    let p = catalogue("clustered", 600);
    let [a, b, c] = EPOCHS;
    let full = [Full(a, 0.02), Shared(b), Full(c, 0.02)];
    let active = [Active(a, 0.02), Shared(b), Active(c, 0.02)];
    let serial = trajectory(&p, 1, 0.5, &full);
    for ranks in [1, 3, 8] {
        let reference = trajectory(&p, ranks, 0.5, &full);
        let candidate = trajectory(&p, ranks, 0.5, &active);
        for (i, (old, new)) in reference.iter().zip(&candidate).enumerate() {
            old.same_as(&serial[i]);
            new.same_as(old);
            println!(
                "IMPORTS {ranks} {i} {} {} {} {} {:?}",
                old.interior[0], new.interior[0], old.endpoint[0], new.endpoint[0], new.bins
            );
            if let Some(bins) = &new.bins {
                assert!(bins.particles_per_bin.iter().filter(|&&n| n > 0).count() >= 2);
                if ranks > 1 {
                    assert!(new.interior[0] < old.interior[0]);
                }
            } else {
                assert_eq!(old.interior, [0; 2]);
                assert_eq!(new.interior, [0; 2]);
            }
        }
    }
    // The highest bin here exceeds the last separate work-estimate slot.
    let p = active::rectangle(&catalogue("uniform", 64));
    let end = 0.5001;
    let eta = active::eta_for_ratio(&p, end, 160.);
    let old = trajectory(&p, 4, 0.5, &[Full(end, eta)]);
    let new = trajectory(&p, 4, 0.5, &[Active(end, eta)]);
    new[0].same_as(&old[0]);
    let bins = new[0].bins.as_ref().unwrap();
    println!(
        "DEEP {} {} {bins:?}",
        old[0].interior[0], new[0].interior[0]
    );
    assert_eq!(bins.particles_per_bin, [0, 0, 0, 0, 0, 0, 0, 32, 32]);
    assert_eq!(bins.finest_intervals, 256);
    // Four owners. Every odd drift omits just the two directed slow-slow
    // transfers. Clamping the physical clock to level seven would omit none.
    assert_eq!(old[0].interior[0], 255 * 64 * 3);
    assert_eq!(new[0].interior[0], 255 * 64 * 3 - 128 * 32);
}

#[test]
fn active_imports_restore_across_layouts() {
    use active::{Step::*, trajectory};
    let p = catalogue("clustered", 600);
    let [a, _, b] = EPOCHS;
    let reference = trajectory(&p, 1, 0.5, &[Full(a, 0.02), Full(b, 0.02)]);
    // Restore only the synchronized particle fields and epoch, in another ID
    // order and on a different layout. Neither a cached tree nor bins survive.
    for (before, after) in [
        (Active(a, 0.02), Full(b, 0.02)),
        (Full(a, 0.02), Active(b, 0.02)),
    ] {
        let saved = trajectory(&p, 2, 0.5, &[before]);
        saved[0].same_as(&reference[0]);
        let mut rows = saved[0].particles();
        rows.reverse();
        let resumed = trajectory(&rows, 4, a, &[after]);
        resumed[0].same_as(&reference[1]);
        println!(
            "RESTORE 2 4 {} {} {:?}",
            saved[0].interior[0], resumed[0].interior[0], resumed[0].bins
        );
    }
}

#[test]
fn active_imports_collective_and_single_clock() {
    use active::{Step::*, trajectory};
    let p = active::symmetric(&catalogue("uniform", 64));
    let end = 0.501;
    let eta = active::eta_for_ratio(&p, end, 3.);
    let old = trajectory(&p, 4, 0.5, &[Full(end, eta)]);
    let new = trajectory(&p, 4, 0.5, &[Active(end, eta)]);
    new[0].same_as(&old[0]);
    let bins = new[0].bins.as_ref().unwrap();
    println!(
        "SINGLE {} {} {bins:?}",
        old[0].interior[0], new[0].interior[0]
    );
    assert_eq!(bins.particles_per_bin, [0, 0, 64]);
    assert!(new[0].interior[0] > 0);
    assert_eq!(new[0].interior, old[0].interior);
    assert_eq!(new[0].endpoint, old[0].endpoint);

    let p = catalogue("uniform", 9);
    let old = trajectory(&p, 1, 0.5, &[Full(end, eta)]);
    let new = trajectory(&p, 4, 0.5, &[Active(end, eta)]);
    new[0].same_as(&old[0]);
    assert_eq!(new[0].empty, 3);

    // Incompatible participation must fail collectively before any mutation.
    let outcomes = run(4, 1, |l| {
        let rank = l_rank(l);
        let mut state =
            DistributedTreePm::new(l, background(), mesh(32, 0.5), 0.5, slice(&p, rank, 4))
                .unwrap();
        let before = state.particles().copied().collect::<Vec<_>>();
        let force = state.forces().unwrap();
        let rejected = if rank == 1 {
            state.block_step_to(end, eta, 16)
        } else {
            state.block_step_with_active_imports(end, eta, 16)
        }
        .is_err();
        let intact = state.scale_factor() == 0.5
            && state.particles().copied().eq(before)
            && state.forces().unwrap() == force;
        let retry = state.block_step_with_active_imports(end, eta, 16).unwrap();
        (rejected, intact, retry)
    });
    for (rejected, intact, retry) in outcomes {
        assert!(rejected && intact);
        assert_eq!(&retry, old[0].bins.as_ref().unwrap());
    }
    println!("COLLECTIVE 4 3 rejected intact retried");
}
