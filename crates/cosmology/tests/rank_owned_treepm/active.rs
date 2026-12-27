//! Collect synchronized rows only in this test harness. Production exchanges
//! complete cells or omits them, and keeps no such copy of the catalogue.
use super::{LENGTH, background, l_rank, mesh, norm, run, slice};
use cosmology::{BlockStepReport, ComovingParticle, DistributedTreePm, TreePmBalance};

#[derive(Clone, Copy)]
pub(super) enum Step {
    Full(f64, f64),
    Active(f64, f64),
    Shared(f64),
}

type Row = (ComovingParticle, [u64; 7]);

pub(super) struct Frame {
    rows: Vec<Row>,
    time: f64,
    pub bins: Option<BlockStepReport>,
    pairs: [u64; 3],
    pub interior: [u64; 2],
    pub endpoint: [u64; 2],
    pub empty: usize,
}

impl Frame {
    pub fn same_as(&self, reference: &Self) {
        assert_eq!(self.time.to_bits(), reference.time.to_bits());
        assert_eq!(self.bins, reference.bins);
        assert_eq!(self.pairs, reference.pairs);
        assert_eq!(self.rows.len(), reference.rows.len());
        let bits = |p: &ComovingParticle| {
            (
                p.mass().to_bits(),
                p.position().map(f64::to_bits),
                p.canonical_momentum().map(f64::to_bits),
            )
        };
        for ((p, f), (q, g)) in self.rows.iter().zip(&reference.rows) {
            assert_eq!(p.id(), q.id());
            assert_eq!(bits(p), bits(q), "particle {:?} at {}", p.id(), self.time);
            assert_eq!(
                f,
                g,
                "short and total field of {:?} at {}",
                p.id(),
                self.time
            );
        }
    }

    pub fn particles(&self) -> Vec<ComovingParticle> {
        self.rows.iter().map(|r| r.0).collect()
    }
}

pub(super) fn trajectory(
    p: &[ComovingParticle],
    ranks: usize,
    start: f64,
    steps: &[Step],
) -> Vec<Frame> {
    let parts = run(ranks, 1, |l| {
        let local = slice(p, l_rank(l), ranks);
        let mut state = DistributedTreePm::with_balance(
            l,
            background(),
            mesh(32, 0.5),
            start,
            local,
            TreePmBalance::Counted,
        )
        .unwrap();
        steps
            .iter()
            .map(|&step| {
                let bins = match step {
                    Step::Full(a, eta) => Some(state.block_step_to(a, eta, 16).unwrap()),
                    Step::Active(a, eta) => {
                        Some(state.block_step_with_active_imports(a, eta, 16).unwrap())
                    }
                    Step::Shared(a) => {
                        state.step_to(a).unwrap();
                        None
                    }
                };
                let (short, pairs) = state.short_forces().unwrap();
                let forces = state.forces().unwrap();
                let potential = state.short_potential().unwrap();
                let load = state.load().unwrap();
                let rows = state
                    .particles()
                    .enumerate()
                    .map(|(i, &p)| {
                        let [x, y, z] = forces[i];
                        let [u, v, w] = short[i];
                        (p, [x, y, z, u, v, w, potential[i]].map(f64::to_bits))
                    })
                    .collect();
                Frame {
                    rows,
                    time: state.scale_factor(),
                    bins,
                    pairs,
                    interior: state.interior_exchange(),
                    endpoint: [load.imported as u64, load.exported as u64],
                    empty: usize::from(load.particles == 0),
                }
            })
            .collect::<Vec<_>>()
    });
    let mut parts = parts.into_iter();
    let mut frames = parts.next().unwrap();
    for local in parts {
        for (frame, other) in frames.iter_mut().zip(local) {
            assert_eq!(frame.time, other.time);
            assert_eq!(frame.bins, other.bins);
            assert_eq!(frame.pairs, other.pairs);
            frame.rows.extend(other.rows);
            frame.empty += other.empty;
            for k in 0..2 {
                frame.interior[k] += other.interior[k];
                frame.endpoint[k] += other.endpoint[k];
            }
        }
    }
    for f in &mut frames {
        f.rows.sort_by_key(|r| r.0.id());
        assert_eq!(f.rows.len(), p.len());
        assert!(f.rows.windows(2).all(|w| w[0].0.id() < w[1].0.id()));
        assert_eq!(f.interior[0], f.interior[1]);
        assert_eq!(f.endpoint[0], f.endpoint[1]);
    }
    frames
}

// Choose the dimensionless ratio of coarse interval to the shortest allowed
// step directly, avoiding a bin boundary. The solver still assigns all bins.
pub(super) fn eta_for_ratio(p: &[ComovingParticle], end: f64, ratio: f64) -> f64 {
    let a: f64 = 0.5;
    let peak = run(1, 1, |l| {
        let state = DistributedTreePm::new(l, background(), mesh(32, 0.5), a, p.to_vec()).unwrap();
        state
            .forces()
            .unwrap()
            .into_iter()
            .map(norm)
            .fold(0., f64::max)
    })[0];
    let dt = (end / a).ln() / (background().hubble(end).unwrap() * ratio);
    peak * dt.powi(2) / (2. * 0.01 * a.powi(3))
}

/// Equal masses at the eight corners of a smaller cube across the periodic
/// seam. By reflection every particle sees the same force magnitude.
pub(super) fn symmetric(p: &[ComovingParticle]) -> Vec<ComovingParticle> {
    let mass = background().mean_density_today() * LENGTH.powi(3) / p.len() as f64;
    p.iter()
        .enumerate()
        .map(|(i, p)| {
            let x = std::array::from_fn(|k| {
                if i & (1 << k) == 0 {
                    0.25
                } else {
                    LENGTH - 0.25
                }
            });
            ComovingParticle::from_canonical_momentum(p.id(), mass, x, [0.; 3]).unwrap()
        })
        .collect()
}

/// Two heavy and two light cells in a rectangle across both periodic seams.
/// All six cell pairs lie inside the short cutoff. The heavier row accelerates
/// more slowly. Both directions of each heavy-light interaction must survive.
pub(super) fn rectangle(p: &[ComovingParticle]) -> Vec<ComovingParticle> {
    let mass = background().mean_density_today() * LENGTH.powi(3) / (32. * 11.);
    p.iter()
        .enumerate()
        .map(|(i, p)| {
            let heavy = i & 2 == 0;
            let x = if i & 1 == 0 { 0.14 } else { LENGTH - 0.14 };
            let y = if heavy { 0.1 } else { LENGTH - 0.1 };
            let m = if heavy { mass * 10. } else { mass };
            ComovingParticle::from_canonical_momentum(p.id(), m, [x, y, 0.625], [0.; 3]).unwrap()
        })
        .collect()
}
