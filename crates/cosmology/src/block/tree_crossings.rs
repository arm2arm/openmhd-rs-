use super::*;
use crate::{EntityId, Multipole};
use std::num::NonZeroUsize;

const CAP: f64 = 0.0001;
const ETA: f64 = 0.000001625;

fn mesh(theta: f64, order: Multipole, lanes: usize) -> ParticleMesh {
    ParticleMesh::gaussian_split_tsc(32, 1., 0.01)
        .unwrap()
        .with_octree(theta, order)
        .unwrap()
        .with_tree_lanes(NonZeroUsize::new(lanes).unwrap())
        .unwrap()
}

fn pair() -> ComovingSystem {
    let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
    let particles = [(0.99475, 75.), (0.00525, -75.)]
        .into_iter()
        .enumerate()
        .map(|(i, (x, q))| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(9, i as u64)),
                bg.mean_density_today() / 2.,
                [x, 0.5, 0.5],
                [q, 0., 0.],
            )
            .unwrap()
        })
        .collect();
    ComovingSystem::new(bg, mesh(0.3, Multipole::Quadrupole, 4), 1., particles).unwrap()
}

fn copy(s: &ComovingSystem, m: ParticleMesh) -> ComovingSystem {
    ComovingSystem::new(s.background, m, s.scale_factor, s.particles.clone()).unwrap()
}

#[test]
fn periodic_pair_holds_and_releases_after_tree_restart() {
    let mut s = pair();
    let ids = s.particles.iter().map(|p| p.id()).collect::<Vec<_>>();
    s.block_step_to_crossing(CAP.exp(), ETA, 12, &ids).unwrap();
    let saved = s.crossing_clock_checkpoint(CAP).unwrap();
    assert_eq!(&saved[16..24], b"C1TRC001");
    let mut r = copy(&s, mesh(0.3, Multipole::Quadrupole, 4));
    let before = Arc::clone(r.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap());
    r.restore_crossing_clock(&saved, ETA, 12, CAP).unwrap();
    assert!(Arc::ptr_eq(
        &before,
        r.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap()
    ));
    for (n, held, bin) in [(2, true, 3), (3, false, 2)] {
        let end = (CAP * f64::from(n)).exp();
        let (a, t, ca) = s.block_step_to_crossing(end, ETA, 12, &ids).unwrap();
        let (b, u, cb) = r.block_step_to_crossing(end, ETA, 12, &ids).unwrap();
        assert_eq!(a, b);
        assert_eq!(t, u);
        assert!(ca.compared && cb.compared);
        assert_eq!(ca.retained, cb.retained);
        assert_eq!(cb.inward, usize::from(held));
        assert_eq!(cb.outward, 0);
        assert_eq!(cb.retained.len(), if held { 2 } else { 0 });
        assert!(u.iter().all(|p| p.bin == bin));
        assert_eq!(cb.tree_group_kicks, 0);
        assert_eq!(cb.tree_exact_kicks, 2_u64 << bin);
        assert_eq!(
            s.crossing_clock_checkpoint(CAP).unwrap(),
            r.crossing_clock_checkpoint(CAP).unwrap()
        );
    }
}

#[test]
fn reject_force_model_mismatch_even_when_its_acceleration_matches() {
    let mut s = pair();
    s.block_step_to_crossing(CAP.exp(), ETA, 12, &[]).unwrap();
    let saved = s.crossing_clock_checkpoint(CAP).unwrap();
    for m in [
        mesh(0.15, Multipole::Quadrupole, 4),
        mesh(0.3, Multipole::Monopole, 4),
        mesh(0.3, Multipole::Quadrupole, 1),
    ] {
        let mut r = copy(&s, m);
        assert_eq!(s.forces(), r.forces());
        assert!(r.restore_crossing_clock(&saved, ETA, 12, CAP).is_err());
        assert!(r.crossing_clock_checkpoint(CAP).is_err());
    }
    let mut direct = copy(&s, ParticleMesh::gaussian_split_tsc(32, 1., 0.01).unwrap());
    assert!(direct.restore_crossing_clock(&saved, ETA, 12, CAP).is_err());
    direct
        .block_step_to_crossing((2. * CAP).exp(), ETA, 12, &[])
        .unwrap();
    let raw = direct.crossing_clock_checkpoint(CAP).unwrap();
    let mut tree = copy(&direct, mesh(0.3, Multipole::Quadrupole, 4));
    assert!(tree.restore_crossing_clock(&raw, ETA, 12, CAP).is_err());
}

