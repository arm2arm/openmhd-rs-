//! Independent tests from benchmarks/discs/stratified-magnetic/PROTOCOL.md.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};
use moving_mesh::parallel::{peers, with_threads};
use std::f64::consts::TAU;

const G: f64 = 0.05;

fn config(n: usize) -> Config {
    Config {
        cells: [8, 8, n],
        lengths: [6.; 3],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma: 5. / 3.,
        mean: [0., 0., 0.1],
        vertical_speed: 0.,
    }
}

fn law(nu: f64) -> Gravity {
    Gravity::Stratified { g: G, nu }
}

fn small(x: f64, bound: f64) {
    assert!(x.abs() < bound, "{x:.12e} vs {bound}");
}

// Integrate separately on each side of the cusp. Independent of the
// layer discretisation, plane sweeps, FFT normalization and shear code.
fn integrate(a: f64, b: f64, f: impl Fn(f64) -> f64) -> f64 {
    let h = (b - a) / 512.;
    let mut total = f(a) + f(b);
    for j in 1..512 {
        total += (if j % 2 == 0 { 2. } else { 4. }) * f(a + h * j as f64);
    }
    h * total / 3.
}

fn column(offset: f64, wave: bool) {
    let k = TAU / 6.;
    let density = |z: f64| (-0.5 * (z - offset).powi(2)).exp();
    let mut last = [f64::INFINITY; 4];
    for n in [32, 64, 128] {
        let m = config(n).mesh(0.).unwrap();
        let base: Vec<_> = (0..64 * n)
            .map(|i| m.volume() * density(m.position(i)[2] - 3.))
            .collect();
        let background = m.gravity(law(0.), &base).unwrap();
        let masses: Vec<_> = base
            .iter()
            .enumerate()
            .map(|(i, v)| {
                let [x, y, _] = m.position(i);
                v * (1. + (k * x).cos() * (k * y).cos())
            })
            .collect();
        let both = m.gravity(law(0.), &masses).unwrap();
        let mut error = [0_f64; 4];
        let mut scale = [0_f64; 4];
        for j in 0..n {
            let z = m.position(64 * j)[2] - 3.;
            let w = if wave { k.hypot(k) } else { 0. };
            let source = |p: f64| TAU * G * density(p) * (-w * (z - p).abs()).exp();
            let green = |p: f64| source(p) * if wave { -1. / w } else { (z - p).abs() };
            let phi = integrate(-3., z, green) + integrate(z, 3., green);
            let gz = integrate(z, 3., source) - integrate(-3., z, source);
            for i in 64 * j..64 * (j + 1) {
                let [x, y, _] = m.position(i);
                let (sx, cx) = (k * x).sin_cos();
                let (sy, cy) = (k * y).sin_cos();
                let expected = if wave {
                    [
                        phi * cx * cy,
                        k * phi * sx * cy,
                        k * phi * cx * sy,
                        gz * cx * cy,
                    ]
                } else {
                    [phi, 0., 0., gz]
                };
                let select = |a: f64, b: f64| if wave { b - a } else { a };
                let mut found = [0.; 4];
                found[0] = select(background.potential[i], both.potential[i]);
                for d in 0..3 {
                    found[d + 1] = select(background.acceleration[i][d], both.acceleration[i][d]);
                }
                for d in 0..4 {
                    scale[d] = scale[d].max(expected[d].abs());
                    error[d] = error[d].max((found[d] - expected[d]).abs());
                }
            }
        }
        for d in 0..4 {
            if scale[d] == 0. {
                small(error[d], 2e-12);
                continue;
            }
            error[d] /= scale[d];
            assert!(error[d] < last[d]);
            if n == 128 {
                small(error[d], 0.005);
            }
        }
        println!(
            "COLUMN {offset} {wave} {n} {:.12e} {:.12e} {:.12e} {:.12e}",
            error[0], error[1], error[2], error[3]
        );
        last = error;
    }
}

#[test]
fn centred_gaussian() {
    column(0., false);
}

#[test]
fn displaced_gaussian() {
    column(2., false);
}

#[test]
fn modulated_gaussian() {
    column(0., true);
}

