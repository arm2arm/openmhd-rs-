//! Time integration of one gas cell against independent and exact histories.
//! The cases are registered in `benchmarks/g3/one-zone/PROTOCOL.md`.

use galaxy_ism::{
    IsmError,
    closure::{Closure, Parameters},
    constants::density_from_hydrogen,
    cooling::{CoolingModel, Exchange, Primordial},
    photo::PhotoRates,
    source::{Advance, Cell, Interstellar, Regime},
};

const HISTORIES: &str = include_str!("../../../benchmarks/g3/one-zone/reference/histories.csv");
const EVENTS: &str = include_str!("../../../benchmarks/g3/one-zone/reference/events.csv");

fn primordial() -> Primordial {
    Primordial::new(PhotoRates::ZERO, 0.0).unwrap()
}

/// The threshold of the test cases, 1e-3 hydrogen nuclei per cm^3. It is not a physical one.
fn closure() -> Closure {
    Closure::new(Parameters::default(), density_from_hydrogen(1e-3)).unwrap()
}

/// One kilogram of gas.
fn cell(hydrogen: f64, cold: f64, hot_temperature: f64) -> Cell {
    let density = density_from_hydrogen(hydrogen);
    let hot = primordial()
        .energy((1.0 - cold) * density, hot_temperature)
        .unwrap();
    let cloud = Parameters::default().cloud_energy();
    Cell {
        gas: 1.0,
        cold,
        thermal: cold * cloud + (1.0 - cold) * hot,
        metals: 1e-3,
        volume: 1.0 / density,
    }
}

/// Cooling with a made-up law and the true relation of energy and temperature.
struct Heated(Primordial);

impl CoolingModel for Heated {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        let p = Parameters::default();
        Ok(Exchange {
            cooling: 0.0,
            heating: density * p.supernova_energy() / p.formation_time,
            temperature: self.0.temperature(density, energy)?,
        })
    }
    fn energy(&self, density: f64, temperature: f64) -> Result<f64, IsmError> {
        self.0.energy(density, temperature)
    }
}

/// `du/dt = -(u - rest) / time - loss / time`, with `T = 1e6 K u / u_SN`.
struct Law {
    rest: f64,
    loss: f64,
    time: f64,
}

impl CoolingModel for Law {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        let temperature = energy / Parameters::default().supernova_energy() * 1e6;
        if !(1e3..=1e8).contains(&temperature) {
            return Err(IsmError::OutsideRateDomain { density, energy });
        }
        let net = density * (energy - self.rest + self.loss) / self.time;
        Ok(Exchange {
            cooling: net.max(0.0),
            heating: (-net).max(0.0),
            temperature,
        })
    }
    fn energy(&self, _: f64, temperature: f64) -> Result<f64, IsmError> {
        Ok(temperature / 1e6 * Parameters::default().supernova_energy())
    }
}

struct Constant(f64);

impl CoolingModel for Constant {
    fn exchange(&self, density: f64, energy: f64) -> Result<Exchange, IsmError> {
        let temperature = energy / Parameters::default().supernova_energy() * 1e6;
        Ok(Exchange {
            cooling: density * self.0,
            heating: 0.0,
            temperature,
        })
    }
    fn energy(&self, _: f64, temperature: f64) -> Result<f64, IsmError> {
        Ok(temperature / 1e6 * Parameters::default().supernova_energy())
    }
}

