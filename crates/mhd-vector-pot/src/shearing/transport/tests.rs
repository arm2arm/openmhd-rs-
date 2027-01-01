//! Isolate only the *physical* operator, including the pointwise heat
//! inferred from the conservative energy transfer and the curl of dA/dt.
use super::*;
use crate::{
    moving3::{CellState3, OrbitalShear3},
    shearing::{PRIMITIVE_ODD, packed, totals},
};
use std::f64::consts::TAU;

fn mesh(n: usize, shear: f64, time: f64) -> Mesh {
    Config {
        cells: [n, n, 1],
        lengths: [1.; 3],
        orbit: OrbitalShear3 { rate: 1., shear },
        gamma: 2.,
        mean: [0.; 3],
        vertical_speed: 0.,
    }
    .mesh(time)
    .unwrap()
}

fn isolate(m: &Mesh, q: &[Primitive], k: Transport) -> Rate {
    let gradient: Vec<_> = (0..q.len())
        .map(|i| {
            m.gradient(i, PRIMITIVE_ODD, |j| {
                packed(q[j], m.auxiliary(m.position(j)[0]))
            })
        })
        .collect();
    let mut rate = Rate {
        cells: vec![
            CellState3 {
                conserved: [0.; 5],
                potential: [0.; 3],
                phi: 0.
            };
            q.len()
        ]
        .into(),
        exchange: Exchange::default(),
    };
    let bound = k.add_rates(m, q, &gradient, &mut rate, None).unwrap().rate;
    assert!(bound.is_finite() && bound > 0.);
    for (change, seam) in totals(&rate.cells).into_iter().zip(rate.exchange.seam) {
        close(change, seam);
    }
    rate
}

fn thermal(m: &Mesh, i: usize, q: Primitive, rate: &Rate) -> f64 {
    let [mass, x, y, z, energy] = rate.cells[i].conserved;
    assert_eq!(mass, 0.);
    (energy - dot(q.velocity, [x, y, z])) / m.volume
        - dot(q.magnetic, m.field(&rate.cells, [0.; 3], i))
}

fn close(got: f64, want: f64) {
    assert!((got - want).abs() <= 2e-12, "{got} vs {want}");
}

#[test]
fn fourier_symbols_and_heat_recovery() {
    let k = Transport {
        resistivity: 0.017,
        viscosity: 0.013,
        conductivity: 0.019,
    };
    let mut previous = [f64::INFINITY; 3];
    for n in [8, 16, 32] {
        let m = mesh(n, 0., 0.);
        let h = m.spacing[0];
        let k2 = ((TAU * h).sin() / h).powi(2);
        let laplace = (2. * (0.5 * TAU * h).sin() / h).powi(2);
        let q: Vec<_> = (0..n * n)
            .map(|i| {
                let (s, c) = (TAU * m.position(i)[0]).sin_cos();
                Primitive {
                    density: 1.,
                    velocity: [0.2 * c, 0.1 * s, 0.3 * c],
                    magnetic: [0., 0.1 * c, 0.2 * s],
                    pressure: 1. + 0.1 * c,
                }
            })
            .collect();
        let rate = isolate(&m, &q, k);
        let mut errors = [0.0_f64; 3];
        let mut ohmic = 0.;
        let mut viscous = 0.;
        for (i, p) in q.into_iter().enumerate() {
            let (s, c) = (TAU * m.position(i)[0]).sin_cos();
            let bdot = m.field(&rate.cells, [0.; 3], i);
            let pdot = rate.cells[i].conserved.map(|x| x / m.volume);
            for d in 0..3 {
                close(bdot[d], -k.resistivity * k2 * p.magnetic[d]);
                let factor = if d == 0 { 4. / 3. } else { 1. };
                close(pdot[d + 1], -k.viscosity * factor * k2 * p.velocity[d]);
            }
            let joule = k.resistivity * k2 * (0.01 * s * s + 0.04 * c * c);
            let friction = k.viscosity * k2 * ((4. / 3. * 0.04 + 0.09) * s * s + 0.01 * c * c);
            ohmic += m.volume * joule;
            viscous += m.volume * friction;
            let conduction = thermal(&m, i, p, &rate) - joule - friction;
            close(conduction, -k.conductivity * laplace * 0.1 * c);
            // Compare measured rates to continuous amplitudes, separately
            // from the exact stencil comparisons above.
            let continuum = TAU * TAU;
            let measured = [
                -bdot[1] / (k.resistivity * 0.1),
                -pdot[3] / (k.viscosity * 0.3),
                -conduction / (k.conductivity * 0.1),
            ];
            for (error, value) in errors.iter_mut().zip(measured) {
                *error = error.max((value / continuum - c).abs());
            }
        }
        close(rate.exchange.ohmic_heat, ohmic);
        close(rate.exchange.viscous_heat, viscous);
        println!(
            "SHEET_RATES {n} {} {} {} {ohmic} {viscous}",
            errors[0], errors[1], errors[2]
        );
        for (error, old) in errors.into_iter().zip(previous) {
            assert!(error > 0. && error < old / 2.0_f64.powf(1.7));
            if n == 32 {
                assert!(error < 0.02);
            }
        }
        previous = errors;
    }
}

