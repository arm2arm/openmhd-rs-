//! Small expanding gas controls for the opt-in table source and its identity.
use cosmology::FlatLambdaCdm;
use galaxy_ism::{
    cooling::{CoolingModel, Primordial},
    cooling_table::{Axes, CoolingTable},
    photo::PhotoRates,
};
use galaxy_sim::{
    cosmic::{
        Accuracy, Background, CosmicError, Dark, GAMMA, GravityClock, StarConfig, ThermalHistory,
        Universe,
    },
    gas::{Gas, Motion, Primitive},
    voronoi::Domain,
};
use mhd_parallel::peers::{local, range};
use std::fs;

const START: f64 = 0.25;
const FIRST: f64 = 0.25001;
const SECOND: f64 = 0.25002;
const STARS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 0.1,
    seed: [17; 32],
    wind: None,
};
const ACCURACY: Accuracy = Accuracy {
    mesh: 32,
    softening: 0.01,
    opening: 0.3,
    longest: 0.02,
    fall: 0.01,
    courant: 0.3,
    gas_steps: 4,
    cool: 100.,
};

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(100., 0.3, 43.018_708_368_144_7).unwrap()
}

fn density() -> f64 {
    0.16 * background().mean_density_today() * STARS.mass_kg() / (START * STARS.length_m()).powi(3)
}

fn axes() -> Axes {
    let rho = density();
    Axes {
        densities: vec![0.99 * rho, rho, 1.01 * rho],
        temperatures: vec![4.1e7, 4.5e7, 4.9e7],
        redshifts: vec![2.9, 3., 3.1],
        metallicities: vec![0., 0.01, 0.02],
    }
}

fn carbon(altered: bool) -> ThermalHistory {
    let mut grid = axes();
    if altered {
        // The modified plane is never reached by this evolution.
        grid.redshifts[2] = 3.125;
    }
    let table = CoolingTable::hot_carbon(grid).unwrap();
    ThermalHistory::tabulated(Background::zero(), table).unwrap()
}

fn matter(mixed: bool) -> (Gas, Vec<Dark>) {
    let density_code = background().mean_density_today();
    let xyz = |i: usize, delta: f64| [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + delta) / 4.);
    let u = Primordial::new(PhotoRates::ZERO, 3.)
        .unwrap()
        .energy(density(), 4.5e7)
        .unwrap();
    let gas = Gas::new(
        Domain::cube(1., true),
        GAMMA,
        Motion::Flow,
        (0..64).map(|i| xyz(i, 0.25)).collect(),
        |position| {
            let z = if !mixed {
                0.
            } else if position[0] < 0.5 {
                0.0025
            } else {
                0.015
            };
            Primitive {
                density: 0.16 * density_code,
                velocity: [0.; 3],
                pressure: (GAMMA - 1.) * 0.16 * density_code * START.powi(2) * u / 1e6,
                tracers: [z, 0., 0., 0.],
            }
        },
    )
    .unwrap();
    let dark = (0..64)
        .map(|i| Dark {
            position: xyz(i, 0.75),
            velocity: [0.; 3],
            mass: 0.84 * density_code / 64.,
        })
        .collect();
    (gas, dark)
}

fn serial(mixed: bool) -> Universe {
    let (gas, dark) = matter(mixed);
    Universe::new(background(), ACCURACY, START, gas, dark).unwrap()
}

fn divided(rank: usize, size: usize) -> Universe {
    let (gas, dark) = matter(true);
    Universe::divided(
        background(),
        ACCURACY,
        START,
        gas.divide().unwrap(),
        dark[range(rank, size, dark.len())].to_vec(),
        dark.len(),
    )
    .unwrap()
}

fn step(run: &mut Universe, end: f64) {
    run.step(end).unwrap();
    assert_eq!(run.a, end);
}

