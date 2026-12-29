//! Short deterministic checks of the experimental coupled wind.
//! The deliberately large loading makes events affordable in tiny steps.

use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    cooling::Primordial,
    photo::PhotoRates,
};
use galaxy_sim::{
    gas::{Gas, Motion, Primitive},
    system::{
        ENERGY, Finest, LENGTH, MASS, Settings, Stars, System, SystemError,
        wind::{Launch, Units, Wind, launch},
    },
    vector::{cross, norm, sub},
    voronoi::Domain,
};
use mhd_parallel::peers::local;

const GAMMA: f64 = 5.0 / 3.0;
const SEED: [u8; 32] = [7; 32];
const UNITS: Units = Units {
    mass_kg: MASS,
    velocity_m_s: 1e3,
    length_m: LENGTH,
};

fn original() -> Parameters {
    Parameters {
        threshold_gas: ThresholdGas::Ionized,
        largest_metal_fraction: 1.0,
        ..Parameters::default()
    }
}

fn close(a: f64, b: f64) {
    assert!(
        (a - b).abs() <= 1e-10 * a.abs().max(b.abs()),
        "{a:e} != {b:e}"
    );
}

/// A row of cells with walls, unequal masses and a velocity difference.
fn row(xs: &[f64]) -> Gas {
    let domain = Domain::cube(1.0, false).with_width([xs.len() as f64, 1.0, 1.0]);
    let sites = xs.iter().map(|&x| [x, 0.5, 0.5]).collect();
    Gas::new(domain, GAMMA, Motion::Fixed, sites, |x| Primitive {
        density: if x[0] < 1.0 { 1.0 } else { 2.0 },
        velocity: [30.0 - 20.0 * x[0], 5.0, -7.0],
        pressure: 100.0,
        tracers: [0.01, 0.3, 0.25, 0.5],
    })
    .unwrap()
}

#[test]
fn an_affordable_pair_spends_once_and_keeps_momentum_heat_mass_and_tracers() {
    let mut gas = row(&[0.5, 1.5]);
    let before = gas.cells.clone();
    let wind = Wind::new(0.1, 2.0).unwrap();
    let pair = before[0].mass * MASS + before[1].mass * MASS;
    let cost = wind.event_energy(original(), pair).unwrap();
    let run = |gas: &mut Gas, credit: &mut [f64]| {
        launch(gas, &[13, 17], credit, wind, original(), UNITS).unwrap()
    };
    let mut short = [cost.next_down(), 0.0];
    assert_eq!(run(&mut gas, &mut short), Launch::default());
    assert_eq!(gas.cells, before);
    assert_eq!(short, [cost.next_down(), 0.0]);

    let mut credit = [0.5 * cost, 0.75 * cost];
    let kicked = run(&mut gas, &mut credit);
    assert_eq!(
        kicked,
        Launch {
            events: 1,
            launched_kg: pair,
            spent_j: cost
        }
    );
    close(credit[0], 0.1 * cost);
    close(credit[1], 0.15 * cost);
    let after = &gas.cells;
    let p = sub(after[1].momentum, before[1].momentum);
    assert!(p[0] > 0.0);
    let opposite = sub(before[0].momentum, after[0].momentum);
    assert!(norm(sub(p, opposite)) < 1e-12 * norm(p));
    assert!(norm(cross(sub(gas.center(1), gas.center(0)), p)) < 1e-12 * norm(p));
    close(
        (after[0].energy - before[0].energy + after[1].energy - before[1].energy) * ENERGY,
        cost,
    );
    for (a, b) in after.iter().zip(&before) {
        assert_eq!((a.mass, a.tracers), (b.mass, b.tracers));
        close(a.thermal(), b.thermal());
    }
    let once = gas.cells.clone();
    assert_eq!(run(&mut gas, &mut credit), Launch::default());
    assert_eq!(gas.cells, once);
}