#[test]
fn corrupted_tree_clock_preserves_impulse_and_history() {
    let mut s = pair();
    s.block_step_to_crossing(CAP.exp(), ETA, 12, &[]).unwrap();
    let valid = s.crossing_clock_checkpoint(CAP).unwrap();
    let before = Arc::clone(s.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap());
    let mut broken = valid.clone();
    broken[48] ^= 1;
    let version = u64::from_le_bytes(*b"C1TRC001");
    let mut bad = mhd_io::unseal(&valid, version).unwrap().to_vec();
    let last = bad.len() - 8;
    bad[last..].copy_from_slice(&f64::NAN.to_le_bytes());
    for bytes in [broken, mhd_io::seal(version, &bad)] {
        assert!(s.restore_crossing_clock(&bytes, ETA, 12, CAP).is_err());
        assert_eq!(s.crossing_clock_checkpoint(CAP).unwrap(), valid);
        assert!(Arc::ptr_eq(
            &before,
            s.block_mesh_force.as_ref().unwrap().tree.as_ref().unwrap()
        ));
    }
    let (_, _, report) = s
        .block_step_to_crossing((2. * CAP).exp(), ETA, 12, &[])
        .unwrap();
    assert_eq!(report.retained.len(), 2);
}

#[test]
fn tree_groups_are_counted_and_cache_can_be_rebuilt() {
    let mut s = endpoint_tests::fixture(Multipole::Quadrupole);
    let mut ordinary = endpoint_tests::fixture(Multipole::Quadrupole);
    let (a, _, ca) = s.block_step_to_crossing(1.00001, 1., 0, &[]).unwrap();
    let b = ordinary.block_step_to(1.00001, 1., 0).unwrap();
    assert_eq!(a, b);
    assert_eq!(s.particles(), ordinary.particles());
    assert!(ca.tree_group_kicks > 0 && ca.tree_exact_kicks > 0);
    assert!(ca.tree_group_kicks + ca.tree_exact_kicks < a.pair_kicks_per_bin[0]);
    let saved = s.crossing_clock_checkpoint(CAP).unwrap();
    ordinary.block_mesh_force = None;
    ordinary.restore_crossing_clock(&saved, 1., 0, CAP).unwrap();
    assert!(ordinary.block_mesh_force.as_ref().unwrap().tree.is_some());
    let end = 1.00001f64.powi(2);
    let (a, _, ca) = s.block_step_to_crossing(end, 1., 0, &[]).unwrap();
    let (b, _, cb) = ordinary.block_step_to_crossing(end, 1., 0, &[]).unwrap();
    assert_eq!(a, b);
    assert_eq!(s.particles(), ordinary.particles());
    assert_eq!(ca.tree_group_kicks, cb.tree_group_kicks);
    assert_eq!(ca.tree_exact_kicks, cb.tree_exact_kicks);
}

#[test]
fn opened_mixed_clock_matches_direct_pair_coverage() {
    let mut tree = endpoint_tests::fixture(Multipole::Quadrupole);
    tree = copy(
        &tree,
        ParticleMesh::gaussian_split_tsc(32, 1., 0.003)
            .unwrap()
            .with_octree(0., Multipole::Quadrupole)
            .unwrap()
            .with_tree_lanes(NonZeroUsize::new(4).unwrap())
            .unwrap(),
    );
    let mut direct = copy(
        &tree,
        ParticleMesh::gaussian_split_tsc(32, 1., 0.003).unwrap(),
    );
    for end in [1.001, 1.001f64.powi(2)] {
        let (a, _, ca) = tree.block_step_to_crossing(end, 0.001, 12, &[]).unwrap();
        let (b, _, cb) = direct.block_step_to_crossing(end, 0.001, 12, &[]).unwrap();
        assert!(a.particles_per_bin.iter().filter(|n| **n > 0).count() > 1);
        assert_eq!(a.particles_per_bin, b.particles_per_bin);
        assert_eq!(a.pair_kicks_per_bin, b.pair_kicks_per_bin);
        assert_eq!(
            ca.tree_exact_kicks,
            a.pair_kicks_per_bin.iter().sum::<u64>()
        );
        assert_eq!(ca.tree_group_kicks, 0);
        assert_eq!(ca.retained, cb.retained);
    }
}