/// Checks the conservation of mass, metals and energy over one call.
fn check_ledgers(before: &Cell, result: &Advance) {
    let p = Parameters::default();
    let (after, t) = (&result.cell, &result.transfers);
    let locked: f64 = result.stars.iter().map(|star| star.mass).sum();
    let star_metals: f64 = result.stars.iter().map(|star| star.metals).sum();
    let energy = before.gas * p.supernova_energy();
    let close = |value: f64, scale: f64| {
        assert!(
            value.abs() <= 1e-10 * scale,
            "ledger {value:e} of {scale:e}"
        );
    };
    close(after.gas + locked - before.gas, before.gas);
    close(locked - (1.0 - p.returned_fraction) * t.formed, before.gas);
    close(
        after.metals + star_metals - before.metals - p.metal_yield * locked,
        before.metals,
    );
    let supernovae = p.returned_fraction * p.supernova_energy() * t.formed;
    close(
        after.thermal + locked * p.cloud_energy() - before.thermal - supernovae + t.cooled
            - t.heated,
        energy,
    );
    // Steps without clouds form no stars, so there can be fewer packets than steps.
    assert_eq!(result.stars.is_empty(), t.formed == 0.0);
    assert!(result.stars.len() <= result.steps);
    assert!(
        result
            .stars
            .iter()
            .all(|star| star.interval[0] < star.interval[1])
    );
    for pair in result.stars.windows(2) {
        assert!(pair[0].interval[1] <= pair[1].interval[0]);
    }
}

/// The errors in short scientific notation.
fn list(errors: &[f64]) -> String {
    errors
        .iter()
        .map(|error| format!("{error:.1e}"))
        .collect::<Vec<_>>()
        .join(" ")
}

/// Order of accuracy from the three finest errors.
fn order(errors: &[f64]) -> f64 {
    let n = errors.len();
    (errors[n - 3] / errors[n - 1]).log2() / 2.0
}

fn reference(case: &str) -> Vec<[f64; 5]> {
    HISTORIES
        .lines()
        .filter_map(|line| line.strip_prefix(case)?.strip_prefix(','))
        .map(|line| {
            let mut fields = line.split(',').map(|field| field.parse().unwrap());
            std::array::from_fn(|_| fields.next().unwrap())
        })
        .collect()
}

/// Integrates one case with 16 to 256 equal steps and returns the largest error of each.
fn ladder<C: CoolingModel>(case: &str, cooling: &C, start: Cell) -> Vec<f64> {
    let rows = reference(case);
    let model = Interstellar {
        closure: closure(),
        cooling,
    };
    let p = Parameters::default();
    let last_stars = rows[32][4].max(1e-8);
    let mut errors = Vec::new();
    for level in 0..5 {
        let steps = 16_u32 << level;
        let dt = rows[32][0] / f64::from(steps);
        let (mut now, mut stars, mut worst) = (start, 0.0, [0.0_f64; 5]);
        for step in 0..steps {
            let result = model.advance(&now, f64::from(step) * dt, dt).unwrap();
            check_ledgers(&now, &result);
            assert_eq!(
                (result.steps, result.refused),
                (1, 0),
                "{case} {level} {step}"
            );
            now = result.cell;
            stars += result.stars.iter().map(|star| star.mass).sum::<f64>();
            if (step + 1) * 32 % steps == 0 {
                let row = &rows[usize::try_from((step + 1) * 32 / steps).unwrap()];
                let hot = row[2] - row[1];
                let energy = 1e-8 * p.supernova_energy();
                for (slot, error) in worst.iter_mut().zip([
                    (now.cold - row[1]) / start.cold.max(row[1]),
                    (now.hot() - hot) / start.hot().max(hot),
                    (now.gas - row[2]) / start.gas,
                    (now.thermal - row[3]) / start.thermal.max(row[3]).max(energy),
                    (stars - row[4]) / last_stars,
                ]) {
                    *slot = slot.max(error.abs());
                }
            }
        }
        errors.push(worst.into_iter().fold(0.0, f64::max));
    }
    println!(
        "{case}: errors {} order {:.3}",
        list(&errors),
        order(&errors)
    );
    errors
}

#[test]
fn condensing_gas_converges_to_the_reference() {
    let errors = ladder("O02", &primordial(), cell(1.0, 0.5, 3e5));
    assert!(errors[4] <= 1e-3 && order(&errors) >= 0.9, "{errors:?}");
}

