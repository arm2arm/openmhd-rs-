use super::*;
use crate::Multipole;
use std::array::from_fn;
use std::f64::consts::{FRAC_2_SQRT_PI, PI};

const G: f64 = 1.3;
const LIMIT: usize = 300_000;
const MASS: [f64; 8] = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];

fn mesh() -> ParticleMesh {
    ParticleMesh::gaussian_split(32, 2., 0.01)
        .unwrap()
        .with_octree(0., Multipole::Quadrupole)
        .unwrap()
}

fn point(i: u64, mass: f64, x: Vec3) -> ComovingParticle {
    ComovingParticle::from_canonical_momentum(
        ParticleId::new(EntityId::new(9, i)),
        mass,
        x,
        [0.; 3],
    )
    .unwrap()
}

fn check(x: f64, y: f64) {
    assert!((x - y).abs() < 2e-11, "{x} vs {y}");
}

fn total_acceleration(v: &VolumeShort) -> Vec<Vec3> {
    let a = &v.interactions.from_gas;
    let b = &v.interactions.from_particles;
    a.gas
        .iter()
        .chain(&a.particles)
        .zip(b.gas.iter().chain(&b.particles))
        .map(|(x, y)| from_fn(|k| x[k] + y[k]))
        .collect()
}

#[test]
fn reciprocal_short_force_energy_and_seams() {
    let pm = mesh();
    let x = [[1.94, 0.5, -0.2], [0.01, 0.47, 1.83], [0.01, 0.47, 1.83]];
    let run = |shift: Vec3| {
        let g = geometry(2, 0.043, shift);
        let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
        let p: Vec<_> = x
            .iter()
            .enumerate()
            .map(|(i, v)| point(i as u64, 0.1 + 0.1 * i as f64, from_fn(|k| v[k] + shift[k])))
            .collect();
        let v = map.direct_short(&g, &MASS, &p, G, 0, LIMIT).unwrap();
        let tree = pm.tree_short(&p, G).unwrap();
        assert_eq!(tree.exact_pairs, 3);
        check(v.interactions.particle_pairs, tree.energy);
        for (f, t) in v
            .interactions
            .from_particles
            .particles
            .iter()
            .zip(tree.acceleration)
        {
            for k in 0..3 {
                check(f[k], t[k]);
            }
        }
        let m = MASS.into_iter().chain(p.iter().map(ComovingParticle::mass));
        let phi = v.gas_potential.iter().chain(&v.particle_potential);
        check(
            v.energy(),
            0.5 * m.clone().zip(phi).map(|(m, v)| m * v).sum::<f64>(),
        );
        let field = total_acceleration(&v);
        for k in 0..3 {
            check(m.clone().zip(&field).map(|(m, f)| m * f[k]).sum(), 0.);
        }
        v
    };
    let a = run([0.; 3]);
    let b = run([2.25, -0.5, -1.25]);
    check(a.energy(), b.energy());
    for (x, y) in total_acceleration(&a)
        .into_iter()
        .zip(total_acceleration(&b))
    {
        for k in 0..3 {
            check(x[k], y[k]);
        }
    }
}

