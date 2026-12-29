//! Joint gas and dust gravity in a vacuum. The controls and limits are in
//! benchmarks/discs/joint-gravity/PROTOCOL.md.

use galaxy_sim::{
    disc::{DiscBox, DiscError, Limits, Orbit, Physics},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, Primitive, TRACERS},
    layer::Layer,
    vector::{Vec3, add, norm, scale, sub},
};
use mhd_parallel::peers::local;
use std::f64::consts::{FRAC_1_SQRT_2, PI, TAU};

const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};
const LIMITS: Limits = Limits {
    courant: 0.3,
    longest: 0.05,
    fall: 0.05,
};
const WIDTH: f64 = 6.0;
const WAVE: f64 = TAU / WIDTH;

fn physics(n: usize) -> Physics {
    let layer = Layer {
        grid: [n; 3],
        softening: (4.0 / 15.0) * WIDTH / n as f64,
        split: 1.2,
        cutoff: 5.1, // Keep the near cut strictly between cubic lattice shells.
    };
    Physics {
        gravity: Some((layer, 1.0)),
        ..Physics::NONE
    }
}

// The species have different vertical and horizontal profiles. Their *sum*
// gives the truncated Gaussian times (1 + amplitude C), with C the product.
fn fluids(n: usize, offset: f64, shear: f64, amplitude: f64) -> (Gas, Dust) {
    let domain = ORBIT.domain([WIDTH; 3], true).later(shear / ORBIT.shear);
    let h = WIDTH / n as f64;
    let sites = (0..n.pow(3))
        .map(|i| [i % n, i / n % n, i / (n * n)].map(|j| h * (j as f64 + 0.5)))
        .collect();
    let split = |[x, y, z]: Vec3| {
        let v = WAVE * (y + shear * x);
        let fraction = 0.3 + 0.1 * (z - 3.0) / 3.0 + 0.05 * v.sin();
        let total = (-0.5 * (z - 3.0 - offset).powi(2)).exp()
            * (1.0 + amplitude * (WAVE * x).cos() * v.cos());
        [(1.0 - fraction) * total, fraction * total]
    };
    let velocity = |x: Vec3| [0.0, ORBIT.flow(&domain, x[0]), 0.0];
    let gas = Gas::new(domain, 5.0 / 3.0, Motion::Flow, sites, |x| Primitive {
        density: split(x)[0],
        velocity: velocity(x),
        pressure: split(x)[0],
        tracers: [0.0; TRACERS],
    })
    .unwrap();
    let dust = Dust::new(&gas, Stopping::Constant(0.5), |x| {
        (split(x)[1], velocity(x))
    });
    (gas, dust)
}

// Exact integrals of the *continuous* vacuum kernel between z = 0 and 6.
// For k > 0, completing the square shifts the Gaussian by +k below and
// -k above the observation point. For k = 0 use 2πG |z-z'| directly.
fn column(z: f64, centre: f64, k: f64) -> [f64; 2] {
    let integral = |a: f64, b: f64, c: f64| {
        let erf = |x: f64| libm::erf((x - c) * FRAC_1_SQRT_2);
        (PI / 2.0).sqrt() * (erf(b) - erf(a))
    };
    let d = z - centre;
    let below = (0.5 * k * k - k * d).exp() * integral(0.0, z, centre + k);
    let above = (0.5 * k * k + k * d).exp() * integral(z, WIDTH, centre - k);
    let potential = if k == 0.0 {
        let rho = |s: f64| (-0.5 * (s - centre).powi(2)).exp();
        TAU * (d * (below - above) + 2.0 * rho(z) - rho(0.0) - rho(WIDTH))
    } else {
        -TAU * (below + above) / k
    };
    [potential, TAU * (above - below)]
}

