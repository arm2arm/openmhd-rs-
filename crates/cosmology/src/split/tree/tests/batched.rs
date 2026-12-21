//! Both sides of an interaction must follow the same clock, including
//! periodic images and mixed nodes that open to individual particle pairs.
use super::*;
use crate::{ComovingSystem, FlatLambdaCdm};

fn count(n: usize) -> NonZeroUsize {
    NonZeroUsize::new(n).unwrap()
}

fn fixture() -> Vec<ComovingParticle> {
    (0..768)
        .map(|i| {
            let group = i / 32;
            let x = i as f64;
            let span = if group % 2 == 0 { 0.005 } else { 0.035 };
            let pos = [
                0.999 + (group % 4) as f64 * 0.238 + span * (1.7 * x).sin(),
                0.105 + (group / 4 % 3) as f64 * 0.305 + span * (1.3 * x).cos(),
                0.348 + (group / 12) as f64 * 0.278 + span * (1.1 * x).sin(),
            ];
            point(5000 - i, (1. + 0.4 * (1.5 * x).sin()) / 768., pos)
        })
        .collect()
}

fn census(field: &ShortForces) -> (usize, u64, u64, u64) {
    (
        field.nodes,
        field.accepted_groups,
        field.exact_pairs,
        field.covered_pairs,
    )
}

fn values(field: &ShortForces) -> impl Iterator<Item = f64> + '_ {
    field
        .acceleration
        .iter()
        .flatten()
        .chain(&field.potential)
        .copied()
        .chain(std::iter::once(field.energy))
}

fn identical(a: &ShortForces, b: &ShortForces) {
    assert_eq!(census(a), census(b));
    assert!(values(a).map(f64::to_bits).eq(values(b).map(f64::to_bits)));
}

fn compare(points: &[ComovingParticle], a: &ShortForces, b: &ShortForces) {
    assert_eq!(census(a), census(b));
    let mut net = [0.; 3];
    let mut energy = 0.;
    let mut scale = 0.;
    for (i, p) in points.iter().enumerate() {
        add_scaled(&mut net, p.mass(), b.acceleration[i]);
        scale += p.mass() * norm(b.acceleration[i]);
        energy += 0.5 * p.mass() * b.potential[i];
    }
    assert!(norm(net) < 1e-12 * (1. + scale));
    assert!((energy - b.energy).abs() < 1e-12 * (1. + energy.abs()));
    for (x, y) in values(a).zip(values(b)) {
        assert!((x - y).abs() < 1e-11 * (1. + x.abs()), "{x} {y}");
    }
}

#[test]
fn uniform_fine_bin_preserves_every_node_moment_and_inherited_field() {
    let particles = fixture();
    let n = particles.len();
    let levels = vec![3; n];
    let split = GaussianSplit::new(&[], 1. / 32., 1., 0.008, 6).unwrap();
    let kernel = split.kernel;
    let expansion = |uniform: bool, width| {
        let mut order: Vec<_> = (0..n).collect();
        order.sort_unstable_by_key(|&i| particles[i].id());
        let mut tree = Tree {
            particles: &particles,
            positions: particles
                .iter()
                .map(|p| p.position().map(|x| wrap(x, 1.)))
                .collect(),
            order,
            nodes: Vec::new(),
            length: 1.,
            isolated: false,
            bins: uniform.then_some((&levels, 3)),
        };
        let root = tree.build(0..n, [0.5; 3], 1., 0).unwrap();
        let nodes = tree.nodes.len();
        let mut walk = Walk {
            frontier: None,
            tree: &tree,
            kernel,
            gravity: 1.,
            opening: Opening::new(0.5, Multipole::Quadrupole).unwrap(),
            shift: kernel.shift(),
            local: vec![Field::default(); nodes],
            out: ShortForces::empty(n, nodes),
        };
        if width == 1 {
            walk.visit(root, root);
        } else {
            lanes::run(&mut walk, root, count(width));
        }
        walk.distribute(root);
        assert!(walk.out.accepted_groups > 0);
        let mut bits = Vec::new();
        for (node, field) in tree.nodes.iter().zip(walk.local) {
            let level = if uniform { 3 } else { 0 };
            assert_eq!((node.low, node.high), (level, level));
            let values = [node.mass, node.radius, field.phi]
                .into_iter()
                .chain(node.center)
                .chain(node.second.into_iter().flatten())
                .chain(field.accel)
                .chain(field.hessian.into_iter().flatten());
            bits.extend(values.map(f64::to_bits));
        }
        (bits, walk.out)
    };
    for width in [1, 3, 19, 144, usize::MAX] {
        let (reference, unbinned) = expansion(false, width);
        let (fine, binned) = mhd_parallel::with_team(count(4), || expansion(true, width)).unwrap();
        assert_eq!(reference, fine);
        identical(&unbinned, &binned);
    }
}

#[test]
fn periodic_lanes_preserve_uniform_clocks_and_rank_shares() {
    let points = fixture();
    let uniform = vec![3; points.len()];
    let ranks = count(3);
    for (theta, order) in [
        (0., Multipole::Quadrupole),
        (0.5, Multipole::Monopole),
        (0.5, Multipole::Quadrupole),
    ] {
        let serial = mesh(theta, order);
        let reference = serial.tree_short(&points, 1.).unwrap();
        assert_eq!(reference.accepted_groups > 0, theta > 0.);
        let one = mesh(theta, order).with_tree_lanes(count(1)).unwrap();
        identical(&reference, &one.tree_short(&points, 1.).unwrap());
        for width in [3, 19, usize::MAX] {
            let tree = mesh(theta, order).with_tree_lanes(count(width)).unwrap();
            let value = tree.tree_short(&points, 1.).unwrap();
            compare(&points, &reference, &value);
            for workers in [1, 4] {
                mhd_parallel::with_team(count(workers), || {
                    identical(&value, &tree.tree_short(&points, 1.).unwrap());
                    identical(
                        &value,
                        &tree.tree_bin(&points, 1., Some((&uniform, 3))).unwrap(),
                    );
                })
                .unwrap();
            }
            if width == 19 {
                for rank in 0..ranks.get() {
                    identical(
                        &serial.tree_share(&points, 1., rank, ranks).unwrap(),
                        &tree.tree_share(&points, 1., rank, ranks).unwrap(),
                    );
                }
            }
        }
    }
}

