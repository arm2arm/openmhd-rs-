//! Dense G3 replay. See benchmarks/cosmology/stellar-mpi/PROTOCOL.md.
//! The --live-k08 control is defined in benchmarks/cosmology/live-k08-mpi.
//! The --restart-* controls are defined in benchmarks/cosmology/source-restart.
//! Only summaries and fixed-size fingerprints cross ranks for diagnostics.

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{
        Accuracy, CosmicError, Dark, GAMMA, HoleBudget, K08, K08Config, SourceBudget, StarConfig,
        Universe,
    },
    gas::{Gas, Motion, Primitive, bounds, conserved},
    vector::scale,
    voronoi::Domain,
};
use mhd_parallel::peers::{current, ordered, range};
use mpi::{Threading, traits::*};
use sha2::{Digest, Sha256};

const SIDE: usize = 16;
const N: usize = SIDE * SIDE * SIDE;
const A: f64 = 0.01;
const DA: f64 = 1e-7;
#[path = "cosmic_stars/active.rs"]
mod active;
#[path = "cosmic_stars/restart.rs"]
mod restart;

fn layout() -> (usize, usize) {
    current().map_or((0, 1), |p| (p.rank(), p.size()))
}

fn dense(divided: bool) -> (Universe, StarConfig) {
    lattice_box(divided, false, 1.0)
}

// A reader reconstructs the requested settings without creating a fresh box.
fn parameters(width: f64) -> (FlatLambdaCdm, Accuracy) {
    let background = FlatLambdaCdm::new(100.0, 1.0, 43.018_708_368_144_7).unwrap();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.01 * width,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.0,
    };
    (background, accuracy)
}

fn star_config(no_dark: bool, density: f64, volume: f64) -> StarConfig {
    StarConfig {
        h: 0.678,
        target_mass: if no_dark { 5e-7 } else { 2e-7 } * density * volume,
        seed: [17; 32],
        wind: None,
    }
}

fn lattice_box(divided: bool, no_dark: bool, width: f64) -> (Universe, StarConfig) {
    let domain = Domain::cube(width, true);
    let side = if no_dark { 4 } else { SIDE };
    let count = side.pow(3);
    let particles = if no_dark { 0 } else { count };
    let fraction = if no_dark { 1.0 } else { 0.16 };
    let (rank, size) = layout();
    let (background, accuracy) = parameters(width);
    let density = background.mean_density_today();
    let lattice = |i: usize, offset: f64| {
        [i % side, i / side % side, i / (side * side)]
            .map(|k| width * (k as f64 + offset) / side as f64)
    };
    let velocity = scale(A, [7.0, -3.0, 2.0]);
    // Neutral specific energy in SI, as in galaxy_ism::closure::neutral_energy.
    let temperature = 0.6 * 1000.0 + 0.4 * 40000.0;
    let heat =
        1.380_649e-23 * temperature * (0.76 + 0.24 / 4.0) / ((GAMMA - 1.0) * 1.672_621_925_95e-27);
    let initial = Primitive {
        density: fraction * density,
        velocity,
        pressure: (GAMMA - 1.0) * fraction * density * (A.powi(2) * heat / 1e6),
        tracers: [0.001, 0.6, 0.0, 0.0],
    };
    let limits = bounds(count, size);
    let own = limits[rank]..limits[rank + 1];
    let sites = own.clone().map(|i| lattice(i, 0.25)).collect();
    let volume = domain.volume() / count as f64;
    let gas = if divided {
        let cells = vec![conserved(&initial, volume, GAMMA); own.len()];
        Gas::divided(
            domain,
            GAMMA,
            Motion::Flow,
            count,
            (sites, cells),
            &vec![volume; own.len()],
        )
    } else {
        Gas::new(domain, GAMMA, Motion::Flow, sites, |_| initial)
    }
    .unwrap();
    let dark = range(rank, size, particles)
        .map(|i| {
            let mut position = lattice(i, 0.75);
            if i % 4 == 1 {
                position[0] += 0.02 * width;
            }
            Dark {
                mass: 0.84 * density * volume,
                position,
                velocity,
            }
        })
        .collect();
    let run = if divided {
        Universe::divided(background, accuracy, A, gas, dark, particles)
    } else {
        Universe::new(background, accuracy, A, gas, dark)
    }
    .unwrap();
    (run, star_config(no_dark, initial.density, volume))
}

// Four wrapping sums of SHA-256 words from independent ID-tagged records.
// Each rank only fingerprints its own rows. Include the table name in the tag.
#[derive(Default)]
struct Fingerprint([i64; 4]);

