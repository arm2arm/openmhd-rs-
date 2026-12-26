//! SI source and pair checks for experimental kinetic stellar feedback.

use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    constants::{GAMMA, GIGAYEAR, hydrogen_per_cm3},
    cooling::{CoolingModel, Primordial},
    photo::PhotoRates,
    source::{Cell, Interstellar, Regime},
    stars::RandomStars,
    wind::{Wind, impulse},
};
use galaxy_types::{CellId, EntityId};

fn close(value: f64, expected: f64) {
    assert!(
        (value - expected).abs() <= 1e-12 * expected.abs(),
        "{value:e} vs {expected:e}"
    );
}

fn galaxy() -> (Parameters, Primordial) {
    let p = Parameters {
        threshold_gas: ThresholdGas::Ionized,
        largest_metal_fraction: 1.0,
        ..Parameters::default()
    };
    let cooling = Primordial::new(PhotoRates::ZERO, 0.0)
        .unwrap()
        .with_cold_gas()
        .with_hot_gas();
    (p, cooling)
}

#[test]
fn mass_loading() {
    let original = Parameters {
        returned_fraction: 0.2,
        supernova_temperature: 1.2e8,
        ..Parameters::default()
    };
    let specific = 0.2 * original.supernova_energy() / 0.8;
    for (fraction, loading) in [(0.125, 0.75), (0.4, 3.0)] {
        let wind = Wind::new(fraction, loading).unwrap();
        let thermal = wind.thermal(original).unwrap();
        close(
            thermal.supernova_energy_per_star(),
            (1.0 - fraction) * specific,
        );
        for locked in [1.0e-12, 1.0, 2.0e35] {
            let credit = wind.credit(original, locked).unwrap();
            close(credit, fraction * specific * locked);
            close(
                wind.event_energy(original, loading * locked).unwrap(),
                credit,
            );
        }
    }
}

#[test]
fn reduced_pressure_curve() {
    let (original, cooling) = galaxy();
    let old_threshold = original.threshold(&cooling).unwrap();
    for fraction in [0.1, 0.25, 0.5] {
        let wind = Wind::new(fraction, 2.0).unwrap();
        let p = wind.thermal(original).unwrap();
        assert_eq!(
            p,
            Parameters {
                supernova_temperature: (1.0 - fraction) * 1.0e8,
                ..original
            }
        );
        let threshold = p.threshold(&cooling).unwrap();
        assert_ne!(threshold, old_threshold);
        let closure = Closure::new(p, threshold).unwrap();
        let onset = closure.equilibrium(threshold, &cooling).unwrap();
        assert!((onset.energy / p.threshold_energy() - 1.0).abs() <= 1e-8);
        println!(
            "f={fraction}, threshold={:e} H/cm³, original={:e} H/cm³",
            hydrogen_per_cm3(threshold),
            hydrogen_per_cm3(old_threshold)
        );
        let mut last_pressure = 0.0;
        for ratio in [1.0, 2.0, 10.0, 100.0, 1000.0] {
            let density = ratio * threshold;
            let e = closure.equilibrium(density, &cooling).unwrap();
            let hot = 1.0 - e.cold_fraction;
            assert!(hot > 0.0 && hot < 1.0);
            let hot_energy = p.cloud_energy()
                + (1.0 - fraction) * original.supernova_energy()
                    / (1.0 + original.evaporation * ratio.powf(-0.8));
            close(e.hot_energy, hot_energy);
            let energy = hot * hot_energy + e.cold_fraction * p.cloud_energy();
            close(e.pressure, (GAMMA - 1.0) * density * energy);
            assert!(e.pressure > last_pressure);
            last_pressure = e.pressure;
            let loss = cooling.exchange(hot * density, e.hot_energy).unwrap();
            let gain = p.supernova_gain() * e.cold_fraction * density / e.formation_time;
            let rounding = 4.0 * f64::EPSILON / hot;
            assert!((loss.net() - gain).abs() <= (1e-12 + rounding) * gain);
        }
    }
}

