use super::*;
use mhd_core::dot;
use moving_mesh::three_d::{fit::FitOrder3, operator_mesh::OperatorMesh3};
use std::f64::consts::TAU;

#[test]
fn irregular_work_and_pair_reaction_on_a_shifted_grid() {
    check_reactions(None, false);
}

#[test]
fn compensated_band_preserves_shifted_face_work() {
    check_reactions(Some(CicWindow::Compensated), false);
}

#[test]
fn interlaced_band_preserves_shifted_face_work() {
    check_reactions(None, true);
}

fn check_reactions(window: Option<CicWindow>, interlaced: bool) {
    // Reconstruct arbitrary momentum explicitly, without using the
    // adjoint's scatter or signed source transform.
    let g = geometry(2, 0.079, [0.53, 0.07, -0.36]);
    let op = OperatorMesh3::from_validated(&g).unwrap();
    let pm = ParticleMesh::new(7, 2.).unwrap();
    let v = pm.volume_cic_at(&g, [0.23, -1.7, 0.14], 100_000).unwrap();
    let v = match window {
        _ if interlaced => v.with_interlaced_band(2).unwrap(),
        Some(w) => v.with_band(2, w).unwrap(),
        None => v,
    };
    let phi = v
        .energy(&g, &vec![1.; g.cells().len()], &dm(), 1.7)
        .unwrap()
        .gas_potential;
    let self_phi = v
        .energy(&g, &vec![1.; g.cells().len()], &[], 1.7)
        .unwrap()
        .gas_potential;
    let phi: Vec<_> = phi.iter().zip(self_phi).map(|(x, y)| x - y).collect();
    let m: Vec<_> = (0..g.cells().len())
        .map(|i| 0.4 + i as f64 * 0.19)
        .collect();
    let p: Vec<Vec3> = (0..m.len())
        .map(|i| std::array::from_fn(|k| ((7 * i + 11 * k) as f64).cos()))
        .collect();
    let points = dm();
    for rule in [FaceMomentum::Constant, FaceMomentum::Linear] {
        let field = v.face_cross_forces(&g, &m, &points, 1.7, rule).unwrap();
        let mut work = 0.;
        let mut net = [0.; 3];
        for (i, &a) in field.gas.iter().enumerate() {
            work += dot(p[i], a);
            for k in 0..3 {
                net[k] += m[i] * a[k];
            }
        }
        let mut reaction = vec![[0.; 3]; points.len()];
        for (j, point) in points.iter().enumerate() {
            for (k, x) in net.iter_mut().enumerate() {
                reaction[j][k] = point.mass() * field.particles[j][k];
                *x += reaction[j][k];
            }
            // Resolve one particle at a time to catch global-only repairs.
            let pair = v.face_cross_forces(&g, &m, &[*point], 1.7, rule).unwrap();
            for k in 0..3 {
                let on_gas: f64 = m.iter().zip(&pair.gas).map(|(mass, a)| mass * a[k]).sum();
                assert!((on_gas + reaction[j][k]).abs() < 1e-12);
            }
        }
        assert!(net.iter().all(|x| x.abs() < 1e-12));
        let mut transfer = 0.;
        for f in op.faces() {
            let r = f.right.unwrap();
            let mut u = [0.; 3];
            for (i, center) in [
                (f.left, op.cells()[f.left].centroid),
                (r, op.lifted(r, f.right_image)),
            ] {
                for (k, x) in u.iter_mut().enumerate() {
                    let density = |j: usize| p[j][k] / g.cells()[j].volume;
                    *x += density(i);
                    if rule == FaceMomentum::Linear {
                        let fit = op.fit(i, FitOrder3::Linear).unwrap();
                        let y: Vec<_> = fit.owners.iter().map(|&j| density(j)).collect();
                        let gradient = fit.fit.apply(&y).unwrap().gradient;
                        *x += dot(gradient, std::array::from_fn(|q| f.centroid[q] - center[q]));
                    }
                }
            }
            transfer += 0.5 * f.area * dot(u, f.normal) * (phi[r] - phi[f.left]);
        }
        assert!(work.abs() > 1e-5);
        assert!((work + transfer).abs() < 2e-12, "{work} {transfer}");
    }
}

