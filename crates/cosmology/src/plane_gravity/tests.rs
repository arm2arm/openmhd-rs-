use super::*;
use std::f64::consts::PI;

fn near(a: f64, b: f64, e: f64) {
    assert!((a - b).abs() <= e, "{a} vs {b}, limit {e}");
}

const EDGES: [f64; 5] = [-0.07, 0.12, 0.32, 0.68, 0.93];
const MASS: [f64; 4] = [0.09, 0.14, 0.02, 0.31];
const POINTS: [(f64, f64); 3] = [(0.932, 0.23), (0.37, 0.15), (0.16, 0.06)];

fn field(edges: &[f64], masses: &[f64], particles: &[(f64, f64)]) -> PlaneGravity {
    periodic_plane_gravity(1., 1., 0.06, edges, masses, particles).unwrap()
}

#[test]
fn periodic_spline_fourier() {
    // The projected kernel must preserve the zero mode and the 3D
    // Fourier transform of the radial spline for each axial harmonic.
    let r: f64 = 2.8 / 16.;
    for m in 0..=3 {
        let k = TAU * f64::from(m);
        let mut moment = 0.;
        let mut factor = 1.;
        for n in (0..=30).step_by(2) {
            let denominator = (n + 3..=n + 6).map(f64::from).product::<f64>();
            moment += factor * 384. * (1. - 2_f64.powi(-n - 4)) / denominator;
            factor *= -(k * r).powi(2) / f64::from((n + 2) * (n + 3));
        }
        let measured = (0..2048)
            .map(|i| {
                let x = (f64::from(i) + 0.5) / 2048.;
                kernel(x, r).p * (k * x).cos()
            })
            .sum::<f64>()
            / 2048.;
        near(
            measured,
            if m == 0 {
                0.
            } else {
                -4. * PI * moment / (k * k)
            },
            2e-13,
        );
    }
}

#[test]
fn volume_null() {
    let mass: Vec<_> = EDGES.windows(2).map(|w| w[1] - w[0]).collect();
    let v = field(&EDGES, &mass, &POINTS);
    for f in v.gas_from_gas.iter().chain(&v.particles_from_gas) {
        near(f.acceleration, 0., 2e-14);
        near(f.potential, 0., 2e-14);
    }
    near(v.gas_self_energy, 0., 2e-14);
    near(v.cross_energy, 0., 2e-14);
}

#[test]
fn volume_reciprocity() {
    let v = field(&EDGES, &MASS, &POINTS);
    let dot = |a: &[PlaneField], b: &[f64], f: fn(&PlaneField) -> f64| {
        a.iter().zip(b).map(|(x, y)| f(x) * y).sum::<f64>()
    };
    let pm = POINTS.map(|p| p.1);
    let g = |p: &PlaneField| p.acceleration;
    let u = |p: &PlaneField| p.potential;
    near(dot(&v.gas_from_gas, &MASS, g), 0., 1e-14);
    near(
        dot(&v.gas_from_particles, &MASS, g),
        -dot(&v.particles_from_gas, &pm, g),
        1e-14,
    );
    near(
        dot(&v.gas_from_gas, &MASS, u),
        2. * v.gas_self_energy,
        1e-14,
    );
    near(dot(&v.gas_from_particles, &MASS, u), v.cross_energy, 1e-14);
    near(dot(&v.particles_from_gas, &pm, u), v.cross_energy, 1e-14);
}

#[test]
fn volume_translation_units() {
    let a = field(&EDGES, &MASS, &POINTS);
    let b = periodic_plane_gravity(
        3.,
        2.,
        0.18,
        &EDGES.map(|x| 3. * (x + 0.38)),
        &MASS,
        &POINTS.map(|(x, m)| (3. * (x + 0.38).rem_euclid(1.), m)),
    )
    .unwrap();
    for (x, y) in [
        (&a.gas_from_gas, &b.gas_from_gas),
        (&a.gas_from_particles, &b.gas_from_particles),
        (&a.particles_from_gas, &b.particles_from_gas),
    ] {
        for (u, v) in x.iter().zip(y) {
            near(2. * u.acceleration, 9. * v.acceleration, 3e-13);
            near(2. * u.potential, 3. * v.potential, 3e-13);
        }
    }
}