#[test]
fn condensation_guard() {
    let (original, cooling) = galaxy();
    let p = Wind::new(0.25, 2.0).unwrap().thermal(original).unwrap();
    let closure = Closure::new(p, p.threshold(&cooling).unwrap()).unwrap();
    let model = Interstellar {
        closure,
        cooling: &cooling,
    };
    // Pressure continuity alone does not permit new clouds below 10⁵ K.
    for (ratio, regime) in [(1.01, Regime::Ordinary), (10.0, Regime::Entry)] {
        let density = ratio * closure.threshold();
        let e = closure.equilibrium(density, &cooling).unwrap();
        let cell = Cell {
            gas: 1.0,
            cold: 0.0,
            thermal: 0.99 * e.energy,
            volume: 1.0 / density,
            metals: 0.0,
        };
        assert_eq!(model.regime(&cell).unwrap(), regime);
    }
}

fn kick(m: [f64; 2], v: [[f64; 3]; 2], j: [f64; 3]) -> [[f64; 3]; 2] {
    [
        std::array::from_fn(|k| v[0][k] - j[k] / m[0]),
        std::array::from_fn(|k| v[1][k] + j[k] / m[1]),
    ]
}

fn kinetic(m: [f64; 2], v: [[f64; 3]; 2]) -> f64 {
    (0..2)
        .map(|i| 0.5 * m[i] * v[i].iter().map(|x| x * x).sum::<f64>())
        .sum()
}

#[test]
fn quiet_source() {
    let (original, cooling) = galaxy();
    let wind = Wind::new(0.25, 2.0).unwrap();
    let [base, reduced] = [original, wind.thermal(original).unwrap()].map(|p| Interstellar {
        closure: Closure::new(p, p.threshold(&cooling).unwrap()).unwrap(),
        cooling: &cooling,
    });
    let density = 0.1 * base.closure.threshold().min(reduced.closure.threshold());
    let initial = Cell {
        gas: 1.0,
        cold: 0.0,
        thermal: cooling.energy(density, 1.0e6).unwrap(),
        volume: 1.0 / density,
        metals: 0.0,
    };
    let dt = 1e-4 * GIGAYEAR;
    let result = reduced.advance(&initial, 0.0, dt).unwrap();
    assert_eq!(result, base.advance(&initial, 0.0, dt).unwrap());
    assert!(result.stars.is_empty() && result.transfers.cooled > 0.0);
    let credit = wind
        .credit(original, result.stars.iter().map(|s| s.mass).sum())
        .unwrap();
    let m = [result.cell.gas, 0.5];
    let v = [[1.0e5, 0.0, 0.0], [-1.0e5, 0.0, 0.0]];
    let j = impulse(m, v, [1.0e19, 0.0, 0.0], credit).unwrap();
    assert_eq!(kick(m, v, j), v);
}

#[test]
fn smooth_source_budget() {
    let (original, cooling) = galaxy();
    let wind = Wind::new(0.25, 2.0).unwrap();
    assert_eq!((wind.fraction(), wind.loading()), (0.25, 2.0));
    assert_eq!(wind.credit(original, 0.0), Ok(0.0));
    let p = wind.thermal(original).unwrap();
    let closure = Closure::new(p, p.threshold(&cooling).unwrap()).unwrap();
    let model = Interstellar {
        closure,
        cooling: &cooling,
    };
    let density = 10.0 * closure.threshold();
    let e = closure.equilibrium(density, &cooling).unwrap();
    let initial = Cell {
        gas: 1.0,
        cold: e.cold_fraction,
        thermal: e.energy,
        volume: 1.0 / density,
        metals: 0.001,
    };
    let dt = 1e-4 * GIGAYEAR;
    let smooth = model.advance(&initial, 0.0, dt).unwrap();
    let t = smooth.transfers;
    let locked = (1.0 - original.returned_fraction) * t.formed;
    assert!(locked > 0.0 && t.cooled > 0.0 && t.evaporated > 0.0);
    close(smooth.cell.gas + locked, initial.gas);
    let total = original.returned_fraction * original.supernova_energy() * t.formed;
    let heat = smooth.cell.thermal - initial.thermal + t.cooled - t.heated
        + locked * original.cloud_energy();
    let earned = wind.credit(original, locked).unwrap();
    close(heat, 0.75 * total);
    close(earned, 0.25 * total);
    close(heat + earned, total);

    // The same reproducible draw misses a large target and takes a smaller
    // particle whose mass differs from the smooth expectation.
    let id = CellId::new(EntityId::new(0, 0));
    for (target, hit) in [(0.5, false), (3.0 * locked, true)] {
        let draws = RandomStars::new([0; 32], target).unwrap();
        let out = draws.advance(&model, &initial, id, 0, 0.0, dt).unwrap();
        assert_eq!(out.star.is_some(), hit);
        close(out.expected, locked);
        close(wind.credit(original, out.expected).unwrap(), earned);
        let star = out.star.map_or((0.0, 0.0), |s| (s.mass, s.thermal));
        assert_ne!(star.0, out.expected);
        close(out.cell.gas + star.0, initial.gas);
        let heat_draw = out.cell.thermal + star.1 - initial.thermal + t.cooled - t.heated;
        close(heat_draw + earned, total);
    }

    // The source cell and a neighbour have just enough saved and new credit
    // for one event. Count only the change in the unspent balance.
    let masses = [smooth.cell.gas, 0.5];
    let pair = masses.iter().sum();
    let cost = wind.event_energy(original, pair).unwrap();
    close(
        cost,
        pair * 0.25 * original.supernova_energy_per_star() / 2.0,
    );
    let opening = cost - 0.5 * earned;
    let closing = opening + earned - cost;
    assert!(opening > 0.0 && opening < cost && closing > 0.0 && closing < cost);
    let v = [[1.0e5, 0.0, 0.0], [-1.0e5, 2.0e5, 0.0]];
    let j = impulse(masses, v, [3.0e19, 0.0, 0.0], cost).unwrap();
    let work = kinetic(masses, kick(masses, v, j)) - kinetic(masses, v);
    close(work, cost);
    let residual = heat + (closing - opening + work) - total;
    println!(
        "locked={locked:e} kg, SN={total:e} J, heat={heat:e} J, credit={earned:e} J, \
         work={work:e} J, remaining={closing:e} J, residual/SN={:e}",
        residual / total
    );
    assert!(residual.abs() <= 1e-10 * total);
}