#[test]
fn a_local_match_uses_stable_ids_and_rejects_bad_plans_atomically() {
    let wind = Wind::new(0.1, 2.0).unwrap();
    let cost = wind.event_energy(original(), 4.0 * MASS).unwrap();
    let result = |xs: &[f64], ids: &[u64]| {
        let mut gas = row(xs);
        let mut credit = ids
            .iter()
            .map(|id| if *id == 1 { cost * 2.0 } else { 0.0 })
            .collect::<Vec<_>>();
        let before = gas.cells.clone();
        let kicked = launch(&mut gas, ids, &mut credit, wind, original(), UNITS).unwrap();
        assert_eq!(kicked.events, 1);
        let mut by_id = Vec::new();
        for (i, &id) in ids.iter().enumerate() {
            // The centre chooses ID 5 over 7. ID 2 is not a face neighbour.
            assert_eq!(gas.cells[i] != before[i], matches!(id, 1 | 5));
            by_id.push((id, gas.cells[i], credit[i]));
        }
        by_id.sort_by_key(|row| row.0);
        by_id
    };
    assert_eq!(
        result(&[0.5, 1.5, 2.5, 3.5], &[7, 1, 5, 2]),
        result(&[3.5, 2.5, 0.5, 1.5], &[2, 5, 7, 1])
    );
    let mut gas = row(&[0.5, 1.5, 2.5, 3.5]);
    let mut credit = [cost; 4];
    let ids = [1, 2, 3, 4];
    // The first pair can launch but the second would have no thermal energy.
    gas.cells[3].energy = 0.0;
    let before = gas.cells.clone();
    assert!(launch(&mut gas, &ids, &mut credit, wind, original(), UNITS).is_err());
    assert_eq!(gas.cells, before);
    assert_eq!(credit, [cost; 4]);
}

#[test]
fn a_pair_across_a_periodic_face_uses_the_near_image() {
    let mut gas = row(&[0.5, 1.5, 2.5, 3.5]);
    gas.domain.periodic = [true; 3];
    gas.remesh().unwrap();
    let before = gas.cells.clone();
    let wind = Wind::new(0.1, 2.0).unwrap();
    let cost = wind.event_energy(original(), 3.0 * MASS).unwrap();
    // Neither cell can afford an event without the other.
    let mut credits = [0.6 * cost, 0.0, 0.0, 0.6 * cost];
    let event = launch(
        &mut gas,
        &[1, 2, 3, 4],
        &mut credits,
        wind,
        original(),
        UNITS,
    )
    .unwrap();
    assert_eq!(event.events, 1);
    assert!(gas.cells[0].momentum[0] > before[0].momentum[0]);
    assert!(gas.cells[3].momentum[0] < before[3].momentum[0]);
    assert_eq!(&gas.cells[1..3], &before[1..3]);
}

fn model(loading: f64) -> Wind {
    Wind::new(0.1, loading).unwrap()
}

fn stars(wind: Option<Wind>) -> Stars {
    Stars::with_wind(SEED, 1.0, wind).unwrap()
}

/// A cube with half its mass in clouds. Use a short step and negligible
/// gravity to isolate the supernova, radiation and wind energy ledgers.
fn cube(n: usize, ratio: f64, stars: Stars) -> System {
    let parameters = stars
        .wind()
        .map_or_else(original, |w| w.thermal(original()).unwrap());
    let closure = Closure::new(parameters, stars.threshold()).unwrap();
    let rho = ratio * stars.threshold();
    let density = rho * LENGTH.powi(3) / MASS;
    let heat = 0.5 * (parameters.cloud_energy() + closure.hot_equilibrium(rho)) / 1e6;
    let sites = (0..n.pow(3))
        .map(|i| [i % n, i / n % n, i / (n * n)].map(|k| k as f64 + 0.5))
        .collect();
    let mut gas = Gas::new(
        Domain::cube(n as f64, false),
        GAMMA,
        Motion::Fixed,
        sites,
        |_| Primitive {
            density,
            velocity: [0.0; 3],
            pressure: (GAMMA - 1.0) * density * heat,
            tracers: [0.001, 0.5, 0.0, 0.0],
        },
    )
    .unwrap();
    gas.floor = stars.floor();
    let settings = Settings {
        gravity: 1e-15,
        softening: 0.1,
        opening: 0.5,
        lanes: 8,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 1e-6,
        cell_mass: 0.0,
        largest_volume: 100.0,
    };
    System::new(settings, Some(stars), gas, Vec::new()).unwrap()
}

