//! Random star particles and gas below 1,000 K: Amendment 1 of
//! `benchmarks/g3/one-zone/PROTOCOL.md`.

use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    constants::density_from_hydrogen,
    cooling::{CoolingModel, Primordial},
    photo::PhotoRates,
    source::{Cell, Interstellar},
    stars::{RandomStars, uniform},
};
use galaxy_types::{CellId, EntityId};

const MEGAYEAR: f64 = 1e6 * 365.25 * 86_400.0;

fn id(namespace: u64, counter: u64) -> CellId {
    CellId::new(EntityId::new(namespace, counter))
}

#[test]
fn random_numbers_equal_those_of_another_program() {
    // From Python's hashlib, times 2^53.
    for (seed, cell, step, draw, expected) in [
        (0, id(0, 0), 0, 0, 1_478_410_023_727_277_u64),
        (7, id(1, 2), 3, 4, 3_900_503_446_460_259),
        (
            255,
            id(u64::MAX, 5),
            (1 << 64) + 9,
            1,
            5_832_088_120_917_147,
        ),
    ] {
        let value = uniform(&[seed; 32], cell, step, draw);
        assert_eq!(value, expected as f64 / (1_u64 << 53) as f64);
    }
}

#[test]
fn drawn_mass_has_the_planned_mean_and_variance() {
    let trials = 1_000_000_u32;
    for probability in [0.01, 0.1] {
        let rules = RandomStars::new([3; 32], 0.25).unwrap();
        let (mass, planned) = rules.plan(1.0, 0.25 * probability);
        assert_eq!((mass, planned), (0.25, probability));
        let hits = (0..trials)
            .filter(|step| uniform(&[3; 32], id(1, 1), u128::from(*step), 0) < planned)
            .count() as f64;
        let n = f64::from(trials);
        let spread = (n * probability * (1.0 - probability)).sqrt();
        println!(
            "p {probability}: {hits} draws, {:.2} errors",
            (hits / n - probability) * n / spread
        );
        assert!((hits - n * probability).abs() <= 5.0 * spread);
        let mean = hits / n;
        let variance = mean * (1.0 - mean) / (probability * (1.0 - probability));
        assert!((variance - 1.0).abs() < 0.02);
    }
}

#[test]
fn particles_never_need_a_probability_above_one() {
    let rules = RandomStars::new([0; 32], 0.25).unwrap();
    assert_eq!(rules.plan(1.0, 0.25), (0.25, 1.0));
    assert_eq!(rules.plan(1.0, 0.4), (0.4, 1.0));
    let (mass, probability) = rules.plan(0.1, 0.01);
    assert_eq!(mass, 0.05);
    assert!((probability - 0.2).abs() < 1e-15);
    assert!(RandomStars::new([0; 32], 0.0).is_err());
}

/// Gas, stars formed and metals of one cell after 100 million years.
fn evolve<C: CoolingModel>(
    model: &Interstellar<'_, C>,
    start: Cell,
    target: f64,
    counter: u64,
) -> (Cell, f64) {
    let rules = RandomStars::new([11; 32], target).unwrap();
    let (mut cell, mut stars) = (start, 0.0);
    for step in 0..100_u32 {
        let time = f64::from(step) * MEGAYEAR;
        let result = rules
            .advance(
                model,
                &cell,
                id(1, counter),
                u128::from(step),
                time,
                MEGAYEAR,
            )
            .unwrap();
        let (mass, metals) = result
            .star
            .map_or((0.0, 0.0), |star| (star.mass, star.metals));
        let new_metals = model.closure.parameters().metal_yield * result.expected;
        assert!((result.cell.gas + mass - cell.gas).abs() <= 1e-10 * start.gas);
        let balance = result.cell.metals + metals - cell.metals - new_metals;
        assert!(balance.abs() <= 1e-10 * start.metals);
        if result.star.is_some() && result.smooth.cell.cold > 0.0 {
            // Drawing a particle keeps the phases as they were.
            let before = (result.smooth.cell.cold + result.expected)
                / (result.smooth.cell.gas + result.expected);
            assert!((result.cell.cold / result.cell.gas - before).abs() < 1e-12);
        }
        cell = result.cell;
        stars += mass;
    }
    (cell, stars)
}

