//! Gravity of a layer against exact potentials.
//! See `benchmarks/discs/shearing-box/PROTOCOL.md`.

use galaxy_sim::{
    disc::Orbit,
    layer::{Layer, Pull},
    vector::{Vec3, add, norm, scale, sub},
    voronoi::Domain,
};
use std::f64::consts::{PI, TAU};

const ORBIT: Orbit = Orbit {
    rate: 1.0,
    shear: 1.5,
};
const WIDTH: Vec3 = [6.0, 6.0, 6.0];

fn accuracy(n: usize) -> Layer {
    Layer {
        grid: [n; 3],
        softening: 1e-3,
        split: 1.2,
        cutoff: 5.0,
    }
}

/// n³ points of a density that need not be positive as two sets of masses.
fn field(
    domain: &Domain,
    n: usize,
    layer: Layer,
    density: impl Fn(Vec3) -> f64,
) -> (Vec<Vec3>, Pull) {
    let h: Vec3 = domain.width.map(|w| w / n as f64);
    let places: Vec<Vec3> = (0..n * n * n)
        .map(|i| {
            let k = [i / (n * n), i / n % n, i % n];
            std::array::from_fn(|a| (k[a] as f64 + 0.5) * h[a])
        })
        .collect();
    let part = |sign: f64| {
        let rows: Vec<[f64; 4]> = places
            .iter()
            .map(|&x| {
                [
                    x[0],
                    x[1],
                    x[2],
                    (sign * density(x)).max(0.0) * h[0] * h[1] * h[2],
                ]
            })
            .collect();
        layer.pull(domain, &rows, 1.0).unwrap()
    };
    let (plus, minus) = (part(1.0), part(-1.0));
    let sum = Pull {
        acceleration: plus
            .acceleration
            .iter()
            .zip(&minus.acceleration)
            .map(|(a, b)| sub(*a, *b))
            .collect(),
        potential: plus
            .potential
            .iter()
            .zip(&minus.potential)
            .map(|(a, b)| a - b)
            .collect(),
    };
    (places, sum)
}

/// Eq. (17) of Rendon Restrepo & Gressel (2026) for a Gaussian layer. Its force.
#[test]
fn a_gaussian_layer_pulls_towards_its_middle() {
    let domain = ORBIT.domain(WIDTH, true);
    for middle in [3.0, 5.0] {
        for (n, limit) in [(16, 0.01), (32, 0.004)] {
            let mut layer = accuracy(n);
            layer.softening = 0.05;
            let (places, pull) = field(&domain, n, layer, |x| {
                (-0.5 * (x[2] - middle).powi(2)).exp()
            });
            let erf = |z: f64| libm::erf(z / 2.0_f64.sqrt());
            let mut worst = 0.0_f64;
            for (x, g) in places.iter().zip(&pull.acceleration) {
                // 2 π G times the mass below minus the mass above.
                let sum = 2.0 * erf(x[2] - middle) - erf(-middle) - erf(6.0 - middle);
                let exact = -2.0 * PI * (0.5 * PI).sqrt() * sum;
                worst = worst.max(norm(sub(*g, [0.0, 0.0, exact])));
            }
            let error = worst / (4.0 * PI * (0.5 * PI).sqrt());
            println!("layer at {middle} n {n}: error {error:.2e} of the largest");
            assert!(error < limit, "layer at {middle}, {n}: {error}");
        }
    }
}

