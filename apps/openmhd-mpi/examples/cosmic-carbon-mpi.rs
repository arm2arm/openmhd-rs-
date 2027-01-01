//! Rank-owned atomic-gas controls. See benchmarks/cosmology/cooling-tables/cii/expanding/mpi.
//! Every invocation performs one independent action. Only summaries and
//! fixed-size fingerprints cross ranks outside the solver and checkpoint.
use cosmology::FlatLambdaCdm;
use galaxy_ism::cooling_table::CoolingTable;
use galaxy_sim::{
    cosmic::{
        Accuracy, Background, CosmicError, Dark, GAMMA, GravityClock, SourceBudget, StarConfig,
        ThermalHistory, Universe,
    },
    gas::{Gas, Motion, Primitive, bounds, conserved},
    voronoi::Domain,
};
use mhd_parallel::peers::{agree, alike, current, ordered, range};
use mpi::{Threading, traits::*};
use sha2::{Digest, Sha256};
use std::{fs, path::Path, time::Instant};

const SIDE: usize = 16;
const N: usize = SIDE.pow(3);
const WIDTH: f64 = 0.005;
const CONFIG: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 1e-10,
    seed: [17; 32],
    wind: None,
};
const ACCURACY: Accuracy = Accuracy {
    mesh: 32,
    softening: WIDTH * 0.01,
    opening: 0.01,
    longest: 0.02,
    fall: 0.01,
    courant: 0.3,
    gas_steps: 4,
    cool: 100.,
};
const INCOMING: &str = "incoming.bin";

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(100., 0.3, 43.018_708_368_144_7).unwrap()
}

fn layout() -> (usize, usize) {
    let p = current().unwrap();
    (p.rank(), p.size())
}

#[derive(Clone, Copy, PartialEq)]
enum Model {
    Direct,
    Atomic,
    Generic,
    ChangedGrid,
}

impl Model {
    fn build(self) -> ThermalHistory {
        let uv = Background::zero();
        match self {
            Self::Direct => uv.into(),
            Self::Atomic => ThermalHistory::cold_carbon(uv).unwrap(),
            Self::Generic | Self::ChangedGrid => {
                let mut axes = ThermalHistory::cold_carbon_axes();
                if self == Self::ChangedGrid {
                    // Identity changes, yet all visited redshift intervals are unchanged.
                    axes.redshifts[1] = 0.51;
                }
                ThermalHistory::tabulated(uv, CoolingTable::cold_carbon(axes).unwrap()).unwrap()
            }
        }
    }
}

fn initial(a: f64, kelvin: f64, metal: f64) -> Universe {
    let (rank, size) = layout();
    let domain = Domain::cube(WIDTH, true);
    let density = background().mean_density_today();
    let volume = domain.volume() / N as f64;
    let position = |i: usize, d: f64| {
        [i % SIDE, i / SIDE % SIDE, i / (SIDE * SIDE)].map(|j| (j as f64 + d) * WIDTH / SIDE as f64)
    };
    let heat =
        1.5 * 1.380_649e-23 / 1.672_621_925_95e-27 * (0.82 * (1. - metal) + metal / 6.) * kelvin;
    let state = Primitive {
        density: 0.16 * density,
        velocity: [0.; 3],
        pressure: (GAMMA - 1.) * 0.16 * density * a * a * heat / 1e6,
        tracers: [metal, 0., 0., 0.],
    };
    let cuts = bounds(N, size);
    let own = cuts[rank]..cuts[rank + 1];
    let sites = own.clone().map(|i| position(i, 0.25)).collect();
    let cells = vec![conserved(&state, volume, GAMMA); own.len()];
    let gas = Gas::divided(
        domain,
        GAMMA,
        Motion::Flow,
        N,
        (sites, cells),
        &vec![volume; own.len()],
    )
    .unwrap();
    let dark = range(rank, size, N)
        .map(|i| Dark {
            mass: 0.84 * density * volume,
            position: position(i, 0.75),
            velocity: [0.; 3],
        })
        .collect();
    Universe::divided(background(), ACCURACY, a, gas, dark, N).unwrap()
}

fn recover(history: ThermalHistory, path: &str) -> Result<Universe, CosmicError> {
    Universe::from_divided_checkpoint_with_radiation(
        Path::new(path),
        background(),
        ACCURACY,
        CONFIG,
        None,
        GravityClock::Shared,
        history,
    )
}

// A bounded sum of eight SHA-256 words per tagged record. At most 2*N
// u32 contributions per word, well below i64::MAX at this resolution.
#[derive(Default)]
struct Fingerprint([i64; 8]);