#[test]
fn mass_and_position_derivatives() {
    let pm = mesh();
    let g = geometry(2, 0.027, [0.17; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let sample = |gas: f64, dm: f64, dx: f64| {
        let mut m = MASS;
        m[3] += gas;
        let p = [
            point(0, 0.3 + dm, [1.99 + dx, 0.45, 0.07]),
            point(1, 0.2, [0.2, 0.35, 0.1]),
        ];
        map.direct_short(&g, &m, &p, G, 0, LIMIT).unwrap()
    };
    let v = sample(0., 0., 0.);
    let h = 1e-6;
    let derivative = |plus: VolumeShort, minus: VolumeShort, want: f64| {
        let d = (plus.energy() - minus.energy()) / (2. * h);
        assert!((d - want).abs() < 2e-7, "{d} vs {want}");
    };
    derivative(sample(h, 0., 0.), sample(-h, 0., 0.), v.gas_potential[3]);
    derivative(
        sample(0., h, 0.),
        sample(0., -h, 0.),
        v.particle_potential[0],
    );
    derivative(
        sample(0., 0., h),
        sample(0., 0., -h),
        -0.3 * total_acceleration(&v)[8][0],
    );
}

#[test]
fn one_cell_keeps_the_finite_gas_diagonal() {
    let pm = mesh();
    let g = geometry(1, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let v = map.direct_short(&g, &[1.], &[], G, 0, 24).unwrap();
    assert_eq!(v.sites, 24);
    assert_eq!(v.interactions.from_gas.gas, [[0.; 3]]);
    check(v.interactions.gas_particle, 0.);
    check(v.interactions.particle_pairs, 0.);
    // The cube's 24 equal tetrahedra have centroids at signed
    // permutations of (3/4, 1/2, 0) about (1, 1, 1).
    let mut p = Vec::new();
    for a in 0..3 {
        for b in (0..3).filter(|&b| b != a) {
            for x in [0.25, 1.75] {
                for y in [0.5, 1.5] {
                    let mut r = [1.; 3];
                    r[a] = x;
                    r[b] = y;
                    p.push(point(p.len() as u64, 1. / 24., r));
                }
            }
        }
    }
    let off = pm.tree_short(&p, G).unwrap().energy;
    let zero = -1. / 0.01 + FRAC_2_SQRT_PI / (3. / 16.) + libm::erfc(4.) / 0.75;
    check(v.energy(), off + 0.5 * G * zero / 24.);
    check(v.gas_potential[0], 2. * v.energy());
    let seam = [point(0, 0.5, [0.; 3]), point(1, 0.25, [2.; 3])];
    let both = map.direct_short(&g, &[1.], &seam, G, 0, 26).unwrap();
    check(both.interactions.particle_pairs, 0.125 * G * zero);
    assert_eq!(both.interactions.from_particles.particles, [[0.; 3]; 2]);
    let single = map.direct_short(&g, &[1.], &seam[..1], G, 0, 25).unwrap();
    assert_eq!(single.interactions.particle_pairs, 0.);
    assert_eq!(single.interactions.from_particles.particles, [[0.; 3]]);
    // Finite inputs can still overflow the gas binding or a pair force.
    assert_eq!(
        map.direct_short(&g, &[1e155], &[], G, 0, 24),
        Err(Error::Nonrepresentable("short binding"))
    );
    let heavy = [point(0, 1e153, [0.; 3]), point(1, 1e153, [0.01, 0., 0.])];
    assert_eq!(
        map.direct_short(&g, &[1.], &heavy, G, 0, 26),
        Err(Error::Nonrepresentable("short acceleration"))
    );
    assert_eq!(map.direct_short(&g, &[1.], &[], G, 0, 24).unwrap(), v);
}

#[test]
fn short_rejects_bad_inputs_before_the_walk() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let other = geometry(2, 0.03, [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let plain = ParticleMesh::new(4, 2.).unwrap();
    let wrong = plain.volume_cic(&g, LIMIT).unwrap();
    let p = point(0, 1., [0.; 3]);
    assert!(wrong.direct_short(&g, &MASS, &[], G, 0, LIMIT).is_err());
    assert!(map.direct_short(&other, &MASS, &[], G, 0, LIMIT).is_err());
    assert!(map.direct_short(&g, &[0.; 8], &[], G, 0, LIMIT).is_err());
    assert!(
        map.direct_short(&g, &MASS, &[], f64::NAN, 0, LIMIT)
            .is_err()
    );
    assert!(map.direct_short(&g, &MASS, &[p, p], G, 0, LIMIT).is_err());
    assert_eq!(
        map.direct_short(&g, &MASS, &[p], G, 0, 192),
        Err(Error::Allocation)
    );
    assert_eq!(
        map.direct_short(&g, &MASS, &[], G, u32::MAX, LIMIT),
        Err(Error::Allocation)
    );
    assert!(map.direct_short(&g, &MASS, &[p], G, 0, 193).is_ok());
}

// Independent radial mass-shell integrals, exchanging the order of
// integration in ∫ r^j D(r) dr. The compact density has a break at q=1/2.
fn moment(power: i32) -> f64 {
    let integrate = |f: &dyn Fn(f64) -> f64| {
        const N: usize = 2048;
        (0..=N)
            .map(|i| {
                let w = if i == 0 || i == N {
                    1.
                } else if i % 2 == 0 {
                    2.
                } else {
                    4.
                };
                w * f(i as f64 / N as f64)
            })
            .sum::<f64>()
            / (3. * N as f64)
    };
    let shell = |r: f64| (0.75_f64.powi(power) - r.powi(power)) / f64::from(power);
    let spline = integrate(&|q| {
        let rho = if q < 0.5 {
            1. - 6. * q * q + 6. * q.powi(3)
        } else {
            2. * (1. - q).powi(3)
        };
        32. * q * q * rho * shell(0.028 * q)
    });
    let gaussian = integrate(&|q| {
        let t = 4. * q;
        16. * t * t * (-t * t).exp() * shell(0.75 * q) / PI.sqrt()
    });
    spline - gaussian
}

fn octant_errors(map: &VolumeCic<'_>, g: &ValidatedGeometry3, depth: u32) -> [f64; 3] {
    let v = map
        .direct_short(g, &[1.; 8], &[point(0, 1., [0.; 3])], G, depth, LIMIT)
        .unwrap();
    assert_eq!(v.sites, 1 + 192 * 8usize.pow(depth));
    let force = G * PI / 4. * moment(1);
    let cross = -8. * G * PI / 6. * moment(2);
    let field = &v.interactions.from_particles.gas;
    let mut max_error = 0_f64;
    for (cell, row) in g.cells().iter().zip(field) {
        for (&x, &a) in cell.generator.position.iter().zip(row) {
            let sign = if x < 1. { -1. } else { 1. };
            assert!(a * sign > 0.);
            max_error = max_error.max((a - sign * force).abs());
        }
    }
    let errors = [
        max_error,
        (v.interactions.gas_particle - cross).abs(),
        (v.interactions.gas_self - 4. * cross).abs(),
    ];
    eprintln!(
        "OCTANT {depth} {} {force:.16e} {cross:.16e} {errors:?}",
        v.sites
    );
    errors
}

#[test]
fn octant_components_point_toward_the_periodic_corner() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let _ = octant_errors(&map, &g, 0);
}

#[test]
#[ignore = "75 million direct pairs, run separately with --release --ignored"]
fn octant_sampling_ladder() {
    let pm = mesh();
    let g = geometry(2, 0., [0.; 3]);
    let map = pm.treepm_volume_long(&g, LIMIT).unwrap();
    let first = octant_errors(&map, &g, 0);
    let _ = octant_errors(&map, &g, 1);
    let last = octant_errors(&map, &g, 2);
    for (a, b) in first.into_iter().zip(last) {
        assert!(b < a, "error grew from {a} to {b}");
    }
}

mod coupled;
mod cross;
mod gas;
