//! A public single-cell driver staged as a galaxy-ism example by prepare.py.
use galaxy_ism::{
    closure::{Closure, Parameters, ThresholdGas},
    constants::{CMB_TEMPERATURE, HELIUM, HYDROGEN, density_from_hydrogen, hydrogen_per_cm3},
    cooling::Primordial,
    photo::PhotoRates,
    radiation::Background,
    source::{Cell, Interstellar},
};
use std::error::Error;

const DEX: f64 = 0.01;
const NH: f64 = 1e-6;
type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn scale(q: f64) -> f64 {
    libm::exp10(q).recip()
}

fn clock(a: f64) -> f64 {
    let h = 70_000.0 / 3.085_677_581_491_367_3e22;
    let x = ((0.7 / 0.3) * a.powi(3)).sqrt();
    2.0 * x.asinh() / (3.0 * h * 0.7_f64.sqrt())
}

fn physics(bg: &Background, a: f64) -> Result<Primordial> {
    Ok(Primordial::new(bg.rates_at(a)?, a.recip() - 1.)?.with_cold_gas())
}

fn parameters() -> Parameters {
    Parameters {
        threshold_gas: ThresholdGas::Ionized,
        ..Parameters::default()
    }
}

fn base() -> Result<Closure> {
    let p = parameters();
    let density = p.threshold(&physics(&Background::zero(), 1.)?)?;
    Ok(Closure::new(p, density)?)
}

fn components(rates: PhotoRates) -> [f64; 6] {
    let [a, b, c] = rates.ionization;
    let [d, e, f] = rates.heating;
    [a, b, c, d, e, f]
}

fn expected(q: f64) -> [f64; 6] {
    let amplitude = if q > 0.75 {
        10_f64.powf(-20. * (q - 0.75))
    } else if q > 0.5 {
        4_f64.powf(3. - 4. * q)
    } else if q > 0.25 {
        4_f64.powf(4. * q - 1.)
    } else {
        10_f64.powf(4. * q - 1.)
    };
    [1e-13, 6e-14, 2e-15, 4e-25, 5e-25, 4e-26].map(|x| amplitude * x)
}

fn limiter(test: &Background) -> Result<()> {
    for a in [0., -1., 1.01, f64::INFINITY, f64::NAN] {
        assert!(test.rates_at(a).is_err());
        assert!(test.limit(a, 1.).is_err());
    }
    assert!(test.identity() != Background::zero().identity());
    assert!(test.identity() != Background::synthetic(DEX / 2.)?.identity());
    let mut a = 1. / 64.;
    assert!(components(test.rates_at(a)?) == [0.; 6]);
    a = test.limit(a, 1.)?;
    assert_eq!(a, 0.1);
    assert!(components(test.rates_at(a)?) == [0.; 6]);
    let mut previous = expected(1.);
    let (mut width, mut change, mut error) = (0_f64, 0_f64, 0_f64);
    let mut steps = 0;
    for target in [0.75, 0.5, 0.25, 0.].map(scale) {
        while a < target {
            let b = test.limit(a, 1.)?;
            assert!(a < b && b <= target && steps < 5000);
            let next = components(test.rates_at(b)?);
            width = width.max((b / a).log10());
            for ((x, before), reference) in next.into_iter().zip(previous).zip(expected(-b.log10()))
            {
                assert!(x.is_finite() && x > 0.);
                error = error.max((x / reference - 1.).abs());
                change = change.max((x / before).log10().abs());
            }
            previous = next;
            a = b;
            steps += 1;
        }
        assert_eq!(a, target);
    }
    println!("limit {steps} {width:e} {change:e} {error:e}");
    assert!(width <= 0.005 + 2e-13 && change <= DEX + 2e-13 && error <= 1e-12);
    Ok(())
}

fn cold(test: &Background, q: f64) -> Result<()> {
    assert!(q == 0.5 || q == 0.75);
    let a = scale(q);
    let density = density_from_hydrogen(NH);
    let x = physics(test, a)?.evaluate(density, 10.)?;
    let signed = x.microwave / density;
    let t = CMB_TEMPERATURE / a;
    println!("cold {q} {t:e} {signed:e}");
    assert!(signed * (10. - t) > 0.);
    Ok(())
}

