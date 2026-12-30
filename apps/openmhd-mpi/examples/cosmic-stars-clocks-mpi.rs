//! Live star births and dark blocks. See benchmarks/cosmology/stars-clocks.
//! Each rank constructs and fingerprints only its own rows.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, CosmicError, Dark, GAMMA, StarConfig, Universe},
    gas::{Gas, Motion, Primitive, bounds, conserved},
    vector::{norm, scale, shift, sub},
    voronoi::Domain,
};
use mhd_parallel::peers::{current, ordered, range};
use mpi::{Threading, traits::*};
use sha2::{Digest, Sha256};

const SIDE: usize = 16;
const N: usize = SIDE.pow(3);
const BOX: Domain = Domain::cube(1.0, true);
const A: f64 = 0.01;
const DA: f64 = 1e-5;
const ETA: f64 = 5e-8;

fn layout() -> (usize, usize) {
    current().map_or((0, 1), |p| (p.rank(), p.size()))
}

fn initial() -> Universe {
    let (rank, size) = layout();
    let background = FlatLambdaCdm::new(100., 1., 43.018_708_368_144_7).unwrap();
    let density = background.mean_density_today();
    let lattice = |i: usize, delta: f64| {
        [i % SIDE, i / SIDE % SIDE, i / SIDE.pow(2)].map(|j| (j as f64 + delta) / SIDE as f64)
    };
    let velocity = scale(A, [7., -3., 2.]);
    let heat = 1.380_649e-23 * (0.6 * 1000. + 0.4 * 40000.) * (0.76 + 0.24 / 4.)
        / ((GAMMA - 1.) * 1.672_621_925_95e-27);
    let initial = Primitive {
        density: 0.16 * density,
        velocity,
        pressure: (GAMMA - 1.) * 0.16 * density * (A * A * heat / 1e6),
        tracers: [0.001, 0.6, 0., 0.],
    };
    let cuts = bounds(N, size);
    let cells = cuts[rank]..cuts[rank + 1];
    let sites = cells.clone().map(|i| lattice(i, 0.25)).collect();
    let volume = 1. / N as f64;
    let gas = if size == 1 {
        Gas::new(BOX, GAMMA, Motion::Flow, sites, |_| initial)
    } else {
        let local = vec![conserved(&initial, volume, GAMMA); cells.len()];
        Gas::divided(
            BOX,
            GAMMA,
            Motion::Flow,
            N,
            (sites, local),
            &vec![volume; cells.len()],
        )
    }
    .unwrap();
    let dark = range(rank, size, N)
        .map(|i| {
            let mut position = lattice(i, 0.75);
            let pair = 7 + SIDE * (8 + 8 * SIDE);
            if (pair..=pair + 1).contains(&i) {
                position[0] = 8.25 / SIDE as f64 + 0.02 * (i - pair) as f64 - 0.01;
            }
            Dark {
                mass: 0.84 * density * volume,
                position,
                velocity,
            }
        })
        .collect();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.01,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.,
    };
    let config = StarConfig {
        h: 0.678,
        target_mass: 2e-5 * initial.density * volume,
        seed: [17; 32],
        wind: None,
    };
    let mut run = if size == 1 {
        Universe::new(background, accuracy, A, gas, dark)
    } else {
        Universe::divided(background, accuracy, A, gas, dark, N)
    }
    .unwrap();
    if size == 1 {
        run.enable_stars(config)
    } else {
        run.enable_divided_stars(config)
    }
    .unwrap();
    run
}

// Sum eight 32-bit words in i64. Each table holds at most 3 * N rows.
fn fingerprints(run: &Universe) -> [String; 3] {
    let (rank, size) = layout();
    let mut sums = [[0_i64; 8]; 3];
    let mut add = |table: usize, name: usize, fields: &[&[f64]]| {
        let mut hash = Sha256::new().chain_update((name as u64).to_le_bytes());
        for x in fields.iter().copied().flatten() {
            hash.update(x.to_le_bytes());
        }
        for (sum, &bytes) in sums[table]
            .iter_mut()
            .zip(hash.finalize().as_chunks::<4>().0)
        {
            *sum += i64::from(u32::from_le_bytes(bytes));
        }
    };
    let gas = &run.gas;
    let (cells, other) = run.pull().split_at(gas.own().len());
    let (dark, stars) = other.split_at(run.dark.len());
    let sources = run.sources().unwrap();
    for (j, i) in gas.own().enumerate() {
        let q = &gas.cells[i];
        add(
            0,
            gas.name(i),
            &[
                &gas.sites[i],
                &q.momentum,
                &q.tracers,
                &[q.mass, q.energy, sources.expected_by_cell[j]],
                &cells[j],
            ],
        );
    }
    let first = range(rank, size, N).start;
    for (j, p) in run.dark.iter().enumerate() {
        add(
            1,
            first + j,
            &[&p.position, &p.velocity, &[p.mass], &dark[j]],
        );
    }
    for (j, p) in run.stars().iter().enumerate() {
        let id = p.id.entity().counter() as usize;
        assert_eq!(id, 2 * N + rank + size * j);
        add(
            2,
            id,
            &[
                &p.position,
                &p.velocity,
                &stars[j],
                &[
                    p.mass,
                    p.metals,
                    p.thermal,
                    p.birth_a,
                    p.birth_seconds,
                    p.step as f64,
                    p.parent.entity().counter() as f64,
                ],
            ],
        );
    }
    sums.map(|mut words| {
        if let Some(peers) = current() {
            peers.sum(&mut words).unwrap();
        }
        let bytes = words.map(i64::to_le_bytes);
        format!("{:x}", Sha256::digest(bytes.as_flattened()))
    })
}