#[test]
fn volume_gradients() {
    let v = field(&EDGES, &MASS, &POINTS);
    let dx = 1e-5;
    for (i, &(_, m)) in POINTS.iter().enumerate() {
        let eval = |d: f64| {
            let mut p = POINTS;
            p[i].0 += d;
            field(&EDGES, &MASS, &p).cross_energy
        };
        let derivative =
            (eval(-2. * dx) - 8. * eval(-dx) + 8. * eval(dx) - eval(2. * dx)) / (12. * dx);
        near(derivative, -m * v.particles_from_gas[i].acceleration, 2e-11);
    }
    for (i, _) in MASS.iter().enumerate() {
        let eval = |d: f64| {
            let mut mass = MASS;
            mass[i] += d;
            let f = field(&EDGES, &mass, &POINTS);
            f.gas_self_energy + f.cross_energy
        };
        near(
            (eval(dx) - eval(-dx)) / (2. * dx),
            v.gas_from_gas[i].potential + v.gas_from_particles[i].potential,
            2e-11,
        );
    }
}

#[test]
fn slab_self_gradient() {
    let a = Slab {
        left: 0.23,
        right: 0.54,
        mass: 1.,
    };
    let b = Slab {
        left: 0.56,
        right: 0.97,
        mass: 1.,
    };
    let potential = |d: f64| {
        Slab {
            left: a.left + d,
            right: a.right + d,
            ..a
        }
        .slab_average(&b, 0.16)
        .potential
    };
    let dx = 1e-6;
    near(
        (potential(-dx) - potential(dx)) / (2. * dx),
        a.slab_average(&b, 0.16).acceleration,
        5e-10,
    );
}

#[test]
fn volume_refinement() {
    let a = field(&EDGES, &MASS, &POINTS);
    let b = field(
        &[-0.07, 0.12, 0.17, 0.32, 0.68, 0.93],
        &[0.09, 0.035, 0.105, 0.02, 0.31],
        &POINTS,
    );
    near(a.gas_self_energy, b.gas_self_energy, 2e-14);
    near(a.cross_energy, b.cross_energy, 2e-14);
    for (u, v) in a.particles_from_gas.iter().zip(b.particles_from_gas) {
        near(u.acceleration, v.acceleration, 2e-14);
        near(u.potential, v.potential, 2e-14);
    }
    for (u, v) in [
        (&a.gas_from_gas, &b.gas_from_gas),
        (&a.gas_from_particles, &b.gas_from_particles),
    ] {
        near(
            u[1].acceleration,
            0.25 * v[1].acceleration + 0.75 * v[2].acceleration,
            2e-14,
        );
        near(
            u[1].potential,
            0.25 * v[1].potential + 0.75 * v[2].potential,
            2e-14,
        );
    }
}

#[test]
fn reject_invalid_slab() {
    for edges in [
        [0., 0., 1.],
        [0., 0.5, 0.97],
        [0., f64::NAN, 1.],
        [0.2, 0.1, 1.2],
    ] {
        assert!(periodic_plane_gravity(1., 1., 0.04, &edges, &[1., 2.], &POINTS).is_err());
    }
    for p in [(1., 1.), (-0.02, 1.), (0., 0.), (0., -1.), (0., f64::NAN)] {
        assert!(periodic_plane_gravity(1., 1., 0.04, &EDGES, &MASS, &[p]).is_err());
    }
    assert!(periodic_plane_gravity(1., 1., 0.2, &EDGES, &MASS, &POINTS).is_err());
    assert!(periodic_plane_gravity(1., 1., 0.1, &EDGES, &MASS[1..], &POINTS).is_err());
}
