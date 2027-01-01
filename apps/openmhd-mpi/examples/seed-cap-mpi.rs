//! Fixed-epoch K08 transfer control for cooling-tables/coupled/fuel/SEED.md.
use galaxy_sim::{
    cosmic::{GAMMA, K08, K08Config, Star, StarConfig},
    gas::{Gas, Motion, OWED, Primitive, bounds, conserved},
    vector::dot,
    voronoi::Domain,
};
use galaxy_types::{CellId, EntityId, ParticleId};
use mpi::{Threading, traits::*};

const WIDTH: f64 = 4.;
const A: f64 = 0.252;
const MASS: f64 = 85.24035304493192;
const UNITS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 0.1,
    seed: [17; 32],
    wind: None,
};

fn lattice(side: usize, rank: usize, size: usize) -> Gas {
    let n = side.pow(3);
    let density = MASS / WIDTH.powi(3);
    let volume = WIDTH.powi(3) / n as f64;
    let state = Primitive {
        density,
        pressure: (GAMMA - 1.) * density * 60000.,
        velocity: [0.; 3],
        tracers: [0.015, 0., 0., 0.],
    };
    let cuts = bounds(n, size);
    let own = cuts[rank]..cuts[rank + 1];
    let sites = own
        .clone()
        .map(|i| {
            [i % side, i / side % side, i / (side * side)]
                .map(|j| (j as f64 + 0.25) * WIDTH / side as f64)
        })
        .collect();
    let cells = vec![conserved(&state, volume, GAMMA); own.len()];
    Gas::divided(
        Domain::cube(WIDTH, true),
        GAMMA,
        Motion::Flow,
        n,
        (sites, cells),
        &vec![volume; own.len()],
    )
    .unwrap()
}

fn inventory(gas: &Gas) -> [f64; 3] {
    let whole = gas.unite().unwrap();
    assert!(whole.cells.iter().all(|q| q.mass > 0. && q.thermal() > 0.));
    let q = whole.total();
    [q.mass, q.tracers[0], q.energy + q.tracers[OWED]]
}

fn run(rank: usize, size: usize) {
    let side = std::env::args().nth(1).unwrap().parse::<usize>().unwrap();
    assert!(matches!(side, 16 | 32 | 64));
    let mut gas = lattice(side, rank, size);
    let first = inventory(&gas);
    let center = [WIDTH / 2.; 3];
    let host = Star {
        id: ParticleId::new(EntityId::new(0, 1000000)),
        parent: CellId::new(EntityId::new(0, 0)),
        step: 1,
        birth_a: 0.25,
        birth_seconds: 0.,
        mass: K08::HOST_MASS,
        metals: 0.,
        thermal: 0.,
        position: center,
        velocity: [0.; 3],
    };
    let stars = if rank == 0 {
        std::slice::from_ref(&host)
    } else {
        &[]
    };
    let config = K08Config {
        seed_a: A,
        anchor: 0,
        radius_kpc_h: 100.,
    };
    let mut sink = K08::for_box(config, 0.25, WIDTH, 1, gas.count()).unwrap();
    let mut history = Vec::new();
    for i in 0..64 {
        let site = (i == 0).then_some(center);
        let changed = sink
            .advance_divided(&mut gas, stars, UNITS, A, 31_557_600e6, site)
            .unwrap();
        assert!(changed);
        let s = sink.sample;
        let t = sink.last;
        let hole = sink.hole.unwrap();
        assert_eq!(s.host_stars, K08::HOST_MASS);
        assert_eq!(hole.active_since.is_some(), hole.mass >= K08::SEED_MASS);
        history.push([
            s.radius_kpc_h,
            s.density_kg_m3,
            t.seeded,
            hole.mass,
            s.bondi_kg_s,
            t.accreted,
            t.heat,
        ]);
        if t.accreted > 0. {
            assert!(s.bondi_kg_s > 0. && t.heat > 0. && t.seeded == 0.);
            break;
        }
        assert!(t.seeded > 0. && s.bondi_kg_s == 0. && t.heat == 0.);
    }
    let hole = sink.hole.unwrap();
    let last = inventory(&gas);
    let kinetic = 0.5 * hole.mass * dot(hole.velocity, hole.velocity);
    let balance = [
        (last[0] + hole.mass - first[0]) / first[0],
        (last[1] + hole.metals - first[1]) / first[1],
        (last[2] + kinetic - first[2] - sink.total.scaled_exchange) / first[2],
    ];
    if rank == 0 {
        println!("CASE {side} {size}");
        println!("HISTORY {history:?}");
        println!("BALANCE {balance:?}");
    }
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