#[test]
fn sliding_cell_heating_and_pair_balance() {
    let law = Transport {
        resistivity: 0.021,
        viscosity: 0.037,
        conductivity: 0.,
    };
    for time in [0.37, 2. / 3., 1.13] {
        let m = mesh(8, 1.5, time);
        let q: Vec<_> = (0..64)
            .map(|i| {
                let [x, y, _] = m.position(i);
                let a = TAU * (y + 1.5 * time * x);
                let b = TAU * x + a;
                Primitive {
                    density: 1. + 0.07 * a.cos(),
                    velocity: [0.21 * a.cos(), -1.5 * x + 0.14 * b.sin(), 0.1 * b.cos()],
                    magnetic: [0.2 * a.cos(), 0.4 * b.sin(), 0.3 * b.cos()],
                    pressure: 1.,
                }
            })
            .collect();
        let rate = isolate(&m, &q, law);
        let mut total = 0.;
        for (i, p) in q.iter().enumerate() {
            let [dx, dy, _] = m.gradient(i, 0, |j| {
                let b = q[j].magnetic;
                let [u, v, w] = q[j].velocity;
                [u, v + 1.5 * m.position(j)[0], w, b[0], b[1], b[2]]
            });
            let j2 = dx[5].powi(2) + dy[5].powi(2) + (dx[4] - dy[3]).powi(2);
            let shear = dx[1] - 1.5 + dy[0];
            let work = 2. * (dx[0].powi(2) + dy[1].powi(2)) - 2. / 3. * (dx[0] + dy[1]).powi(2)
                + shear * shear
                + dx[2].powi(2)
                + dy[2].powi(2);
            let want = law.resistivity * j2 + law.viscosity * p.density * work;
            close(thermal(&m, i, *p, &rate), want);
            total += m.volume * want;
        }
        close(total, rate.exchange.ohmic_heat + rate.exchange.viscous_heat);
        assert!(rate.exchange.seam[4] > 0.);
        println!("SHEET_SLIDE {time} {total} {}", rate.exchange.seam[4]);
    }
}

#[test]
fn local_density_bound_ignores_distant_extremes() {
    let m = mesh(16, 0., 0.);
    let mut q = vec![
        Primitive {
            density: 1.,
            velocity: [0.; 3],
            magnetic: [0.; 3],
            pressure: 1.,
        };
        m.config.cells[0] * m.config.cells[1]
    ];
    q[0].density = 100.;
    let last = q.len() - 1;
    q[last].density = 0.01;
    let slopes: Vec<_> = (0..q.len())
        .map(|i| {
            m.gradient(i, PRIMITIVE_ODD, |j| {
                packed(q[j], m.auxiliary(m.position(j)[0]))
            })
        })
        .collect();
    let mut rate = Rate {
        cells: vec![
            CellState3 {
                conserved: [0.; 5],
                potential: [0.; 3],
                phi: 0.,
            };
            q.len()
        ]
        .into(),
        exchange: Exchange::default(),
    };
    let limit = Transport {
        viscosity: 0.001,
        ..Transport::default()
    }
    .add_rates(&m, &q, &slopes, &mut rate, None)
    .unwrap();
    let k2 = 2. * 16_f64.powi(2);
    // Local ratio is 100 (dense patch or thin patch against unit gas), not
    // the global high/low ratio 10000.
    assert!(
        (limit.rate - k2 * 0.002 * 100.).abs() < 1e-9,
        "{}",
        limit.rate
    );
    assert!(limit.rate < k2 * 0.002 * 1000.);
}
