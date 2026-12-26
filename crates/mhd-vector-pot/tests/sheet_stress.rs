//! Frozen controls in benchmarks/discs/sheet-stress/PROTOCOL.md.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{
        Config, Disc, Gravity, Initial, ShearingBox, Transport,
        stress::{Sample, Window},
    },
};
use std::f64::consts::{PI, TAU};

const G: f64 = 0.2;
const S: f64 = 1.5;
const DT: f64 = 1. / 128.;

fn config() -> Config {
    Config {
        cells: [8, 8, 1],
        lengths: [1.; 3],
        orbit: OrbitalShear3 { rate: 1., shear: S },
        gamma: 2.,
        mean: [0.; 3],
        vertical_speed: 0.,
    }
}

fn disc(beta: f64) -> Disc {
    Disc {
        gravity: Gravity::Sheet(G),
        beta: Some(beta),
        regularize: false,
    }
}

fn rest() -> Initial {
    Initial {
        density: 1.,
        pressure: 0.5,
        peculiar: [0.; 3],
        potential: [0.; 3],
        phi: 0.,
    }
}

fn close(got: f64, target: f64) {
    assert!((got - target).abs() < 1e-11, "{got} vs {target}");
}

fn sample(sim: &ShearingBox) -> Sample {
    let d = sim.diagnostics().unwrap();
    assert!(d.minimum_pressure > 0. && d.minimum_density > 0.);
    for value in d.budget {
        close(value, 0.);
    }
    close(d.gravity_balance, 0.);
    close(d.centred, 0.);
    close(d.face, 0.);
    let s = sim.snapshot();
    for (got, target) in d.mean.into_iter().zip(s.config.mean_at(s.time)) {
        close(got, target);
    }
    Sample::measure(sim).unwrap()
}

#[test]
fn oblique_stress_and_mean_q() {
    // A single real cosine carries equal power in two conjugate modes.
    // Its sound speed is *correlated* with density to discriminate
    // <sqrt(gamma P / rho)> from sqrt(gamma <P> / <rho>).
    let (a, b, d, u, v, w) = (0.25, 0.15, 0.01, 0.2, -0.3, 0.1);
    let law = Transport {
        viscosity: d,
        ..Transport::default()
    };
    for kx in [-2_f64, 2.] {
        let c = Config {
            cells: [16, 16, 1],
            lengths: [TAU, TAU, 1.],
            mean: [0.1, -0.15, 0.],
            vertical_speed: 0.25,
            gamma: 5. / 3.,
            ..config()
        };
        let sim = ShearingBox::new_with_transport(c, disc(20.), law, |[x, y, _]| {
            let (sin, cos) = (kx * x + y).sin_cos();
            let density = 1. + a * cos;
            Initial {
                density,
                pressure: density * (1. + b * cos).powi(2) / c.gamma,
                peculiar: [u * cos, v * cos + w * sin, 0.],
                ..rest()
            }
        })
        .unwrap();
        let row = sample(&sim);
        let k = kx.hypot(1.);
        let h = TAU / 16.;
        let gravity = PI * G * a * a * kx / (2. * k.powi(3));
        let reynolds = 0.5 * u * v;
        let maxwell = 0.015;
        let viscous = d * (S - 0.5 * a * w * (kx * h).sin() / h);
        let pressure = (1. + 0.5 * b * b + a * b) / c.gamma;
        close(row.stress.reynolds, reynolds);
        close(row.stress.maxwell, maxwell);
        close(row.stress.viscous, viscous);
        close(row.stress.gravity, gravity);
        close(row.kinetic, 0.25 * (u * u + v * v + w * w));
        close(row.magnetic, 0.5 * (0.1 * 0.1 + 0.15 * 0.15));
        close(row.potential, -PI * G * a * a / (2. * k));
        close(row.pressure, pressure);
        close(row.density, 1.);
        close(row.toomre, 1. / (PI * G));
        close(
            row.alpha(),
            (gravity + reynolds + maxwell + viscous) / (S * c.gamma * pressure),
        );
        println!(
            "OBLIQUE {kx} {:?} {} {}",
            row.stress,
            row.alpha(),
            row.toomre
        );
    }
}

