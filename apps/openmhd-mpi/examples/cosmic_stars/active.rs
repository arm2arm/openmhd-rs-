//! Joint active sink and dark block run. See benchmarks/cosmology/active-k08-clocks.
use super::{K08, K08Config, N, Universe, lattice_box, layout, report};
use galaxy_sim::vector::shift;

const SEED: f64 = 0.0101;
const SITES: [f64; 3] = [SEED, 0.010101, 0.010102];

fn rejected(run: &mut Universe) {
    let (rank, _) = layout();
    let clock = (run.a, run.steps, run.repeated, run.released);
    let sources = run.sources().unwrap().clone();
    let sink = run.k08().cloned();
    let gas = run.gas.cells.clone();
    let sites = run.gas.sites.clone();
    let dark = run.dark.clone();
    let pull = run.pull().to_vec();
    let mismatch = run
        .step_dark_blocks(SITES[1], 1.0 + rank as f64, 8)
        .unwrap_err();
    assert!(mismatch.to_string().contains("different dark block clocks"));
    let depth = run.step_dark_blocks(SITES[1], 1e-40, 0).unwrap_err();
    assert!(
        depth.to_string().contains("requires a finer bin") || depth.to_string().contains("another"),
        "{depth}"
    );
    assert_eq!((run.a, run.steps, run.repeated, run.released), clock);
    assert_eq!(run.gas.cells, gas);
    assert_eq!(run.gas.sites, sites);
    assert_eq!(run.dark, dark);
    assert_eq!(run.pull(), pull);
    let now = run.sources().unwrap();
    assert_eq!((now.total, now.last), (sources.total, sources.last));
    assert_eq!(now.stars, sources.stars);
    assert_eq!(now.expected_by_cell, sources.expected_by_cell);
    assert_eq!(run.k08(), sink.as_ref());
}

fn close(got: f64, expected: f64) {
    assert!(
        (got - expected).abs() <= 1e-11 * expected.abs(),
        "{got:e} vs {expected:e}"
    );
}

pub(super) fn replay(mode: &str, clock: &str) {
    let (rank, size) = layout();
    let divided = matches!(mode, "divided" | "guard");
    assert!(divided || mode == "serial");
    let (mut run, mut config) = lattice_box(divided, false, 50.0);
    config.target_mass *= 1000.0;
    let bh = K08Config {
        seed_a: SEED,
        anchor: N - 1,
        radius_kpc_h: 245.0,
    };
    if divided {
        run.enable_divided_stars(config).unwrap();
        run.enable_divided_k08(bh).unwrap();
    } else {
        run.enable_stars(config).unwrap();
        run.enable_k08(bh).unwrap();
    }
    report(&run);
    for (i, end) in SITES.into_iter().enumerate() {
        let (first, drift, _) = run.background.step_factors(run.a, end).unwrap();
        let predict = |x, v, g| run.gas.domain.wrap(shift(x, drift, shift(v, first, g)));
        let first_star = run.gas.own().len() + run.dark.len();
        let positions: Vec<_> = run
            .stars()
            .iter()
            .zip(&run.pull()[first_star..])
            .map(|(p, &g)| predict(p.position, p.velocity, g))
            .collect();
        let next_sink = run
            .black_hole()
            .map(|p| predict(p.position, p.velocity, *run.pull().last().unwrap()));
        let births = run.sources().unwrap().star_count();
        if clock == "shared" {
            run.step(end).unwrap();
        } else {
            let (eta, max_bin) = match clock {
                "zero" => (1., 0),
                "mixed" => (if i == 0 { 2.5e-5 } else { 2.5e-9 }, 8),
                _ => panic!("unknown active clock"),
            };
            let b = run.step_dark_blocks(end, eta, max_bin).unwrap();
            assert_eq!(b.particles_per_bin.iter().sum::<usize>(), N);
            if rank == 0 {
                println!(
                    "BINS {{\"step\":{},\"population\":{:?},\"kicks\":{:?},\"intervals\":{}}}",
                    i + 1,
                    b.particles_per_bin,
                    b.pair_kicks_per_bin,
                    b.finest_intervals
                );
            }
        }
        assert_eq!(run.a, end);
        for (j, x) in positions.into_iter().enumerate() {
            assert_eq!(run.stars()[j].position, x);
        }
        let s = run.sources().unwrap();
        assert!(s.star_count() > births && s.last.expected_sfr(config) > 0.);
        for cell in &run.gas.cells[run.gas.own()] {
            assert!(cell.mass > 0. && cell.thermal() > 0.);
        }
        let hole = run.black_hole().unwrap();
        let model = run.k08().unwrap();
        assert_eq!(
            hole.active_since,
            Some(SEED),
            "host {}",
            model.sample.host_stars
        );
        if let Some(position) = next_sink {
            assert_eq!(hole.position, position);
            let rate = model.sample.bondi_kg_s.min(model.sample.eddington_kg_s);
            let dm = model.last.accreted;
            assert!(dm > 0. && model.last.heat > 0.);
            close(dm, rate * s.last.seconds / config.mass_kg());
            close(model.last.heat, 0.005 * dm * 299792.458_f64.powi(2));
        } else {
            assert!(model.sample.host_stars >= K08::HOST_MASS);
            assert_eq!(hole.mass, K08::SEED_MASS);
            assert_eq!((model.last.accreted, model.last.heat), (0., 0.));
        }
        report(&run);
        if i == 0 && mode == "guard" {
            rejected(&mut run);
        }
    }
    println!(
        "COMPLETE mode={mode} rank={rank} size={size} pid={}",
        std::process::id()
    );
}