#[test]
fn periodic_lanes_conserve_both_signs_and_count_every_fast_pair() {
    let points = fixture();
    let bins: Vec<u8> = (0..points.len())
        .map(|i| if i % 64 < 32 { (i % 3) as u8 } else { 2 })
        .collect();
    let serial = mesh(0.5, Multipole::Quadrupole);
    let tree = mesh(0.5, Multipole::Quadrupole)
        .with_tree_lanes(count(17))
        .unwrap();
    let mut exact = [0_u64; 3];
    for (i, p) in points.iter().enumerate() {
        for j in i + 1..points.len() {
            let d = minimum_image(p.position(), points[j].position(), 1.);
            if dot(d, d) < (12_f64 / 32.).powi(2) {
                exact[usize::from(bins[i].max(bins[j]))] += 1;
            }
        }
    }
    for level in 0..=3 {
        let eval = |pm: &ParticleMesh| pm.tree_bin(&points, 1., Some((&bins, level))).unwrap();
        let base = eval(&serial);
        let result = mhd_parallel::with_team(count(4), || eval(&tree)).unwrap();
        assert_eq!(
            result.covered_pairs,
            exact.get(level as usize).copied().unwrap_or(0)
        );
        identical(&result, &eval(&tree));
        compare(&points, &base, &result);
    }
    assert_eq!(
        exact.iter().sum::<u64>(),
        tree.tree_short(&points, 1.).unwrap().covered_pairs
    );
    let mut reversed = points.clone();
    reversed.reverse();
    let mut back = tree.tree_short(&reversed, 1.).unwrap();
    back.acceleration.reverse();
    back.potential.reverse();
    identical(&tree.tree_short(&points, 1.).unwrap(), &back);
    assert!(tree.tree_bin(&points, 1., Some((&bins[1..], 0))).is_err());
    assert!(tree.tree_short(&[points[0], points[0]], 1.).is_err());
    assert!(
        ParticleMesh::gaussian_split(32, 1., 0.008)
            .unwrap()
            .with_tree_lanes(count(2))
            .is_err()
    );
}

#[test]
fn periodic_lanes_restart_mixed_blocks_across_worker_counts() {
    let cosmology = FlatLambdaCdm::new(1., 0.3, 1.).unwrap();
    let mut points = fixture();
    let mass = points.iter().map(ComovingParticle::mass).sum::<f64>();
    for p in &mut points {
        p.mass *= cosmology.mean_density_today() / mass;
        p.position = p.position.map(|x| wrap(x, 1.));
    }
    let create = || mesh(0.45, Multipole::Quadrupole);
    let parallel = || create().with_tree_lanes(count(17)).unwrap();
    let mut serial = ComovingSystem::new(cosmology, create(), 0.5, points.clone()).unwrap();
    let mut live = ComovingSystem::new(cosmology, parallel(), 0.5, points).unwrap();
    let original = live.particles().to_vec();
    let force = live.forces().to_vec();
    assert!(live.block_step_to(0.504, 1e-10, 0).is_err());
    assert_eq!(live.particles(), original);
    assert_eq!(live.forces(), force);
    let step = |system: &mut ComovingSystem, a| system.block_step_to(a, 0.01, 8).unwrap();
    let first = mhd_parallel::with_team(count(4), || step(&mut live, 0.504)).unwrap();
    assert_eq!(first, step(&mut serial, 0.504));
    assert!(first.particles_per_bin.iter().filter(|&&n| n > 0).count() >= 2);
    let mut resumed = ComovingSystem::new(
        cosmology,
        parallel(),
        live.scale_factor(),
        live.particles().to_vec(),
    )
    .unwrap();
    let last = mhd_parallel::with_team(count(4), || step(&mut live, 0.508)).unwrap();
    assert_eq!(last, step(&mut serial, 0.508));
    let other = step(&mut resumed, 0.508);
    assert_eq!(last.particles_per_bin, other.particles_per_bin);
    assert_eq!(last.pair_kicks_per_bin, other.pair_kicks_per_bin);
    let mut net = [0.; 3];
    for i in 0..original.len() {
        let a = live.particles()[i];
        let b = resumed.particles()[i];
        let c = serial.particles()[i];
        assert_eq!(a.id(), b.id());
        assert_eq!(
            a.position().map(f64::to_bits),
            b.position().map(f64::to_bits)
        );
        assert_eq!(
            a.canonical_momentum().map(f64::to_bits),
            b.canonical_momentum().map(f64::to_bits)
        );
        assert_eq!(
            live.forces()[i].map(f64::to_bits),
            resumed.forces()[i].map(f64::to_bits)
        );
        assert!(norm(sub(a.position(), c.position())) < 1e-11);
        assert!(norm(sub(a.canonical_momentum(), c.canonical_momentum())) < 1e-11);
        assert!(norm(sub(live.forces()[i], serial.forces()[i])) < 1e-10);
        add_scaled(&mut net, a.mass(), a.canonical_momentum());
    }
    assert!(norm(net) < 1e-12);
}