#[test]
fn nonuniform_time_windows() {
    let c = Config {
        mean: [0.2, -0.1, 0.],
        ..config()
    };
    let mut sim = ShearingBox::new_disc(c, disc(1.), |_| rest()).unwrap();
    let mut rows = Vec::new();
    for step in 1..=80 {
        sim.step(DT).unwrap();
        if matches!(step, 16 | 24 | 80) {
            rows.push(sample(&sim));
        }
    }
    // Unequal intervals 1/16 and 7/16. The integration starts at t > 0.
    let mean = |f: fn(f64) -> f64| (f(0.125) + 8. * f(0.1875) + 7. * f(0.625)) / 16.;
    fn pressure(t: f64) -> f64 {
        0.5 * (-t).exp()
    }
    fn maxwell(t: f64) -> f64 {
        0.2 * (0.1 + 0.2 * S * t)
    }
    let out = Window::average(&rows).unwrap();
    let cooling = (pressure(0.125) - pressure(0.625)) / 0.5;
    close(out.stress.maxwell, mean(maxwell));
    close(out.shear_power, S * mean(maxwell));
    close(out.cooling_law, mean(pressure));
    close(out.cooling, cooling);
    close(out.storage, S * mean(maxwell) - cooling);
    close(out.residual, 0.);
    close(out.toomre, mean(|t| (-0.5 * t).exp() / (PI * G)));
    close(out.alpha, mean(|t| maxwell(t) / (3. * pressure(t))));
    close(
        out.pressure_weighted_alpha,
        mean(maxwell) / (3. * mean(pressure)),
    );
    assert!((out.alpha - out.pressure_weighted_alpha).abs() > 1e-4);
    println!(
        "WINDOW {} {} {} {}",
        out.alpha, out.pressure_weighted_alpha, out.toomre, out.residual
    );

    assert!(Window::average(&[]).is_err());
    assert!(Window::average(&rows[..1]).is_err());
    assert!(Window::average(&[rows[0], rows[0]]).is_err());
    assert!(Window::average(&[rows[1], rows[0]]).is_err());
    let mut bad = rows[1];
    bad.cooled = 0.;
    assert!(Window::average(&[rows[0], bad]).is_err());
    bad = rows[1];
    bad.stress.gravity = f64::NAN;
    assert!(Window::average(&[rows[0], bad]).is_err());
    let other = ShearingBox::new_disc(c, disc(2.), |_| rest()).unwrap();
    assert!(Window::average(&[sample(&other), rows[0]]).is_err());
    for setup in [
        Disc {
            beta: None,
            ..disc(1.)
        },
        Disc {
            gravity: Gravity::None,
            ..disc(1.)
        },
    ] {
        let other = ShearingBox::new_disc(c, setup, |_| rest()).unwrap();
        assert!(Sample::measure(&other).is_err());
    }
}

#[test]
fn laminar_cooling_balance() {
    let beta = 20.;
    let z = DT / beta;
    // The exact fixed point of two exponential half-losses enclosing
    // the constant viscous heat source differs from the continuum by O(z²).
    let factor = z / (2. * (0.5 * z).sinh());
    for gamma in [5. / 3., 2.] {
        let c = Config { gamma, ..config() };
        let heat = 1. / (gamma * (gamma - 1.) * beta);
        let law = Transport {
            viscosity: heat / (S * S),
            ..Transport::default()
        };
        let mut sim = ShearingBox::new_with_transport(c, disc(beta), law, |_| Initial {
            pressure: factor / gamma,
            ..rest()
        })
        .unwrap();
        let mut rows = vec![sample(&sim)];
        for step in 1..=96 {
            sim.step(DT).unwrap();
            if step % 8 == 0 {
                rows.push(sample(&sim));
            }
        }
        let out = Window::average(&rows).unwrap();
        let theory = if gamma == 2. { 1. / 90. } else { 0.02 };
        close(out.equilibrium_alpha, theory);
        close(out.pressure, factor / gamma);
        close(out.toomre, factor.sqrt() / (PI * G));
        close(out.alpha, theory / factor);
        close(out.pressure_weighted_alpha, theory / factor);
        assert!((out.alpha - theory).abs() < 1e-9);
        close(out.stress.viscous, heat / S);
        close(out.shear_power, heat);
        close(out.cooling_law, factor * heat);
        close(out.cooling, heat);
        close(out.storage, 0.);
        close(out.residual, 0.);
        close(sim.snapshot().exchange.seam[4], 0.75 * heat);
        close(sim.snapshot().exchange.viscous_heat, 0.75 * heat);
        println!(
            "BALANCE {gamma} {} {} {} {} {}",
            out.alpha, theory, out.toomre, out.cooling, out.residual
        );
    }
}