#[test]
fn local_metal_fraction_drives_hot_energy() {
    let mut plain = serial(true);
    let mut run = serial(true);
    run.enable_stars_with_radiation(STARS, carbon(false))
        .unwrap();
    step(&mut plain, FIRST);
    step(&mut run, FIRST);
    let b = run.sources().unwrap().last;
    assert!(b.cooled > 0. && b.seconds > 0.);
    assert_eq!(
        (b.heated, b.formed, b.drawn, b.supernovae),
        (0., 0., 0., 0.)
    );
    assert!(run.stars().is_empty());

    // Recover the source step independently of the gas transport. In
    // ordinary gas the accepted backward-Euler transfer is dt V times
    // the rate at the final energy, with the opening cell abundance.
    let table = CoolingTable::hot_carbon(axes()).unwrap();
    let epoch = FIRST.recip() - 1.;
    let joules = STARS.mass_kg() * 1e6;
    let (mut high, mut total, mut worst) = (0, 0., 0_f64);
    let mut contrast = f64::INFINITY;
    for (i, q) in plain.gas.cells.iter().enumerate() {
        let volume = plain.gas.mesh.shapes[i].volume * (FIRST * STARS.length_m()).powi(3);
        let z = q.tracers[0] / q.mass;
        let rho = q.mass * STARS.mass_kg() / volume;
        let after = run.gas.cells[i];
        assert_eq!(after.mass, q.mass);
        let u = after.thermal() * 1e6 / (FIRST * FIRST * q.mass);
        let transfer = |metal| {
            let at = table.bind([0; 32], epoch, metal).unwrap();
            at.exchange(rho, u).unwrap().net() * volume * b.seconds / joules
        };
        let expected = transfer(z);
        let observed = (q.thermal() - after.thermal()) / (FIRST * FIRST);
        assert!(expected > 0.);
        let error = (observed / expected - 1.).abs();
        assert!(error <= 1e-7, "cell {i} error {error:e}");
        worst = worst.max(error);
        total += expected;
        if z > 0.01 {
            high += 1;
            contrast = contrast.min((observed / transfer(0.) - 1.).abs());
        }
    }
    let ledger = (b.cooled / total - 1.).abs();
    assert_eq!(high, 32);
    assert!(contrast > 1e-4 && ledger <= 1e-7);
    println!("HOT_CELLS {worst:e} {ledger:e} {contrast:e}");
}

#[test]
fn primordial_zero_uv_matches_direct() {
    let mut grid = axes();
    grid.metallicities = vec![0.];
    let history = ThermalHistory::primordial(Background::zero(), grid).unwrap();
    for mixed in [false, true] {
        let mut direct = serial(mixed);
        let mut sampled = serial(mixed);
        direct.enable_stars(STARS).unwrap();
        sampled
            .enable_stars_with_radiation(STARS, history.clone())
            .unwrap();
        step(&mut direct, FIRST);
        step(&mut sampled, FIRST);
        let one = direct.sources().unwrap();
        let two = sampled.sources().unwrap();
        assert_eq!(one.threshold(), two.threshold());
        assert!(one.last.cooled > 0.);
        let rate = (two.last.cooled / one.last.cooled - 1.).abs();
        let mut worst = 0_f64;
        for (a, b) in direct.gas.cells.iter().zip(&sampled.gas.cells) {
            assert_eq!(a.tracers[0], b.tracers[0]);
            let delta = (b.thermal() / a.thermal() - 1.).abs();
            assert!(delta <= 1e-7);
            worst = worst.max(delta);
        }
        assert!(rate <= 1e-3);
        println!("PRIMORDIAL {mixed} {rate:e} {worst:e}");
    }
}

#[test]
fn failed_lookup_rolls_back_trial() {
    let mut run = serial(true);
    let mut grid = axes();
    grid.metallicities.pop();
    let table = CoolingTable::hot_carbon(grid).unwrap();
    let history = ThermalHistory::tabulated(Background::zero(), table).unwrap();
    run.enable_stars_with_radiation(STARS, history).unwrap();
    let bytes = run.stellar_checkpoint().unwrap();
    let forces = run.pull().to_vec();
    let err = run.step(FIRST).unwrap_err();
    assert!(matches!(err, CosmicError::Source { .. }), "{err}");
    assert_eq!((run.a, run.steps, run.repeated), (START, 0, 0));
    assert_eq!(run.stellar_checkpoint().unwrap(), bytes);
    assert_eq!(run.pull(), forces);
    assert_eq!(run.sources().unwrap().total.seconds, 0.);
    for cell in &mut run.gas.cells {
        cell.tracers[0] = 0.005 * cell.mass;
    }
    step(&mut run, FIRST);
    assert!(run.sources().unwrap().last.cooled > 0.);
}

#[test]
fn serial_restart_requires_original_table() {
    let uv = Background::synthetic(0.05).unwrap();
    assert!(ThermalHistory::tabulated(uv, CoolingTable::hot_carbon(axes()).unwrap()).is_err());
    let mut direct = serial(true);
    direct
        .enable_stars_with_radiation(STARS, carbon(false))
        .unwrap();
    step(&mut direct, FIRST);
    let bytes = direct.stellar_checkpoint().unwrap();
    let restore = |history| {
        Universe::from_source_checkpoint_with_radiation(
            &bytes,
            background(),
            ACCURACY,
            STARS,
            None,
            history,
        )
    };
    assert!(restore(carbon(true)).is_err());
    assert!(Universe::from_stellar_checkpoint(&bytes, background(), ACCURACY, STARS).is_err());
    let mut resumed = restore(carbon(false)).unwrap();
    assert_eq!(resumed.stellar_checkpoint().unwrap(), bytes);
    step(&mut direct, SECOND);
    step(&mut resumed, SECOND);
    let uninterrupted = direct.stellar_checkpoint().unwrap();
    assert_eq!(resumed.stellar_checkpoint().unwrap(), uninterrupted);
}

