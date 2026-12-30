//! Build as an example of apps/openmhd-mpi in a staged checkout.
//! The serial invocation uses no peer scope. MPI ranks generate only their
//! own sites and stars. No serial gas catalogue or solver runs inside MPI.

use galaxy_sim::{
    cosmic::{GAMMA, HoleBudget, K08, K08Config, Star, StarConfig},
    gas::{Conserved, Gas, Motion, OWED, Primitive, bounds, conserved},
    vector::dot,
    voronoi::Domain,
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mhd_parallel::peers;
use mpi::{Threading, traits::*};
use sha2::{Digest, Sha256};

const N: usize = 16;
const CELLS: usize = N * N * N;
const BLOCK: usize = 1024;
const SITE: [f64; 3] = [0.0, 0.5, 0.0];
const UNITS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 1e-5,
    seed: [0; 32],
    wind: None,
};

fn gas(rank: usize, size: usize, divided: bool) -> Gas {
    let endpoints = bounds(CELLS, size);
    let own = endpoints[rank]..endpoints[rank + 1];
    let volume = 1.0 / CELLS as f64;
    let sites = own
        .clone()
        .map(|i| [i % N, i / N % N, i / N / N].map(|x| (x as f64 + 0.5) / N as f64))
        .collect();
    let cells = own
        .clone()
        .map(|i| {
            let q = Primitive {
                density: 4.0,
                velocity: [
                    0.125 * (i % 13) as f64,
                    -0.25 * (i % 7) as f64,
                    0.5 * (i % 3) as f64,
                ],
                pressure: GAMMA * 4.0 * 0.1_f64.powi(2),
                tracers: [0.001 + 0.0001 * (i % 11) as f64, 0.25, 0.03125, 0.0],
            };
            conserved(&q, volume, GAMMA)
        })
        .collect();
    let d = Domain::cube(1.0, true);
    if divided {
        Gas::divided(
            d,
            GAMMA,
            Motion::Flow,
            CELLS,
            (sites, cells),
            &vec![volume; own.len()],
        )
        .unwrap()
    } else {
        Gas::restore(d, GAMMA, Motion::Flow, sites, cells).unwrap()
    }
}

// One exterior object, then two host stars. The central aperture crosses
// the periodic boundary. Contiguous birth IDs are assigned cyclically.
fn stars(rank: usize, size: usize, count: usize) -> Vec<Star> {
    (rank..count)
        .step_by(size)
        .map(|i| Star {
            id: ParticleId::new(EntityId::new(0, (CELLS + 1 + i) as u64)),
            parent: CellId::new(EntityId::new(0, i as u64)),
            position: [[0.5, 0.5, 0.5], [0.99, 0.5, 0.0], [0.01, 0.5, 0.0]][i],
            velocity: [0.0; 3],
            mass: if i == 0 { 2.0 } else { 0.6 },
            metals: 0.0,
            thermal: 0.0,
            birth_a: 0.09,
            birth_seconds: 1.0,
            step: 1,
        })
        .collect()
}

fn words(q: &Conserved) -> [u64; 9] {
    let [x, y, z] = q.momentum;
    let [m, c, w, s] = q.tracers;
    [q.mass, x, y, z, q.energy, m, c, w, s].map(f64::to_bits)
}

// Diagnostic only. Four fixed global blocks fit whole on owners at every
// tested partition. Only block sums and hashes cross the wire.
fn census(gas: &Gas, model: &K08) -> ([f64; 6], String) {
    let mut rows = [[0_i64; 11]; CELLS / BLOCK];
    assert!(gas.own().len().is_multiple_of(BLOCK));
    for first in gas.own().step_by(BLOCK) {
        let name = gas.name(first);
        assert!(name.is_multiple_of(BLOCK));
        let row = &mut rows[name / BLOCK];
        row[0] = 1;
        let mut digest = Sha256::new();
        let mut total = [0.0; 6];
        for i in first..first + BLOCK {
            let q = &gas.cells[i];
            digest.update((gas.name(i) as u64).to_le_bytes());
            for v in words(q) {
                digest.update(v.to_le_bytes());
            }
            let [x, y, z] = q.momentum;
            for (sum, v) in total
                .iter_mut()
                .zip([q.mass, q.tracers[0], x, y, z, q.energy])
            {
                *sum += v;
            }
        }
        row[1..7].copy_from_slice(&total.map(|v| v.to_bits() as i64));
        for (slot, word) in row[7..]
            .iter_mut()
            .zip(digest.finalize().as_chunks::<8>().0)
        {
            *slot = i64::from_le_bytes(*word);
        }
    }
    if let Some(p) = peers::current() {
        p.sum(rows.as_flattened_mut()).unwrap();
    }
    let mut digest = Sha256::new();
    let mut total = [0.0; 6];
    for row in rows {
        assert_eq!(row[0], 1);
        for (sum, v) in total.iter_mut().zip(&row[1..7]) {
            *sum += f64::from_bits(*v as u64);
        }
        for word in &row[7..] {
            digest.update(word.to_le_bytes());
        }
    }
    if let Some(h) = model.hole {
        total[0] += h.mass;
        total[1] += h.metals;
        for (sum, v) in total[2..5].iter_mut().zip(h.velocity) {
            *sum += h.mass * v;
        }
        total[5] += 0.5 * h.mass * dot(h.velocity, h.velocity);
    }
    (total, format!("{:x}", digest.finalize()))
}