#[test]
fn clouds_in_cooler_gas_converge_to_the_reference() {
    let errors = ladder("O03", &primordial(), cell(0.1, 0.2, 2e4));
    assert!(errors[4] <= 1e-3 && order(&errors) >= 0.9, "{errors:?}");
}

#[test]
fn clouds_in_heated_gas_converge_to_the_reference() {
    let errors = ladder("O04", &Heated(primordial()), cell(0.1, 0.2, 2e4));
    assert!(errors[4] <= 1e-3 && order(&errors) >= 0.9, "{errors:?}");
}

#[test]
fn hot_gas_relaxes_at_the_published_rate() {
    // The masses are held fixed here, as Eq. (12) assumes.
    let cooling = Constant(0.0);
    let p = Parameters::default();
    let model = Interstellar {
        closure: closure(),
        cooling: &cooling,
    };
    let density = closure().threshold();
    let (cloud, rest) = (p.cloud_energy(), closure().hot_equilibrium(density));
    let start = cloud + 2.0 * (rest - cloud);
    let time = closure().relaxation_time(density, 0.5);
    let mut errors = Vec::new();
    for level in 0..5 {
        let steps = 32 << level;
        let dt = 2.0 * time / f64::from(steps);
        let (mut hot, mut worst) = (start, 0.0_f64);
        for step in 1..=steps {
            // Backward Euler with the rates of the production code.
            let rate = |hot: f64| {
                let gas = Cell {
                    gas: 1.0,
                    cold: 0.5,
                    thermal: 0.5 * cloud + 0.5 * hot,
                    metals: 0.0,
                    volume: 1.0 / density,
                };
                let [gas_rate, cold, thermal] = model.rates(&gas, Regime::Condensing).unwrap();
                ((thermal - cold * cloud) - (gas_rate - cold) * hot) / 0.5
            };
            let slope = (rate(1.1 * start) - rate(start)) / (0.1 * start);
            let next = (hot + dt * (rate(start) - slope * start)) / (1.0 - dt * slope);
            assert!((next - hot - dt * rate(next)).abs() < 1e-11 * start);
            hot = next;
            let exact = rest + (start - rest) * (-f64::from(step) * dt / time).exp();
            worst = worst.max((hot - exact).abs() / (start - rest));
        }
        errors.push(worst);
    }
    println!("O01: errors {} order {:.3}", list(&errors), order(&errors));
    assert!(errors[4] <= 1e-3 && order(&errors) >= 0.9, "{errors:?}");
}

#[test]
fn stars_stop_forming_below_the_threshold() {
    let event: f64 = EVENTS
        .lines()
        .find_map(|line| line.strip_prefix("O06,")?.split(',').next()?.parse().ok())
        .unwrap();
    let cooling = primordial();
    let model = Interstellar {
        closure: closure(),
        cooling: &cooling,
    };
    let start = cell((1.0 + 1e-6) * 1e-3, 0.9, 3e5);
    let first = Parameters::default().formation_time / f64::from(1 << 22);
    let mut errors = Vec::new();
    for level in 0..5 {
        let steps = 16 << level;
        let dt = 16.0 * first / f64::from(steps);
        let (mut now, mut seen, mut stars) = (start, Vec::new(), 0.0);
        for step in 0..steps {
            let result = model.advance(&now, f64::from(step) * dt, dt).unwrap();
            check_ledgers(&now, &result);
            stars += result.stars.iter().map(|star| star.mass).sum::<f64>();
            seen.extend(result.events);
            now = result.cell;
        }
        assert_eq!(now.cold, 0.0);
        assert!(now.density() <= closure().threshold());
        assert!((stars / 1e-6 - 1.0).abs() < 1e-3, "{stars}");
        assert_eq!(seen.len(), 1, "{seen:?}");
        assert_eq!(seen[0].1, Regime::Ordinary);
        errors.push((seen[0].0 - event).abs() / first);
    }
    println!("O06: event time errors {} of the first step", list(&errors));
    assert!(errors[4] <= 1e-3, "{errors:?}");
}