#[test]
fn peers_require_identical_table_and_uv() {
    let outcomes = local::run(3, |rank| {
        let mut run = divided(rank, 3);
        let gas = run.gas.cells.clone();
        let sites = run.gas.sites.clone();
        let dark = run.dark.clone();
        let forces = run.pull().to_vec();
        let intact = |u: &Universe| {
            u.a == START
                && u.steps == 0
                && u.sources().is_none()
                && u.gas.cells == gas
                && u.gas.sites == sites
                && u.dark == dark
                && u.pull() == forces
        };
        // Rank zero has no owned gas. It must still take part in both votes.
        let changed = run
            .enable_divided_stars_with_radiation(STARS, carbon(rank == 0))
            .is_err();
        let after_table = intact(&run);
        let uv = Background::synthetic(if rank == 0 { 0.025 } else { 0.05 }).unwrap();
        let clock = run.enable_divided_stars_with_radiation(STARS, uv).is_err();
        let after_uv = intact(&run);
        let agreed = run
            .enable_divided_stars_with_radiation(STARS, carbon(false))
            .is_ok();
        changed && after_table && clock && after_uv && agreed
    });
    assert_eq!(outcomes, [true; 3]);
}

#[test]
fn divided_restart_requires_all_readers() {
    let dir = std::env::temp_dir().join(format!("openmhd-cooling-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let path = dir.join("source.bin");
    let written = local::run(2, |rank| {
        let mut run = divided(rank, 2);
        run.enable_divided_stars_with_radiation(STARS, carbon(false))
            .unwrap();
        step(&mut run, FIRST);
        run.write_divided_checkpoint(&path, None).unwrap();
        run.sources().unwrap().total
    });
    assert_eq!(written[0], written[1]);
    let bytes = fs::read(&path).unwrap();
    let read = |altered| {
        Universe::from_divided_checkpoint_with_radiation(
            &path,
            background(),
            ACCURACY,
            STARS,
            None,
            GravityClock::Shared,
            carbon(altered),
        )
    };
    let rejected = local::run(3, |rank| read(rank == 1).is_err());
    assert_eq!(rejected, [true; 3]);
    assert_eq!(fs::read(&path).unwrap(), bytes);
    let restored = local::run(3, |_| {
        let mut run = read(false).unwrap();
        let before = run.sources().unwrap().total;
        step(&mut run, SECOND);
        (before, run.sources().unwrap().total)
    });
    fs::remove_dir_all(dir).unwrap();
    for &(before, after) in &restored {
        assert_eq!(before, written[0]);
        assert!(after.cooled > before.cooled);
        assert_eq!(after, restored[0].1);
    }
}

#[test]
fn matched_threshold_requires_agreement_before_enabling_or_restoring() {
    use galaxy_sim::cosmic::PressureMatch;
    let policy = |different| {
        let target = if different {
            PressureMatch::Ionized
        } else {
            PressureMatch::Atomic
        };
        ThermalHistory::pressure_matched(Background::synthetic(0.05).unwrap(), target)
    };
    let dir = std::env::temp_dir().join(format!("openmhd-onset-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let path = dir.join("source.bin");
    let written = local::run(2, |rank| {
        let mut run = divided(rank, 2);
        let rejected = run.enable_divided_stars_with_radiation(STARS, policy(rank == 1));
        assert!(rejected.is_err() && run.sources().is_none());
        run.enable_divided_stars_with_radiation(STARS, policy(false))
            .unwrap();
        step(&mut run, FIRST);
        run.write_divided_checkpoint(&path, None).unwrap();
        let before = run.sources().unwrap().threshold();
        step(&mut run, SECOND);
        let s = run.sources().unwrap();
        (before, s.threshold(), s.total)
    });
    let bytes = fs::read(&path).unwrap();
    let read = |different| {
        Universe::from_divided_checkpoint_with_radiation(
            &path,
            background(),
            ACCURACY,
            STARS,
            None,
            GravityClock::Shared,
            policy(different),
        )
    };
    assert_eq!(local::run(3, |rank| read(rank == 1).is_err()), [true; 3]);
    assert_eq!(local::run(3, |_| read(true).is_err()), [true; 3]);
    assert_eq!(bytes, fs::read(&path).unwrap());
    let restored = local::run(3, |_| {
        let mut run = read(false).unwrap();
        let before = run.sources().unwrap().threshold();
        step(&mut run, SECOND);
        let s = run.sources().unwrap();
        (before, s.threshold(), s.total)
    });
    fs::remove_dir_all(dir).unwrap();
    assert_ne!(written[0].0, written[0].1);
    assert_eq!(written, [written[0]; 2]);
    assert_eq!(restored, [written[0]; 3]);
}
