//! Small, bounded #561 comparison. See benchmarks/galaxy/carried-mpi/PROTOCOL.md.
//! One process for the unmodified reference. All processes enter the same
//! checkpoint and step calls. Keep the comparison arrays out of step timings.
use galaxy_sim::{
    gas::{Gas, Motion, Primitive, TRACERS, bounds},
    magnetic::carried::Carried,
    system::{Body, GRAVITY, Kind, Settings, System, SystemError},
    voronoi::Domain,
};
use mhd_parallel::peers::{agree, current, profile};
use mpi::{Threading, traits::*};
use std::fs;

const N: usize = 4096;
const DARK: usize = 64;
const DT: f64 = 0.0001;

fn initial(amplitude: f64) -> System {
    let sites = (0..N)
        .map(|i| {
            let lattice = [i % 16, i / 16 % 16, i / 256];
            std::array::from_fn(|k| lattice[k] as f64 + 0.5 + 0.05 * ((i * 3 + k + 1) as f64).sin())
        })
        .collect();
    let gas = Gas::new(
        Domain::cube(16., false),
        5. / 3.,
        Motion::Flow,
        sites,
        |p| {
            let [x, y, z] = p.map(|x| x - 8.);
            let r = x * x + y * y;
            let density = 1e-5 + 0.001 * (-r / 9. - z * z / 2.25).exp();
            let v = 55. * (-(r + z * z) / 25.).exp() / (1. + r).sqrt();
            Primitive {
                density,
                pressure: 100. * density,
                velocity: [-v * y, v * x, 0.],
                tracers: [0.; TRACERS],
            }
        },
    )
    .unwrap();
    let bodies = (0..DARK)
        .map(|i| Body {
            id: i as u64,
            kind: Kind::Dark,
            mass: 0.03,
            position: [i % 4, i / 4 % 4, i / 16].map(|j| 4. * j as f64 + 2.),
            velocity: [0.; 3],
            metals: 0.,
            born: 0.,
        })
        .collect();
    let settings = Settings {
        gravity: GRAVITY,
        softening: 0.3,
        opening: 0.3,
        lanes: 1,
        courant: 0.3,
        gas_steps: 2,
        fall: 0.02,
        longest_step: DT,
        cell_mass: 0.,
        largest_volume: 0.,
    };
    let mut system = System::new(settings, None, gas, bodies).unwrap();
    let gas = &system.gas;
    let field = Carried::new(gas, |p| {
        let r = p.map(|x| (x - 8.).powi(2)).iter().sum::<f64>();
        [0., 0., amplitude * (1. - r / 9.).max(0.).powi(4)]
    })
    .damped(gas)
    .unwrap();
    system.carried = Some(field);
    system
}

fn pair(s: &System) -> (Vec<u8>, Vec<u8>) {
    let state = s.to_bytes();
    let field = s.carried.as_ref().unwrap().to_bytes(&state);
    (state, field)
}

fn physical(s: &System, seed: f64, size: usize) -> Vec<u8> {
    let f = s.carried.as_ref().unwrap();
    let g = &s.gas;
    let heat = f.heat.as_ref().unwrap();
    let (b, failed) = f.field(g);
    let summary = f.summary(g, [8.; 3]);
    let t = s.totals();
    let mut d = summary.divergence;
    if seed == 0. {
        assert!(d.iter().all(|v| v.is_nan()));
        assert!(b.iter().chain(&f.potential).all(|p| *p == [0.; 3]));
        assert!(heat.energy.iter().all(|&x| x == 0.));
        assert_eq!(
            [
                summary.energy,
                f.work,
                heat.given,
                heat.taken,
                f.growth,
                f.grown
            ],
            [0.; 6]
        );
        d = [0.; 2];
    } else {
        assert!(summary.energy > 0. && heat.energy.iter().sum::<f64>() > 0.);
    }
    let mut values = vec![
        s.time,
        s.steps as f64,
        s.ledger.repeated as f64,
        t.gas,
        t.bodies,
        t.kinetic,
        t.thermal,
        t.potential,
        t.owed,
        t.energy() + t.owed + summary.energy,
        f.linear as f64,
        f.work,
        heat.given,
        heat.taken,
        f.growth,
        f.grown,
        summary.energy,
        summary.magnitude,
        summary.peak,
        summary.ratio,
        summary.failed as f64,
        failed as f64,
    ];
    values.extend(t.momentum);
    values.extend(d);
    assert_eq!(values.len(), 27);
    let cuts = bounds(N, size);
    let mut changed = 0;
    let mut ids = s.names.clone();
    ids.sort_unstable();
    assert!(ids.iter().copied().eq(DARK as u64..(DARK + N) as u64));
    let rank = |j| cuts.partition_point(|&c| c <= j);
    for (i, &id) in s.names.iter().enumerate() {
        changed += usize::from(rank(i) != rank(id as usize - DARK));
        let q = &g.cells[i];
        let volume = g.mesh.shapes[i].volume;
        assert!(volume > 0. && q.mass > 0. && q.thermal() > 0.);
        values.push(id as f64);
        values.extend(g.sites[i]);
        values.extend([q.mass, q.energy, q.thermal(), volume]);
        values.extend(q.momentum);
        values.extend(q.tracers);
        values.extend(b[i]);
        values.extend(f.potential[i]);
        values.push(heat.energy[i]);
    }
    for p in s.bodies() {
        values.extend([p.id as f64, p.mass]);
        values.extend(p.position);
        values.extend(p.velocity);
    }
    assert!(values.iter().all(|x| x.is_finite()));
    assert_eq!(values.len(), 27 + 22 * N + 8 * DARK);
    assert_eq!(changed == 0, size == 1);
    println!(
        "STATE {} {size} {changed} {:.16e} {:.16e} {:.16e}",
        s.steps, summary.energy, d[0], d[1]
    );
    values.into_iter().flat_map(f64::to_le_bytes).collect()
}