fn check_budget(system: &System, wind: Wind) {
    let b = system.wind_budget().unwrap();
    close(
        b.credited_j,
        wind.credit(original(), system.ledger.expected * MASS)
            .unwrap(),
    );
    close(b.credited_j, b.pending_j + b.launched.spent_j);
    let credits = system.wind_credits_j().unwrap();
    assert_eq!(credits.len(), system.gas.len());
    assert!(credits.iter().all(|c| *c >= 0.0 && c.is_finite()));
    close(credits.iter().sum(), b.pending_j);
    if b.launched.events > 0 {
        close(
            b.launched.spent_j,
            wind.event_energy(original(), b.launched.launched_kg)
                .unwrap(),
        );
    }
}

#[test]
fn dense_gas_launches_from_smooth_star_formation_and_closes_the_energy_budget() {
    let wind = model(1e7);
    let mut system = cube(4, 10.0, stars(Some(wind)));
    let cooling = Primordial::new(PhotoRates::ZERO, 0.0)
        .unwrap()
        .with_cold_gas()
        .with_hot_gas();
    let thermal = wind.thermal(original()).unwrap();
    let threshold = system.stars.as_ref().unwrap().threshold();
    assert_eq!(threshold, thermal.threshold(&cooling).unwrap());
    assert_ne!(threshold, original().threshold(&cooling).unwrap());
    let start = system.totals();
    close(
        system.sfr_msun_per_year(),
        0.9 * 0.5 * start.gas * 1e10 * 10_f64.sqrt() / 2.1e9,
    );
    system.step(1.0).unwrap();
    let b = system.wind_budget().unwrap();
    assert!(b.launched.events > 0 && b.launched.events <= 32);
    assert!(b.launched.launched_kg > 0.0 && b.pending_j > 0.0);
    assert!(system.ledger.expected > 0.0 && system.ledger.expected != system.ledger.drawn);
    assert_eq!(system.ledger.refused, 0);
    check_budget(&system, wind);
    let end = system.totals();
    close(end.gas + end.bodies, start.gas);
    close(end.metals, start.metals + system.ledger.metals);
    assert!(
        system
            .gas
            .cells
            .iter()
            .all(|q| q.mass > 0.0 && q.thermal() > 0.0)
    );
    assert!(norm(end.momentum) < 1e-10 * end.momenta);
    close(
        end.energy(),
        start.energy() + system.ledger.exchanged + system.gas.added + b.launched.spent_j / ENERGY,
    );
}

#[test]
fn no_stars_or_launch_below_the_recomputed_threshold() {
    let wind = model(1e7);
    let mut system = cube(4, 0.5, stars(Some(wind)));
    assert_eq!(system.sfr_msun_per_year(), 0.0);
    system.step(1.0).unwrap();
    assert_eq!(system.ledger.expected, 0.0);
    assert_eq!(system.ledger.refused, 0);
    assert_eq!(system.wind_budget().unwrap(), Default::default());
}

#[test]
fn a_reserve_can_fund_a_later_step_after_restart() {
    let wind = model(1e6);
    let draws = || Stars::with_wind(SEED, 1e-20, Some(wind)).unwrap();
    let mut system = cube(4, 10.0, draws());
    system.step(1.0).unwrap();
    let first = system.wind_budget().unwrap();
    assert!(first.pending_j > 0.0 && first.launched.events == 0);
    let mut resumed = System::from_bytes(&system.to_bytes(), Some(draws())).unwrap();
    resumed.step(1.0).unwrap();
    let second = resumed.wind_budget().unwrap();
    assert!(second.launched.events > 0);
    assert!(second.launched.spent_j > second.credited_j - first.credited_j);
    check_budget(&resumed, wind);
}

