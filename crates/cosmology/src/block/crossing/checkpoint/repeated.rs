//! Real force, drift and serialization paths. The initial velocities arrange
//! two crossings on the same particle without prescribing either schedule.
use super::VERSION;
use crate::block::BinRule;
use crate::{ComovingParticle, ComovingSystem, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh};
use mhd_io::{Decoder, seal, unseal};

const CAP: f64 = 0.0001;
const ETA: f64 = 0.000001625;
const EPS: f64 = 0.01;
const MAX: u8 = 12;

fn mesh() -> ParticleMesh {
    ParticleMesh::gaussian_split_tsc(32, 1., EPS).unwrap()
}

fn initial(spec: &[(f64, f64, f64, f64, f64)]) -> ComovingSystem {
    let bg = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
    let particles = spec
        .iter()
        .enumerate()
        .map(|(i, &(fraction, x, y, qx, qy))| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(7, 100 + 3 * i as u64)),
                fraction * bg.mean_density_today(),
                [0.5 + x, 0.5 + y, 0.5],
                [qx, qy, 0.],
            )
            .unwrap()
        })
        .collect();
    ComovingSystem::new(bg, mesh(), 1., particles).unwrap()
}

fn step_end(n: u32) -> f64 {
    (f64::from(n) * CAP).exp()
}

fn proposals(s: &ComovingSystem, n: u32) -> Vec<u8> {
    let rule = BinRule::new(s.background, s.scale_factor(), step_end(n), ETA, EPS, MAX).unwrap();
    s.forces().iter().map(|&g| rule.bin(g).unwrap()).collect()
}

fn separation(s: &ComovingSystem, partner: usize) -> f64 {
    let p = s.particles();
    let mut norm = 0_f64;
    for (x, y) in p[0].position().into_iter().zip(p[partner].position()) {
        let d = x - y;
        norm = norm.hypot(d - d.round());
    }
    norm
}

fn encounter(mut live: ComovingSystem, expected: [u8; 3], final_bin: u8) {
    let ids = live.particles().iter().map(|p| p.id()).collect::<Vec<_>>();
    let tied = ids.len() == 2;
    let next_partner = ids.len() - 1;
    let r0 = separation(&live, 1);
    let first = proposals(&live, 1);
    assert_eq!(first[0], expected[0]);
    let (_, _, cold) = live
        .block_step_to_crossing(step_end(1), ETA, MAX, &ids)
        .unwrap();
    assert!(!cold.compared && cold.retained.is_empty());
    let stale = live.crossing_clock_checkpoint(CAP).unwrap();

    let r1 = separation(&live, 1);
    let r2 = separation(&live, next_partner);
    assert_eq!((r0 < EPS, r1 < EPS, r2 < EPS), (!tied, tied, tied));
    let second = proposals(&live, 2);
    assert_eq!(second[0], expected[1]);
    let (_, samples, hold) = live
        .block_step_to_crossing(step_end(2), ETA, MAX, &ids)
        .unwrap();
    assert!(hold.compared);
    assert_eq!(
        (hold.inward, hold.outward),
        if tied { (1, 0) } else { (0, 1) }
    );
    let count = if tied { 2 } else { 1 };
    for i in 0..count {
        assert_eq!(samples[i].bin, expected[0]);
        assert_eq!(hold.retained[i], (ids[i], expected[1], expected[0]));
    }
    assert_eq!(hold.retained.len(), count);
    let r3 = separation(&live, next_partner);
    assert_eq!(r3 < EPS, !tied);

    // Check the bytes themselves before relying on a successful round trip.
    let saved = live.crossing_clock_checkpoint(CAP).unwrap();
    let payload = unseal(&saved, VERSION).unwrap();
    let mut reader = Decoder::new(payload);
    assert_eq!(reader.bytes().unwrap().len(), 32);
    assert!((reader.float().unwrap() - CAP).abs() < 1e-14);
    assert_eq!(reader.bytes().unwrap(), second);

    let mut resumed = ComovingSystem::new(
        live.background,
        mesh(),
        live.scale_factor(),
        live.particles().to_vec(),
    )
    .unwrap();
    resumed
        .restore_crossing_clock(&saved, ETA, MAX, CAP)
        .unwrap();
    // Reject both an earlier opening and a malformed last position under
    // a valid envelope. The next comparison must still use the held step.
    let mut damaged = payload.to_vec();
    let last = damaged.len() - 8;
    damaged[last..].copy_from_slice(&f64::NAN.to_le_bytes());
    for bad in [stale, seal(VERSION, &damaged)] {
        assert!(resumed.restore_crossing_clock(&bad, ETA, MAX, CAP).is_err());
        assert_eq!(resumed.crossing_clock_checkpoint(CAP).unwrap(), saved);
    }
    let third = proposals(&live, 3);
    assert_eq!(third[0], expected[2]);
    assert_eq!(proposals(&resumed, 3), third);
    let (a, t, ca) = live
        .block_step_to_crossing(step_end(3), ETA, MAX, &ids)
        .unwrap();
    let (b, u, cb) = resumed
        .block_step_to_crossing(step_end(3), ETA, MAX, &ids)
        .unwrap();
    assert!(ca.compared && cb.compared);
    assert_eq!(a, b);
    assert_eq!(t, u);
    assert_eq!(live.particles(), resumed.particles());
    assert_eq!(live.forces(), resumed.forces());
    assert_eq!(
        live.crossing_clock_checkpoint(CAP).unwrap(),
        resumed.crossing_clock_checkpoint(CAP).unwrap()
    );
    assert_eq!(
        (ca.inward, ca.outward, &ca.retained),
        (cb.inward, cb.outward, &cb.retained)
    );
    assert_eq!(u[0].bin, final_bin);
    if final_bin > expected[2] {
        assert_eq!((cb.inward, cb.outward), (1, 0));
        assert_eq!(cb.retained, [(ids[0], expected[2], expected[1])]);
    } else {
        assert_eq!((cb.inward, cb.outward), (0, 0));
        assert!(cb.retained.is_empty());
        assert_eq!(u.iter().map(|s| s.bin).collect::<Vec<_>>(), third);
    }
    println!("separations {r0:.9e} -> {r1:.9e}, {r2:.9e} -> {r3:.9e}");
    println!("proposed {first:?} {second:?} {third:?}");
    println!("retained {:?} {:?}", hold.retained, cb.retained);
    println!(
        "final populations {:?}, kicks {:?}",
        b.particles_per_bin, b.pair_kicks_per_bin
    );
}

#[test]
fn same_pair_exits_without_inheriting_either_hold() {
    let s = initial(&[(0.5, -0.00525, 0., 75., 0.), (0.5, 0.00525, 0., -75., 0.)]);
    encounter(s, [3, 2, 2], 2);
}

#[test]
fn a_new_slowdown_reuses_only_the_previous_proposal() {
    let s = initial(&[
        (0.02, 0., 0., 0., 0.),
        (0.76, 0., 0.009, 0., 700.),
        (0.22, 0.0239, 0., -110., 0.),
    ]);
    encounter(s, [3, 2, 1], 2);
}

#[test]
fn a_faster_encounter_refines_immediately_after_a_hold() {
    let s = initial(&[
        (0.02, 0., 0., 0., 0.),
        (0.22, 0., 0.009, 0., 700.),
        (0.76, 0.1, 0., -460., 0.),
    ]);
    encounter(s, [2, 1, 3], 3);
}