impl Fingerprint {
    fn add(&mut self, tag: &[u8], id: usize, parts: &[&[f64]]) {
        let mut h = Sha256::new()
            .chain_update(tag)
            .chain_update((id as u64).to_le_bytes());
        for v in parts.iter().copied().flatten() {
            h.update(v.to_le_bytes());
        }
        for (sum, chunk) in self.0.iter_mut().zip(h.finalize().as_chunks::<8>().0) {
            *sum = sum.wrapping_add(i64::from_le_bytes(*chunk));
        }
    }

    fn finish(mut self) -> String {
        if let Some(peers) = current() {
            peers.sum(&mut self.0).unwrap();
        }
        let [a, b, c, d] = self.0;
        format!("{a:016x}{b:016x}{c:016x}{d:016x}")
    }
}

// The hole is replicated, including its closing acceleration. Check every
// copy before counting rank zero's record once in each global fingerprint.
fn report_hole(run: &Universe, force: &mut Fingerprint) {
    let model = run.k08().unwrap();
    let hole = run.black_hole().expect("gas-funded seed");
    let g = run.pull().last().unwrap();
    let name = run.gas.count() + run.particles() + run.sources().unwrap().star_count();
    let sample = model.sample;
    let sample = [
        sample.host_stars,
        sample.radius_kpc_h,
        sample.density_kg_m3,
        sample.sound_m_s,
        sample.bondi_kg_s,
        sample.eddington_kg_s,
    ];
    let row = |b: HoleBudget| [b.seeded, b.accreted, b.heat, b.swallowed, b.scaled_exchange];
    let (last, total) = (row(model.last), row(model.total));
    let state = [
        hole.mass,
        hole.metals,
        hole.active_since.unwrap_or_default(),
        hole.position[0],
        hole.position[1],
        hole.position[2],
        hole.velocity[0],
        hole.velocity[1],
        hole.velocity[2],
        g[0],
        g[1],
        g[2],
    ];
    let values = [state.as_slice(), &sample, &last, &total].concat();
    assert!(mhd_parallel::peers::alike(&values));
    assert!(values.iter().all(|v| v.is_finite()));
    assert!(hole.mass > 0.0 && hole.metals > 0.0 && model.total.seeded > 0.0);
    let mut record = Fingerprint::default();
    let rank = layout().0;
    if rank == 0 {
        force.add(b"g", name, &[g]);
        record.add(b"hole", name, &[&state]);
    }
    let digest = record.finish();
    if rank == 0 {
        println!(
            "HOLE {{\"step\":{},\"hash\":\"{digest}\",\"state\":{state:?},\"sample\":{sample:?},\"last\":{last:?},\"total\":{total:?}}}",
            run.steps
        );
    }
}

fn report(run: &Universe) {
    let (rank, size) = layout();
    let gas = &run.gas;
    let sources = run.sources();
    let mut cells = Fingerprint::default();
    let mut dark = Fingerprint::default();
    let mut stars = Fingerprint::default();
    let mut births = Fingerprint::default();
    let mut force = Fingerprint::default();
    let pull = run.pull();
    let own = gas.own();
    let sink = run.black_hole().is_some();
    assert_eq!(
        pull.len(),
        own.len() + run.dark.len() + run.stars().len() + usize::from(sink)
    );
    if sink {
        report_hole(run, &mut force);
    }
    for (local, i) in own.clone().enumerate() {
        let q = gas.cells[i];
        let name = gas.name(i);
        let expected = sources.map_or(0.0, |s| s.expected_by_cell[local]);
        cells.add(
            b"gas",
            name,
            &[
                &gas.sites[i],
                &[q.mass, q.energy, expected],
                &q.momentum,
                &q.tracers,
            ],
        );
        force.add(b"g", name, &[&pull[local]]);
    }
    for (local, p) in run.dark.iter().enumerate() {
        let name = gas.count() + range(rank, size, run.particles()).start + local;
        dark.add(b"dark", name, &[&[p.mass], &p.position, &p.velocity]);
        force.add(b"g", name, &[&pull[own.len() + local]]);
    }
    for (local, p) in run.stars().iter().enumerate() {
        let name = p.id.entity().counter() as usize;
        assert_eq!(name, gas.count() + run.particles() + size * local + rank);
        assert!(p.parent.entity().counter() < gas.count() as u64);
        let key = [
            p.parent.entity().counter() as f64,
            p.step as f64,
            p.birth_a,
            p.birth_seconds,
        ];
        births.add(b"id", name, &[&key]);
        stars.add(
            b"star",
            name,
            &[
                &key,
                &[p.mass, p.metals, p.thermal],
                &p.position,
                &p.velocity,
            ],
        );
        force.add(b"g", name, &[&pull[own.len() + run.dark.len() + local]]);
    }
    let digests = [cells, dark, stars, births, force].map(Fingerprint::finish);
    let inventory = |mut totals: [f64; 4]| {
        for q in &gas.cells[own] {
            totals[0] += q.mass;
            totals[1] += q.tracers[0];
        }
        for p in run.stars() {
            totals[2] += p.mass;
            totals[3] += p.metals;
        }
        totals
    };
    let masses = match current() {
        Some(peers) => ordered(&*peers, [0.0; 4], inventory).unwrap(),
        None => inventory([0.0; 4]),
    };
    let e = run.energy();
    let (momentum, _) = run.momentum();
    let b = sources.map_or(SourceBudget::default(), |s| s.last);
    let sfr = sources.map_or(0.0, |s| b.expected_sfr(s.config));
    let count = sources.map_or(0, |s| s.star_count());
    let budget = budget_row(b, sfr);
    let energy = [e.thermal, e.kinetic, e.owed, e.potential, run.released];
    if rank == 0 {
        println!(
            "BOX {{\"step\":{},\"a\":{},\"stars\":{},\"hash\":{digests:?},\"inventory\":{masses:?},\"momentum\":{momentum:?},\"energy\":{energy:?},\"budget\":{budget:?}}}",
            run.steps, run.a, count
        );
    }
}

