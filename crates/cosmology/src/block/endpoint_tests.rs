use super::*;
use crate::{EntityId, Multipole, ParticleId};

pub(super) fn fixture(order: Multipole) -> ComovingSystem {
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

#[test]
fn sparse_trace_does_not_change_mixed_tree_steps() {
    let mut plain = fixture(Multipole::Quadrupole);
    let mut traced = fixture(Multipole::Quadrupole);
    let ids = [plain.particles[95].id(), plain.particles[18].id()];
    for end in [1.001, 1.002] {
        let start = plain.particles.clone();
        let forces = plain.force.clone();
        let expected = plain.block_step_to(end, 0.001, 12).unwrap();
        let (actual, rows) = traced.block_step_to_traced(end, 0.001, 12, &ids).unwrap();
        assert_eq!(expected, actual);
        check_equal(&traced, plain.particles(), plain.forces());
        assert_eq!(rows.len(), 2);
        for (i, row) in [18, 95].into_iter().zip(rows) {
            assert_eq!(row.start, start[i]);
            assert_eq!(row.start_force, forces[i]);
            assert_eq!(row.end, plain.particles[i]);
            assert_eq!(row.end_force, plain.force[i]);
            assert_eq!(
                row.end_mesh_force,
                plain.block_mesh_force.as_ref().unwrap().long[i]
            );
            assert_eq!(row.short_impulses.len(), actual.particles_per_bin.len());
            assert!(
                row.short_impulses[..usize::from(row.bin)]
                    .iter()
                    .all(|q| *q == [0.; 3])
            );
            for k in 0..3 {
                let total = row.short_impulses.iter().map(|q| q[k]).sum::<f64>();
                assert!((total - (row.before_closing[k] - row.after_opening[k])).abs() < 1e-13);
            }
        }
    }
}

#[test]
fn slower_particle_records_the_faster_pair_clock_across_the_seam() {
    let background = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
    let mesh = ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap();
    let pair = [(7, 0.99, 0.99), (3, 0.01, 0.01)].map(|(i, weight, x)| {
        ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(1, i)),
            weight * background.mean_density_today(),
            [x, 0.5, 0.5],
            [0.; 3],
        )
        .unwrap()
    });
    let mut s = ComovingSystem::new(background, mesh, 1., pair.to_vec()).unwrap();
    let ids = pair.map(|p| p.id());
    let (_, rows) = s.block_step_to_traced(1.002, 0.001, 12, &ids).unwrap();
    let [fast, slow] = &rows[..] else {
        panic!("incomplete trace")
    };
    assert!(fast.bin > slow.bin);
    assert_eq!(fast.start.id(), ids[1]);
    let index = usize::from(fast.bin);
    for row in [slow, fast] {
        assert!(row.short_impulses[..index].iter().all(|q| *q == [0.; 3]));
        assert!(row.short_impulses[index][0].abs() > 0.);
        let (open, _, close) = background.step_factors(1., 1.002).unwrap();
        for k in 0..3 {
            assert_eq!(row.after_opening[k], open * row.start_mesh_force[k]);
            assert_eq!(
                row.end.canonical_momentum()[k],
                row.before_closing[k] + close * row.end_mesh_force[k]
            );
            let sum = fast.start.mass() * fast.short_impulses[index][k]
                + slow.start.mass() * slow.short_impulses[index][k];
            assert!(sum.abs() < 1e-15);
        }
    }
}

#[test]
fn sparse_trace_rejects_bad_requests_without_advancing() {
    let mut s = fixture(Multipole::Quadrupole);
    let first = s.particles[0].id();
    let unknown = ParticleId::new(EntityId::new(2, 0));
    let before = s.particles.clone();
    let forces = s.force.clone();
    for ids in [[first, first], [unknown, first]] {
        assert!(s.block_step_to_traced(1.001, 0.001, 12, &ids).is_err());
    }
    assert!(s.block_step_to_traced(1.001, 1e-18, 0, &[first]).is_err());
    check_equal(&s, &before, &forces);
    assert_eq!(s.scale_factor(), 1.);
    let (_, empty) = s.block_step_to_traced(1.001, 0.001, 12, &[]).unwrap();
    assert!(empty.is_empty());
}
