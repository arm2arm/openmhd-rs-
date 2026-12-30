//! Small direct pair calculation, independent of the tree and clock recursion.
use super::*;
use crate::{
    cosmic::{Accuracy, BlackHole, Dark, GAMMA, K08Config, Star, StarConfig},
    gas::{Gas, Motion, Primitive},
    voronoi::Domain,
};
use cosmology::{FlatLambdaCdm, ParticleMesh};
use galaxy_types::CellId;

const G: f64 = 43.018_708_368_144_7;
const L: f64 = 50.;
const EPS: f64 = 0.5;
const A: f64 = 0.25;
const END: f64 = 0.250025;

fn setup() -> Universe {
    let background = FlatLambdaCdm::new(100., 1., G).unwrap();
    let total = background.mean_density_today() * L.powi(3);
    let accuracy = Accuracy {
        mesh: 32,
        softening: EPS,
        opening: 0.,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 100.,
    };
    let sites = (0..64)
        .map(|i| [i % 4, i / 4 % 4, i / 16].map(|x| (x as f64 + 0.5) * L / 4.))
        .collect();
    let gas = Gas::new(Domain::cube(L, true), GAMMA, Motion::Flow, sites, |_| {
        Primitive {
            density: 0.1 * background.mean_density_today(),
            velocity: [0.; 3],
            pressure: 0.01,
            tracers: [0.; 4],
        }
    })
    .unwrap();
    let dark = [
        (0.55, [49.8, 25., 25.]),
        (0.19, [0.8, 25.1, 25.]),
        (0.16, [6., 25., 25.]),
    ]
    .into_iter()
    .map(|(m, position)| Dark {
        mass: m * total,
        position,
        velocity: [m, -0.5 * m, 0.2],
    })
    .collect();
    let mut run = Universe::new(background, accuracy, 0.24, gas, dark).unwrap();
    run.enable_stars(StarConfig {
        h: 0.678,
        target_mass: 1e-5,
        seed: [17; 32],
        wind: None,
    })
    .unwrap();
    run.enable_k08(K08Config {
        seed_a: A,
        anchor: 0,
        radius_kpc_h: 245.,
    })
    .unwrap();
    // Pure gravity fixture. Partition the first mass without a source step.
    run.a = A;
    run.dark[0].mass = 0.34 * total;
    let s = run.sources.as_mut().unwrap();
    for (i, (m, position)) in [(0.09, [49.6, 25.3, 25.]), (0.07, [4., 26., 25.])]
        .into_iter()
        .enumerate()
    {
        s.stars.push(Star {
            id: ParticleId::new(EntityId::new(0, 67 + i as u64)),
            parent: CellId::new(EntityId::new(0, i as u64)),
            step: 1,
            birth_a: A,
            birth_seconds: 1.,
            mass: m * total,
            metals: 0.,
            thermal: 0.,
            position,
            velocity: [0.02, -m, 0.5],
        });
    }
    s.k08.as_mut().unwrap().hole = Some(BlackHole {
        mass: 0.05 * total,
        position: [0., 25.3, 25.3],
        velocity: [-0.8, 0.04, 0.3],
        metals: 0.,
        active_since: None,
    });
    run.attract(true).unwrap();
    run
}

fn rows(run: &Universe) -> Vec<Dark> {
    let h = run.black_hole().unwrap();
    let mut out = run.dark.clone();
    out.extend(run.stars().iter().map(|s| Dark {
        mass: s.mass,
        position: s.position,
        velocity: s.velocity,
    }));
    out.push(Dark {
        mass: h.mass,
        position: h.position,
        velocity: h.velocity,
    });
    out
}