fn budget_row(b: SourceBudget, sfr: f64) -> [f64; 19] {
    [
        b.seconds,
        b.expected,
        b.formed,
        b.returned,
        b.drawn,
        b.new_metals,
        b.stellar_metals,
        b.cooled,
        b.heated,
        b.supernovae,
        b.stellar_thermal,
        b.stellar_kinetic,
        b.scaled_thermal,
        b.scaled_binding,
        b.scaled_wind,
        sfr,
        b.stellar_momentum[0],
        b.stellar_momentum[1],
        b.stellar_momentum[2],
    ]
}

fn rejection(run: &mut Universe) {
    let rank = layout().0;
    let clock = (run.a, run.steps, run.repeated, run.released);
    let sources = run.sources().unwrap().clone();
    let sink = run.k08().cloned();
    assert!(run.step(run.a + (rank + 1) as f64 * DA).is_err());
    let bad = run.gas.own().find(|&i| run.gas.name(i) == N - 1);
    let good = bad.map(|i| run.gas.cells[i]);
    if let Some(i) = bad {
        run.gas.cells[i].tracers[0] = 0.03 * run.gas.cells[i].mass;
    }
    let before = run.gas.cells.clone();
    let sites = run.gas.sites.clone();
    let dark = run.dark.clone();
    let pull = run.pull().to_vec();
    let err = run.step(run.a + DA).unwrap_err();
    if let Some(i) = bad {
        assert!(matches!(err,CosmicError::Source{cell,..} if cell == N-1));
        assert_eq!(run.gas.cells[i], before[i]);
    }
    assert_eq!(run.gas.cells, before);
    assert_eq!(run.gas.sites, sites);
    assert_eq!(run.dark, dark);
    assert_eq!(run.pull(), pull);
    assert_eq!((run.a, run.steps, run.repeated, run.released), clock);
    let now = run.sources().unwrap();
    assert_eq!((now.total, now.last), (sources.total, sources.last));
    assert_eq!(now.expected_by_cell, sources.expected_by_cell);
    assert_eq!(now.stars, sources.stars);
    assert_eq!(run.k08(), sink.as_ref());
    if let Some(i) = bad {
        run.gas.cells[i] = good.unwrap();
    }
}

fn empty_owners(mode: &str) {
    let (rank, size) = layout();
    let divided = mode == "empty";
    let (mut run, config) = lattice_box(divided, true, 1.0);
    if divided {
        assert_eq!(size, 4);
        assert_eq!(run.pull().is_empty(), rank < size - 1);
        run.enable_divided_stars(config).unwrap();
    } else {
        run.enable_stars(config).unwrap();
    }
    report(&run);
    for step in 1..=3 {
        let count = run.sources().unwrap().star_count();
        let end = A + DA * step as f64;
        run.step(end).unwrap();
        assert_eq!(run.a, end);
        let s = run.sources().unwrap();
        assert!((1..run.gas.count()).contains(&(s.star_count() - count)));
        assert!(s.last.cooled > 0.0 && s.last.supernovae > 0.0);
        assert!(!run.stars().is_empty());
        report(&run);
    }
    println!(
        "COMPLETE mode={mode} rank={rank} size={size} pid={}",
        std::process::id()
    );
}