impl Fingerprint {
    fn add(&mut self, tag: u8, name: usize, fields: &[&[f64]]) {
        let mut hash = Sha256::new()
            .chain_update([tag])
            .chain_update((name as u64).to_le_bytes());
        for v in fields.iter().copied().flatten() {
            hash.update(v.to_le_bytes());
        }
        for (total, part) in self.0.iter_mut().zip(hash.finalize().as_chunks::<4>().0) {
            *total += i64::from(u32::from_le_bytes(*part));
        }
    }
    fn finish(mut self) -> String {
        current().unwrap().sum(&mut self.0).unwrap();
        let mut digest = Sha256::new();
        for word in self.0 {
            digest.update(word.to_le_bytes());
        }
        format!("{:x}", digest.finalize())
    }
}

fn budget(b: SourceBudget) -> [f64; 18] {
    [
        b.seconds,
        b.cooled,
        b.heated,
        b.scaled_thermal,
        b.formed,
        b.returned,
        b.expected,
        b.drawn,
        b.new_metals,
        b.stellar_metals,
        b.supernovae,
        b.stellar_thermal,
        b.stellar_kinetic,
        b.scaled_binding,
        b.scaled_wind,
        b.stellar_momentum[0],
        b.stellar_momentum[1],
        b.stellar_momentum[2],
    ]
}

fn report(run: &Universe) {
    let peers = current().unwrap();
    let (rank, size) = layout();
    let gas = &run.gas;
    let own = gas.own();
    let s = run.sources().unwrap();
    let (last, total) = (budget(s.last), budget(s.total));
    assert!(alike(&last) && alike(&total));
    assert_eq!(s.star_count(), 0);
    assert!(run.k08().is_none() && s.wind_budget().is_none());
    assert_eq!(own.len(), N / size);
    assert_eq!(run.dark.len(), N / size);
    assert_eq!(run.pull().len(), own.len() + run.dark.len());
    let mut gas_rows = Fingerprint::default();
    let mut volumes = Fingerprint::default();
    let mut dark = Fingerprint::default();
    let mut forces = Fingerprint::default();
    for (local, i) in own.clone().enumerate() {
        let q = gas.cells[i];
        let name = gas.name(i);
        let volume = gas.mesh.shapes[i].volume;
        assert!(q.mass > 0. && q.thermal() > 0. && volume > 0. && q.tracers[1] == 0.);
        gas_rows.add(
            0,
            name,
            &[
                &gas.sites[i],
                &[q.mass, q.energy, s.expected_by_cell[local]],
                &q.momentum,
                &q.tracers,
            ],
        );
        volumes.add(1, name, &[&[volume]]);
        forces.add(2, name, &[&run.pull()[local]]);
    }
    for (local, p) in run.dark.iter().enumerate() {
        let name = N + range(rank, size, N).start + local;
        dark.add(3, name, &[&[p.mass], &p.position, &p.velocity]);
        forces.add(2, name, &[&run.pull()[own.len() + local]]);
    }
    let [g, v, d, f] = [gas_rows, volumes, dark, forces].map(Fingerprint::finish);
    let totals = ordered(&*peers, [0.; 5], |mut t| {
        for i in own {
            let q = gas.cells[i];
            t[0] += q.mass;
            t[1] += q.tracers[0];
            t[2] += q.thermal();
            t[3] += gas.mesh.shapes[i].volume;
        }
        for p in &run.dark {
            t[4] += p.mass;
        }
        t
    })
    .unwrap();
    if rank == 0 {
        println!(
            "SNAP {} {} {:e} {g} {v} {d} {f} {totals:?}",
            run.steps, run.repeated, run.a
        );
        println!("LAST {last:?}");
        println!("TOTAL {total:?}");
    }
}

fn activate(case: &str, mut run: Universe, model: &ThermalHistory) -> Universe {
    let (rank, size) = layout();
    if case.starts_with("start-") {
        let bad = rank == size - 1;
        let i = run.gas.own().start;
        let good = run.gas.cells[i];
        if bad && case == "start-owner" {
            run.gas.cells[i].tracers[0] = 0.0031 * good.mass;
        }
        let wrong = match (case, bad) {
            ("start-table", true) => Model::ChangedGrid.build(),
            ("start-policy", true) => Model::Atomic.build(),
            _ => model.clone(),
        };
        let gas = run.gas.cells.clone();
        let sites = run.gas.sites.clone();
        let dark = run.dark.clone();
        let gravity = run.pull().to_vec();
        let a = run.a;
        let failed = run
            .enable_divided_stars_with_radiation(CONFIG, wrong)
            .is_err();
        assert!(agree(
            failed
                && run.sources().is_none()
                && run.steps == 0
                && run.repeated == 0
                && run.a == a
                && run.gas.cells == gas
                && run.gas.sites == sites
                && run.dark == dark
                && run.pull() == gravity
        ));
        run.gas.cells[i] = good;
        if rank == 0 {
            println!("REJECT {case} {size}");
        }
    }
    run.enable_divided_stars_with_radiation(CONFIG, model.clone())
        .unwrap();
    run
}

