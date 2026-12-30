use super::*;
use crate::{EntityId, Multipole};

const WIDTH: f64 = 0.0001;
const ETA: f64 = 1.0e-6;
const EPS: f64 = 0.03;

fn mesh(theta: f64) -> ParticleMesh {
    ParticleMesh::gaussian_split_tsc(32, 1., EPS)
        .unwrap()
        .with_octree(theta, Multipole::Quadrupole)
        .unwrap()
}

fn material() -> (FlatLambdaCdm, Vec<ComovingParticle>, [Vec3; 4]) {
    let bg = FlatLambdaCdm::new(1., 1., 1.).unwrap();
    let particles = (0..4)
        .map(|i| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(3, i)),
                0.001 * (i + 1) as f64,
                [0.12 + 0.05 * i as f64, 0.5, 0.4],
                [0.2 * i as f64, 0., 0.],
            )
            .unwrap()
        })
        .collect();
    let threshold = 2. * ETA * EPS * bg.hubble(WIDTH.exp()).unwrap().powi(2) / WIDTH.powi(2);
    (
        bg,
        particles,
        [0.1, 0.5, 2., 8.].map(|s| [s * threshold, 0., 0.]),
    )
}

#[test]
fn faster_clock_owns_each_reciprocal_pair() {
    let (bg, initial, force) = material();
    let result = mesh(0.)
        .advance_short_blocks(
            bg,
            [1., WIDTH.exp()],
            &initial,
            &force,
            ShortClock::Adaptive {
                eta: ETA,
                maximum_bin: 2,
            },
        )
        .unwrap();
    assert_eq!(result.particle_bins, [0, 0, 1, 2]);
    assert_eq!(
        result
            .levels
            .iter()
            .map(|r| r.pair_kicks)
            .collect::<Vec<_>>(),
        [2, 8, 24]
    );
    let energy = |p: &[ComovingParticle]| {
        p.iter()
            .map(|x| 0.5 * x.mass * dot(x.canonical_momentum, x.canonical_momentum))
            .sum::<f64>()
    };
    for r in &result.levels {
        assert!(
            r.absolute_work > 0.
                && r.discrepancy < 1e-12
                && r.impulse_error < 1e-12
                && r.net_force < 1e-12
        );
    }
    let work = result.levels.iter().map(|r| r.force_work).sum::<f64>();
    assert!((energy(&result.particles) - energy(&initial) - work).abs() < 1e-12);
}

#[test]
fn common_bin_matches_four_unfused_steps() {
    let (bg, mut p, force) = material();
    let pm = mesh(0.);
    let result = pm
        .advance_short_blocks(bg, [1., WIDTH.exp()], &p, &force, ShortClock::Uniform(2))
        .unwrap();
    assert_eq!(result.levels[2].pair_kicks, 48);
    for j in 0..4 {
        let scale = |i: f64| (WIDTH * i / 4.).exp();
        let (first, drift, last) = bg
            .step_factors(scale(j as f64), scale((j + 1) as f64))
            .unwrap();
        let opening = pm.tree_short(&p, 1.).unwrap();
        mesh_kick(&mut p, &opening.acceleration, first).unwrap();
        for body in &mut p {
            body.position = from_fn(|k| body.position[k] + drift * body.canonical_momentum[k]);
        }
        let closing = pm.tree_short(&p, 1.).unwrap();
        mesh_kick(&mut p, &closing.acceleration, last).unwrap();
    }
    for (x, y) in p.iter().zip(result.particles) {
        for i in 0..3 {
            assert!((x.position[i] - y.position[i]).abs() < 1e-12);
            assert!((x.canonical_momentum[i] - y.canonical_momentum[i]).abs() < 1e-12);
        }
    }
}

#[test]
fn reject_bad_acceleration_inventory_or_interval() {
    let (bg, p, g) = material();
    let pm = mesh(0.);
    let c = ShortClock::Adaptive {
        eta: ETA,
        maximum_bin: 2,
    };
    let epoch = [1., WIDTH.exp()];
    assert!(pm.advance_short_blocks(bg, epoch, &p, &g[..3], c).is_err());
    let mut invalid = g;
    invalid[1][0] = f64::NAN;
    assert!(pm.advance_short_blocks(bg, epoch, &p, &invalid, c).is_err());
    assert!(pm.advance_short_blocks(bg, [1., 1.], &p, &g, c).is_err());
    let mut dup = p.clone();
    dup[3] = p[2];
    assert!(pm.advance_short_blocks(bg, epoch, &dup, &g, c).is_err());
    assert!(
        mesh(0.1)
            .advance_short_blocks(bg, epoch, &p, &g, c)
            .is_err()
    );
    for clock in [
        ShortClock::Uniform(17),
        ShortClock::Adaptive {
            eta: ETA,
            maximum_bin: 1,
        },
        ShortClock::Adaptive {
            eta: f64::NAN,
            maximum_bin: 8,
        },
    ] {
        assert!(pm.advance_short_blocks(bg, epoch, &p, &g, clock).is_err());
    }
}