/// Follows ordinary gas with a made-up law and compares with an exact history.
fn follow(
    cooling: &impl CoolingModel,
    temperature: f64,
    dt: f64,
    steps: u32,
    exact: impl Fn(f64) -> f64,
) -> f64 {
    let model = Interstellar {
        closure: closure(),
        cooling,
    };
    let unit = Parameters::default().supernova_energy();
    let start = temperature / 1e6 * unit;
    let mut now = Cell {
        gas: 1.0,
        cold: 0.0,
        thermal: start,
        metals: 1e-3,
        volume: 1.0 / density_from_hydrogen(1e-6),
    };
    let mut worst = 0.0_f64;
    for step in 0..steps {
        let result = model.advance(&now, f64::from(step) * dt, dt).unwrap();
        check_ledgers(&now, &result);
        now = result.cell;
        let expected = exact(f64::from(step + 1) * dt);
        worst = worst.max((now.thermal - expected).abs() / start.max(expected));
    }
    worst
}

#[test]
fn constant_and_exponential_cooling_match_exact_solutions() {
    let p = Parameters::default();
    let (unit, time) = (p.supernova_energy(), p.formation_time / f64::from(1 << 20));
    let mut errors = Vec::new();
    for level in 0..5 {
        let steps = 8_u32 << level;
        let dt = 0.5 * time / f64::from(steps);
        let constant = Constant(unit / time);
        let linear = follow(&constant, 1e6, dt, steps, |t| unit * (1.0 - t / time));
        assert!(linear < 1e-10, "{linear}");
        let law = Law {
            rest: 0.0,
            loss: 0.0,
            time,
        };
        let factor = |t: f64| (1.0 + dt / time).powf(-t / dt);
        let discrete = follow(&law, 1e6, dt, 4 * steps, |t| unit * factor(t));
        assert!(discrete < 1e-10, "{discrete}");
        errors.push(follow(&law, 1e6, dt, 4 * steps, |t| {
            unit * (-t / time).exp()
        }));
    }
    println!("L01: errors {} order {:.3}", list(&errors), order(&errors));
    assert!(errors[4] <= 1e-3 && order(&errors) >= 0.9, "{errors:?}");
}

#[test]
fn gas_approaches_a_thermal_equilibrium_without_crossing_it() {
    let p = Parameters::default();
    let (unit, time) = (p.supernova_energy(), p.formation_time / f64::from(1 << 20));
    for (name, temperature, levels) in [("cooling", 1e6, 5), ("heating", 1e4, 6)] {
        let (start, rest) = (temperature / 1e6 * unit, 0.1 * unit);
        let law = Law {
            rest,
            loss: 0.0,
            time,
        };
        let mut errors = Vec::new();
        for level in 0..levels {
            let steps = 32_u32 << level;
            let dt = 2.0 * time / f64::from(steps);
            let exact = |t: f64| rest + (start - rest) * (-t / time).exp();
            errors.push(follow(&law, temperature, dt, steps, exact));
        }
        println!(
            "L02 {name}: errors {} order {:.3}",
            list(&errors),
            order(&errors)
        );
        assert!(
            errors[levels - 1] <= 1e-3 && order(&errors) >= 0.9,
            "{errors:?}"
        );
        // One long call must divide its steps and stay on its side.
        let model = Interstellar {
            closure: closure(),
            cooling: &law,
        };
        let gas = Cell {
            gas: 1.0,
            cold: 0.0,
            thermal: start,
            metals: 0.0,
            volume: 1e30,
        };
        let result = model.advance(&gas, 0.0, 8.0 * time).unwrap();
        assert!(result.refused > 0 && result.steps > 1);
        assert!((result.cell.thermal - rest) * (start - rest) > 0.0);
    }
}