fn dense(test: &Background, j: u32) -> Result<()> {
    assert!(j <= 8);
    let q = f64::from(j) / 8.;
    let uv = physics(test, scale(q))?;
    let fixed = base()?;
    let p = parameters();
    let actual = Closure::new(p, p.threshold(&uv)?)?;
    print!("dense {q}");
    for model in [fixed, actual] {
        let rho = model.threshold();
        print!(" {:e}", hydrogen_per_cm3(rho));
    }
    for model in [fixed, actual] {
        let rho = model.threshold();
        let eq = model.equilibrium(rho, &uv)?;
        let cold = eq.cold_fraction;
        let energy = eq.energy / p.threshold_energy();
        let ordinary = uv.evaluate(rho, 1e4)?.energy / p.threshold_energy();
        print!(" {cold:e} {energy:e} {ordinary:e}");
    }
    println!();
    Ok(())
}

fn write(q: f64, gas: &Primordial, cell: &Cell, channels: [f64; 3]) -> Result<()> {
    let rho = cell.density();
    let u = cell.thermal / cell.gas;
    let t = gas.temperature(rho, u)?;
    let s = gas.species(rho, t)?;
    let nhe = NH * HELIUM / (4. * HYDROGEN);
    print!("row {q:e} {u:e} {t:e}");
    for value in [
        s.electrons / NH,
        s.hi / NH,
        s.hii / NH,
        s.hei / nhe,
        s.heii / nhe,
        s.heiii / nhe,
    ] {
        print!(" {value:e}");
    }
    for x in channels {
        print!(" {x:e}");
    }
    println!();
    Ok(())
}

fn evolve(bg: &Background, n: u32) -> Result<()> {
    assert!([512, 1024, 2048, 4096, 8192].contains(&n));
    let rho = density_from_hydrogen(NH);
    let closure = base()?;
    assert!(rho < closure.threshold());
    let mut a = scale(1.25);
    let start = physics(bg, a)?;
    let initial = start.evaluate(rho, 20000.)?.energy;
    let mut cell = Cell {
        gas: 1.,
        cold: 0.,
        thermal: initial,
        metals: 0.,
        volume: rho.recip(),
    };
    let mut sum = [0.; 3];
    let (mut cooled, mut heated, mut residual) = (0., 0., 0_f64);
    let mut max_limit_error = 0_f64;
    write(1.25, &start, &cell, sum)?;
    for k in 1..=5 * n {
        let q = 1.25 - f64::from(k) / f64::from(4 * n);
        let b = scale(q);
        let allowed = bg.limit(a, b)?;
        max_limit_error = max_limit_error.max((allowed / b).log10().abs());
        assert!(max_limit_error <= 2e-13);
        let uv = physics(bg, b)?;
        let model = Interstellar {
            closure,
            cooling: &uv,
        };
        let dt = clock(b) - clock(a);
        let state = model.advance(&cell, clock(a), dt)?;
        assert!(state.steps == 1 && state.refused == 0 && state.stars.is_empty());
        assert!(state.events.is_empty() && state.cell.cold == 0. && state.cell.gas == 1.);
        assert!(state.cell.volume == cell.volume && state.cell.metals == 0.);
        cell = state.cell;
        let t = uv.temperature(cell.density(), cell.thermal)?;
        let eval = uv.evaluate(cell.density(), t)?;
        let atom: f64 = eval.channels.iter().sum();
        assert!(atom >= 0. && eval.photoheating >= 0. && eval.microwave > 0.);
        for (total, x) in sum
            .iter_mut()
            .zip([atom, eval.photoheating, eval.microwave])
        {
            *total += x * dt * cell.volume;
        }
        cooled += state.transfers.cooled;
        heated += state.transfers.heated;
        let denom = initial.max(cooled + heated);
        for diff in [
            cell.thermal - initial + cooled - heated,
            cooled - sum[0] - sum[2],
            heated - sum[1],
        ] {
            residual = residual.max(diff.abs() / denom);
        }
        if k % (n / 8) == 0 {
            write(q, &uv, &cell, sum)?;
        }
        a = b;
    }
    println!("end {n} {residual:e} {max_limit_error:e} {cooled:e} {heated:e}");
    assert!(residual <= 1e-10);
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let test = Background::synthetic(DEX)?;
    if let Some(receipt) = test.receipt() {
        println!("fixture {receipt}");
    }
    match args[0].as_str() {
        "limit" => limiter(&test),
        "cold" => cold(&test, args[1].parse()?),
        "dense" => dense(&test, args[1].parse()?),
        "zero" => evolve(&Background::zero(), args[1].parse()?),
        "test" => evolve(&test, args[1].parse()?),
        _ => Err("unknown public probe".into()),
    }
}