// Three-point Gaussian quadrature integrates each degree-five piece of
// the cubic spline shell mass exactly. Subtract the enclosed Gaussian.
fn radial(r: f64) -> f64 {
    let rs = 1.5 * L / 32.;
    assert!(r > 0. && r < 6. * rs);
    let x = (r / (2.8 * EPS)).min(1.);
    let integrate = |lo: f64, hi: f64| {
        let mid = (lo + hi) * 0.5;
        let half = (hi - lo) * 0.5;
        let f = |u: f64| {
            32. * u
                * u
                * if u < 0.5 {
                    1. - 6. * u * u + 6. * u.powi(3)
                } else {
                    2. * (1. - u).powi(3)
                }
        };
        let d = 0.6_f64.sqrt() * half;
        half * (5. * (f(mid - d) + f(mid + d)) + 8. * f(mid)) / 9.
    };
    let spline = integrate(0., x.min(0.5)) + integrate(x.min(0.5), x);
    let z = r / (2. * rs);
    (spline - libm::erf(z) + 2. * z * (-z * z).exp() / std::f64::consts::PI.sqrt()) / r.powi(3)
}

// Exact integrals in an Einstein-de Sitter universe. Arguments are ln(a).
fn kick(x: f64, y: f64) -> f64 {
    (x / 2.).exp() * ((y - x) / 2.).exp_m1() / 50.
}
fn drift(x: f64, y: f64) -> f64 {
    (-x / 2.).exp() * (-((x - y) / 2.).exp_m1()) / 50.
}

fn oracle(p: &mut [Dark], bins: &[usize], end: f64) {
    let n = 1 << bins.iter().max().unwrap();
    let mut grid = vec![0.; n + 1];
    grid[0] = A.ln();
    grid[n] = end.ln();
    let mut stride = n;
    while stride > 1 {
        for i in (0..n).step_by(stride) {
            grid[i + stride / 2] = (grid[i] + grid[i + stride]) / 2.;
        }
        stride /= 2;
    }
    for t in 0..=n {
        for j in 1..p.len() {
            for i in 0..j {
                let stride = n >> bins[i].max(bins[j]);
                if t % stride != 0 {
                    continue;
                }
                let mut weight = 0.;
                if t > 0 {
                    weight += kick((grid[t - stride] + grid[t]) / 2., grid[t]);
                }
                if t < n {
                    weight += kick(grid[t], (grid[t] + grid[t + stride]) / 2.);
                }
                let middle = (grid[0] + grid[n]) / 2.;
                if t == 0 {
                    weight -= kick(grid[0], middle);
                }
                if t == n {
                    weight -= kick(middle, grid[n]);
                }
                let delta = [0, 1, 2].map(|k| {
                    let d = p[j].position[k] - p[i].position[k];
                    d - L * (d / L).round()
                });
                let r = delta.iter().map(|d| d * d).sum::<f64>().sqrt();
                let f = G * weight * radial(r);
                for (k, d) in delta.into_iter().enumerate() {
                    p[i].velocity[k] += p[j].mass * f * d;
                    p[j].velocity[k] -= p[i].mass * f * d;
                }
            }
        }
        if t < n {
            for row in &mut *p {
                for (x, v) in row.position.iter_mut().zip(row.velocity) {
                    *x = (*x + drift(grid[t], grid[t + 1]) * v).rem_euclid(L);
                }
            }
        }
    }
}