fn exact([x, y, z]: Vec3, offset: f64, shear: f64, product: bool) -> [f64; 4] {
    if !product {
        let [phi, gz] = column(z, 3.0 + offset, 0.0);
        return [phi, 0.0, 0.0, gz];
    }
    // cos(kx) cos(k(y + s x)) is a sum of two different tilted waves.
    let mut sum = [0.0; 4];
    for kx in [WAVE * (shear + 1.0), WAVE * (shear - 1.0)] {
        let [phi, gz] = column(z, 3.0, kx.hypot(WAVE));
        let (sin, cos) = (kx * x + WAVE * y).sin_cos();
        let wave = [phi * cos, kx * phi * sin, WAVE * phi * sin, gz * cos];
        for (total, value) in sum.iter_mut().zip(wave) {
            *total += 0.5 * value;
        }
    }
    sum
}

fn solve(n: usize, offset: f64, shear: f64, amplitude: f64) -> DiscBox {
    let (gas, dust) = fluids(n, offset, shear, amplitude);
    DiscBox::from_fluids(ORBIT, LIMITS, physics(n), gas, Some(dust)).unwrap()
}

// Test each positive realization before differencing its field.
fn residual(disc: &DiscBox) -> f64 {
    let mut total = [0.0; 3];
    let mut scale_sum = 0.0;
    let grains = &disc.dust.as_ref().unwrap().cells;
    for ((gas, dust), &pull) in disc.gas.cells.iter().zip(grains).zip(&disc.pull) {
        let force = scale(gas.mass + dust.mass, pull);
        total = add(total, force);
        scale_sum += norm(force);
    }
    norm(total) / scale_sum
}

fn ladder(offset: f64, shear: f64, product: bool) {
    let mut previous = [f64::INFINITY; 4];
    for n in [16, 32] {
        let plus = solve(n, offset, shear, if product { 0.5 } else { 0.0 });
        let minus = product.then(|| solve(n, offset, shear, -0.5));
        let mut imbalance = residual(&plus);
        assert!(imbalance.is_finite());
        if let Some(other) = &minus {
            let other = residual(other);
            assert!(other.is_finite());
            imbalance = imbalance.max(other);
        }
        let mut peak = [0.0_f64; 4];
        let mut error = [0.0_f64; 4];
        for i in 0..n.pow(3) {
            let x = plus.gas.domain.wrap(plus.gas.center(i));
            let reference = exact(x, offset, shear, product);
            let field = |d: &DiscBox| [d.potential[i], d.pull[i][0], d.pull[i][1], d.pull[i][2]];
            let a = field(&plus);
            let b = minus.as_ref().map_or([0.0; 4], field);
            for j in 0..4 {
                let difference = (a[j] - b[j] - reference[j]).abs();
                assert!(difference.is_finite());
                peak[j] = peak[j].max(reference[j].abs());
                error[j] = error[j].max(difference);
            }
        }
        for j in 0..4 {
            if peak[j] > 0.0 {
                error[j] /= peak[j];
            }
        }
        let [phi, x, y, z] = error;
        println!(
            "JOINT {offset} {shear} {product} {n} {phi:.12e} {x:.12e} {y:.12e} {z:.12e} {imbalance:.12e}"
        );
        assert!(imbalance < 1e-10);
        let limit = match (product, n) {
            (false, 16) => 0.01,
            (false, _) => 0.004,
            (true, 16) => 0.12,
            (true, _) => 0.03,
        };
        for j in 0..4 {
            if peak[j] == 0.0 {
                assert!(error[j] < 2e-12);
            } else {
                assert!(error[j] < limit && error[j] < previous[j], "component {j}");
            }
        }
        previous = error;
    }
}

#[test]
fn centred_column() {
    ladder(0.0, 0.0, false);
}

#[test]
fn displaced_column() {
    ladder(2.0, 0.0, false);
}

#[test]
fn horizontal_product() {
    ladder(0.0, 0.0, true);
}

#[test]
fn sheared_product() {
    ladder(0.0, 0.25, true);
}