fn run(action: &str, seed: f64) {
    let peers = current().unwrap();
    let (rank, size) = (peers.rank(), peers.size());
    let mut system = if matches!(action, "resume" | "damage" | "stale" | "different") {
        let mut state = fs::read("state.bin").unwrap();
        let mut field = fs::read("field.bin").unwrap();
        match action {
            "damage" => field[113] ^= 1,
            "stale" => state = initial(seed).to_bytes(),
            "different" if rank == 1 => field[99] ^= 1,
            _ => (),
        }
        let loaded = System::from_divided_field(&state, &field);
        if action != "resume" {
            assert!(agree(loaded.is_err()));
            println!("REJECT {rank} {action}");
            return;
        }
        loaded.unwrap()
    } else {
        initial(if action == "strong" { 100. } else { seed })
    };
    if matches!(
        action,
        "duplicate" | "source" | "mesh" | "input" | "strong" | "legacy"
    ) {
        match action {
            "duplicate" if rank == 0 => system.names[0] = system.names[1],
            "mesh" if rank == 1 => system.settings.cell_mass = 0.1,
            "source" if rank == 0 => {
                system.stars = Some(galaxy_sim::system::Stars::new([2; 32], 0.01).unwrap())
            }
            "input" if rank == 1 => system.carried.as_mut().unwrap().potential[33][0] += 0.01,
            "legacy" => {
                let err = system.step(DT).unwrap_err();
                assert!(agree(matches!(
                    err,
                    SystemError::Field("it needs a single process")
                )));
                println!("REJECT {rank} {action}");
                return;
            }
            _ => (),
        }
        let before = pair(&system);
        let totals = system.totals();
        let error = system.step_divided_field(DT).unwrap_err();
        assert!(matches!(error, SystemError::Field(_)));
        if action == "strong" {
            assert!(
                error
                    .to_string()
                    .contains("stronger than what its damping was tested with")
            );
        }
        assert!(agree(pair(&system) == before && system.totals() == totals));
        println!("REJECT {rank} {action}");
        return;
    }
    assert!(matches!(action, "reference" | "direct" | "resume" | "stop"));
    if action == "reference" {
        assert_eq!(size, 1);
    }
    let end = if action == "stop" { 1 } else { 2 };
    assert_eq!(system.steps, u64::from(action == "resume"));
    while system.steps < end {
        let target = (system.steps + 1) as f64 * DT;
        let step = profile::phase("magnetic step", || {
            if action == "reference" {
                system.step(target)
            } else {
                system.step_divided_field(target)
            }
        });
        step.unwrap();
        assert_eq!(system.time, target);
        system.unite().unwrap();
        if rank == 0 {
            fs::write(
                format!("epoch-{}.bin", system.steps),
                physical(&system, seed, size),
            )
            .unwrap();
        }
    }
    if action == "stop" && rank == 0 {
        let (state, field) = pair(&system);
        fs::write("state.bin", state).unwrap();
        fs::write("field.bin", field).unwrap();
    }
    println!("COMPLETE {rank} {action}");
}

fn main() {
    let (world, support) = mpi::initialize_with_threading(Threading::Funneled).unwrap();
    let world = world.world();
    assert!(support >= Threading::Funneled);
    let args: Vec<_> = std::env::args().skip(1).collect();
    assert_eq!(args.len(), 2);
    let action = &args[0];
    let seed = args[1].parse().unwrap();
    let rank = world.rank();
    let output = openmhd_mpi::peers::run_here(&world, || {
        std::panic::catch_unwind(|| {
            let (_, report) = profile::measure(current().unwrap(), || run(action, seed));
            profile_report(rank, report);
        })
    });
    if output.is_err() {
        world.abort(1);
    }
}
fn profile_report(rank: i32, report: profile::Report) {
    // Linux VmHWM covers this whole process including initialization.
    // Zero means unavailable. Do not infer this from periodic RSS samples.
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let peak = status
        .lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .and_then(|s| s.split_whitespace().next()?.parse::<u64>().ok())
        .unwrap_or_default()
        * 1024;
    println!("MPI_PEAK {rank} {peak}");
    println!("MPI_TEAM {rank} {}", mhd_parallel::team_size());
    let rows = std::iter::once(("all", report.total)).chain(report.phases);
    for (name, row) in rows {
        println!(
            "MPI_PHASE {rank} {} {} {} {} {} {} {} {name}",
            row.invocations,
            row.elapsed.as_nanos(),
            row.calls,
            row.communication.as_nanos(),
            row.sent,
            row.received,
            row.reduced
        );
    }
}
