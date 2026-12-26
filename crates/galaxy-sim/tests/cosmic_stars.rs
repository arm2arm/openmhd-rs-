//! Small physical-unit controls for the opt-in expanding box. An early, dense
//! Einstein-de Sitter lattice tests the source, not a cosmological initial condition.
use cosmology::FlatLambdaCdm;
use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas, neutral_energy},
    cooling::Primordial,
    photo::PhotoRates,
    source::{Cell, Interstellar},
    stars::RandomStars,
    wind::Wind,
};
use galaxy_sim::{
    cosmic::{Accuracy, CosmicError, Dark, GAMMA, StarConfig, Universe},
    gas::{ENTROPY, Gas, Motion, Primitive},
    vector::{Vec3, dot, scale, shift},
    voronoi::Domain,
};
use galaxy_types::{CellId, EntityId};

#[path = "../examples/cosmic-box.rs"]
#[allow(dead_code)]
mod driver;

const BOX: Domain = Domain::cube(1.0, true);
const START: f64 = 0.01;
const END: f64 = 0.010_000_1;
const COUNT: usize = 64;
const CONFIG: StarConfig = StarConfig {
    h: 0.678,
    // Smaller than L: even the first short step must draw real particles.
    target_mass: 1e-18,
    seed: [17; 32],
    wind: None,
};

fn dense() -> Universe {
    let background = FlatLambdaCdm::new(100.0, 1.0, 43.018_708_368_144_7).unwrap();
    let density = background.mean_density_today();
    let lattice =
        |i: usize, offset: f64| [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + offset) / 4.0);
    let sites = (0..COUNT).map(|i| lattice(i, 0.25)).collect();
    let speed = scale(START, [7.0, -3.0, 2.0]);
    let heat = START.powi(2) * neutral_energy(0.6 * 1000.0 + 0.4 * 40000.0) / 1e6;
    let gas = Gas::new(BOX, GAMMA, Motion::Flow, sites, |_| Primitive {
        density: 0.16 * density,
        velocity: speed,
        pressure: (GAMMA - 1.0) * 0.16 * density * heat,
        tracers: [0.001, 0.6, 0.0, 0.0],
    })
    .unwrap();
    let dark = (0..COUNT)
        .map(|i| {
            let mut position = lattice(i, 0.75);
            // Break translation symmetry to give the stars a nonzero force.
            if i % 4 == 1 {
                position[0] += 0.02;
            }
            Dark {
                mass: 0.84 * density / COUNT as f64,
                position,
                velocity: speed,
            }
        })
        .collect();
    let accuracy = Accuracy {
        mesh: 32,
        softening: 0.01,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.0,
    };
    Universe::new(background, accuracy, START, gas, dark).unwrap()
}

fn close(got: f64, wanted: f64, tolerance: f64) {
    assert!(
        (got - wanted).abs() <= tolerance * wanted.abs(),
        "{got:e} vs {wanted:e}"
    );
}