#[test]
fn uniform_sources_stale_epoch_and_invalid_input() {
    let g = geometry(2, 0.05, [0.; 3]);
    let other = geometry(2, 0.05, [0.; 3]);
    let pm = ParticleMesh::new(4, 2.).unwrap();
    let v = pm.volume_cic(&g, 100_000).unwrap();
    let m: Vec<_> = g.cells().iter().map(|c| c.volume).collect();
    for rule in [FaceMomentum::Constant, FaceMomentum::Linear] {
        let f = v.face_cross_forces(&g, &m, &dm(), 1., rule).unwrap();
        assert!(f.particles.iter().flatten().all(|a| a.abs() < 1e-12));
        let empty = v.face_cross_forces(&g, &m, &[], 1., rule).unwrap();
        assert!(empty.particles.is_empty());
        assert!(empty.gas.iter().all(|x| *x == [0.; 3]));
        assert!(v.face_cross_forces(&other, &m, &dm(), 1., rule).is_err());
        assert!(v.face_cross_forces(&g, &m[1..], &dm(), 1., rule).is_err());
        assert!(v.face_cross_forces(&g, &m, &dm(), f64::NAN, rule).is_err());
    }
}

#[test]
fn exact_volume_average_and_discrete_force_symbol() {
    for n in [4_usize, 8] {
        // Use the same exact product geometry as the live regular wave.
        // The general all-pairs construction exceeds its cap at 8^3.
        let (domain, sites) = fixture(n, 0., [0.; 3]);
        let product = HalfSpaceOracle3::try_supported_product(domain, &sites)
            .unwrap()
            .expect("regular lattice");
        let g = product.geometry();
        assert_eq!(g.faces().len(), 3 * n.pow(3));
        assert_eq!(g.cells().len(), n.pow(3));
        let pm = ParticleMesh::new(n, 2.).unwrap();
        let v = pm.volume_cic(g, 100_000).unwrap();
        let theta = TAU / n as f64;
        let volume = (2. / n as f64).powi(3);
        let mode = |i: usize| (i % n) as f64 * theta;
        let points: Vec<_> = (0..n.pow(3))
            .map(|i| {
                ComovingParticle::from_canonical_momentum(
                    ParticleId::new(EntityId::new(9, i as u64)),
                    volume * (1. + 0.25 * mode(i).cos()),
                    [i % n, i / n % n, i / n / n].map(|j| 2. * j as f64 / n as f64),
                    [0.; 3],
                )
                .unwrap()
            })
            .collect();
        let m: Vec<_> = (0..n.pow(3))
            .map(|i| volume * (1. + 0.12 * (mode(i) + theta / 2.).sin()))
            .collect();
        let f = v.interactions(g, &m, &points, 1.).unwrap();
        for method in [
            None,
            Some(FaceMomentum::Constant),
            Some(FaceMomentum::Linear),
        ] {
            let central = theta.sin() / theta;
            let (field, symbol) = match method {
                None => (
                    VolumeForces {
                        gas: f.from_particles.gas.clone(),
                        particles: f.from_gas.particles.clone(),
                    },
                    1.,
                ),
                Some(r) => (
                    v.face_cross_forces(g, &m, &points, 1., r).unwrap(),
                    if r == FaceMomentum::Constant {
                        central
                    } else {
                        central * (1. + (theta / 2.).sin().powi(2))
                    },
                ),
            };
            let factor = 4. * (theta / 2.).cos() * symbol;
            for (i, (a, b)) in field.gas.iter().zip(&field.particles).enumerate() {
                assert!(
                    (a[0] + 0.25 * factor * (mode(i) + theta / 2.).sin()).abs() < 2e-12,
                    "{n} {i} {a:?}"
                );
                assert!((b[0] - 0.12 * factor * mode(i).cos()).abs() < 2e-12);
                assert!(a[1..].iter().chain(&b[1..]).all(|x| x.abs() < 2e-12));
            }
        }
    }
}
