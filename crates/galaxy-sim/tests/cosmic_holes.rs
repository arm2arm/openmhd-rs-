//! Coupled K08 controls on the manufactured dense box, not a cosmological zoom.
use cosmology::FlatLambdaCdm;
use galaxy_ism::wind::Wind;
use galaxy_sim::{
    cosmic::{Accuracy, Dark, K08, K08Config, StarConfig, Universe},
    gas::Gas,
    vector::shift,
};
use std::fs;

#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

const STARS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 1e-12,
    seed: [17; 32],
    wind: None,
};
const BH: K08Config = K08Config {
    seed_a: 0.010_000_1,
    anchor: 0,
    radius_kpc_h: 1.0,
};

fn dense() -> Universe {
    let (gas, dark) = driver::dense_box(4).unwrap();
    let background = FlatLambdaCdm::new(100., 0.308, 43.018_708_368_144_7).unwrap();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.5,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.0,
    };
    Universe::new(background, accuracy, 0.01, gas, dark).unwrap()
}

fn close(got: f64, wanted: f64) {
    assert!(
        (got - wanted).abs() <= 1e-11 * wanted.abs(),
        "{got:e} vs {wanted:e}"
    );
}

fn check_gravity(run: &Universe) {
    let gas = &run.gas;
    let copy = Gas::restore(
        gas.domain,
        gas.gamma,
        gas.motion,
        gas.sites.clone(),
        gas.cells.clone(),
    )
    .unwrap();
    let mut dark = run.dark.clone();
    dark.extend(run.stars().iter().map(|p| Dark {
        mass: p.mass,
        position: p.position,
        velocity: p.velocity,
    }));
    let p = run.black_hole().unwrap();
    dark.push(Dark {
        mass: p.mass,
        position: p.position,
        velocity: p.velocity,
    });
    let control = Universe::new(run.background, run.accuracy, run.a, copy, dark).unwrap();
    assert_eq!(control.pull(), run.pull());
    assert_eq!(control.energy(), run.energy());
    assert_eq!(control.momentum(), run.momentum());
}

#[test]
fn seed_is_gas_funded_then_drifting_and_frozen() {
    let mut off = dense();
    off.enable_stars(STARS).unwrap();
    let mut run = dense();
    run.enable_stars(STARS).unwrap();
    run.enable_k08(BH).unwrap();
    let end = BH.seed_a + 1e-7;
    off.step(BH.seed_a).unwrap();
    run.step(end).unwrap();
    assert_eq!(run.a, BH.seed_a);
    assert_eq!(off.stars(), run.stars());
    let p = *run.black_hole().unwrap();
    assert_eq!(p.position, run.dark[BH.anchor].position);
    assert_eq!((p.mass, p.active_since), (K08::SEED_MASS, None));
    let after = run.gas.total();
    let before = off.gas.total();
    close(after.mass + p.mass, before.mass);
    close(after.tracers[0] + p.metals, before.tracers[0]);
    assert!(p.metals > 0.0);
    for k in 0..3 {
        close(run.momentum().0[k], off.momentum().0[k]);
    }
    let b = run.k08().unwrap().last;
    assert_eq!((b.seeded, b.accreted, b.heat), (0.002, 0.0, 0.0));
    close(
        run.energy().thermal + run.energy().kinetic,
        off.energy().thermal + off.energy().kinetic + b.scaled_exchange,
    );
    let binding =
        run.sources().unwrap().last.scaled_binding - off.sources().unwrap().last.scaled_binding;
    close(
        binding,
        run.a * (run.energy().potential - off.energy().potential),
    );
    check_gravity(&run);
    let (first, drift, _) = run.background.step_factors(run.a, end).unwrap();
    let speed = shift(p.velocity, first, *run.pull().last().unwrap());
    let expected = run.gas.domain.wrap(shift(p.position, drift, speed));
    run.step(end).unwrap();
    assert_eq!(run.black_hole().unwrap().position, expected);
    assert_ne!(p.position, expected);
    assert_eq!(run.k08().unwrap().total, b);
    check_gravity(&run);
}