#[test]
fn dense_source_matches_physical_g3_and_the_disabled_control() {
    let mut plain = dense();
    let mut run = dense();
    run.enable_stars(CONFIG).unwrap();
    plain.step(END).unwrap();
    run.step(END).unwrap();
    assert_eq!(run.a, END);
    assert!(plain.sources().is_none() && plain.stars().is_empty());
    assert!(plain.stellar_checkpoint().is_err());
    assert_eq!(plain.dark, run.dark);
    assert_eq!(plain.gas.sites, run.gas.sites);
    let s = run.sources().unwrap();
    let b = s.last;
    assert_eq!(b, s.total);
    assert!(b.expected > 0.0 && b.cooled > 0.0 && b.supernovae > 0.0);
    assert_eq!(run.stars().len(), COUNT);
    assert_eq!(s.expected_by_cell.iter().sum::<f64>(), b.expected);
    close(b.expected, b.drawn, 1e-12);
    close(b.expected + b.returned, b.formed, 1e-12);
    close(b.new_metals, 0.02 * b.expected, 1e-12);
    let mass = (1.327_124_4e30 / 6.674_30e-11) / CONFIG.h;
    let length = 3.085_677_581_491_367e22 / CONFIG.h;
    // Analytic EdS time, independent of the integrator's quadrature.
    let seconds = (END.powf(1.5) - START.powf(1.5)) * (2.0 / 300.0) * (length / 1e3);
    close(b.seconds, seconds, 1e-10);
    close(
        b.expected_sfr(CONFIG),
        b.expected * 1.0e10 / CONFIG.h / seconds * 31557600.0,
        1e-10,
    );
    let cooling = Primordial::new(PhotoRates::ZERO, 1.0 / END - 1.0)
        .unwrap()
        .with_cold_gas();
    let parameters = Parameters {
        threshold_gas: ThresholdGas::Ionized,
        ..Parameters::default()
    };
    let model = Interstellar {
        closure: Closure::new(parameters, s.threshold()).unwrap(),
        cooling: &cooling,
    };
    let draws = RandomStars::new(CONFIG.seed, CONFIG.target_mass * mass).unwrap();
    let mut cooled = 0.0;
    let mut momentum = [0.0; 3];
    for (i, star) in s.stars.iter().enumerate() {
        let q = plain.gas.cells[i];
        let volume = plain.gas.mesh.shapes[i].volume;
        let cell = Cell {
            gas: mass * q.mass,
            cold: mass * q.tracers[1],
            metals: mass * q.tracers[0],
            thermal: q.thermal() / END.powi(2) * mass * 1e6,
            volume: END.powi(3) * volume * length.powi(3),
        };
        let id = CellId::new(EntityId::new(0, i as u64));
        let out = draws.advance(&model, &cell, id, 1, 0.0, seconds).unwrap();
        cooled += out.smooth.transfers.cooled / (mass * 1e6);
        close(s.expected_by_cell[i], out.expected / mass, 1e-9);
        let after = run.gas.cells[i];
        close(
            after.thermal(),
            out.cell.thermal * END.powi(2) / (mass * 1e6),
            1e-9,
        );
        let entropy = (GAMMA - 1.0) * after.thermal() * (volume / after.mass).powf(GAMMA - 1.0);
        close(after.tracers[ENTROPY], entropy, 1e-12);
        assert_eq!(star.parent, id);
        assert_eq!(star.id.entity(), EntityId::new(0, (2 * COUNT + i) as u64));
        assert_eq!(
            (star.step, star.birth_a, star.birth_seconds),
            (1, END, b.seconds)
        );
        assert_eq!(star.velocity, q.velocity());
        assert_eq!(star.position, plain.gas.home(i));
        momentum = shift(momentum, star.mass / END, star.velocity);
    }
    close(b.cooled, cooled, 1e-8);
    for (k, expected) in momentum.into_iter().enumerate() {
        close(b.stellar_momentum[k], expected, 1e-12);
        close(run.momentum().0[k], plain.momentum().0[k], 1e-12);
    }
    let gas = run.gas.total();
    let initial = plain.gas.total();
    close(gas.mass + b.drawn, initial.mass, 1e-12);
    close(
        gas.tracers[0] + b.stellar_metals,
        initial.tracers[0] + b.new_metals,
        1e-12,
    );
    close(
        run.energy().thermal,
        plain.energy().thermal + b.scaled_thermal,
        1e-11,
    );
    close(run.energy().kinetic, plain.energy().kinetic, 1e-12);
    close(run.released, plain.released + b.scaled_binding, 1e-11);
    let stellar_kinetic = s
        .stars
        .iter()
        .map(|p| 0.5 * p.mass * dot(p.velocity, p.velocity) / END.powi(2))
        .sum();
    close(b.stellar_kinetic, stellar_kinetic, 1e-12);
}

