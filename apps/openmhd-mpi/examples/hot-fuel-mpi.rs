//! Matched expanding hot-gas histories followed by an isolated K08 source test.
//! See benchmarks/cosmology/cooling-tables/coupled/fuel/PROTOCOL.md.
use cosmology::FlatLambdaCdm;
use galaxy_ism::{
    cooling::Primordial,
    cooling_table::{Axes, CoolingTable},
    photo::PhotoRates,
};
use galaxy_sim::{
    cosmic::{
        Accuracy, Background, Dark, GAMMA, K08, K08Config, Star, StarConfig, ThermalHistory,
        Universe,
    },
    gas::{Gas, Motion, OWED, Primitive, bounds, conserved},
    vector::dot,
    voronoi::Domain,
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mhd_parallel::peers::range;
use mpi::{Threading, traits::*};

const WIDTH: f64 = 4.;
const A: f64 = 0.25;
const END: f64 = 0.252;
const Z: f64 = 0.015;
const SECONDS: f64 = 31_557_600e6;
const UNITS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 0.1,
    seed: [17; 32],
    wind: None,
};

fn axes(rho: f64, live: bool) -> Axes {
    Axes {
        densities: (95..=105).map(|k| rho * f64::from(k) / 100.).collect(),
        temperatures: (82..=98).map(|k| f64::from(k) * 5e5).collect(),
        redshifts: (295..=300).map(|k| f64::from(k) / 100.).collect(),
        metallicities: if live { vec![0., 0.01, 0.02] } else { vec![0.] },
    }
}

fn history(mode: &str, rho: f64) -> (ThermalHistory, Option<CoolingTable>) {
    let uv = Background::zero();
    match mode {
        "direct" => (uv.into(), None),
        "passive" => {
            let model = ThermalHistory::primordial(uv, axes(rho, false)).unwrap();
            let table =
                CoolingTable::primordial(axes(rho, false), [0; 32], |_| Ok(PhotoRates::ZERO));
            (model, Some(table.unwrap()))
        }
        "carbon" => {
            let make = || CoolingTable::hot_carbon(axes(rho, true)).unwrap();
            (ThermalHistory::tabulated(uv, make()).unwrap(), Some(make()))
        }
        _ => panic!("expected direct, passive or carbon"),
    }
}

fn initial(side: usize, rank: usize, size: usize, mode: &str) -> (Universe, Option<CoolingTable>) {
    let model = FlatLambdaCdm::new(100., 0.3, 43.018_708_368_144_7).unwrap();
    let settings = Accuracy {
        mesh: 32,
        softening: 0.01 * WIDTH,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.,
    };
    let n = side.pow(3);
    let density = model.mean_density_today();
    let volume = WIDTH.powi(3) / n as f64;
    let rho = 0.16 * density * UNITS.mass_kg() / (A * UNITS.length_m()).powi(3);
    let u = galaxy_ism::cooling::CoolingModel::energy(
        &Primordial::new(PhotoRates::ZERO, 3.).unwrap(),
        rho,
        4.5e7,
    )
    .unwrap();
    let state = Primitive {
        density: 0.16 * density,
        pressure: (GAMMA - 1.) * 0.16 * density * A * A * u / 1e6,
        velocity: [0.; 3],
        tracers: [Z, 0., 0., 0.],
    };
    let at = |i: usize, delta: f64| {
        [i % side, i / side % side, i / (side * side)]
            .map(|j| (j as f64 + delta) * WIDTH / side as f64)
    };
    let domain = Domain::cube(WIDTH, true);
    let cuts = bounds(n, size);
    let own = cuts[rank]..cuts[rank + 1];
    let sites = own.clone().map(|i| at(i, 0.25)).collect();
    let dark = range(rank, size, n)
        .map(|i| Dark {
            mass: 0.84 * density * volume,
            position: at(i, 0.75),
            velocity: [0.; 3],
        })
        .collect();
    let (thermal, table) = history(mode, rho);
    let run = if size == 1 {
        let gas = Gas::new(domain, GAMMA, Motion::Flow, sites, |_| state).unwrap();
        let mut run = Universe::new(model, settings, A, gas, dark).unwrap();
        run.enable_stars_with_radiation(UNITS, thermal).unwrap();
        run
    } else {
        let cells = vec![conserved(&state, volume, GAMMA); own.len()];
        let gas = Gas::divided(
            domain,
            GAMMA,
            Motion::Flow,
            n,
            (sites, cells),
            &vec![volume; own.len()],
        )
        .unwrap();
        let mut run = Universe::divided(model, settings, A, gas, dark, n).unwrap();
        run.enable_divided_stars_with_radiation(UNITS, thermal)
            .unwrap();
        run
    };
    (run, table)
}

// Only diagnostics materialize the complete gas, after each distributed operation.
fn snapshot(gas: &Gas) -> Gas {
    if gas.part().is_some() {
        gas.unite().unwrap()
    } else {
        gas.clone()
    }
}

fn totals(gas: &Gas) -> [f64; 3] {
    assert!(gas.cells.iter().all(|q| q.mass > 0. && q.thermal() > 0.));
    let q = gas.total();
    [q.mass, q.tracers[0], q.energy + q.tracers[OWED]]
}

