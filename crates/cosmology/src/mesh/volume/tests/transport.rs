use super::*;
mod grid;
use std::f64::consts::TAU;

const CAP: usize = 200_000;
const TOL: f64 = 1e-10;

// Preserve integer winding when crossing the seam. The box width is two.
fn relocate(g: &ValidatedGeometry3, shift: impl Fn(Vec3) -> Vec3) -> ValidatedGeometry3 {
    let sites = g
        .cells()
        .iter()
        .map(|c| {
            let mut p = c.generator;
            let delta = shift(p.position);
            for (k, v) in delta.into_iter().enumerate() {
                let t = p.position[k] + v;
                p.winding.0[k] += (t / 2.).floor() as i64;
                p.position[k] = t.rem_euclid(2.);
            }
            p
        })
        .collect::<Vec<_>>();
    HalfSpaceOracle3::build(g.domain(), &sites).unwrap()
}

fn mode(mesh: &ParticleMesh) -> CicBalance<'_> {
    let n = mesh.side;
    let mut b = (0..mesh.cells)
        .map(|j| {
            let [x, y, z] = [j % n, j / n % n, j / (n * n)].map(|a| TAU * a as f64 / n as f64);
            1. + 0.2 * x.sin() + 0.13 * y.cos() - 0.08 * z.sin() + 0.07 * (x + y + z).cos()
        })
        .collect::<Vec<_>>();
    normalize(&mut b);
    CicBalance::from_factors(mesh, b).unwrap()
}

fn normalize(a: &mut [f64]) {
    let m = a.iter().copied().fold(0., f64::max);
    for v in a {
        *v /= m;
    }
}

fn difference(a: &[f64], b: &[f64]) -> f64 {
    assert_eq!(a.len(), b.len());
    a.iter()
        .zip(b)
        .map(|(x, y)| (x - y).abs())
        .fold(0., f64::max)
}

fn moved_particles(d: Vec3) -> Vec<ComovingParticle> {
    dm().into_iter()
        .map(|p| {
            ComovingParticle::from_canonical_momentum(
                p.id(),
                p.mass(),
                std::array::from_fn(|k| p.position()[k] + d[k]),
                [0.; 3],
            )
            .unwrap()
        })
        .collect()
}

#[test]
fn integer_motion_transports_the_source_across_periodic_images() {
    let g = geometry(3, 0.043, [0.25, 0.17, 0.21]);
    let mesh = ParticleMesh::new(8, 2.).unwrap();
    let b = mode(&mesh);
    let origin = CicOrigin::new(&g).unwrap();
    let m = g
        .cells()
        .iter()
        .enumerate()
        .map(|(i, c)| c.volume * (1. + 0.1 * (i as f64).sin()))
        .collect::<Vec<_>>();
    let old = b.assignment(&g, CAP).unwrap();
    let grid = old.gas_nodes(&g, &m).unwrap();
    let forces = old.forces(&g, &m, &dm(), 1.).unwrap();
    let energy = old.energy(&g, &m, &dm(), 1.).unwrap();
    let dx = [2.25, -0.5, -1.25];
    let shifted = relocate(&g, |_| dx);
    let (a, v) = b.transported(&origin, &shifted, &m, CAP).unwrap();
    let new_grid = v.gas_nodes(&shifted, &m).unwrap();
    for (j, &mass) in grid.iter().enumerate() {
        let dest = (j + 1) % 8 + 8 * ((j / 8 + 6) % 8 + 8 * ((j / 64 + 3) % 8));
        assert!((a.factors()[dest] - b.factors()[j]).abs() < TOL);
        assert!((new_grid[dest] - mass).abs() < TOL);
    }
    let particles = moved_particles(dx);
    let f = v.forces(&shifted, &m, &particles, 1.).unwrap();
    let e = v.energy(&shifted, &m, &particles, 1.).unwrap();
    assert!((e.deposited - energy.deposited).abs() < TOL);
    for (x, y) in forces
        .gas
        .iter()
        .chain(&forces.particles)
        .zip(f.gas.iter().chain(&f.particles))
    {
        assert!(difference(x, y) < TOL);
    }
    let anchored = b
        .assignment(&shifted, CAP)
        .unwrap()
        .forces(&shifted, &m, &particles, 1.)
        .unwrap();
    assert!(difference(&anchored.gas[0], &forces.gas[0]) > 1e-4);
}

#[test]
fn fractional_shift_refines_and_does_not_accumulate_interpolation() {
    let g = geometry(1, 0., [0.4, 0.2, 0.1]);
    let anchor = CicOrigin::new(&g).unwrap();
    let mut errors = Vec::new();
    for n in [8, 16, 32] {
        let mesh = ParticleMesh::new(n, 2.).unwrap();
        let sample = |j: f64| 1. + 0.25 * (TAU * j / n as f64).sin();
        let mut factors = (0..mesh.cells)
            .map(|j| sample((j % n) as f64))
            .collect::<Vec<_>>();
        normalize(&mut factors);
        let b = CicBalance::from_factors(&mesh, factors).unwrap();
        let partial = relocate(&g, |_| [0.5 / n as f64, 0., 0.]);
        let endpoint = relocate(&g, |_| [1. / n as f64, 0., 0.]);
        let eval = |geo| b.transported(&anchor, geo, &[1.], CAP).unwrap().0;
        let a = eval(&endpoint);
        let _mid = eval(&partial);
        assert_eq!(eval(&endpoint).factors(), a.factors());
        let y = &a.factors()[..n];
        let avg = y.iter().sum::<f64>() / n as f64;
        let mut sum = 0.;
        for (j, &v) in y.iter().enumerate() {
            let j = j as f64;
            assert!((v / avg - 0.5 * (sample(j) + sample(j - 1.))).abs() < TOL);
            sum += (v / avg - sample(j - 0.5)).powi(2);
        }
        errors.push((sum / n as f64).sqrt());
    }
    eprintln!("Half-spacing factor RMS {errors:?}");
    for pair in errors.windows(2) {
        assert!(pair[1] > 0. && (pair[0] / pair[1]).log2() >= 1.8);
    }
}