#[test]
fn stars_have_fresh_gravity_and_drift_only_after_birth() {
    let mut run = dense();
    run.enable_stars(CONFIG).unwrap();
    run.step(END).unwrap();
    // Independently put all collisionless particles in a control catalogue.
    let gas = Gas::restore(
        BOX,
        GAMMA,
        Motion::Flow,
        run.gas.sites.clone(),
        run.gas.cells.clone(),
    )
    .unwrap();
    let mut dark = run.dark.clone();
    dark.extend(run.stars().iter().map(|p| Dark {
        mass: p.mass,
        position: p.position,
        velocity: p.velocity,
    }));
    let control = Universe::new(run.background, run.accuracy, END, gas, dark).unwrap();
    assert_eq!(run.pull(), control.pull());
    assert_eq!(run.energy().potential, control.energy().potential);
    assert_eq!(run.particles(), COUNT);
    let end = END + 1e-7;
    let (kick, drift, _) = run.background.step_factors(END, end).unwrap();
    let pulls = &run.pull()[2 * COUNT..];
    assert!(pulls.iter().any(|g| dot(*g, *g) > 0.0));
    let expected: Vec<Vec3> = run
        .stars()
        .iter()
        .zip(pulls)
        .map(|(p, g)| BOX.wrap(shift(p.position, drift, shift(p.velocity, kick, *g))))
        .collect();
    run.step(end).unwrap();
    assert_eq!(run.a, end);
    for (p, x) in run.stars().iter().zip(expected) {
        assert_eq!(p.position, x);
        assert_eq!(p.step, 1);
    }
}

#[test]
fn source_rejection_does_not_consume_a_draw_or_an_endpoint() {
    let mut run = dense();
    run.enable_stars(CONFIG).unwrap();
    assert!(run.sort().is_err());
    let last = run.gas.cells.last_mut().unwrap();
    last.tracers[0] = 0.03 * last.mass;
    let gas = run.gas.cells.clone();
    let dark = run.dark.clone();
    let pull = run.pull().to_vec();
    let before = run.stellar_checkpoint().unwrap();
    let error = run.step(END).unwrap_err();
    assert!(
        matches!(error, CosmicError::Source { cell, .. } if cell == COUNT - 1),
        "{error}"
    );
    assert_eq!(
        (run.a, run.steps, run.repeated, run.released),
        (START, 0, 0, 0.0)
    );
    assert_eq!(run.gas.cells, gas);
    assert_eq!(run.dark, dark);
    assert_eq!(run.pull(), pull);
    assert_eq!(run.stellar_checkpoint().unwrap(), before);
    assert_eq!(run.sources().unwrap().total.seconds, 0.0);
    assert!(run.stars().is_empty());
    let last = run.gas.cells.last_mut().unwrap();
    last.tracers[0] = 0.001 * last.mass;
    run.step(END).unwrap();
    assert_eq!(run.stars().len(), COUNT);
    assert!(run.stars().iter().all(|p| p.step == 1));
}

#[test]
fn ordinary_hot_gas_cools_without_any_stellar_transfers() {
    let mut run = dense();
    for q in &mut run.gas.cells {
        q.tracers[1] = 0.0;
        q.energy += q.mass * START.powi(2) * neutral_energy(1.0e6) / 1e6;
    }
    run.gas.trust_entropy(run.gas.faint);
    run.enable_stars(CONFIG).unwrap();
    run.step(END).unwrap();
    let b = run.sources().unwrap().last;
    assert!(b.cooled > 0.0 && b.scaled_thermal < 0.0);
    assert_eq!((b.formed, b.expected, b.drawn), (0.0, 0.0, 0.0));
    assert_eq!(
        (b.new_metals, b.supernovae, b.stellar_thermal),
        (0.0, 0.0, 0.0)
    );
    assert!(run.stars().is_empty());
}