fn baryons(run: &Universe) -> f64 {
    let sum = |[total]: [f64; 1]| {
        let total = run.gas.cells[run.gas.own()]
            .iter()
            .fold(total, |m, q| m + q.mass);
        [run.stars().iter().fold(total, |m, p| m + p.mass)]
    };
    current().map_or_else(|| sum([0.]), |p| ordered(&*p, [0.], sum).unwrap())[0]
}

fn reject(run: &mut Universe, end: f64) {
    let (rank, size) = layout();
    assert!(size > 1);
    let old = run.sources().unwrap();
    let budgets = (old.last, old.total);
    let clock = (run.steps, run.a, run.repeated, run.released);
    let check = |run: &Universe, hashes: &[String; 3]| {
        assert_eq!(&fingerprints(run), hashes);
        let s = run.sources().unwrap();
        assert_eq!(budgets, (s.last, s.total));
        assert_eq!(clock, (run.steps, run.a, run.repeated, run.released));
    };
    let before = fingerprints(run);
    assert!(
        run.step_dark_blocks(end, ETA * (rank + 1) as f64, 8)
            .is_err()
    );
    check(run, &before);
    let err = run.step_dark_blocks(end, ETA, 0).unwrap_err();
    assert!(err.to_string().contains("finer bin"));
    check(run, &before);
    let bad = run.gas.own().find(|&i| run.gas.name(i) == N - 1);
    let saved = bad.map(|i| run.gas.cells[i]);
    if let Some(i) = bad {
        run.gas.cells[i].tracers[0] = 0.03 * run.gas.cells[i].mass;
    }
    let tampered = fingerprints(run);
    let err = run.step_dark_blocks(end, ETA, 8).unwrap_err();
    check(run, &tampered);
    if let Some(i) = bad {
        assert!(matches!(err, CosmicError::Source {cell, ..} if cell == N - 1));
        run.gas.cells[i] = saved.unwrap();
    }
    check(run, &before);
    assert_ne!(before, tampered);
}

fn run(mode: &str) {
    let (rank, size) = layout();
    let mut run = initial();
    let mass = baryons(&run);
    let momentum = run.momentum().0;
    for step in 0..=3 {
        let end = A + step as f64 * DA;
        let mut bins = Vec::new();
        let mut kicks = Vec::new();
        if step > 0 {
            if mode == "retry" && step == 2 {
                reject(&mut run, end);
            }
            let (first, drift, _) = run.background.step_factors(run.a, end).unwrap();
            let forces = &run.pull()[run.gas.own().len() + run.dark.len()..];
            let landing: Vec<_> = run
                .stars()
                .iter()
                .zip(forces)
                .map(|(p, &g)| BOX.wrap(shift(p.position, drift, shift(p.velocity, first, g))))
                .collect();
            let old = run.sources().unwrap().star_count();
            if mode == "shared" {
                run.step(end).unwrap();
            } else {
                let (eta, maximum) = match mode {
                    "coarse" => (1., 0),
                    "active" | "retry" => (ETA, 8),
                    _ => panic!("unknown clock mode"),
                };
                let report = run.step_dark_blocks(end, eta, maximum).unwrap();
                bins = report.particles_per_bin;
                kicks = report.pair_kicks_per_bin;
                if mode == "coarse" {
                    assert_eq!(bins, [N]);
                    assert_eq!(kicks, [0]);
                } else {
                    assert!(bins.iter().filter(|&&n| n > 0).count() >= 2);
                    assert!(kicks.iter().skip(1).any(|&n| n > 0));
                }
            }
            assert_eq!(run.a, end);
            assert!(
                landing
                    .iter()
                    .zip(run.stars())
                    .all(|(&x, p)| x == p.position)
            );
            let s = run.sources().unwrap();
            assert!(s.star_count() > old && s.last.expected_sfr(s.config) > 0.);
        }
        for q in &run.gas.cells[run.gas.own()] {
            assert!(q.mass > 0. && q.thermal() > 0.);
        }
        let dm = (baryons(&run) / mass - 1.).abs();
        let dp = norm(sub(run.momentum().0, momentum)) / norm(momentum);
        assert!(dm < 1e-11 && dp < 1e-11, "mass {dm:e} momentum {dp:e}");
        let hashes = fingerprints(&run);
        if rank == 0 {
            let s = run.sources().unwrap();
            let sfr = if step == 0 {
                0.
            } else {
                s.last.expected_sfr(s.config)
            };
            println!(
                "BOX {{\"step\":{step},\"a\":{end},\"stars\":{},\"hash\":{hashes:?},\"bins\":{bins:?},\"kicks\":{kicks:?},\"sfr\":{sfr},\"expected\":{},\"drawn\":{},\"mass_error\":{dm},\"momentum_error\":{dp}}}",
                s.star_count(),
                s.total.expected,
                s.total.drawn,
            );
        }
    }
    println!(
        "COMPLETE mode={mode} rank={rank} size={size} pid={}",
        std::process::id()
    );
}

fn main() {
    let mode = std::env::args().nth(1).unwrap();
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).unwrap();
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let run_here = || std::panic::catch_unwind(|| run(&mode));
    let result = if world.size() == 1 {
        run_here()
    } else {
        openmhd_mpi::peers::run_here(&world, run_here)
    };
    if result.is_err() {
        world.abort(1);
    }
}