#[test]
fn many_cells_form_the_stars_of_the_smooth_solution() {
    let gas = Primordial::new(PhotoRates::ZERO, 0.0).unwrap();
    let p = Parameters {
        threshold_gas: ThresholdGas::Ionized,
        ..Parameters::default()
    };
    let closure = Closure::new(p, p.threshold(&gas).unwrap()).unwrap();
    let model = Interstellar {
        closure,
        cooling: &gas,
    };
    let density = 10.0 * closure.threshold();
    let state = closure.equilibrium(density, &gas).unwrap();
    let start = Cell {
        gas: 1.0,
        cold: state.cold_fraction,
        thermal: state.energy,
        metals: 1e-3,
        volume: 1.0 / density,
    };
    let mut smooth = start;
    for step in 0..100_u32 {
        smooth = model
            .advance(&smooth, f64::from(step) * MEGAYEAR, MEGAYEAR)
            .unwrap()
            .cell;
    }
    let expected = start.gas - smooth.gas;
    let count = 256_u64;
    let mut last = f64::INFINITY;
    for target in [0.5, 0.25, 0.125] {
        let results: Vec<_> = (0..count)
            .map(|cell| evolve(&model, start, target, cell))
            .collect();
        let backwards: Vec<_> = (0..count)
            .rev()
            .map(|cell| evolve(&model, start, target, cell))
            .collect();
        assert!(results.iter().eq(backwards.iter().rev()), "order of cells");
        let mean = results.iter().map(|result| result.1).sum::<f64>() / count as f64;
        let variance = results
            .iter()
            .map(|result| (result.1 - mean).powi(2))
            .sum::<f64>()
            / (count - 1) as f64;
        let error = (variance / count as f64).sqrt();
        println!(
            "particle mass {target}: stars {mean:.4} +- {error:.4}, smooth {expected:.4}, \
             variance {variance:.2e}"
        );
        assert!((mean - expected).abs() <= 5.0 * error + 0.01 * expected);
        assert!(variance < last);
        last = variance;
    }
}

#[test]
fn cold_gas_uses_the_same_rates_without_collisions() {
    let synthetic = PhotoRates {
        ionization: [4e-14, 2e-14, 1e-17],
        heating: [3e-25, 2e-25, 1e-27],
    };
    for photo in [PhotoRates::ZERO, synthetic] {
        let usual = Primordial::new(photo, 0.0).unwrap();
        let cold = usual.with_cold_gas();
        for hydrogen in [1e-8, 1e-6, 1e-3, 1.0, 1e2] {
            let density = density_from_hydrogen(hydrogen);
            let mut last = 0.0;
            for index in 0..=2560 {
                let temperature = 10.0_f64
                    .powf(-2.0 + f64::from(index) / 256.0)
                    .clamp(1e-2, 1e8);
                let state = cold.evaluate(density, temperature).unwrap();
                assert!(state.energy > last, "{hydrogen} {temperature}");
                last = state.energy;
                let back = cold.temperature(density, state.energy).unwrap();
                assert!((back / temperature - 1.0).abs() <= 1e-10);
                assert!(state.exchange().cooling.is_finite());
                if temperature < 1e3 {
                    assert!(usual.evaluate(density, temperature).is_err());
                    assert!(usual.temperature(density, 0.4 * state.energy).is_err());
                } else {
                    let same = usual.evaluate(density, temperature).unwrap();
                    assert_eq!(same.energy, state.energy);
                    assert_eq!(same.exchange(), state.exchange());
                }
            }
        }
        assert!(cold.evaluate(1e-24, 0.009).is_err());
    }
    let neutral = Primordial::new(PhotoRates::ZERO, 20.0)
        .unwrap()
        .with_cold_gas();
    let exchange = neutral
        .evaluate(density_from_hydrogen(1e-3), 10.0)
        .unwrap()
        .exchange();
    assert_eq!((exchange.cooling, exchange.heating), (0.0, 0.0));
}

#[test]
fn hot_gas_continues_the_free_free_emission() {
    let usual = Primordial::new(PhotoRates::ZERO, 0.0).unwrap();
    let hot = usual.with_hot_gas();
    let density = 1e-22;
    // Nothing changes up to 10⁸ K, and the rates have no jump there.
    for temperature in [1e4, 3e6, 4.7e7, 1e8] {
        let [a, b] = [usual, hot].map(|model| model.evaluate(density, temperature).unwrap());
        assert_eq!((a.exchange(), a.energy), (b.exchange(), b.energy));
        let [a, b] = [usual, hot].map(|model| model.temperature(density, a.energy * 0.999));
        assert_eq!(a, b);
    }
    let cooling = |t: f64| hot.evaluate(density, t).unwrap().exchange().cooling;
    assert!((cooling(1e8 * (1.0 + 1e-9)) / cooling(1e8) - 1.0).abs() < 1e-8);
    for temperature in [1.001e8, 1e9, 1e10] {
        let state = hot.evaluate(density, temperature).unwrap();
        let back = hot.temperature(density, state.energy).unwrap();
        assert!((back / temperature - 1.0).abs() < 1e-9);
        assert!(usual.evaluate(density, temperature).is_err());
        assert!(usual.temperature(density, state.energy).is_err());
        // Rybicki & Lightman (1979), Eq. (5.15b) and (5.25) with a Gaunt factor of 1.1 to 1.2.
        let s = state.species;
        let charge = s.electrons * (s.hii + s.heii + 4.0 * s.heiii);
        let emission = 0.1 * 1.4e-27 * temperature.sqrt() * charge * (1.0 + 4.4e-10 * temperature);
        let gaunt = state.exchange().cooling / emission;
        println!("{temperature:e} K: Gaunt factor {gaunt:.3}");
        assert!((1.05..=1.25).contains(&gaunt));
    }
    let hottest = hot.evaluate(density, 1e10).unwrap().energy;
    assert!(hot.temperature(density, hottest * 1.001).is_err());
}