#[test]
fn no_draw_keeps_the_gas_but_regulates_it() {
    let mut run = dense();
    run.enable_stars(StarConfig {
        target_mass: 1.0,
        ..CONFIG
    })
    .unwrap();
    run.step(END).unwrap();
    let b = run.sources().unwrap().last;
    assert!(b.expected > 0.0 && b.supernovae > 0.0 && b.new_metals > 0.0);
    assert_eq!(b.drawn, 0.0);
    assert_eq!(run.stars().len(), 0);
    assert_eq!(b.scaled_binding, 0.0);
    assert_eq!(run.pull().len(), 2 * COUNT);
}

#[test]
fn checkpoint_replays_fractional_draws_and_rejects_mismatches() {
    let mut run = dense();
    // At this mass only part of the cells should actually form a particle.
    let config = StarConfig {
        target_mass: 2e-7 * run.gas.cells[0].mass,
        ..CONFIG
    };
    run.enable_stars(config).unwrap();
    run.step(END).unwrap();
    assert!((1..COUNT).contains(&run.stars().len()));
    let mut bytes = run.stellar_checkpoint().unwrap();
    let load = |data: &[u8], cfg| {
        Universe::from_stellar_checkpoint(data, run.background, run.accuracy, cfg)
    };
    let mut restored = load(&bytes, config).unwrap();
    assert_eq!(restored.stellar_checkpoint().unwrap(), bytes);
    assert_eq!(restored.pull(), run.pull());
    assert_eq!(restored.energy(), run.energy());
    for changed in [
        StarConfig {
            seed: [0; 32],
            ..config
        },
        StarConfig { h: 0.7, ..config },
        StarConfig {
            target_mass: 2.0 * config.target_mass,
            ..config
        },
    ] {
        assert!(load(&bytes, changed).is_err());
    }
    assert!(load(&bytes[..bytes.len() - 1], config).is_err());
    bytes[100] ^= 1;
    assert!(load(&bytes, config).is_err());
    for end in [END + 1e-7, END + 2e-7] {
        run.step(end).unwrap();
        restored.step(end).unwrap();
        assert_eq!(
            run.stellar_checkpoint().unwrap(),
            restored.stellar_checkpoint().unwrap()
        );
        assert_eq!(run.pull(), restored.pull());
    }
}

#[test]
fn unsupported_source_epochs_and_peer_layouts_are_refused() {
    let mut run = dense();
    assert!(run.enable_stars(StarConfig { h: 0.0, ..CONFIG }).is_err());
    assert!(run.sources().is_none());
    run.enable_stars(CONFIG).unwrap();
    assert!(run.enable_stars(CONFIG).is_err());
    assert!(run.step(1.1).is_err());
    let checkpoint = run.stellar_checkpoint().unwrap();
    let (background, accuracy) = (run.background, run.accuracy);
    for refused in mhd_parallel::peers::local::run(2, |_| {
        Universe::from_stellar_checkpoint(&checkpoint, background, accuracy, CONFIG).is_err()
    }) {
        assert!(refused);
    }
}

#[test]
fn dense_driver_records_births_and_resumes_only_in_the_same_mode() {
    let temp = std::env::temp_dir().join(format!("cosmic-stars-{}", std::process::id()));
    std::fs::create_dir(&temp).unwrap();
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
    ]
    .map(str::to_owned);
    driver::run(&args).unwrap();
    let restart = temp.join("restart.bin");
    let bytes = std::fs::read(&restart).unwrap();
    assert!(bytes.starts_with(&Universe::STELLAR_MAGIC));
    args[8] = "18".into();
    assert!(driver::run(&args).is_err());
    args[0] = "gas".into();
    assert!(driver::run(&args[..6]).is_err());
    assert_eq!(std::fs::read(&restart).unwrap(), bytes);
    args[0] = "stars-zero-uv".into();
    args[8] = "17".into();
    args[3] = "0.0100002".into();
    driver::run(&args).unwrap();
    let steps = std::fs::read_to_string(temp.join("sources.tsv")).unwrap();
    assert_eq!(steps.lines().count(), 3);
    for (index, row) in steps.lines().skip(1).enumerate() {
        let columns: Vec<_> = row.split('\t').collect();
        assert_eq!(
            columns.len(),
            steps.lines().next().unwrap().split('\t').count()
        );
        assert_eq!(columns[0].parse::<usize>().unwrap(), index + 1);
        assert!(columns[4].parse::<f64>().unwrap() > 0.0);
        assert!(columns[6].parse::<f64>().unwrap() > 0.0);
    }
    let births = std::fs::read_to_string(temp.join("births.tsv")).unwrap();
    assert_eq!(births.lines().count(), 1 + 2 * COUNT);
    std::fs::remove_dir_all(temp).unwrap();
}

