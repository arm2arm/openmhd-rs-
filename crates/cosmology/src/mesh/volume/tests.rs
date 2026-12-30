mod adjoint;
mod band;
mod between;
mod clocks;
mod interlaced;
mod short;
mod stream;
mod transport;
mod treepm;

use super::*;
use crate::{EntityId, ParticleId};
use moving_mesh::three_d::{Domain3, Generator3, HalfSpaceOracle3, Image3, fit::SampleKey3};

fn fixture(n: usize, jitter: f64, offset: Vec3) -> (Domain3, Vec<Generator3>) {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [2.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (0..n.pow(3))
        .map(|i| {
            let indices = [i % n, i / n % n, i / n / n];
            let position = std::array::from_fn(|k| {
                let shift = jitter * ((i * 23 + k * 101) as f64).cos();
                ((indices[k] as f64 + 0.5) * 2. / n as f64 + offset[k] + shift).rem_euclid(2.)
            });
            Generator3 {
                id: SampleKey3::from_words(1, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect::<Vec<_>>();
    (domain, sites)
}

fn geometry(n: usize, jitter: f64, offset: Vec3) -> ValidatedGeometry3 {
    let (domain, sites) = fixture(n, jitter, offset);
    HalfSpaceOracle3::build(domain, &sites).unwrap()
}

fn dm() -> Vec<ComovingParticle> {
    [[1.94, 0.5, -0.2], [0.61, 1.34, 1.68], [0.08, -0.3, 1.45]]
        .into_iter()
        .enumerate()
        .map(|(i, x)| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(9, i as u64)),
                0.1 * (1 + i) as f64,
                x,
                [0.; 3],
            )
            .unwrap()
        })
        .collect()
}

#[test]
fn boxes_match_separable_integrals_including_wraps_and_self_images() {
    // Independent one-dimensional trapezoids split at the hat apex.
    fn average(center: f64, radius: f64, node: usize, n: usize) -> f64 {
        let mut total = 0.;
        let hi = center + radius;
        let mut x = center - radius;
        while x < hi {
            let next = (x.floor() + 1.).min(hi);
            let hat = |z: f64| {
                let d = (z - node as f64).abs().rem_euclid(n as f64);
                (1. - d.min(n as f64 - d)).max(0.)
            };
            total += (next - x) * 0.5 * (hat(x) + hat(next));
            x = next;
        }
        total / (2. * radius)
    }
    for (count, shift) in [
        (1, [0.37, -0.2, 0.65]),
        (2, [0.; 3]),
        (2, [0.25, 0.49, -0.61]),
    ] {
        let g = geometry(count, 0., shift);
        for n in [3_usize, 4, 7] {
            let mesh = ParticleMesh::new(n, 2.).unwrap();
            let v = mesh.volume_cic(&g, 100_000).unwrap();
            for (row, cell) in v.rows().iter().zip(g.cells()) {
                let mut actual = vec![0.; n.pow(3)];
                for &(j, w) in row {
                    assert_eq!(actual[j], 0.);
                    actual[j] = w;
                }
                for (j, a) in actual.into_iter().enumerate() {
                    let expected = [j % n, j / n % n, j / n / n]
                        .into_iter()
                        .enumerate()
                        .map(|(k, l)| {
                            average(
                                cell.generator.position[k] * n as f64 / 2.,
                                n as f64 / (2 * count) as f64,
                                l,
                                n,
                            )
                        })
                        .product::<f64>();
                    assert!((a - expected).abs() < 2e-14, "{a} {expected}");
                }
            }
        }
    }
}

#[test]
fn unpaired_binding_rejects_an_overflowing_zero_mode_and_recovers() {
    let g = geometry(2, 0., [0.; 3]);
    let pm = ParticleMesh::new(4, 2.).unwrap();
    let map = pm.volume_cic(&g, 100_000).unwrap();
    let l = mhd_parallel::layout::LocalLayout(std::num::NonZeroUsize::MIN);
    // Each mass and the uniform density are finite. The zero-mode
    // norm overflows before multiplication by the zero Green function.
    let huge = [2.0e153; 8];
    assert!(map.energy(&g, &huge, &[], 1.).is_err());
    assert!(map.distributed_binding(&l, &g, &huge, &[], 1.).is_err());
    let m = [0.25; 8];
    let e = map.energy(&g, &m, &[], 1.).unwrap();
    let (a, _) = map.distributed_binding(&l, &g, &m, &[], 1.).unwrap();
    assert_eq!(a.deposited.to_bits(), e.deposited.to_bits());
    assert_eq!(a.particle_diagonal.to_bits(), e.particle_diagonal.to_bits());
}

#[test]
fn uniform_irregular_gas_creates_no_field_or_artificial_binding() {
    let g = geometry(2, 0.08, [0.461, 0.24, 0.59]);
    let mesh = ParticleMesh::new(7, 2.).unwrap();
    let v = mesh.volume_cic(&g, 100_000).unwrap();
    let mass = g.cells().iter().map(|c| c.volume).collect::<Vec<_>>();
    let mut grid = vec![0.; 343];
    for (row, m) in v.rows().iter().zip(&mass) {
        for &(j, w) in row {
            grid[j] += m * w;
        }
    }
    assert!(grid.iter().all(|m| (m - 8. / 343.).abs() < 1e-14));
    let f = v.forces(&g, &mass, &[], 1.).unwrap();
    assert!(f.gas.iter().flatten().all(|a| a.abs() < 1e-13));
    let p = dm();
    let combined = v.energy(&g, &mass, &p, 1.).unwrap();
    let bare = mesh.mesh_energy(&p, 1.).unwrap();
    assert_eq!(combined.particle_diagonal, bare.diagonal);
    assert!((combined.deposited - bare.deposited).abs() < 1e-13);
    let joint = v.forces(&g, &mass, &p, 1.).unwrap();
    for (a, b) in joint
        .particles
        .iter()
        .flatten()
        .zip(mesh.forces(&p, 1.).unwrap().iter().flatten())
    {
        assert!((a - b).abs() < 1e-13);
    }
}

#[test]
fn reciprocal_forces_mass_derivatives_and_parallel_replay() {
    let g = geometry(2, 0.072, [0.4, -0.1, 0.02]);
    let mesh = ParticleMesh::new(8, 2.).unwrap();
    let m = (0..8).map(|i| 0.4 + i as f64 / 8.).collect::<Vec<_>>();
    let p = dm();
    let run = || {
        let v = mesh.volume_cic(&g, 100_000).unwrap();
        let f = v.forces(&g, &m, &p, 1.2).unwrap();
        let e = v.energy(&g, &m, &p, 1.2).unwrap();
        (v.rows, f, e)
    };
    let serial = run();
    let parallel = mhd_parallel::with_threads(3, run).unwrap();
    assert_eq!(serial, parallel);
    let (_, f, e) = serial;
    for k in 0..3 {
        let drift = m.iter().zip(&f.gas).map(|(m, a)| m * a[k]).sum::<f64>()
            + p.iter()
                .zip(&f.particles)
                .map(|(p, a)| p.mass() * a[k])
                .sum::<f64>();
        assert!(drift.abs() < 1e-13);
    }
    let v = mesh.volume_cic(&g, 100_000).unwrap();
    let potential = |shift: f64| {
        let mut mass = m.clone();
        mass[0] += shift;
        mass[2] -= shift;
        let a = v.energy(&g, &mass, &p, 1.2).unwrap();
        a.deposited - a.particle_diagonal
    };
    let d = 0.125;
    assert!(
        ((potential(d) - potential(-d)) / (2. * d) - (e.gas_potential[0] - e.gas_potential[2]))
            .abs()
            < 1e-12
    );
    let gas = m
        .iter()
        .zip(&e.gas_potential)
        .map(|(m, v)| m * v)
        .sum::<f64>();
    let dark = p
        .iter()
        .zip(&e.particle_potential)
        .map(|(p, v)| p.mass() * v)
        .sum::<f64>();
    assert!((0.5 * (gas + dark) - (e.deposited - e.particle_diagonal)).abs() < 1e-12);
}

#[test]
fn rejects_stale_masses_unsupported_kernels_and_excess_storage() {
    let g = geometry(1, 0., [0.; 3]);
    let new = geometry(1, 0., [0.1; 3]);
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    let v = mesh.volume_cic(&g, 4096).unwrap();
    assert!(mesh.volume_cic(&g, v.node_bound() - 1).is_err());
    assert!(mesh.volume_cic(&g, v.node_bound()).is_ok());
    assert!(v.forces(&new, &[1.], &[], 1.).is_err());
    assert!(v.energy(&new, &[1.], &[], 1.).is_err());
    assert!(v.forces(&g, &[], &[], 1.).is_err());
    for x in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(v.energy(&g, &[x], &[], 1.).is_err());
    }
    for mesh in [
        ParticleMesh::planar(4, 2.).unwrap(),
        ParticleMesh::new(4, 1.).unwrap(),
        ParticleMesh::gaussian_split(32, 2., 0.01).unwrap(),
    ] {
        assert!(mesh.volume_cic(&g, 100_000).is_err());
    }
}

#[test]
fn remap_redistributes_nonuniform_gas_without_changing_node_or_particle_forces() {
    let mesh = ParticleMesh::new(12, 2.).unwrap();
    let old = geometry(3, 0.02, [0.07, 0.5, 0.]);
    let new = geometry(4, 0.02, [0.07, 0.5, 0.]);
    let masses = |g: &ValidatedGeometry3| {
        let mut m = g
            .cells()
            .iter()
            .map(|c| {
                c.volume * (1. + 0.07 * (c.generator.position[0] * std::f64::consts::PI).sin())
            })
            .collect::<Vec<_>>();
        let total = m.iter().sum::<f64>();
        for x in &mut m {
            *x /= total;
        }
        m
    };
    let (a, b) = (masses(&old), masses(&new));
    let p = dm();
    let prior = CicBalance::new(&mesh, 1728).unwrap();
    let v = prior.assignment(&old, 100_000).unwrap();
    let target = v.gas_nodes(&old, &a).unwrap();
    let run = || prior.remap(&new, &b, &target, 100_000, 2048).unwrap();
    let (f, report) = run();
    let (parallel, same) = mhd_parallel::with_threads(4, run).unwrap();
    assert_eq!(report, same);
    assert_eq!(f.factors(), parallel.factors());
    assert!(report.iterations > 0 && report.residual <= 1e-12);
    let u = f.assignment(&new, 100_000).unwrap();
    let actual = u.gas_nodes(&new, &b).unwrap();
    for (x, y) in actual.iter().zip(&target) {
        assert!((x / y - 1.).abs() <= 1e-12);
    }
    let orig = v.forces(&old, &a, &p, 1.).unwrap();
    let post = u.forces(&new, &b, &p, 1.).unwrap();
    for (x, y) in orig
        .particles
        .iter()
        .flatten()
        .zip(post.particles.iter().flatten())
    {
        assert!((x - y).abs() < 1e-11);
    }
    assert!(
        (v.energy(&old, &a, &p, 1.).unwrap().deposited
            - u.energy(&new, &b, &p, 1.).unwrap().deposited)
            .abs()
            < 1e-12
    );
    assert!(u.gas_nodes(&old, &b).is_err());
}

#[test]
fn uniform_density_needs_no_balance_correction_after_refinement() {
    let old = geometry(2, 0.03, [0.8; 3]);
    let new = geometry(3, 0.01, [0.6; 3]);
    let mesh = ParticleMesh::new(5, 2.).unwrap();
    let map = CicBalance::new(&mesh, 125).unwrap();
    let masses = |g: &ValidatedGeometry3| g.cells().iter().map(|c| c.volume).collect::<Vec<_>>();
    let target = map
        .assignment(&old, 10_000)
        .unwrap()
        .gas_nodes(&old, &masses(&old))
        .unwrap();
    let (next, r) = map.remap(&new, &masses(&new), &target, 10_000, 0).unwrap();
    assert_eq!(r.iterations, 0);
    assert_eq!(next.factors(), map.factors());
    assert_eq!(
        next.assignment(&new, 10_000).unwrap().rows(),
        mesh.volume_cic(&new, 10_000).unwrap().rows()
    );
}

#[test]
fn failed_remaps_leave_the_input_balance_unchanged() {
    let g = geometry(1, 0., [0.; 3]);
    let mesh = ParticleMesh::new(4, 2.).unwrap();
    assert!(CicBalance::new(&mesh, 63).is_err());
    let f = CicBalance::new(&mesh, 64).unwrap();
    let mut t = vec![1.; 64];
    t[0] = 0.5;
    t[1] = 1.5;
    for (size, cap) in [(0, 2), (1000, 0)] {
        assert!(f.remap(&g, &[64.], &t, size, cap).is_err());
    }
    assert!(f.remap(&g, &[65.], &t, 1000, 8).is_err());
    assert!(f.remap(&g, &[64.], &t[..63], 1000, 8).is_err());
    for bad in [0., -1., f64::NAN, f64::INFINITY] {
        t[0] = bad;
        assert!(f.remap(&g, &[64.], &t, 1000, 8).is_err());
        let mut saved = f.factors().to_vec();
        saved[0] = bad;
        assert!(CicBalance::from_factors(&mesh, saved).is_err());
    }
    assert!(CicBalance::from_factors(&mesh, vec![0.5; 64]).is_err());
    assert_eq!(f.factors(), &[1.; 64]);
}

#[test]
fn separate_sources_sum_to_the_joint_field_at_a_shifted_origin() {
    let g = geometry(2, 0.02, [0.76, 0.1, 0.4]);
    let mesh = ParticleMesh::new(8, 2.).unwrap();
    let rows = mesh
        .volume_cic_at(&g, [0.17, -0.07, 0.27], 100_000)
        .unwrap();
    let mass: Vec<_> = (0..8).map(|i| (i + 1) as f64 / 17.).collect();
    let dm = dm();
    let energy = rows.energy(&g, &mass, &dm, 0.7).unwrap();
    let field = rows.forces(&g, &mass, &dm, 0.7).unwrap();
    let q = rows.interactions(&g, &mass, &dm, 0.7).unwrap();
    let error = energy.deposited
        - energy.particle_diagonal
        - q.gas_self
        - q.gas_particle
        - q.particle_pairs;
    assert!(error.abs() < 1e-12);
    assert!(q.gas_particle.abs() > 1e-9);
    for k in 0..3 {
        let mut gas_self = 0.;
        let mut pairs = 0.;
        let mut cross = 0.;
        for (i, &m) in mass.iter().enumerate() {
            let a = q.from_gas.gas[i][k];
            let b = q.from_particles.gas[i][k];
            gas_self += m * a;
            cross += m * b;
            assert!((field.gas[i][k] - a - b).abs() < 1e-12);
        }
        for (i, p) in dm.iter().enumerate() {
            let a = q.from_gas.particles[i][k];
            let b = q.from_particles.particles[i][k];
            cross += p.mass() * a;
            pairs += p.mass() * b;
            assert!((field.particles[i][k] - a - b).abs() < 1e-12);
        }
        for f in [gas_self, pairs, cross] {
            assert!(f.abs() < 1e-12);
        }
    }
    let gas = rows.interactions(&g, &mass, &[], 0.7).unwrap();
    assert_eq!(gas.gas_self, q.gas_self);
    assert_eq!(gas.gas_particle, 0.);
    assert_eq!(gas.particle_pairs, 0.);
    assert_eq!(gas.from_gas.gas, q.from_gas.gas);
    assert_eq!(gas.from_particles.gas, vec![[0.; 3]; mass.len()]);
    let other = geometry(2, 0., [0.; 3]);
    assert!(rows.interactions(&other, &mass, &dm, 0.7).is_err());
    assert!(rows.interactions(&g, &mass[1..], &dm, 0.7).is_err());
    let mut invalid = mass;
    assert!(rows.interactions(&g, &invalid, &dm, f64::NAN).is_err());
    invalid[3] = 0.;
    assert!(rows.interactions(&g, &invalid, &dm, 0.7).is_err());
}

#[test]
fn binding_on_small_periodic_grids() {
    let g = geometry(2, 0.038, [0.25, 0.38, 0.51]);
    let particles = dm();
    let m = [0.31, 0.61, 0.39, 0.41, 0.73, 0.35, 0.1, 0.33];
    let l = mhd_parallel::layout::LocalLayout(std::num::NonZeroUsize::MIN);
    for n in [3, 4, 5, 8, 11] {
        let pm = ParticleMesh::new(n, 2.).unwrap();
        let assignment = || pm.volume_cic_at(&g, [0.076, -0.83, 0.22], 100_000).unwrap();
        for map in [
            assignment(),
            assignment().with_interlaced_band((n - 1) / 2).unwrap(),
        ] {
            for p in [&particles[..], &particles[..1], &particles[..0]] {
                let reference = map.energy(&g, &m, p, 1.3).unwrap();
                let (binding, work) = map.distributed_binding(&l, &g, &m, p, 1.3).unwrap();
                assert_eq!(binding.deposited.to_bits(), reference.deposited.to_bits());
                assert_eq!(
                    binding.particle_diagonal.to_bits(),
                    reference.particle_diagonal.to_bits()
                );
                assert_eq!(
                    binding.binding(),
                    reference.deposited - reference.particle_diagonal
                );
                assert_eq!(work.sources, m.len() + p.len());
                assert_eq!(work.sampled_nodes, n.min(5).pow(3));
                assert_eq!(work.fft_lines, 6 * n * n);
            }
            assert!(
                map.distributed_binding(&l, &g, &m[1..], &particles, 1.3)
                    .is_err()
            );
            assert!(
                map.distributed_binding(&l, &g, &m, &particles, f64::NAN)
                    .is_err()
            );
        }
    }
}