#[test]
fn central_kicks() {
    let m = [2.0, 6.0];
    let r = [[1.0, 3.0, -2.0], [3.0, 2.0, 0.0]];
    let separation = [2.0, -1.0, 2.0];
    // Reduced mass 3/2 kg, radial speed -3, 0 or +3 m/s, work 12 J.
    // The positive roots of j²/3 + u j = 12 are 12, 6 and 3 kg m/s.
    for (sign, root) in [(-1.0, 12.0), (0.0, 6.0), (1.0, 3.0)] {
        for boost in [[0.0; 3], [4.0, -8.0, 16.0]] {
            let first = std::array::from_fn(|k| [-2.0, 1.0, 1.0][k] + boost[k]);
            let second =
                std::array::from_fn(|k| first[k] + [1.0, 2.0, 0.0][k] + sign * separation[k]);
            let v = [first, second];
            let j = impulse(m, v, separation, 12.0).unwrap();
            let after = kick(m, v, j);
            close(kinetic(m, after) - kinetic(m, v), 12.0);
            for k in 0..3 {
                close(j[k], root * separation[k] / 3.0);
                let a = (k + 1) % 3;
                let b = (k + 2) % 3;
                let momentum = |w: [[f64; 3]; 2]| m[0] * w[0][k] + m[1] * w[1][k];
                let angular = |w: [[f64; 3]; 2]| {
                    (0..2)
                        .map(|i| m[i] * (r[i][a] * w[i][b] - r[i][b] * w[i][a]))
                        .sum::<f64>()
                };
                assert!((momentum(after) - momentum(v)).abs() <= 1e-12);
                assert!((angular(after) - angular(v)).abs() <= 1e-12);
            }
        }
    }
}

#[test]
fn dimensional_scaling() {
    // Scale mass, speed and separation independently. Some naive squared
    // lengths and mass products would underflow or overflow here.
    for (mass, speed, length) in [
        (1e36, 1e5, 1e19),
        (1e180, 1e-50, 1e200),
        (1e-180, 1e50, 1e-200),
    ] {
        let m = [6.0 * mass, 2.0 * mass];
        let v = [[0.0; 3], [2.0 * speed, -speed, 2.0 * speed]];
        let r = [2.0 * length, -length, 2.0 * length];
        let energy = 12.0 * mass * speed * speed;
        let j = impulse(m, v, r, energy).unwrap();
        close(kinetic(m, kick(m, v, j)) - kinetic(m, v), energy);
        for k in 0..3 {
            close(j[k], mass * v[1][k]);
        }
    }
}
