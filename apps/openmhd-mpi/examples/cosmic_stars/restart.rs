//! Cross-layout replay for benchmarks/cosmology/source-restart. Each action
//! is a separate MPI invocation. A reader never constructs an initial box.
use super::{
    A, DA, Domain, Fingerprint, K08Config, N, Universe, budget_row, lattice_box, layout,
    parameters, report, star_config,
};
use galaxy_sim::vector::shift;
use mhd_parallel::peers;
use std::path::Path;

const EPOCHS: [f64; 3] = [0.0101, 0.010101, 0.010102];
const SINK: K08Config = K08Config {
    seed_a: EPOCHS[0],
    anchor: N - 1,
    radius_kpc_h: 245.0,
};
const NEXT: (f64, u8) = (2.5e-9, 8);

fn read(mixed: bool, width: f64, action: &str) -> Universe {
    let (background, accuracy) = parameters(width);
    let volume = Domain::cube(width, true).volume() / N as f64;
    let mut stars = star_config(false, 0.16 * background.mean_density_today(), volume);
    if mixed {
        stars.target_mass *= 1000.;
    }
    let sink = mixed.then_some(SINK);
    let clock = mixed.then_some(NEXT);
    let load = |name: &str, config, next| {
        Universe::from_divided_checkpoint(Path::new(name), background, accuracy, config, sink, next)
    };
    if !matches!(action, "middle" | "finish") {
        assert!(mixed);
        let (rank, size) = layout();
        let mut bad = stars;
        let mut next = clock;
        let mut file = "previous.bin";
        match action {
            "key" => bad.seed[0] ^= 1,
            "clock" => next = None,
            "rank" => {
                if rank == size - 1 {
                    next = Some((NEXT.0, NEXT.1 - 1));
                }
            }
            "corrupt" => file = "corrupt.bin",
            _ => panic!("unknown restart action"),
        }
        let rejected = load(file, bad, next).is_err();
        assert!(peers::agree(rejected), "accepted invalid {action} input");
        if rank == 0 {
            println!("REJECT {action} ranks={size}");
        }
    }
    let run = load("previous.bin", stars, clock).unwrap();
    assert_eq!(run.sources().unwrap().config, stars);
    assert_eq!(run.k08().map(|k| k.config), sink);
    run
}

fn snapshot(run: &Universe) {
    let sources = run.sources().unwrap();
    assert_eq!(sources.start_a, A);
    let row = |b: super::SourceBudget| budget_row(b, b.expected_sfr(sources.config));
    let total = row(sources.total);
    assert!(peers::alike(&total) && peers::alike(&row(sources.last)));
    let mut volumes = Fingerprint::default();
    for i in run.gas.own() {
        let q = run.gas.cells[i];
        let volume = run.gas.mesh.shapes[i].volume;
        assert!(volume > 0. && q.mass > 0. && q.thermal() > 0.);
        volumes.add(b"volume", run.gas.name(i), &[&[volume]]);
    }
    let digest = volumes.finish();
    report(run);
    if layout().0 == 0 {
        println!(
            "TOTAL {{\"step\":{},\"start\":{},\"repeated\":{},\"volumes\":\"{digest}\",\"budget\":{total:?}}}",
            run.steps, sources.start_a, run.repeated
        );
    }
}

fn advance(run: &mut Universe, mixed: bool, i: usize) {
    let end = if mixed {
        EPOCHS[i]
    } else {
        A + DA * (i + 1) as f64
    };
    let (first, drift, _) = run.background.step_factors(run.a, end).unwrap();
    let predict = |x, v, g| run.gas.domain.wrap(shift(x, drift, shift(v, first, g)));
    let offset = run.gas.own().len() + run.dark.len();
    let stars: Vec<_> = run
        .stars()
        .iter()
        .zip(&run.pull()[offset..])
        .map(|(p, &g)| (p.id, predict(p.position, p.velocity, g)))
        .collect();
    let hole = run
        .black_hole()
        .map(|p| predict(p.position, p.velocity, *run.pull().last().unwrap()));
    let old_count = run.sources().unwrap().star_count();
    if mixed {
        let (eta, max_bin) = if i == 0 { (2.5e-5, 8) } else { NEXT };
        let b = run.step_dark_blocks(end, eta, max_bin).unwrap();
        if layout().0 == 0 {
            println!(
                "BINS {{\"step\":{},\"population\":{:?},\"kicks\":{:?},\"intervals\":{}}}",
                i + 1,
                b.particles_per_bin,
                b.pair_kicks_per_bin,
                b.finest_intervals
            );
        }
    } else {
        run.step(end).unwrap();
    }
    assert_eq!((run.steps, run.a), (i as u64 + 1, end));
    for (j, predicted) in stars.into_iter().enumerate() {
        let p = run.stars()[j];
        assert_eq!((p.id, p.position), predicted);
    }
    let s = run.sources().unwrap();
    assert!(s.star_count() > old_count && s.last.expected_sfr(s.config) > 0.);
    if mixed {
        let p = run.black_hole().unwrap();
        assert_eq!(p.active_since, Some(SINK.seed_a));
        if let Some(position) = hole {
            assert_eq!(p.position, position);
            let last = run.k08().unwrap().last;
            assert!(last.accreted > 0. && last.heat > 0.);
        }
    }
    snapshot(run);
}

pub(super) fn replay(mode: &str, action: &str) {
    let mixed = match mode {
        "mixed" => true,
        "thermal" => false,
        _ => panic!("unknown restart model"),
    };
    let width = if mixed { 50. } else { 1. };
    let (start, end) = match action {
        "reference" => (0, 3),
        "start" => (0, 1),
        "middle" => (1, 2),
        "finish" => (2, 3),
        "key" | "clock" | "rank" | "corrupt" => (1, 1),
        _ => panic!("unknown restart action"),
    };
    let mut run = if start == 0 {
        let (mut run, mut config) = lattice_box(true, false, width);
        if mixed {
            config.target_mass *= 1000.;
        }
        run.enable_divided_stars(config).unwrap();
        if mixed {
            run.enable_divided_k08(SINK).unwrap();
        }
        run
    } else {
        read(mixed, width, action)
    };
    assert_eq!(run.steps, start as u64);
    snapshot(&run);
    for i in start..end {
        advance(&mut run, mixed, i);
    }
    if matches!(action, "start" | "middle") {
        let output = Path::new("next.bin");
        assert!(peers::agree(!output.exists()));
        run.write_divided_checkpoint(output, mixed.then_some(NEXT))
            .unwrap();
    }
    let (rank, size) = layout();
    println!(
        "COMPLETE mode={mode} rank={rank} size={size} pid={}",
        std::process::id()
    );
}