#[test]
fn both_fluids_receive_the_same_acceleration() {
    let initial = || fluids(8, 0.0, 0.21, 0.5);
    let (gas, dust) = initial();
    let mut on = DiscBox::from_fluids(ORBIT, LIMITS, physics(16), gas, Some(dust)).unwrap();
    let (gas, dust) = initial();
    let old = DiscBox::new(ORBIT, LIMITS, physics(16), gas)
        .unwrap()
        .with_dust(dust)
        .unwrap();
    assert_eq!(on.pull, old.pull);
    assert_eq!(on.potential, old.potential);
    let (gas, dust) = initial();
    let mut off = DiscBox::from_fluids(ORBIT, LIMITS, Physics::NONE, gas, Some(dust)).unwrap();
    // Difference two complete steps at fixed initial data. Keep cell names
    // fixed by skipping the step-zero sort. The comparison is a derivative.
    let dt = 1e-6;
    for disc in [&mut on, &mut off] {
        disc.steps = 1;
        disc.step(dt).unwrap();
        assert_eq!(disc.time, dt);
    }
    let peak = old.pull.iter().map(|&g| norm(g)).fold(0.0, f64::max);
    let mut worst = [0.0_f64; 2];
    for (i, &g) in old.pull.iter().enumerate() {
        let velocities = |d: &DiscBox| {
            [
                d.gas.cells[i].velocity(),
                d.dust.as_ref().unwrap().cells[i].velocity(),
            ]
        };
        for (error, (a, b)) in worst
            .iter_mut()
            .zip(velocities(&on).into_iter().zip(velocities(&off)))
        {
            let delta = norm(sub(scale(1.0 / dt, sub(a, b)), g)) / peak;
            assert!(delta.is_finite());
            *error = error.max(delta);
        }
    }
    println!("KICKS {:.12e} {:.12e}", worst[0], worst[1]);
    assert!(worst.into_iter().all(|e| e < 1e-4));
}

#[test]
fn local_boxes_do_not_exchange_without_distributed_work() {
    use mhd_parallel::peers::{Peers, scope};
    use std::sync::Arc;

    // Fail immediately instead of blocking if a local constructor starts a
    // collective while another rank is doing unrelated work.
    struct LocalOnly;
    impl Peers for LocalOnly {
        fn rank(&self) -> usize {
            0
        }
        fn size(&self) -> usize {
            2
        }
        fn exchange(&self, _: Vec<Vec<f64>>, _: &[usize]) -> Result<Vec<Vec<f64>>, String> {
            panic!("unexpected collective for an undivided box without self-gravity")
        }
    }

    let (gas, dust) = fluids(4, 0.0, 0.0, 0.0);
    assert!(gas.part().is_none());
    scope(Arc::new(LocalOnly), || {
        let gas_only = DiscBox::new(ORBIT, LIMITS, Physics::NONE, gas).unwrap();
        let both = gas_only.with_dust(dust).unwrap();
        assert_eq!(both.pull, vec![[0.0; 3]; both.gas.len()]);
        let mut bad = both.dust.unwrap();
        bad.cells[0].mass = -1.0;
        assert!(matches!(
            DiscBox::from_fluids(ORBIT, LIMITS, Physics::NONE, both.gas, Some(bad)),
            Err(DiscError::Gravity(_))
        ));
    });
}

#[test]
fn invalid_deposits_are_rejected_on_every_peer() {
    for case in 0..5 {
        let results = local::run(2, |rank| {
            let (mut gas, mut dust) = fluids(4, 0.0, 0.0, 0.0);
            if rank == 1 {
                match case {
                    0 => {
                        dust.cells.pop();
                    }
                    1 => dust.cells[0].mass = -0.1 * gas.cells[0].mass,
                    2 => gas.cells[0].mass = -0.1 * dust.cells[0].mass,
                    3 => dust.cells[0].mass = f64::INFINITY,
                    _ => {}
                }
            }
            let grains = (case != 4 || rank == 0).then_some(dust);
            matches!(
                DiscBox::from_fluids(ORBIT, LIMITS, physics(16), gas, grains),
                Err(DiscError::Gravity(_))
            )
        });
        assert_eq!(results, [true; 2]);
    }
}