#[test]
fn cosmological_wind_debits_the_smooth_source_and_preserves_peculiar_momentum() {
    let profile = |eta| StarConfig {
        wind: Some(Wind::new(0.25, eta).unwrap()),
        ..CONFIG
    };
    // Both runs reserve the same energy. Only the artificially high loading
    // can fund whole-cell kicks in this tiny fraction of a formation time.
    let mut stored = dense();
    stored.enable_stars(profile(2.)).unwrap();
    let mut run = dense();
    let config = profile(1e8);
    run.enable_stars(config).unwrap();
    stored.step(END).unwrap();
    run.step(END).unwrap();
    let sources = run.sources().unwrap();
    let w = sources.wind_budget().unwrap();
    let unspent = stored.sources().unwrap().wind_budget().unwrap();
    assert_eq!(unspent.launched.events, 0);
    assert!(w.launched.events > 0 && w.pending_j > 0.0);
    assert_eq!(w.credited_j, unspent.credited_j);
    assert_eq!(run.stars().len(), COUNT);
    assert!(sources.last.drawn > 0.0);
    assert_eq!(run.stars(), stored.stars());
    assert_eq!(run.pull(), stored.pull());
    let joules = config.mass_kg() * 1e6;
    let total = sources.total;
    let full =
        Parameters::default().supernova_energy_per_star() * total.expected * config.mass_kg();
    close(total.supernovae * joules, 0.75 * full, 1e-12);
    close(w.credited_j, 0.25 * full, 1e-12);
    close(w.pending_j + w.launched.spent_j, w.credited_j, 1e-12);
    close(
        w.launched.spent_j,
        w.launched.launched_kg * 0.25 * full / (1e8 * total.expected * config.mass_kg()),
        1e-12,
    );
    close(
        total.scaled_wind,
        w.launched.spent_j * END.powi(2) / joules,
        1e-12,
    );
    close(
        run.energy().kinetic - stored.energy().kinetic,
        total.scaled_wind,
        1e-8,
    );
    for (a, b) in run.gas.cells.iter().zip(&stored.gas.cells) {
        assert_eq!((a.mass, a.tracers), (b.mass, b.tracers));
        close(a.thermal(), b.thermal(), 1e-12);
    }
    let (momentum, size) = stored.momentum();
    for (a, b) in run.momentum().0.into_iter().zip(momentum) {
        assert!((a - b).abs() <= 1e-12 * size);
    }
    let bytes = run.stellar_checkpoint().unwrap();
    assert!(bytes.starts_with(&Universe::WIND_MAGIC));
    let load = |c| Universe::from_stellar_checkpoint(&bytes, run.background, run.accuracy, c);
    assert!(load(CONFIG).is_err());
    assert!(load(profile(2.)).is_err());
    let mut resumed = load(config).unwrap();
    assert!(resumed.stellar_checkpoint().unwrap() == bytes);
    for u in [&mut run, &mut resumed] {
        u.step(END + 1e-7).unwrap();
    }
    assert!(run.stellar_checkpoint().unwrap() == resumed.stellar_checkpoint().unwrap());
    let sources = run.sources().unwrap();
    let new = sources.wind_budget().unwrap();
    assert!(new.launched.events > w.launched.events);
    close(new.pending_j + new.launched.spent_j, new.credited_j, 1e-12);
    close(
        sources.total.scaled_wind,
        total.scaled_wind + (new.launched.spent_j - w.launched.spent_j) * run.a.powi(2) / joules,
        1e-12,
    );
}

