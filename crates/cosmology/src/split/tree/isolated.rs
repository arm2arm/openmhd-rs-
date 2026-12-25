//! Isolated, unscreened limit of the reciprocal quadrupole walk.
//! Parallelize over disjoint unordered subtree pairs. No periodic images or PM.
use super::*;
use rayon::prelude::*;

pub fn isolated_share(
    particles: &[ComovingParticle],
    gravity: f64,
    epsilon: f64,
    theta: f64,
    rank: usize,
    ranks: NonZeroUsize,
) -> Result<ShortForces, Error> {
    isolated_share_with_lanes(
        particles,
        gravity,
        epsilon,
        theta,
        rank,
        ranks,
        NonZeroUsize::new(rayon::current_num_threads()).unwrap(),
    )
}

/// Fix the number of partial sums independently of the physical thread
/// count. A restart can reproduce the original summation order on fewer CPUs.
pub fn isolated_share_with_lanes(
    particles: &[ComovingParticle],
    gravity: f64,
    epsilon: f64,
    theta: f64,
    rank: usize,
    ranks: NonZeroUsize,
    sums: NonZeroUsize,
) -> Result<ShortForces, Error> {
    positive(gravity, "isolated G")?;
    let n = particles.len();
    if rank >= ranks.get() || n == 0 || n > u32::MAX as usize {
        return Err(Error::Invalid("isolated force layout"));
    }
    let opening = Opening::new(theta, Multipole::Quadrupole)?;
    let kernel = kernel(epsilon)?;
    let spline_radius = kernel.spline_radius;
    let mut order: Vec<_> = (0..n).collect();
    order.sort_unstable_by_key(|&i| particles[i].id());
    for w in order.windows(2) {
        if particles[w[0]].id() == particles[w[1]].id() {
            return Err(Error::DuplicateParticle(particles[w[0]].id()));
        }
    }
    let positions: Vec<_> = particles.iter().map(ComovingParticle::position).collect();
    let mut low = positions[0];
    let mut high = low;
    for x in &positions {
        for k in 0..3 {
            low[k] = low[k].min(x[k]);
            high[k] = high[k].max(x[k]);
        }
    }
    let length = positive(
        sub(high, low).into_iter().fold(spline_radius, f64::max),
        "isolated extent",
    )?;
    let center = from_fn(|k| 0.5 * high[k] + 0.5 * low[k]);
    let mut tree = Tree {
        particles,
        positions,
        order,
        nodes: Vec::new(),
        length,
        isolated: true,
        bins: None,
    };
    let root = tree.build(0..n, center, length, 0)?;
    let nodes = tree.nodes.len();
    let make = |frontier| Walk {
        frontier,
        tree: &tree,
        kernel,
        gravity,
        opening,
        shift: 0.,
        local: vec![Field::default(); nodes],
        out: ShortForces {
            acceleration: vec![[0.; 3]; n],
            potential: vec![0.; n],
            energy: 0.,
            nodes,
            accepted_groups: 0,
            exact_pairs: 0,
            covered_pairs: 0,
        },
    };
    let mut plan = make(Some(Frontier {
        limit: 256,
        pairs: Vec::new(),
        sites: Vec::new(),
    }));
    plan.visit(root, root);
    let front = plan
        .frontier
        .take()
        .ok_or(Error::Invalid("empty isolated frontier"))?;
    drop(plan);
    // Each lane stores both signs. The lane reduction order is fixed for
    // this communicator and lane count, independent of work stealing.
    let lanes = sums.get().min(front.pairs.len()).max(1);
    let workers = lanes
        .checked_mul(ranks.get())
        .ok_or(Error::Invalid("worker count"))?;
    let mut lanes: Vec<_> = (0..lanes)
        .into_par_iter()
        .map(|lane| {
            let mut walk = make(None);
            for &(i, j) in front
                .pairs
                .iter()
                .skip(rank + lane * ranks.get())
                .step_by(workers)
            {
                walk.visit(i, j);
            }
            walk.distribute(root);
            walk.out
        })
        .collect();
    let mut out = lanes.pop().unwrap();
    out.acceleration
        .par_chunks_mut(256)
        .zip(out.potential.par_chunks_mut(256))
        .enumerate()
        .for_each(|(b, (a, p))| {
            for w in &lanes {
                for (j, (acc, phi)) in a.iter_mut().zip(p.iter_mut()).enumerate() {
                    let i = 256 * b + j;
                    add_scaled(acc, 1., w.acceleration[i]);
                    *phi += w.potential[i];
                }
            }
        });
    for w in lanes {
        out.energy += w.energy;
        out.accepted_groups += w.accepted_groups;
        out.exact_pairs += w.exact_pairs;
        out.covered_pairs += w.covered_pairs;
    }
    if !out.energy.is_finite()
        || out
            .potential
            .iter()
            .chain(out.acceleration.iter().flatten())
            .any(|x| !x.is_finite())
    {
        return Err(Error::Nonrepresentable("isolated force"));
    }
    Ok(out)
}

pub(super) fn kernel(epsilon: f64) -> Result<ShortRangeKernel, Error> {
    let spline_radius = positive(2.8 * epsilon, "isolated spline radius")?;
    Ok(ShortRangeKernel {
        cutoff: f64::INFINITY,
        inv_diameter: 0.,
        spline_radius,
        inv_spline_cube: positive(
            spline_radius.recip().powi(3),
            "isolated inverse spline volume",
        )?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ParticleId;

    #[test]
    fn isolated_pair_has_no_minimum_image_or_gaussian_tail() {
        let points = [-499., 501.].map(|x| {
            ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(0, u64::from(x > 0.))),
                2.,
                [x, 0., 0.],
                [0.; 3],
            )
            .unwrap()
        });
        let f = isolated_share(&points, 1., 1., 0.4, 0, NonZeroUsize::MIN).unwrap();
        assert_eq!(f.covered_pairs, 1);
        assert!((f.energy + 4e-3).abs() < 1e-16);
        assert!((f.acceleration[0][0] - 2e-6).abs() < 1e-18);
        assert_eq!(f.acceleration[0], f.acceleration[1].map(|v| -v));
    }
}