#[test]
fn periodic_shear_uses_current_mass_and_commutes_with_a_rigid_shift() {
    let g = geometry(3, 0.023, [0.31, 0.1, 0.]);
    let shear = |p: Vec3| [0.09 * (TAU * p[1] / 2.).sin(), 0., 0.];
    let h = relocate(&g, shear);
    let mesh = ParticleMesh::new(8, 2.).unwrap();
    let b = mode(&mesh);
    let origin = CicOrigin::new(&g).unwrap();
    let raw = mesh.volume_cic(&h, CAP).unwrap();
    let mut m = h.cells().iter().map(|c| c.volume).collect::<Vec<_>>();
    let uniform = b.transported(&origin, &h, &m, CAP).unwrap().0;
    let exchanged = 0.25 * m[0];
    m[0] -= exchanged;
    m[3] += exchanged;
    let run = || b.transported(&origin, &h, &m, CAP).unwrap();
    let (a, v) = run();
    let (threaded, t) = mhd_parallel::with_threads(4, run).unwrap();
    assert_eq!(a.factors(), threaded.factors());
    assert_eq!(v.rows(), t.rows());
    assert!(difference(a.factors(), uniform.factors()) > 1e-6);
    // Independent row-first accumulation. Use nearest images for this
    // short path and all periodic hats, without the PM stencil routine.
    let mut den = vec![0.; 512];
    let mut delta = vec![[0.; 3]; 512];
    for (i, row) in raw.rows().iter().enumerate() {
        let c = &g.cells()[i];
        let f = &h.cells()[i];
        for &(j, w) in row {
            den[j] += w * m[i];
            for k in 0..3 {
                let x = f.generator.position[k] - c.generator.position[k] + f.centroid_offset[k]
                    - c.centroid_offset[k];
                delta[j][k] += w * m[i] * (x - 2. * (x / 2.).round());
            }
        }
    }
    let xyz = |j: usize| [j % 8, j / 8 % 8, j / 64].map(|u| u as f64);
    let mut expected = vec![0.; 512];
    for (j, out) in expected.iter_mut().enumerate() {
        for (i, &value) in b.factors().iter().enumerate() {
            let mut weight = 1.;
            for (k, shift) in delta[j].iter().enumerate() {
                let d = (xyz(j)[k] - 4. * shift / den[j] - xyz(i)[k])
                    .abs()
                    .rem_euclid(8.);
                weight *= (1. - d.min(8. - d)).max(0.);
            }
            *out += weight * value;
        }
    }
    normalize(&mut expected);
    assert!(difference(&expected, a.factors()) < TOL);
    let p = dm();
    let field = v.forces(&h, &m, &p, 1.).unwrap();
    let shift = [0.25, 0., 0.];
    let shifted = relocate(&g, |x| [shear(x)[0] + shift[0], 0., 0.]);
    let (moved, v2) = b.transported(&origin, &shifted, &m, CAP).unwrap();
    for j in 0..512 {
        assert!((moved.factors()[j / 8 * 8 + (j + 1) % 8] - a.factors()[j]).abs() < TOL);
    }
    let q = moved_particles(shift);
    let other = v2.forces(&shifted, &m, &q, 1.).unwrap();
    for (x, y) in field
        .gas
        .iter()
        .chain(&field.particles)
        .zip(other.gas.iter().chain(&other.particles))
    {
        assert!(difference(x, y) < TOL);
    }
    for k in 0..3 {
        let net = m
            .iter()
            .zip(&field.gas)
            .map(|(mass, x)| mass * x[k])
            .sum::<f64>()
            + p.iter()
                .zip(&field.particles)
                .map(|(s, x)| s.mass() * x[k])
                .sum::<f64>();
        assert!(net.abs() < 1e-12);
    }
}

#[test]
fn transport_validates_origins_owners_masses_and_storage() {
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let g = geometry(2, 0., [0.; 3]);
    let origin = CicOrigin::new(&g).unwrap();
    let mut saved = origin.anchors().to_vec();
    let b = mode(&mesh);
    let same = CicOrigin::restore(&g, saved.clone()).unwrap();
    let (new, v) = b.transported(&same, &g, &[1.; 8], CAP).unwrap();
    assert_eq!(new.factors(), b.factors());
    assert_eq!(v.rows(), b.assignment(&g, CAP).unwrap().rows());
    saved.swap(0, 1);
    assert!(CicOrigin::restore(&g, saved.clone()).is_err());
    saved.swap(0, 1);
    saved[1].centroid[0] = f64::NAN;
    assert!(CicOrigin::restore(&g, saved).is_err());
    assert!(b.transported(&origin, &g, &[1.; 7], CAP).is_err());
    assert!(b.transported(&origin, &g, &[f64::NAN; 8], CAP).is_err());
    assert!(b.transported(&origin, &g, &[1.; 8], 1).is_err());
    let other = geometry(1, 0., [0.; 3]);
    assert!(b.transported(&origin, &other, &[1.], CAP).is_err());
    let mut owners = g.cells().iter().map(|c| c.generator).collect::<Vec<_>>();
    owners[0].id = SampleKey3::from_words(3, 99, Image3::ZERO).owner;
    let changed = HalfSpaceOracle3::build(g.domain(), &owners).unwrap();
    assert!(b.transported(&origin, &changed, &[1.; 8], CAP).is_err());
}