fn sink_digest(model: &K08) -> String {
    let c = model.config;
    let mut fields = vec![
        c.seed_a,
        f64::from_bits(c.anchor as u64),
        c.radius_kpc_h,
        f64::from(model.hole.is_some()),
    ];
    if let Some(h) = model.hole {
        fields.extend(h.position);
        fields.extend(h.velocity);
        fields.extend([
            h.mass,
            h.metals,
            f64::from(h.active_since.is_some()),
            h.active_since.unwrap_or_default(),
        ]);
    }
    let s = model.sample;
    fields.extend([
        s.host_stars,
        s.radius_kpc_h,
        s.density_kg_m3,
        s.sound_m_s,
        s.bondi_kg_s,
        s.eddington_kg_s,
    ]);
    for HoleBudget {
        seeded,
        accreted,
        heat,
        swallowed,
        scaled_exchange,
    } in [model.last, model.total]
    {
        fields.extend([seeded, accreted, heat, swallowed, scaled_exchange]);
    }
    assert!(peers::alike(&fields) && fields.iter().all(|v| v.is_finite()));
    let mut digest = Sha256::new();
    for x in fields {
        digest.update(x.to_le_bytes());
    }
    format!("{:x}", digest.finalize())
}

fn run() {
    let p = peers::current();
    let (rank, size) = p.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
    let mut gas = gas(rank, size, p.is_some());
    let mut model = K08::for_box(
        K08Config {
            seed_a: 0.1,
            anchor: 0,
            radius_kpc_h: 5.0,
        },
        0.09,
        1.0,
        1,
        CELLS,
    )
    .unwrap();
    println!(
        "WORKER rank={rank} size={size} pid={} own={} copies={}",
        std::process::id(),
        gas.own().len(),
        gas.len() - gas.own().len()
    );
    let mut before = census(&gas, &model).0;
    for (phase, a, count, seconds) in [
        ("prior", 0.095, 1, 1e13),
        ("seed", 0.1, 1, 1e13),
        ("frozen", 0.101, 2, 1e13),
        ("latch", 0.102, 3, 1e13),
        ("heat", 0.103, 3, 1e13),
        ("cap", 0.104, 3, 1e44),
    ] {
        let site = (phase == "seed").then_some(SITE);
        let local = stars(rank, size, count);
        let prior = gas.cells.clone();
        let changed = if p.is_some() {
            model.advance_divided(&mut gas, &local, UNITS, a, seconds, site)
        } else {
            model.advance(&mut gas, &local, UNITS, a, seconds, site)
        }
        .unwrap();
        assert_eq!(changed, matches!(phase, "seed" | "heat" | "cap"));
        assert_eq!(model.sample.host_stars, [0.0, 0.0, 0.6, 1.2][count]);
        assert_eq!(
            model.hole.and_then(|h| h.active_since),
            (count == 3).then_some(0.102)
        );
        assert_eq!(model.last.heat > 0.0, matches!(phase, "heat" | "cap"));
        if phase == "seed" {
            assert_eq!(model.last.seeded, K08::SEED_MASS);
        }
        let mut peak = [0.0_f64];
        let mut debits = 0;
        for i in gas.own() {
            let q = &gas.cells[i];
            assert_eq!(q.tracers[OWED].to_bits(), prior[i].tracers[OWED].to_bits());
            let debit = 1.0 - q.mass / prior[i].mass;
            assert!((0.0..=0.5 + 2e-14).contains(&debit));
            peak[0] = peak[0].max(debit);
            debits += i64::from(debit > 0.0);
        }
        let mut stats = [i64::from(debits > 0), debits];
        if let Some(p) = &p {
            p.sum(&mut stats).unwrap();
            p.most(&mut peak).unwrap();
            let copies: Vec<_> = gas.cells.iter().map(words).collect();
            gas.refresh();
            assert!(gas.cells.iter().map(words).eq(copies));
        }
        let [owners, donors] = stats;
        if changed {
            assert!(owners >= size.min(2) as i64 && donors <= 40);
        }
        if phase == "cap" {
            assert!((peak[0] - 0.5).abs() <= 2e-14);
        }
        let (after, digest) = census(&gas, &model);
        let mut residual = 0.0_f64;
        for i in 0..6 {
            let exchange = if i == 5 {
                a * a * (model.last.heat - model.last.swallowed)
            } else {
                0.0
            };
            let scale = 1.0_f64
                .max(before[i].abs())
                .max(after[i].abs())
                .max(exchange.abs());
            let error = (after[i] - before[i] - exchange).abs() / scale;
            assert!(error <= 2e-11, "{phase} quantity={i} error={error:e}");
            residual = residual.max(error);
        }
        let sink = sink_digest(&model);
        if rank == 0 {
            println!(
                "STEP {phase} gas={digest} sink={sink} owners={owners} debits={donors} peak={:.17e} residual={residual:.17e} host={:.17e} seeded={:.17e} accreted={:.17e} heat={:.17e} swallowed={:.17e} bondi={:.17e} eddington={:.17e}",
                peak[0],
                model.sample.host_stars,
                model.last.seeded,
                model.last.accreted,
                model.last.heat,
                model.last.swallowed,
                model.sample.bondi_kg_s,
                model.sample.eddington_kg_s
            );
        }
        before = after;
    }
    println!("COMPLETE rank={rank}");
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("serial") {
        run();
        return;
    }
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).unwrap();
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let result = openmhd_mpi::peers::run_here(&world, || std::panic::catch_unwind(run));
    if result.is_err() {
        world.abort(1);
    }
}