/// A sheared wave in the plane with a Gaussian profile across it.
#[test]
fn a_wave_in_a_layer_has_the_exact_potential() {
    for time in [0.0, 0.31, 1.7] {
        let domain = ORBIT.domain(WIDTH, true).later(time);
        let ky = TAU / WIDTH[1];
        let kx = -TAU / WIDTH[0] + 1.5 * ky * time;
        let k = kx.hypot(ky);
        for (n, limit) in [(16, 0.1), (32, 0.02)] {
            let mut layer = accuracy(n);
            layer.softening = 0.05;
            let wave = |x: Vec3| kx * x[0] + ky * x[1];
            let (places, pull) = field(&domain, n, layer, |x| {
                wave(x).cos() * (-0.5 * (x[2] - 3.0).powi(2)).exp()
            });
            // By quadrature: -2 π / k times the integral of exp(-k |z - z'|) ρ.
            let profile = |z: f64| {
                let steps = 6000;
                let h = 6.0 / f64::from(steps);
                let mut sum = 0.0;
                for i in 0..steps {
                    let s = (f64::from(i) + 0.5) * h;
                    sum += h * (-k * (z - s).abs() - 0.5 * (s - 3.0).powi(2)).exp();
                }
                -TAU / k * sum
            };
            let profiles: Vec<f64> = (0..n)
                .map(|i| profile((i as f64 + 0.5) * 6.0 / n as f64))
                .collect();
            let top = profiles.iter().fold(0.0_f64, |a, b| a.max(b.abs()));
            let (mut worst, mut push) = (0.0_f64, 0.0_f64);
            for (i, x) in places.iter().enumerate() {
                let potential = profiles[i % n];
                worst = worst.max((pull.potential[i] - potential * wave(*x).cos()).abs());
                let along = scale(potential * wave(*x).sin(), [kx, ky, 0.0]);
                let [a, b, _] = sub(pull.acceleration[i], along);
                push = push.max(a.hypot(b));
            }
            let (worst, push) = (worst / top, push / (k * top));
            println!("wave t {time} n {n}: potential {worst:.2e} force {push:.2e}");
            assert!(
                worst < limit && push < limit,
                "t {time}, {n}: {worst} {push}"
            );
        }
    }
}

/// Different grids must agree on the force between scattered points.
#[test]
fn points_do_not_feel_the_grid() {
    let mut state = 11_u64;
    let mut next = move || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 33) as f64 / (1_u64 << 31) as f64
    };
    let width = [4.0, 6.0, 2.0];
    let domain = ORBIT.domain(width, true).later(0.77);
    let rows: Vec<[f64; 4]> = (0..500)
        .map(|_| {
            [
                width[0] * next(),
                width[1] * next(),
                width[2] * next(),
                0.5 + next(),
            ]
        })
        .collect();
    let find = |n: usize, split: f64, cutoff: f64| {
        let layer = Layer {
            grid: [2 * n, 3 * n, n],
            softening: 0.02,
            split,
            cutoff,
        };
        layer.pull(&domain, &rows, 1.0).unwrap().acceleration
    };
    let best = find(48, 1.6, 7.0);
    let size = (best.iter().map(|g| norm(*g).powi(2)).sum::<f64>() / 500.0).sqrt();
    for (n, split, cutoff) in [
        (24, 1.0, 5.0),
        (24, 1.2, 5.0),
        (24, 1.2, 6.0),
        (32, 1.6, 7.0),
    ] {
        let found = find(n, split, cutoff);
        let square = found
            .iter()
            .zip(&best)
            .map(|(a, b)| norm(sub(*a, *b)).powi(2))
            .sum::<f64>();
        let error = (square / 500.0).sqrt() / size;
        println!("points {n} {split} {cutoff}: {error:.2e}");
        assert!(error < 2e-3, "{n} {split} {cutoff}: {error}");
    }
    // All forces are pairs, but across the sides only their sum along x and y.
    let sum = rows
        .iter()
        .zip(&best)
        .fold([0.0; 3], |sum, (row, g)| add(sum, scale(row[3], *g)));
    let sum = norm(sum) / (500.0 * size);
    println!("sum of all forces {sum:.1e}");
    assert!(sum < 1e-10, "{sum}");
}

/// More processes than waves of the grid along y, so that some have none.
#[test]
fn processes_that_share_the_layer_change_nothing() {
    let mut next = galaxy_sim::disc::random(5);
    let domain = ORBIT.domain(WIDTH, true).later(0.4);
    let matter: Vec<[f64; 4]> = (0..2000)
        .map(|i| {
            // Most of the matter is in one corner.
            let size = if i % 4 == 0 { 1.0 } else { 0.3 };
            let place = WIDTH.map(|w| w * size * next());
            [place[0], place[1], place[2], 1.0 + next()]
        })
        .collect();
    let run = |_| {
        accuracy(16)
            .pull(&domain, &matter, 1.0)
            .map(|p| (p.acceleration, p.potential))
    };
    let alone = run(0).unwrap();
    for size in [2, 5, 11] {
        for found in mhd_parallel::peers::local::run(size, run) {
            assert!(found.unwrap() == alone, "{size} processes");
        }
    }
}