#[test]
fn an_unrepresentable_debit_rejects_the_stellar_transaction() {
    let wind = model(1e300);
    // A very small target forces a particle draw wherever stars form.
    let draws = Stars::with_wind(SEED, 1e-20, Some(wind)).unwrap();
    let mut system = cube(4, 10.0, draws);
    let opening = system.ledger;
    assert!(matches!(system.step(1.0), Err(SystemError::Wind(_))));
    assert_eq!(system.ledger, opening);
    assert!(system.bodies().is_empty());
    assert_eq!(system.wind_budget().unwrap(), Default::default());
}

#[test]
fn reserves_survive_splitting_merging_and_sorting() {
    let wind = model(2.0);
    let mut system = cube(4, 10.0, stars(Some(wind)));
    let wanted = system.gas.cells[0].mass;
    for target in [0.0, 3.0 * wanted, 0.25 * wanted] {
        system.settings.cell_mass = target;
        system.step(1.0).unwrap();
        check_budget(&system, wind);
        let b = system.wind_budget().unwrap();
        assert!(b.pending_j > 0.0 && b.launched.events == 0);
    }
    assert!(system.ledger.split > 0 && system.ledger.merged > 0);
    let by_name = |s: &System| {
        let mut rows = s
            .names
            .iter()
            .copied()
            .zip(s.wind_credits_j().unwrap().iter().copied())
            .collect::<Vec<_>>();
        rows.sort_by_key(|row| row.0);
        rows
    };
    let before = by_name(&system);
    system.sort().unwrap();
    assert_eq!(before, by_name(&system));
}

#[test]
fn disabled_wind_keeps_the_legacy_state_and_restart_format() {
    let mut old = cube(4, 10.0, Stars::new(SEED, 1.0).unwrap());
    let mut off = cube(4, 10.0, stars(None));
    old.step(1.0).unwrap();
    off.step(1.0).unwrap();
    let bytes = old.to_bytes();
    assert_eq!(&bytes[..8], b"galaxy06");
    assert_eq!(
        bytes.len(),
        8 * (43 + 13 * old.gas.len() + 11 * old.bodies().len()) + 32
    );
    assert!(bytes == off.to_bytes());
    assert!(off.wind_budget().is_none() && off.wind_credits_j().is_none());
    assert!(System::from_bytes(&bytes, Some(stars(Some(model(2.0))))).is_err());
}

#[test]
fn a_wind_restart_keeps_the_model_and_ledgers_across_rank_counts() {
    wind_restart(None, b"galaxy07");
}

#[test]
fn a_wind_restart_keeps_the_region_of_small_cells() {
    let finest = Finest {
        radius: 3.0,
        height: 2.0,
        volume: 0.6,
        growth: 0.5,
    };
    wind_restart(Some(finest), b"galaxy09");
}

fn wind_restart(finest: Option<Finest>, version: &[u8; 8]) {
    let wind = model(1e7);
    // More than one 1024-cell partition so both ranks own gas.
    let mut system = cube(11, 10.0, stars(Some(wind)));
    system.finest = finest;
    if finest.is_some() {
        // Cells split for their size, and each half takes its part of the reserve.
        system.settings.cell_mass = system.gas.cells[0].mass;
    }
    system.step(1.0).unwrap();
    assert_eq!(system.ledger.split > 0, finest.is_some());
    let saved = system.to_bytes();
    assert_eq!(&saved[..8], version);
    assert!(system.wind_budget().unwrap().launched.events > 0);
    assert!(System::from_bytes(&saved, None).is_err());
    assert!(System::from_bytes(&saved, Some(stars(None))).is_err());
    assert!(System::from_bytes(&saved, Some(stars(Some(model(2.0))))).is_err());
    let other_seed = Stars::with_wind([8; 32], 1.0, Some(wind)).unwrap();
    assert!(System::from_bytes(&saved, Some(other_seed)).is_err());
    system.step(1.0).unwrap();
    check_budget(&system, wind);
    let expected = system.to_bytes();
    let restart = |_| {
        let mut resumed = System::from_bytes(&saved, Some(stars(Some(wind)))).unwrap();
        assert!(resumed.to_bytes() == saved);
        resumed.step(1.0).unwrap();
        resumed.unite().unwrap();
        resumed.to_bytes()
    };
    assert!(restart(0) == expected);
    for result in local::run(2, restart) {
        assert!(result == expected);
    }
}
