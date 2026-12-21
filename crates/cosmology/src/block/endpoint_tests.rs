use super::*;
use crate::{EntityId, Multipole, ParticleId};

fn fixture(order: Multipole) -> ComovingSystem {
    let background = FlatLambdaCdm::new(1.0, 0.3, 1.0).unwrap();
    let mesh = ParticleMesh::gaussian_split_tsc(32, 1., 0.003)
        .unwrap()
        .with_octree(0.3, order)
        .unwrap();
    // Two narrow clouds, close enough to interact through the periodic seam.
    let p = (0..128)
        .map(|i| {
            let phase = i as f64;
            let x = if i < 64 { 0.91 } else { 0.09 };
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(1, i)),
                background.mean_density_today() / 128.,
                [
                    x + 0.009 * phase.sin(),
                    0.55 + 0.007 * (2.1 * phase).cos(),
                    0.37 + 0.006 * (1.7 * phase).sin(),
                ],
                [0.01, -0.01, 0.012],
            )
            .unwrap()
        })
        .collect();
    ComovingSystem::new(background, mesh, 1., p).unwrap()
}

// Follow the original two short traversals and the independent final
// total-force query. Keep the order of the four half-kicks explicit.
fn uncached_single_bin(s: &ComovingSystem, end: f64) -> (Vec<ComovingParticle>, Vec<Vec3>, u64) {
    let (start, stop) = (s.scale_factor.ln(), end.ln());
    let (first, drift, last) = s.background.log_step_factors(start, stop).unwrap();
    let g = s.background.gravitational_constant();
    let mut p = s.particles.clone();
    let bins = vec![0; p.len()];
    let opening = s.mesh.mesh_forces(&p, g).unwrap();
    mesh_kick(&mut p, &opening, first).unwrap();
    let a = s.mesh.tree_bin(&p, g, Some((&bins, 0))).unwrap();
    assert!(a.accepted_groups > 0 && a.exact_pairs > 0);
    mesh_kick(&mut p, &a.acceleration, first).unwrap();
    for q in &mut p {
        for k in 0..3 {
            q.position[k] = wrap(q.position[k] + drift * q.canonical_momentum[k], 1.);
        }
    }
    let b = s.mesh.tree_bin(&p, g, Some((&bins, 0))).unwrap();
    mesh_kick(&mut p, &b.acceleration, last).unwrap();
    let closing = s.mesh.mesh_forces(&p, g).unwrap();
    mesh_kick(&mut p, &closing, last).unwrap();
    let force = s.mesh.forces(&p, g).unwrap();
    (p, force, a.covered_pairs + b.covered_pairs)
}

fn check_equal(s: &ComovingSystem, p: &[ComovingParticle], force: &[Vec3]) {
    assert_eq!(s.particles.len(), p.len());
    assert_eq!(s.force.len(), force.len());
    for (((x, y), a), b) in s.particles.iter().zip(p).zip(&s.force).zip(force) {
        assert_eq!((x.id(), x.mass()), (y.id(), y.mass()));
        assert_eq!(
            x.position().map(f64::to_bits),
            y.position().map(f64::to_bits)
        );
        assert_eq!(
            x.canonical_momentum().map(f64::to_bits),
            y.canonical_momentum().map(f64::to_bits)
        );
        assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
    }
}

#[test]
fn tree_endpoint_drift_retry_and_global_step() {
    for order in [Multipole::Monopole, Multipole::Quadrupole] {
        let mut s = fixture(order);
        for end in [1.00001, 1.00002] {
            let prior = s.block_mesh_force.as_ref().unwrap().tree.clone().unwrap();
            assert!(s.block_step_to(end, 1e-18, 0).is_err());
            assert!(Arc::ptr_eq(
                &prior,
                s.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap()
            ));
            let (p, force, pairs) = uncached_single_bin(&s, end);
            let report = s.block_step_to(end, 1., 0).unwrap();
            assert_eq!(report.mesh_evaluations, 1);
            assert_eq!(report.pair_kicks_per_bin, [pairs]);
            check_equal(&s, &p, &force);
            let cached = s.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap();
            assert!(!Arc::ptr_eq(&prior, cached));
            assert_ne!(prior.acceleration, cached.acceleration);
        }
        s.step_to(1.00003).unwrap();
        assert!(s.block_mesh_force.is_none());
        let (p, force, pairs) = uncached_single_bin(&s, 1.00004);
        let after = s.block_step_to(1.00004, 1., 0).unwrap();
        assert_eq!(after.mesh_evaluations, 2);
        assert_eq!(after.pair_kicks_per_bin, [pairs]);
        check_equal(&s, &p, &force);
    }
}

#[test]
fn mixed_tree_clocks_restart_into_a_uniform_step() {
    let mut s = fixture(Multipole::Quadrupole);
    let r = s.block_step_to(1.001, 0.001, 12).unwrap();
    assert!(r.particles_per_bin.iter().filter(|&&n| n > 0).count() > 1);
    check_equal(
        &s,
        &s.particles,
        &s.mesh
            .forces(&s.particles, s.background.gravitational_constant())
            .unwrap(),
    );
    let mut reset = ComovingSystem::new(
        s.background,
        fixture(Multipole::Quadrupole).mesh,
        s.scale_factor,
        s.particles.clone(),
    )
    .unwrap();
    let (p, force, pairs) = uncached_single_bin(&s, 1.00101);
    let a = s.block_step_to(1.00101, 1., 0).unwrap();
    let b = reset.block_step_to(1.00101, 1., 0).unwrap();
    assert_eq!(a, b);
    assert_eq!(a.pair_kicks_per_bin, [pairs]);
    check_equal(&s, &p, &force);
    check_equal(&reset, &p, &force);
}