#[test]
fn seed_chooses_deeper_neighbour_across_the_periodic_boundary() {
    let initial = dense();
    let mut dark = initial.dark;
    // Both samples lie inside the search sphere. Without self-interaction
    // the lighter one sees the much deeper potential of its heavy neighbour.
    dark[0].position[0] = 49.95;
    dark[1].position[0] = 0.05;
    dark[0].mass *= 1.5;
    dark[1].mass *= 0.5;
    let mut run = Universe::new(
        initial.background,
        initial.accuracy,
        initial.a,
        initial.gas,
        dark,
    )
    .unwrap();
    run.enable_stars(STARS).unwrap();
    run.enable_k08(K08Config {
        radius_kpc_h: 2.0,
        ..BH
    })
    .unwrap();
    run.step(BH.seed_a).unwrap();
    assert_eq!(run.black_hole().unwrap().position, run.dark[1].position);
    check_gravity(&run);
}

#[test]
fn wind_and_active_hole_resume_with_identical_growth_and_forces() {
    let config = StarConfig {
        wind: Some(Wind::new(0.1, 2.0).unwrap()),
        ..STARS
    };
    let bh = K08Config {
        seed_a: 0.0101,
        radius_kpc_h: 245.0,
        ..BH
    };
    let mut run = dense();
    run.enable_stars(config).unwrap();
    run.enable_k08(bh).unwrap();
    let load = |u: &Universe| {
        let bytes = u.stellar_checkpoint().unwrap();
        let other =
            Universe::from_source_checkpoint(&bytes, u.background, u.accuracy, config, Some(bh))
                .unwrap();
        assert!(bytes == other.stellar_checkpoint().unwrap());
        assert_eq!(u.pull(), other.pull());
        other
    };
    let mut resumed = load(&run);
    for end in [bh.seed_a, bh.seed_a + 1e-6, bh.seed_a + 2e-6] {
        while run.a < end {
            run.step(end).unwrap();
            resumed.step(end).unwrap();
        }
        let model = run.k08().unwrap();
        println!(
            "a {} local stars {} mass {} accreted {} heat {}",
            run.a,
            model.sample.host_stars,
            run.black_hole().unwrap().mass,
            model.last.accreted,
            model.last.heat
        );
        assert_eq!(run.black_hole().unwrap().active_since, Some(bh.seed_a));
        assert!(run.sources().unwrap().wind_budget().unwrap().credited_j > 0.0);
        if end > bh.seed_a {
            assert!(model.last.accreted > 0.0 && model.last.heat > 0.0);
            let rate = model.sample.bondi_kg_s.min(model.sample.eddington_kg_s);
            close(
                model.last.accreted,
                rate * run.sources().unwrap().last.seconds / config.mass_kg(),
            );
            close(
                model.last.heat,
                0.005 * model.last.accreted * 299792.458_f64.powi(2),
            );
        } else {
            assert_eq!(model.last.heat, 0.0);
        }
        check_gravity(&run);
        assert!(run.stellar_checkpoint().unwrap() == resumed.stellar_checkpoint().unwrap());
        resumed = load(&run);
    }
}

#[test]
fn bin_zero_repeats_active_k08_and_refused_depth_preserves_the_sink() {
    let bh = K08Config {
        seed_a: 0.0101,
        radius_kpc_h: 245.0,
        ..BH
    };
    let make = || {
        let mut run = dense();
        run.enable_stars(STARS).unwrap();
        run.enable_k08(bh).unwrap();
        run
    };
    let (mut shared, mut blocks) = (make(), make());
    let end = bh.seed_a + 1e-6;
    for target in [bh.seed_a, end] {
        shared.step(end).unwrap();
        let report = blocks.step_dark_blocks(end, 1., 0).unwrap();
        assert_eq!(report.finest_intervals, 1);
        assert_eq!(blocks.a, target);
        assert_eq!(blocks.black_hole().unwrap().active_since, Some(bh.seed_a));
        assert_eq!(blocks.pull(), shared.pull());
        assert_eq!(blocks.k08(), shared.k08());
        let before = blocks.stellar_checkpoint().unwrap();
        assert!(before == shared.stellar_checkpoint().unwrap());
        check_gravity(&blocks);
        let err = blocks
            .step_dark_blocks(target + 1e-6, 1e-40, 0)
            .unwrap_err();
        assert!(err.to_string().contains("requires a finer bin"), "{err}");
        assert!(before == blocks.stellar_checkpoint().unwrap());
        if target == end {
            let last = blocks.k08().unwrap().last;
            assert!(last.accreted > 0. && last.heat > 0.);
        }
    }
}