fn read(case: &str, model: &ThermalHistory) -> Universe {
    let (rank, size) = layout();
    if case.starts_with("read-") {
        let bad = rank == size - 1;
        let selected = match (case, bad) {
            ("read-table", true) => Model::ChangedGrid.build(),
            ("read-policy", true) => Model::Atomic.build(),
            ("read-live", true) => Model::Generic.build(),
            ("read-direct", _) => Model::Direct.build(),
            _ => model.clone(),
        };
        let file = if case == "read-damage" {
            "damaged.bin"
        } else {
            INCOMING
        };
        assert!(agree(recover(selected, file).is_err()));
        if rank == 0 {
            println!("REJECT {case} {size}");
        }
    }
    recover(model.clone(), INCOMING).unwrap()
}

fn run(case: &str) {
    let (rank, size) = layout();
    let kind = match case {
        "marker" | "start-table" | "start-policy" | "read-table" | "read-policy"
        | "read-direct" | "read-damage" => Model::Generic,
        "pristine-direct" | "cool-direct" | "heat-direct" => Model::Direct,
        "start-owner" | "read-live" | "pristine-line" | "cool-line" | "heat-line" | "cool-half"
        | "heat-half" | "cool-resume" | "heat-resume" => Model::Atomic,
        _ => panic!("unknown action"),
    };
    let half = case.ends_with("-half");
    assert_eq!(size, if case == "marker" || half { 2 } else { 4 });
    let (a, t, z) = if case.starts_with("heat-") {
        (1. / 49., 110., 0.002)
    } else if case.starts_with("pristine-") {
        (1. / 13., 15_000., 0.)
    } else {
        (1. / 13., 400., 0.002)
    };
    let start = Instant::now();
    let selected = kind.build();
    let model = start.elapsed().as_secs_f64();
    let start = Instant::now();
    let mut run = if case.starts_with("read-") || case.ends_with("-resume") {
        read(case, &selected)
    } else {
        activate(case, initial(a, t, z), &selected)
    };
    let setup = start.elapsed().as_secs_f64();
    let s = run.sources().unwrap();
    let receipt = s
        .thermal_history()
        .table_receipt()
        .unwrap_or_else(|| "direct".to_string());
    assert_eq!(
        s.thermal_history().table_identity(),
        selected.table_identity()
    );
    assert_eq!(s.start_a, a);
    assert_eq!(
        run.steps,
        if case.ends_with("-resume") || case == "read-live" {
            2
        } else {
            0
        }
    );
    if rank == 0 {
        println!("MODEL {receipt}");
    }
    report(&run);
    let last = if half {
        2
    } else if case.starts_with("start-") || case.starts_with("read-") || case == "marker" {
        run.steps
    } else {
        4
    };
    let mut advance = 0.;
    for k in (run.steps + 1)..=last {
        let end = a * (1. + 0.02 * k as f64 / 16.);
        let start = Instant::now();
        run.step(end).unwrap();
        advance += start.elapsed().as_secs_f64();
        assert_eq!((run.steps, run.a), (k, end));
        report(&run);
    }
    let start = Instant::now();
    run.write_divided_checkpoint(Path::new("outgoing.bin"), None)
        .unwrap();
    let save = start.elapsed().as_secs_f64();
    let peak = fs::read_to_string("/proc/self/status")
        .unwrap()
        .lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .unwrap()
        .split_whitespace()
        .next()
        .unwrap()
        .parse::<usize>()
        .unwrap()
        * 1024;
    assert_eq!(mhd_parallel::team_size(), 1);
    let gas = run.gas.own().len();
    let dark = run.dark.len();
    let pid = std::process::id();
    fs::write(
        format!("owner-{rank}"),
        format!(
            "{rank} {size} {pid} {gas} {dark} {peak} {model:e} {setup:e} {advance:e} {save:e}\n"
        ),
    )
    .unwrap();
}

fn main() {
    let (u, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = u.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let action = std::env::args().nth(1).expect("one action");
    let result = openmhd_mpi::peers::run_here(&world, || std::panic::catch_unwind(|| run(&action)));
    if result.is_err() {
        world.abort(1);
    }
}