#[test]
fn a_refused_step_reports_an_error_and_keeps_the_input() {
    let cooling = primordial();
    let model = Interstellar {
        closure: closure(),
        cooling: &cooling,
    };
    let good = cell(1.0, 0.5, 3e5);
    for bad in [
        Cell { gas: 0.0, ..good },
        Cell { cold: 1.0, ..good },
        Cell { cold: -0.1, ..good },
        Cell {
            thermal: f64::NAN,
            ..good
        },
        Cell {
            thermal: 1.0,
            ..good
        },
        Cell {
            volume: 0.0,
            ..good
        },
    ] {
        assert!(matches!(
            model.advance(&bad, 0.0, 1.0),
            Err(IsmError::InvalidInput(_))
        ));
    }
    assert!(model.advance(&good, 0.0, -1.0).is_err());
    let rich = Cell {
        metals: 0.03,
        ..good
    };
    assert!(matches!(
        model.advance(&rich, 0.0, 1e9),
        Err(IsmError::TracerRange(_))
    ));
    let still = model.advance(&good, 5.0, 0.0).unwrap();
    assert_eq!((still.cell, still.steps), (good, 0));
}

#[test]
fn cooling_gas_forms_clouds_and_settles_at_the_equilibrium() {
    let cooling = primordial();
    let p = Parameters::default();
    let threshold = p.threshold(&cooling).unwrap();
    let closure = Closure::new(p, threshold).unwrap();
    let model = Interstellar {
        closure,
        cooling: &cooling,
    };
    let density = 10.0 * threshold;
    let hot = cooling.energy(density, 1e6).unwrap();
    let start = Cell {
        gas: 1.0,
        cold: 0.0,
        thermal: hot,
        metals: 1e-3,
        volume: 1.0 / density,
    };
    let year = 365.25 * 86_400.0;
    let (mut now, mut time, mut events) = (start, 0.0, Vec::new());
    for _ in 0..100 {
        let result = model.advance(&now, time, 1e6 * year).unwrap();
        check_ledgers(&now, &result);
        now = result.cell;
        time += 1e6 * year;
        events.extend(result.events);
    }
    assert_eq!(events[0].1, Regime::Condensing, "{events:?}");
    let equilibrium = closure.equilibrium(now.density(), &cooling).unwrap();
    let ratio = now.thermal / now.gas / equilibrium.energy;
    println!(
        "100 million years: {:.3} of the gas in stars, energy {ratio:.4} of the equilibrium, {} events",
        1.0 - now.gas,
        events.len()
    );
    assert!((ratio - 1.0).abs() < 0.05, "{ratio}");
    assert!((now.cold / now.gas / equilibrium.cold_fraction - 1.0).abs() < 0.05);
    let rate = closure.star_formation_rate(now.density(), now.cold / now.gas);
    assert!(rate > 0.0);
}

#[test]
fn dense_gas_with_a_trace_of_clouds_enters_the_two_phase_state_again() {
    let cooling = primordial();
    let model = Interstellar {
        closure: closure(),
        cooling: &cooling,
    };
    let stalled = |hydrogen, cold, hot| model.stalled(&cell(hydrogen, cold, hot)).unwrap();
    assert!(stalled(1e-2, 0.01, 2e4));
    // Without clouds, below the threshold, or with hot gas that can condense.
    assert!(!stalled(1e-2, 0.0, 2e4));
    assert!(!stalled(5e-4, 0.01, 2e4));
    assert!(!stalled(1e-2, 0.5, 5e5));

    let trapped = cell(1e-2, 0.01, 2e4);
    let mixed = Cell {
        cold: 0.0,
        ..trapped
    };
    let duration = 1e14;
    let clouds = |cell: &Cell| {
        let end = model.advance(cell, 0.0, duration).unwrap().cell;
        end.cold / end.gas
    };
    assert!(clouds(&trapped) < 0.02);
    assert!(clouds(&mixed) > 0.5);
}