#[test]
fn periodic_dark_stellar_sink_pairs_follow_faster_partner() {
    let mut run = setup();
    let mut expected = rows(&run);
    let raw: Vec<_> = expected
        .iter()
        .enumerate()
        .map(|(i, p)| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(0, i as u64)),
                p.mass,
                p.position,
                p.velocity,
            )
            .unwrap()
        })
        .collect();
    let g = ParticleMesh::gaussian_split_tsc(32, L, EPS)
        .unwrap()
        .with_short_cutoff(6.)
        .unwrap()
        .forces(&raw, G)
        .unwrap();
    let norms: Vec<_> = g
        .iter()
        .map(|v| v.iter().map(|x| x * x).sum::<f64>().sqrt())
        .collect();
    let h = 100. / END.powf(1.5);
    let width = (END / A).ln();
    // The strongest acceleration calls for five intervals before rounding.
    let eta = norms.iter().copied().fold(0., f64::max) * (width / (5. * h)).powi(2)
        / (2. * EPS * A.powi(3));
    let bins: Vec<usize> = norms
        .iter()
        .map(|g| {
            let limit = h * (2. * eta * EPS * A.powi(3) / g).sqrt();
            (0..=8)
                .find(|b| width / ((1u32 << b) as f64) <= limit)
                .unwrap()
        })
        .collect();
    assert!(bins.iter().any(|b| *b != bins[0]));
    let first = kick(A.ln(), (A.ln() + END.ln()) / 2.);
    for (p, g) in expected.iter_mut().zip(&run.pull()[64..]) {
        for (u, a) in p.velocity.iter_mut().zip(g) {
            *u += first * a;
        }
    }
    let before = expected.clone();
    oracle(&mut expected, &bins, END);
    let layout = LocalLayout(NonZeroUsize::MIN);
    let report = run.particle_drift(&layout, END, eta, 8).unwrap();
    let hist = |b: &[usize]| {
        (0..=3)
            .map(|i| b.iter().filter(|&&v| v == i).count())
            .collect::<Vec<_>>()
    };
    assert_eq!(report.gravity.finest_intervals, 8);
    assert_eq!(report.dark_per_bin, hist(&bins[..3]));
    assert_eq!(report.stars_per_bin, hist(&bins[3..5]));
    assert_eq!(report.hole_bin, Some(bins[5] as u8));
    let actual = rows(&run);
    let mut dx: f64 = 0.;
    let mut du: f64 = 0.;
    let mut scale: f64 = 1.;
    let mut net = [0.; 3];
    let mut absolute = 0.;
    for ((a, e), b) in actual.iter().zip(&expected).zip(&before) {
        for (k, total) in net.iter_mut().enumerate() {
            dx = dx.max((a.position[k] - e.position[k]).abs());
            du = du.max((a.velocity[k] - e.velocity[k]).abs());
            scale = scale.max(b.velocity[k].abs()).max(e.velocity[k].abs());
            *total += a.mass * (a.velocity[k] - b.velocity[k]);
            absolute += a.mass * b.velocity[k].abs();
        }
    }
    let residue = net.into_iter().map(f64::abs).fold(0., f64::max) / absolute;
    println!(
        "eta={eta:e} bins={bins:?} dx/L={:e} du/scale={:e} dp={residue:e}",
        dx / L,
        du / scale
    );
    assert!(dx / L < 1e-11 && du / scale < 1e-11 && residue < 1e-11);
}

// The MPI source intervals are so short that the position difference is
// only a few ulps. Separate the short-pair drift here over a longer arc.
const ARC: f64 = 0.25025;

fn sample(points: &[Dark]) {
    for (i, p) in points.iter().enumerate() {
        println!("ORBIT {i} {:?} {:?}", p.position, p.velocity);
    }
}

fn production(eta: f64, intervals: u32) {
    let mut run = setup();
    let report = run
        .particle_drift(&LocalLayout(NonZeroUsize::MIN), ARC, eta, 8)
        .unwrap();
    println!(
        "GRAVITY {eta:e} {intervals} {:?}",
        report.gravity.particles_per_bin
    );
    assert_eq!(report.gravity.finest_intervals, intervals);
    assert_eq!(report.gravity.particles_per_bin.iter().sum::<usize>(), 6);
    sample(&rows(&run));
}

fn reference(level: usize) {
    let run = setup();
    let mut p = rows(&run);
    let first = kick(A.ln(), (A.ln() + ARC.ln()) / 2.);
    for (q, g) in p.iter_mut().zip(&run.pull()[64..]) {
        for (u, a) in q.velocity.iter_mut().zip(g) {
            *u += first * a;
        }
    }
    oracle(&mut p, &[level; 6], ARC);
    println!("REFERENCE {}", 1 << level);
    sample(&p);
}

#[test]
fn arc_shared() {
    production(1., 1);
}
#[test]
fn arc_8() {
    production(0.00032, 8);
}
#[test]
fn arc_16() {
    production(0.00008, 16);
}
#[test]
fn arc_32() {
    production(0.00002, 32);
}
#[test]
fn direct_512() {
    reference(9);
}
#[test]
fn direct_1024() {
    reference(10);
}