#[test]
fn each_cell_earns_the_same_wind_credit_with_or_without_a_particle_draw() {
    let wind = Wind::new(0.25, 2.0).unwrap();
    let evolve = |target_mass| {
        let mut run = dense();
        run.enable_stars(StarConfig {
            wind: Some(wind),
            target_mass,
            ..CONFIG
        })
        .unwrap();
        run.step(END).unwrap();
        run
    };
    let sampled = evolve(CONFIG.target_mass);
    let unsampled = evolve(1.0);
    assert_eq!(sampled.stars().len(), COUNT);
    assert!(unsampled.stars().is_empty());
    let a = sampled.sources().unwrap();
    let b = unsampled.sources().unwrap();
    assert_eq!(a.expected_by_cell, b.expected_by_cell);
    assert_eq!(a.wind_budget(), b.wind_budget());
    assert_eq!(a.wind_credits_j(), b.wind_credits_j());
    let budget = b.wind_budget().unwrap();
    assert!(budget.pending_j > 0.0);
    assert_eq!(budget.launched.events, 0);
    let credit = b.wind_credits_j().unwrap();
    assert_eq!(credit.len(), COUNT);
    let specific = 0.25 * Parameters::default().supernova_energy_per_star();
    for (&balance, &locked) in credit.iter().zip(&b.expected_by_cell) {
        assert!(locked > 0.0);
        close(balance, specific * locked * CONFIG.mass_kg(), 1e-12);
    }
}

#[test]
fn rejected_wind_work_rolls_back_the_entire_cosmological_step() {
    let mut run = dense();
    // A debit below the spacing of the accumulated SI credit must fail
    // after the trial has already formed stars and advanced the hydro.
    run.enable_stars(StarConfig {
        wind: Some(Wind::new(0.25, 1e300).unwrap()),
        ..CONFIG
    })
    .unwrap();
    let before = run.stellar_checkpoint().unwrap();
    let gravity = run.pull().to_vec();
    assert!(matches!(run.step(END), Err(CosmicError::Wind(_))));
    assert_eq!(run.pull(), gravity);
    assert!(run.stars().is_empty());
    assert_eq!(
        run.sources().unwrap().wind_budget().unwrap(),
        Default::default()
    );
    assert!(run.stellar_checkpoint().unwrap() == before);
}

#[test]
fn wind_driver_reports_the_reservoir_and_rejects_an_ambiguous_restart() {
    let temp = std::env::temp_dir().join(format!("cosmic-wind-{}", std::process::id()));
    std::fs::create_dir(&temp).unwrap();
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
        "--wind-fraction",
        "0.1",
        "--wind-loading",
        "2",
    ]
    .map(str::to_owned);
    assert!(driver::run(&args[..11]).is_err());
    driver::run(&args).unwrap();
    let checkpoint = temp.join("restart.bin");
    let first = std::fs::read(&checkpoint).unwrap();
    args[3] = "0.0100002".into();
    assert!(driver::run(&args[..9]).is_err());
    args[10] = "0.2".into();
    assert!(driver::run(&args).is_err());
    assert!(std::fs::read(&checkpoint).unwrap() == first);
    args[10] = "0.1".into();
    driver::run(&args).unwrap();
    let data = std::fs::read_to_string(temp.join("winds.tsv")).unwrap();
    assert_eq!(data.lines().count(), 3);
    let mut before = 0.0;
    for line in data.lines().skip(1) {
        let row: Vec<f64> = line.split('\t').map(|s| s.parse().unwrap()).collect();
        assert_eq!(row.len(), 10);
        assert!(row[4] > before);
        close(row[5], row[4], 1e-12);
        assert_eq!(row[6..], [0.0; 4]);
        before = row[4];
    }
    std::fs::remove_dir_all(temp).unwrap();
}