#[test]
fn sheared_sheet_keeps_mean_and_has_no_vertical_images() {
    let c = config(12);
    let at = |t| c.mesh(t).unwrap();
    let start = at(0.);
    let masses: Vec<_> = (0..64 * 12)
        .map(|i| {
            let [x, y, _] = start.position(i);
            if i / 64 == 4 {
                36. / 64. * (1. + 0.1 * (TAU * (x + y) / 6.).cos())
            } else {
                0.
            }
        })
        .collect();
    let mut point = vec![0.; masses.len()];
    point[87] = 1.;
    for t in [-0.28, 0., 0.17, 2. / 3., 1.] {
        let m = at(t);
        let f = m.gravity(law(0.), &masses).unwrap();
        let ky = TAU / 6.;
        let kx = ky * (1. + 1.5 * t);
        let k = kx.hypot(ky);
        let mut error = 0_f64;
        let mut force = [0.; 3];
        for (i, &mass) in masses.iter().enumerate() {
            let [x, y, z] = m.position(i);
            let d = z - start.position(4 * 64)[2];
            let sign = if d == 0. { 0. } else { d.signum() };
            let (s, co) = (kx * x + ky * y).sin_cos();
            let mode = -TAU * G * 0.1 * (-k * d.abs()).exp() / k;
            let phi = TAU * G * d.abs() + mode * co;
            let g = [
                kx * mode * s,
                ky * mode * s,
                sign * (-TAU * G + k * mode * co),
            ];
            error = error.max((f.potential[i] - phi).abs());
            for a in 0..3 {
                error = error.max((f.acceleration[i][a] - g[a]).abs());
                force[a] += mass * f.acceleration[i][a];
            }
        }
        let energy = |time| at(time).gravity(law(0.), &masses).unwrap().energy;
        let power = (energy(t + 1e-5) - energy(t - 1e-5)) / 2e-5 - f.shear_power;
        let own = m.gravity(law(0.), &point).unwrap().acceleration[87];
        for a in force.into_iter().chain(own) {
            error = error.max(a.abs());
        }
        println!("SHEET {t} {error:.12e} {power:.12e}");
        small(error, 2e-12);
        small(power, 1e-8);
    }
}

fn disc() -> Disc {
    Disc {
        gravity: law(1.),
        beta: Some(10.),
        regularize: true,
    }
}

fn offset([x, y, z]: [f64; 3]) -> Initial {
    let rho = (-0.5 * (z - 3.4).powi(2)).exp();
    Initial {
        density: rho,
        pressure: rho,
        peculiar: [0.001 * (TAU * y / 6.).sin(), 0., 0.],
        potential: [
            0.,
            0.001 * (TAU * x / 6.).cos() * (0.5 * TAU * z / 6.).cos(),
            0.,
        ],
        phi: 0.,
    }
}

#[test]
fn restart_preserves_wall_impulse_and_sources() {
    let mut s = ShearingBox::new_disc(config(16), disc(), offset).unwrap();
    for _ in 0..8 {
        s.step(1. / 512.).unwrap();
    }
    let bytes = s.checkpoint().unwrap();
    assert!(s.step(0.25).is_err());
    assert_eq!(s.checkpoint().unwrap(), bytes);
    for _ in 0..8 {
        s.step(1. / 512.).unwrap();
    }
    let d = s.diagnostics().unwrap();
    let e = s.snapshot().exchange;
    let budget = d.budget.into_iter().map(f64::abs).fold(0., f64::max);
    println!(
        "WALL {:.12e} {:.12e} {budget:.12e} {:.12e} {:.12e}",
        e.wall, e.cooled, d.gravity_balance, d.centred
    );
    assert!(e.wall < -1e-6 && e.cooled > 0.);
    small(budget, 1e-9);
    small(d.gravity_balance, 1e-8);
    small(d.centred, 1e-10);
    let expected = s.checkpoint().unwrap();
    for result in peers::local::run(2, |_| {
        with_threads(2, || {
            let mut s = ShearingBox::restart(&bytes).unwrap();
            for _ in 0..8 {
                s.step(1. / 512.).unwrap();
            }
            s.checkpoint().unwrap()
        })
        .unwrap()
    }) {
        assert_eq!(result, expected);
    }
    let mut broken = bytes;
    broken[87] ^= 1;
    assert!(ShearingBox::restart(&broken).is_err());
}

#[test]
fn invalid_wall_inputs_are_rejected() {
    for c in [
        config(1),
        Config {
            vertical_speed: 0.1,
            ..config(8)
        },
        Config {
            mean: [0., 0.1, 0.],
            ..config(8)
        },
    ] {
        assert!(ShearingBox::new_disc(c, disc(), offset).is_err());
    }
    for gravity in [
        law(-0.2),
        law(f64::INFINITY),
        Gravity::Stratified { g: -0.1, nu: 1. },
    ] {
        assert!(ShearingBox::new_disc(config(8), Disc { gravity, ..disc() }, offset).is_err());
    }
}
