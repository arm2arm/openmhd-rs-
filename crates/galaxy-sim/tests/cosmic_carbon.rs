//! Live expanding [C II] comparison. See cooling-tables/cii/expanding.
use cosmology::FlatLambdaCdm;
use galaxy_ism::{IsmError, cooling::CoolingModel, cooling_table::CoolingTable, wind::Wind};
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

const WIDTH: f64 = 0.005;
const START: f64 = 1. / 13.;
const FIRST: f64 = 1.001 / 13.;
const SECOND: f64 = 1.002 / 13.;
const Z: f64 = 0.002;
const STARS: StarConfig = StarConfig {
    h: 0.678,
    target_mass: 1e-10,
    seed: [17; 32],
    wind: None,
};
const ACCURACY: Accuracy = Accuracy {
    mesh: 32,
    softening: 0.01 * WIDTH,
    opening: 0.01,
    longest: 0.02,
    fall: 0.01,
    courant: 0.3,
    gas_steps: 4,
    cool: 100.,
};

fn background() -> FlatLambdaCdm {
    FlatLambdaCdm::new(100., 0.3, 43.018_708_368_144_7).unwrap()
}

fn history() -> ThermalHistory {
    ThermalHistory::cold_carbon(Background::zero()).unwrap()
}

fn raw_table() -> CoolingTable {
    CoolingTable::cold_carbon(ThermalHistory::cold_carbon_axes()).unwrap()
}

// Neutral H/He, one electron per C ion, no contribution from excited states.
fn capacity(z: f64) -> f64 {
    1.5 * 1.380_649e-23 / 1.672_621_925_95e-27 * (0.82 * (1. - z) + z / 6.)
}

fn matter(side: usize, a: f64, t: f64, z: f64) -> (Gas, Vec<Dark>) {
    mixture(side, a, t, z, 0.16)
}

fn mixture(side: usize, a: f64, t: f64, z: f64, gas_fraction: f64) -> (Gas, Vec<Dark>) {
    let count = side.pow(3);
    let density = background().mean_density_today();
    let xyz = |i: usize, delta: f64| {
        [i % side, i / side % side, i / (side * side)]
            .map(|j| (j as f64 + delta) * WIDTH / side as f64)
    };
    let gas = Gas::new(
        Domain::cube(WIDTH, true),
        GAMMA,
        Motion::Flow,
        (0..count).map(|i| xyz(i, 0.25)).collect(),
        |_| Primitive {
            density: gas_fraction * density,
            velocity: [0.; 3],
            pressure: (GAMMA - 1.) * gas_fraction * density * a * a * capacity(z) * t / 1e6,
            tracers: [z, 0., 0., 0.],
        },
    )
    .unwrap();
    let dark = (0..count)
        .map(|i| Dark {
            position: xyz(i, 0.75),
            velocity: [0.; 3],
            mass: (1. - gas_fraction) * density * WIDTH.powi(3) / count as f64,
        })
        .collect();
    (gas, dark)
}

fn serial(side: usize, a: f64, t: f64, z: f64) -> Universe {
    let (gas, dark) = matter(side, a, t, z);
    Universe::new(background(), ACCURACY, a, gas, dark).unwrap()
}