fn temperatures(gas: &Gas, mode: &str, table: Option<&CoolingTable>) -> [f64; 4] {
    let z = END.recip() - 1.;
    let direct = Primordial::new(PhotoRates::ZERO, z).unwrap();
    let mut limits = [f64::INFINITY, 0.0_f64, f64::INFINITY, 0.0_f64];
    for (q, shape) in gas.cells.iter().zip(&gas.mesh.shapes) {
        let rho = q.mass * UNITS.mass_kg() / (shape.volume * (END * UNITS.length_m()).powi(3));
        let u = q.thermal() * 1e6 / (q.mass * END * END);
        let t = if let Some(grid) = table {
            let metal = if mode == "carbon" {
                q.tracers[0] / q.mass
            } else {
                0.
            };
            let bound = grid.bind([0; 32], z, metal).unwrap();
            bound.from_energy(rho, u).unwrap().temperature
        } else {
            direct.temperature(rho, u).unwrap()
        };
        limits[0] = limits[0].min(rho);
        limits[1] = limits[1].max(rho);
        limits[2] = limits[2].min(t);
        limits[3] = limits[3].max(t);
    }
    limits
}

fn measure_sink(mut gas: Gas, rank: usize, active: bool) {
    // This star supplies the host aperture test only. The gas evolution has ended.
    let center = [WIDTH / 2.; 3];
    let host = Star {
        id: ParticleId::new(EntityId::new(0, 100_000)),
        parent: CellId::new(EntityId::new(0, 0)),
        step: 1,
        birth_a: A,
        birth_seconds: 0.,
        mass: K08::HOST_MASS,
        metals: 0.,
        thermal: 0.,
        position: center,
        velocity: [0.; 3],
    };
    let stars = if active && rank == 0 {
        std::slice::from_ref(&host)
    } else {
        &[]
    };
    let config = K08Config {
        seed_a: END,
        anchor: 0,
        radius_kpc_h: 100.,
    };
    let mut sink = K08::for_box(config, A, WIDTH, gas.count(), gas.count()).unwrap();
    let advance = |sink: &mut K08, gas: &mut Gas, site| {
        if gas.part().is_some() {
            sink.advance_divided(gas, stars, UNITS, END, SECONDS, site)
        } else {
            sink.advance(gas, stars, UNITS, END, SECONDS, site)
        }
        .unwrap()
    };
    assert!(advance(&mut sink, &mut gas, Some(center)));
    assert_eq!(sink.last.seeded, K08::SEED_MASS);
    assert_eq!(sink.last.heat, 0.);
    assert_eq!(sink.hole.unwrap().active_since.is_some(), active);
    let seeded = gas.cells.clone();
    assert_eq!(advance(&mut sink, &mut gas, None), active);
    let budget = sink.total;
    if !active {
        assert_eq!(gas.cells, seeded);
        assert_eq!((budget.accreted, budget.heat), (0., 0.));
        return;
    }
    assert!(budget.accreted > 0. && budget.heat > 0.);
    let hole = sink.hole.unwrap();
    let kernel = sink.sample;
    let last = totals(&snapshot(&gas));
    if rank == 0 {
        let sample = [
            kernel.host_stars,
            kernel.radius_kpc_h,
            kernel.density_kg_m3,
            kernel.sound_m_s,
            kernel.bondi_kg_s,
            kernel.eddington_kg_s,
        ];
        let transfers = [
            budget.seeded,
            budget.accreted,
            budget.heat,
            budget.swallowed,
            budget.scaled_exchange,
        ];
        let kinetic = 0.5 * hole.mass * dot(hole.velocity, hole.velocity);
        let particle = [hole.mass, hole.metals, kinetic];
        println!("SAMPLE {sample:?}");
        println!("TRANSFER {transfers:?}");
        println!("SINK {particle:?}");
        println!("FINAL {last:?}");
    }
}

fn run(rank: usize, size: usize) {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [mode, side, intervals] = &args[..] else {
        panic!("expected MODE SIDE INTERVALS");
    };
    let side = side.parse::<usize>().unwrap();
    let steps = intervals.parse::<u32>().unwrap();
    assert!(matches!(side, 8 | 16) && matches!(steps, 4 | 8));
    let (mut run, grid) = initial(side, rank, size, mode);
    let first = totals(&snapshot(&run.gas));
    for i in 1..=steps {
        let a = A + (END - A) * f64::from(i) / f64::from(steps);
        run.step(a).unwrap();
        assert_eq!(run.a, a);
    }
    let source = run.sources().unwrap();
    let b = source.total;
    assert_eq!(run.repeated, 0);
    assert_eq!(source.star_count(), 0);
    assert_eq!(
        (b.formed, b.expected, b.drawn, b.supernovae),
        (0., 0., 0., 0.)
    );
    assert!(b.cooled > 0.);
    let gas = snapshot(&run.gas);
    if rank == 0 {
        let history = source.thermal_history();
        let identity = history.table_identity().unwrap_or_default();
        let channels = [b.seconds, b.cooled, b.heated, b.scaled_thermal];
        println!("CASE {mode} {side} {steps} {size}");
        println!("IDENTITY {identity:?}");
        println!("UNITS {:?}", [UNITS.mass_kg(), SECONDS]);
        println!("FIRST {first:?}");
        println!("GAS {:?}", totals(&gas));
        println!("LIMITS {:?}", temperatures(&gas, mode, grid.as_ref()));
        println!("CHANNELS {channels:?}");
    }
    measure_sink(run.gas.clone(), rank, false);
    measure_sink(run.gas, rank, true);
    println!("PASSED {rank}");
}

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let (rank, size) = (world.rank() as usize, world.size() as usize);
    let result =
        openmhd_mpi::peers::run_here(&world, || std::panic::catch_unwind(|| run(rank, size)));
    if result.is_err() {
        world.abort(1);
    }
}