// The site diagnostic is separate from the source run, which keeps K08
// disabled. Use the same positions and accepted steps as the dense replay.
fn probe(run: &Universe) {
    let (rank, size) = layout();
    let config = K08Config {
        seed_a: A + DA,
        anchor: N - 1,
        radius_kpc_h: 2.0,
    };
    if run.steps == 0 {
        assert!(run.k08_seed_site(config).is_err());
        return;
    }
    if size > 1 {
        assert!(
            run.k08_seed_site(K08Config {
                anchor: rank,
                ..config
            })
            .is_err()
        );
    }
    let position = run.k08_seed_site(config).unwrap();
    assert!(position.iter().all(|x| x.is_finite()));
    assert!(mhd_parallel::peers::alike(&position));
    if rank == 0 {
        let bits = position.map(f64::to_bits);
        println!(
            "SITE {{\"step\":{},\"bits\":{bits:?},\"position\":{position:?}}}",
            run.steps
        );
    }
}

fn replay(mode: &str) {
    if let Some(action) = std::env::args()
        .nth(2)
        .and_then(|v| v.strip_prefix("--restart-").map(str::to_owned))
    {
        return restart::replay(mode, &action);
    }
    if let Some(clock) = std::env::args()
        .nth(2)
        .and_then(|v| v.strip_prefix("--active-").map(str::to_owned))
    {
        return active::replay(mode, &clock);
    }
    if matches!(mode, "empty" | "emptyref") {
        return empty_owners(mode);
    }
    let divided = matches!(mode, "divided" | "guard");
    let (rank, size) = layout();
    let (mut run, config) = dense(divided);
    if divided {
        assert!(run.enable_stars(config).is_err());
        if mode == "guard" {
            let mismatch = StarConfig {
                seed: [rank as u8; 32],
                ..config
            };
            assert!(run.enable_divided_stars(mismatch).is_err());
            assert!(run.sources().is_none());
        }
        run.enable_divided_stars(config).unwrap();
        assert!(run.stellar_checkpoint().is_err());
        assert!(
            run.enable_k08(K08Config {
                seed_a: A + DA,
                anchor: 0,
                radius_kpc_h: 1.0
            })
            .is_err()
        );
        assert!(run.sort().is_err());
    } else if mode == "serial" {
        run.enable_stars(config).unwrap();
    } else {
        assert_eq!(mode, "plain");
    }
    let option = std::env::args().nth(2);
    let query = option.as_deref() == Some("--seed-probe");
    let live = option.as_deref() == Some("--live-k08");
    assert!(option.is_none() || query || live);
    if live {
        let config = K08Config {
            seed_a: A + DA,
            anchor: N - 1,
            radius_kpc_h: 2.0,
        };
        if divided {
            if mode == "guard" {
                assert!(
                    run.enable_divided_k08(K08Config {
                        anchor: rank,
                        ..config
                    })
                    .is_err()
                );
                assert!(run.k08().is_none());
            }
            run.enable_divided_k08(config).unwrap();
            assert!(run.enable_divided_k08(config).is_err());
            assert!(run.stellar_checkpoint().is_err());
        } else {
            run.enable_k08(config).unwrap();
        }
        assert!(run.black_hole().is_none());
    }
    if mode == "guard" {
        rejection(&mut run);
    }
    if query {
        assert!(matches!(mode, "serial" | "divided"));
        probe(&run);
    }
    report(&run);
    let steps = if mode == "plain" || (mode == "guard" && !live) {
        1
    } else {
        3
    };
    for k in 1..=steps {
        let prior = run.stars().first().copied();
        let old_hole = run.black_hole().copied();
        let count = run.sources().map_or(0, |s| s.star_count());
        let end = A + DA * k as f64;
        run.step(end).unwrap();
        assert_eq!(run.a, end);
        if live {
            let hole = run
                .black_hole()
                .expect("seed missing at the accepted endpoint");
            let model = run.k08().unwrap();
            assert!(hole.active_since.is_none() && model.sample.host_stars < K08::HOST_MASS);
            assert_eq!((model.total.accreted, model.total.heat), (0.0, 0.0));
            if let Some(old) = old_hole {
                assert_ne!(hole.position, old.position);
            }
            if k == 1 && mode == "guard" {
                rejection(&mut run);
            }
        }
        if query {
            probe(&run);
        }
        if let Some(s) = run.sources() {
            assert!((1..N).contains(&(s.star_count() - count)));
            assert!(s.last.cooled > 0.0 && s.last.expected > 0.0 && s.last.supernovae > 0.0);
            if let Some(p) = prior {
                assert_ne!(p.position, s.stars[0].position);
            }
        }
        report(&run);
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
    let result = if matches!(mode.as_str(), "plain" | "serial" | "emptyref") {
        assert_eq!(world.size(), 1);
        std::panic::catch_unwind(|| replay(&mode))
    } else {
        openmhd_mpi::peers::run_here(&world, || std::panic::catch_unwind(|| replay(&mode)))
    };
    if result.is_err() {
        world.abort(1);
    }
}