fn divided(rank: usize, size: usize) -> Universe {
    let (gas, dark) = matter(4, START, 400., Z);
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
fn pristine_direct() {
    let mut plain = serial(4, START, 15_000., 0.);
    let mut run = serial(4, START, 15_000., 0.);
    plain.enable_stars(STARS).unwrap();
    run.enable_stars_with_radiation(STARS, history()).unwrap();
    for a in [FIRST, SECOND] {
        step(&mut plain, a);
        step(&mut run, a);
        assert_eq!(plain.gas.cells, run.gas.cells);
        assert_eq!(plain.gas.sites, run.gas.sites);
        assert_eq!(plain.dark, run.dark);
        assert_eq!(plain.pull(), run.pull());
        assert_eq!(
            (plain.a, plain.steps, plain.repeated),
            (run.a, run.steps, run.repeated)
        );
        let p = plain.sources().unwrap();
        let q = run.sources().unwrap();
        assert!(p.last.cooled > 0.);
        assert_eq!(p.threshold(), q.threshold());
        assert_eq!(p.last, q.last);
        assert_eq!(p.total, q.total);
    }
    let s = run.sources().unwrap();
    println!(
        "PRISTINE {} {} {}",
        s.threshold(),
        s.total.cooled,
        s.total.seconds
    );
}

#[test]
fn mixed_source() {
    let mixture = || {
        let mut run = serial(4, START, 400., Z);
        for (i, q) in run.gas.cells.iter_mut().enumerate() {
            q.tracers[0] = q.mass * [0., 0., 0.0005, 0.0025][i % 4];
        }
        run
    };
    let mut plain = mixture();
    let mut run = mixture();
    run.enable_stars_with_radiation(STARS, history()).unwrap();
    step(&mut plain, FIRST);
    step(&mut run, FIRST);
    let b = run.sources().unwrap().last;
    let table = raw_table();
    let mut total = 0.;
    let mut low = 0_f64;
    let mut high = f64::INFINITY;
    let mut zero = 0_f64;
    let mut worst = 0_f64;
    for (i, q) in plain.gas.cells.iter().enumerate() {
        let after = run.gas.cells[i];
        let volume = plain.gas.mesh.shapes[i].volume * (FIRST * STARS.length_m()).powi(3);
        assert_eq!(after.mass, q.mass);
        let observed = (q.thermal() - after.thermal()) / (FIRST * FIRST);
        let relative = (q.thermal() - after.thermal()) / q.thermal();
        if i % 4 < 2 {
            zero = zero.max(relative.abs());
            continue;
        }
        let fraction = q.tracers[0] / q.mass;
        let model = table.bind([0; 32], FIRST.recip() - 1., fraction).unwrap();
        let rho = q.mass * STARS.mass_kg() / volume;
        let u = after.thermal() * 1e6 / (FIRST * FIRST * q.mass);
        let expected =
            model.exchange(rho, u).unwrap().net() * volume * b.seconds / (STARS.mass_kg() * 1e6);
        assert!(observed > 0. && expected > 0.);
        worst = worst.max((observed / expected - 1.).abs());
        total += expected;
        if i % 4 == 2 {
            low = low.max(relative);
        } else {
            high = high.min(relative);
        }
    }
    let ledger = ((b.cooled - b.heated) / total - 1.).abs();
    println!("MIXED {zero:e} {low:e} {high:e} {worst:e} {ledger:e}");
    assert!(zero <= 1e-11 && high > low && low > 0. && worst <= 1e-6 && ledger <= 1e-6);
}

#[test]
fn reject_unsupported_carbon() {
    assert!(ThermalHistory::cold_carbon(Background::synthetic(0.05).unwrap()).is_err());
    let h = history();
    for (a, t, z, cloud) in [
        (START, 400., 0.0031, 0.),
        (START, 2500., 1e-20, 0.),
        (START, 95., Z, 0.),
        (START, 400., Z, 0.01),
        (1., 400., Z, 0.),
        (1. / 65., 400., 0., 0.),
    ] {
        let mut run = serial(4, a, t, z);
        run.gas.cells[0].tracers[1] = cloud * run.gas.cells[0].mass;
        let cells = run.gas.cells.clone();
        let err = run
            .enable_stars_with_radiation(STARS, h.clone())
            .unwrap_err();
        println!("REJECT {a:e} {t:e} {z:e} {cloud:e} {err}");
        assert!(run.sources().is_none());
        assert_eq!(run.gas.cells, cells);
    }
}

fn check_ordinary_guard(err: CosmicError) {
    assert!(
        matches!(
            err,
            CosmicError::Source {
                error: IsmError::InvalidInput(
                    "carbon requires ordinary gas below the G3 threshold"
                ),
                ..
            }
        ),
        "{err}"
    );
}

#[test]
fn configured_g3_threshold() {
    let a = 1. / 64.;
    let h = history();
    let wind = StarConfig {
        wind: Some(Wind::new(0.25, 2.).unwrap()),
        ..STARS
    };
    let mut plain = serial(4, a, 400., Z);
    plain.enable_stars_with_radiation(STARS, h.clone()).unwrap();
    let mut direct = serial(4, a, 400., Z);
    direct.enable_stars(wind).unwrap();
    let rho = plain.gas.cells[0].mass * STARS.mass_kg()
        / (plain.gas.mesh.shapes[0].volume * (a * STARS.length_m()).powi(3));
    let thermal = plain.sources().unwrap().threshold();
    let paired = direct.sources().unwrap().threshold();
    println!("G3 {rho:e} {thermal:e} {paired:e}");
    assert!(paired < rho && rho < thermal);
    let mut windy = serial(4, a, 400., Z);
    check_ordinary_guard(
        windy
            .enable_stars_with_radiation(wind, h.clone())
            .unwrap_err(),
    );
    assert!(windy.sources().is_none());
    for (fraction, dense) in [(0.35, false), (0.6, true)] {
        let (gas, dark) = mixture(4, a, 400., Z, fraction);
        let mut run = Universe::new(background(), ACCURACY, a, gas, dark).unwrap();
        let err = run
            .enable_stars_with_radiation(STARS, h.clone())
            .unwrap_err();
        assert!(run.sources().is_none());
        if dense {
            check_ordinary_guard(err);
        } else {
            assert!(
                matches!(
                    err,
                    CosmicError::Source {
                        error: IsmError::InvalidInput("tabulated gas exchange"),
                        ..
                    }
                ),
                "{err}"
            );
        }
    }
}

#[test]
fn reject_fresh_dense_enrichment() {
    let a = 1. / 64.;
    let end = a * 1.00001;
    let config = StarConfig {
        target_mass: 1e-18,
        ..STARS
    };
    let dense = || {
        let (mut gas, dark) = mixture(4, a, 0.6 * 1000. + 0.4 * 40000., 0., 0.6);
        for q in &mut gas.cells {
            q.tracers[1] = 0.6 * q.mass;
        }
        Universe::new(background(), ACCURACY, a, gas, dark).unwrap()
    };
    let mut direct = dense();
    let mut run = dense();
    direct.enable_stars(config).unwrap();
    run.enable_stars_with_radiation(config, history()).unwrap();
    let bytes = run.stellar_checkpoint().unwrap();
    let forces = run.pull().to_vec();
    step(&mut direct, end);
    let b = direct.sources().unwrap().total;
    println!(
        "ENRICH {:e} {:e} {:e} {}",
        b.formed,
        b.new_metals,
        b.supernovae,
        direct.stars().len()
    );
    assert!(b.formed > 0. && b.new_metals > 0. && b.supernovae > 0.);
    assert!(direct.gas.cells.iter().any(|q| q.tracers[0] > 0.));
    check_ordinary_guard(run.step(end).unwrap_err());
    assert_eq!(run.stellar_checkpoint().unwrap(), bytes);
    assert_eq!(run.pull(), forces);
    assert!(run.stars().is_empty());
}

#[test]
fn cooling_boundary_rollback() {
    let mut run = serial(4, START, 100.1, Z);
    run.enable_stars_with_radiation(STARS, history()).unwrap();
    let bytes = run.stellar_checkpoint().unwrap();
    let forces = run.pull().to_vec();
    let err = run.step(FIRST).unwrap_err();
    assert!(matches!(err, CosmicError::Source { .. }), "{err}");
    println!("BOUNDARY {err}");
    assert_eq!((run.a, run.steps, run.repeated), (START, 0, 0));
    assert_eq!(run.stellar_checkpoint().unwrap(), bytes);
    assert_eq!(run.pull(), forces);
    assert_eq!(run.sources().unwrap().total.seconds, 0.);
    step(&mut run, START * 1.00001);
}

#[test]
fn carbon_restart_policy() {
    let mut run = serial(4, START, 400., Z);
    let h = history();
    let same_table = ThermalHistory::tabulated(Background::zero(), raw_table()).unwrap();
    assert_ne!(h.table_identity(), same_table.table_identity());
    run.enable_stars_with_radiation(STARS, h).unwrap();
    step(&mut run, FIRST);
    let bytes = run.stellar_checkpoint().unwrap();
    let restore = |policy| {
        Universe::from_source_checkpoint_with_radiation(
            &bytes,
            background(),
            ACCURACY,
            STARS,
            None,
            policy,
        )
    };
    assert!(restore(same_table).is_err());
    assert!(Universe::from_stellar_checkpoint(&bytes, background(), ACCURACY, STARS).is_err());
    let mut resumed = restore(history()).unwrap();
    assert_eq!(resumed.stellar_checkpoint().unwrap(), bytes);
    step(&mut run, SECOND);
    step(&mut resumed, SECOND);
    assert_eq!(
        run.stellar_checkpoint().unwrap(),
        resumed.stellar_checkpoint().unwrap()
    );
    // Simulate an externally supplied state carrying the right identity
    // but an impossible column composition. It must not be resumed.
    run.gas.cells[0].tracers[0] = 0.004 * run.gas.cells[0].mass;
    if let Ok(bad) = run.stellar_checkpoint() {
        assert!(
            Universe::from_source_checkpoint_with_radiation(
                &bad,
                background(),
                ACCURACY,
                STARS,
                None,
                history()
            )
            .is_err()
        );
    }
}

#[test]
fn collective_carbon_rejection() {
    let h = history();
    let outcomes = local::run(3, |rank| {
        let mut run = divided(rank, 3);
        let mut changed = false;
        if let Some(i) = run.gas.own().find(|&i| run.gas.name(i) == 0) {
            let q = &mut run.gas.cells[i];
            q.tracers[0] = 0.0031 * q.mass;
            changed = true;
        }
        let cells = run.gas.cells.clone();
        let rejected = run
            .enable_divided_stars_with_radiation(STARS, h.clone())
            .is_err();
        (
            changed,
            rejected && run.sources().is_none() && run.gas.cells == cells,
        )
    });
    println!("PEERS {outcomes:?}");
    assert_eq!(outcomes.iter().filter(|x| x.0).count(), 1);
    assert!(outcomes.iter().all(|x| x.1));
}

#[test]
fn collective_carbon_restart() {
    let dir = std::env::temp_dir().join(format!("openmhd-carbon-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let path = dir.join("source.bin");
    let h = history();
    let written = local::run(2, |rank| {
        let mut run = divided(rank, 2);
        run.enable_divided_stars_with_radiation(STARS, h.clone())
            .unwrap();
        step(&mut run, FIRST);
        run.write_divided_checkpoint(&path, None).unwrap();
        run.sources().unwrap().total
    });
    assert_eq!(written[0], written[1]);
    let bytes = fs::read(&path).unwrap();
    let read = |policy| {
        Universe::from_divided_checkpoint_with_radiation(
            &path,
            background(),
            ACCURACY,
            STARS,
            None,
            GravityClock::Shared,
            policy,
        )
    };
    let other = ThermalHistory::tabulated(Background::zero(), raw_table()).unwrap();
    let rejected = local::run(3, |rank| {
        read(if rank == 1 { other.clone() } else { h.clone() }).is_err()
    });
    assert_eq!(rejected, [true; 3]);
    assert_eq!(fs::read(&path).unwrap(), bytes);
    let restored = local::run(3, |_| {
        let mut run = read(h.clone()).unwrap();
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
    println!("RESTART {} {}", written[0].cooled, restored[0].1.cooled);
}

fn totals(run: &Universe) -> [f64; 3] {
    run.gas.cells.iter().fold([0.; 3], |[m, z, e], q| {
        [m + q.mass, z + q.tracers[0], e + q.thermal()]
    })
}

fn expanding(side: usize, n: usize, initial_z: f64, t: f64) {
    let a = (1. + initial_z).recip();
    let mut run = serial(side, a, t, Z);
    let h = history();
    println!("TABLE {}", h.table_receipt().unwrap());
    run.enable_stars_with_radiation(STARS, h).unwrap();
    let [m0, z0, e0] = totals(&run);
    println!("START {side} {n} {initial_z} {t} {a:e} {m0:e} {z0:e} {e0:e}");
    for k in 1..=n {
        step(&mut run, a * (1. + 0.02 * k as f64 / n as f64));
        let [m, z, e] = totals(&run);
        let s = run.sources().unwrap();
        let b = s.total;
        let balance = (e - e0 - b.scaled_thermal).abs() / e0;
        let mut min_t = f64::INFINITY;
        let mut max_t = 0_f64;
        let mut min_rho = f64::INFINITY;
        let mut max_rho = 0_f64;
        for (i, q) in run.gas.cells.iter().enumerate() {
            let temp =
                q.thermal() * 1e6 / (q.mass * run.a.powi(2) * capacity(q.tracers[0] / q.mass));
            let rho = q.mass * STARS.mass_kg()
                / (run.gas.mesh.shapes[i].volume * (run.a * STARS.length_m()).powi(3));
            min_t = min_t.min(temp);
            max_t = max_t.max(temp);
            min_rho = min_rho.min(rho);
            max_rho = max_rho.max(rho);
        }
        let u = e * 1e6 / (m * run.a.powi(2));
        let mean_t = u / capacity(z / m);
        let mean_rho = m * STARS.mass_kg() / (WIDTH * run.a * STARS.length_m()).powi(3);
        let loss = (b.cooled - b.heated) * 1e6 / m0;
        println!(
            "BOX {k} {:e} {:e} {m:e} {z:e} {u:e} {loss:e} {balance:e} {min_t:e} {mean_t:e} {max_t:e} {min_rho:e} {mean_rho:e} {max_rho:e} {:e} {:e} {:e} {:e} {:e} {:e} {}",
            run.a,
            b.seconds,
            b.cooled,
            b.heated,
            b.scaled_thermal,
            b.formed,
            b.drawn,
            b.expected_sfr(STARS),
            s.star_count()
        );
        assert!(run.k08().is_none());
        assert_eq!(
            (b.formed, b.expected, b.drawn, b.returned, b.supernovae),
            (0., 0., 0., 0., 0.)
        );
        assert_eq!(s.star_count(), 0);
        assert!((m / m0 - 1.).abs() <= 1e-10 && (z / z0 - 1.).abs() <= 1e-10 && balance <= 1e-8);
        assert!(if initial_z == 12. {
            loss > 0.
        } else {
            loss < 0.
        });
    }
}

macro_rules! path {
    ($name:ident,$size:literal,$steps:literal,$z:literal,$t:literal) => {
        #[test]
        fn $name() {
            expanding($size, $steps, $z, $t);
        }
    };
}
path!(box_cool_4_4, 4, 4, 12., 400.);
path!(box_cool_4_8, 4, 8, 12., 400.);
path!(box_cool_4_16, 4, 16, 12., 400.);
path!(box_cool_8_16, 8, 16, 12., 400.);
path!(box_heat_4_4, 4, 4, 48., 110.);
path!(box_heat_4_8, 4, 8, 48., 110.);
path!(box_heat_4_16, 4, 16, 48., 110.);
path!(box_heat_8_16, 8, 16, 48., 110.);