#[test]
fn invalid_selections_and_mismatched_restarts_are_rejected() {
    let mut run = dense();
    assert!(run.enable_k08(BH).is_err());
    run.enable_stars(STARS).unwrap();
    let old = run.stellar_checkpoint().unwrap();
    for invalid in [
        K08Config {
            seed_a: run.a,
            ..BH
        },
        K08Config { anchor: 64, ..BH },
        K08Config {
            radius_kpc_h: 300.0,
            ..BH
        },
        K08Config {
            radius_kpc_h: f64::NAN,
            ..BH
        },
    ] {
        assert!(run.enable_k08(invalid).is_err());
    }
    run.enable_k08(BH).unwrap();
    assert!(run.enable_k08(BH).is_err());
    let bh = run.stellar_checkpoint().unwrap();
    assert!(bh.starts_with(&Universe::K08_MAGIC));
    let load = |bytes: &[u8], cfg| {
        Universe::from_source_checkpoint(bytes, run.background, run.accuracy, STARS, cfg)
    };
    assert!(load(&old, Some(BH)).is_err());
    assert!(load(&bh, None).is_err());
    for changed in [
        K08Config { seed_a: 0.2, ..BH },
        K08Config { anchor: 1, ..BH },
        K08Config {
            radius_kpc_h: 5.0,
            ..BH
        },
    ] {
        assert!(load(&bh, Some(changed)).is_err());
    }
    let mut corrupt = bh.clone();
    corrupt[120] ^= 1;
    assert!(load(&corrupt, Some(BH)).is_err());
    let (background, accuracy) = (run.background, run.accuracy);
    for rejected in mhd_parallel::peers::local::run(2, |_| {
        Universe::from_source_checkpoint(&bh, background, accuracy, STARS, Some(BH)).is_err()
    }) {
        assert!(rejected);
    }
    // A failed G3 trial that reaches the seed epoch must not create a hole.
    run.gas.cells[1].tracers[0] = 0.03 * run.gas.cells[1].mass;
    let corrupt = run.stellar_checkpoint().unwrap();
    assert!(run.step(BH.seed_a).is_err());
    assert!(run.black_hole().is_none());
    assert!(run.stellar_checkpoint().unwrap() == corrupt);
}

#[test]
fn driver_reports_seed_and_resumes_only_in_the_selected_mode() {
    let temp = std::env::temp_dir().join(format!("cosmic-hole-{}", std::process::id()));
    fs::create_dir(&temp).unwrap();
    let mut args = [
        "stars-zero-uv",
        "--dense",
        "4",
        "0.0100001",
        "1",
        temp.to_str().unwrap(),
        "0.678",
        "1e-12",
        "17",
        "--k08-bh",
        "0.0100001",
        "0",
        "1",
        "--wind-fraction",
        "0.1",
        "--wind-loading",
        "2",
    ]
    .map(String::from);
    assert!(driver::run(&args[..12]).is_err());
    driver::run(&args).unwrap();
    let restart = temp.join("restart.bin");
    let bytes = fs::read(&restart).unwrap();
    assert!(bytes.starts_with(&Universe::K08_MAGIC));
    assert!(driver::run(&args[..9]).is_err());
    assert!(driver::run(&args[..13]).is_err());
    let mut legacy = args[..6].to_vec();
    legacy[0] = "gas".into();
    legacy[1] = "unused.csv".into();
    assert!(driver::run(&legacy).is_err());
    assert!(fs::read(&restart).unwrap() == bytes);
    args[3] = "0.0100002".into();
    driver::run(&args).unwrap();
    let table = fs::read_to_string(temp.join("holes.tsv")).unwrap();
    let header = table.lines().next().unwrap();
    assert_eq!(table.lines().count(), 3);
    for (i, line) in table.lines().skip(1).enumerate() {
        let values: Vec<f64> = line.split('\t').map(|s| s.parse().unwrap()).collect();
        assert_eq!(values.len(), header.split('\t').count());
        assert!(values.iter().all(|v| v.is_finite()));
        assert_eq!(values[3], 0.002);
        assert_eq!(values[18], if i == 0 { 0.002 } else { 0.0 });
        assert_eq!(values[24], 0.0);
    }
    fs::remove_dir_all(temp).unwrap();
}
