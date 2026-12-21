//! Timed mutual short-tree calls on a fixed, unequal-mass jittered load.
use cosmology::{ComovingParticle, EntityId, Multipole, ParticleId, ParticleMesh, ShortForces};
use std::io::{BufWriter, Write};
use std::num::NonZeroUsize;
use std::time::Instant;

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let threads: NonZeroUsize = args[0].parse().unwrap();
    let lanes: usize = args[1].parse().unwrap();
    let n: usize = 32;
    let clustered = match args[2].as_str() {
        "lattice" => false,
        "clusters" => true,
        _ => panic!("unknown catalogue"),
    };
    let points: Vec<_> = (0..n.pow(3))
        .map(|i| {
            let cell = [i % n, i / n % n, i / n / n];
            let pos = std::array::from_fn(|k| {
                let phase = (i * 3 + k) as f64;
                let at = cell[k] as f64 + 0.5 + 0.125 * (phase * 1.23456789).sin();
                let center = (4 * (cell[k] / 4) + 2) as f64;
                let x = if clustered {
                    center + (at - center) / 16.
                } else {
                    at
                };
                x / n as f64
            });
            let m = if i % 2 == 0 { 0.75 } else { 1.25 };
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, i as u64)),
                m / n.pow(3) as f64,
                pos,
                [0.; 3],
            )
            .unwrap()
        })
        .collect();
    if args.get(3).is_some_and(|s| s == "count") {
        // Independent, direct periodic enumeration. Positions are in [0,1).
        let cutoff = 12. / (2 * n) as f64;
        let mut pairs = 0_u64;
        let data: Vec<_> = points.iter().map(ComovingParticle::position).collect();
        for (i, p) in data.iter().enumerate() {
            for q in &data[i + 1..] {
                let mut square = 0.;
                for k in 0..3 {
                    let diff = (p[k] - q[k]).abs();
                    let d = diff.min(1. - diff);
                    square += d * d;
                }
                pairs += u64::from(square < cutoff * cutoff);
            }
        }
        println!("{pairs}");
        return;
    }
    let tree = ParticleMesh::gaussian_split_tsc(2 * n, 1., 1. / (50 * n) as f64)
        .unwrap()
        .with_octree(0.3, Multipole::Quadrupole)
        .unwrap();
    let tree = match NonZeroUsize::new(lanes) {
        Some(lanes) => tree.with_tree_lanes(lanes).unwrap(),
        None => tree,
    };
    let team = mhd_parallel::RankTeam::new(threads).unwrap();
    let run = || {
        team.install(|| {
            assert_eq!(threads.get(), mhd_parallel::team_size());
            tree.tree_short(&points, 1.).unwrap()
        })
    };
    let field = run();
    let bytes = |s: &ShortForces| {
        let mut buf = Vec::new();
        for n in [
            s.nodes as u64,
            s.exact_pairs,
            s.accepted_groups,
            s.covered_pairs,
        ] {
            buf.extend(n.to_le_bytes());
        }
        buf.extend(s.energy.to_le_bytes());
        for (i, p) in points.iter().enumerate() {
            buf.extend(p.mass().to_le_bytes());
            for v in s.acceleration[i].into_iter().chain([s.potential[i]]) {
                buf.extend(v.to_le_bytes());
            }
        }
        buf
    };
    let original = bytes(&field);
    let mut output = BufWriter::new(std::fs::File::create_new("short.bin").unwrap());
    output.write_all(&original).unwrap();
    output.flush().unwrap();
    println!(
        "COUNTS {} {} {} {} {} {}",
        threads, lanes, field.nodes, field.exact_pairs, field.accepted_groups, field.covered_pairs
    );
    for _ in 0..3 {
        let start = Instant::now();
        let other = run();
        let elapsed = start.elapsed().as_secs_f64();
        assert_eq!(bytes(&other), original);
        println!("SECONDS {elapsed:.9}");
    }
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let peak = status
        .lines()
        .find(|line| line.starts_with("VmHWM:"))
        .unwrap();
    std::fs::write("rss", peak.split_whitespace().nth(1).unwrap()).unwrap();
}
