//! Deterministic ownership of persistent entities in an orthorhombic box.
pub use galaxy_types::EntityId;
use std::{collections::BTreeMap, num::NonZeroUsize};

#[derive(Clone, Copy, Debug)]
pub struct Site {
    pub id: EntityId,
    pub position: [f64; 3],
    /// Positive measured work from the previous geometry epoch, or 1 at startup.
    pub weight: u64,
}

#[derive(Clone, Debug)]
pub struct Partition {
    ranks: NonZeroUsize,
    owners: BTreeMap<EntityId, usize>,
}

/// The curve affects rank ownership only. Scientific reductions retain ID order.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Curve {
    #[default]
    Morton,
    PeanoHilbert,
}

const BITS: u32 = 21;
/// Bits per axis of a three-dimensional curve key.
pub const KEY_BITS: u32 = BITS;

/// Position of a cell of the 2^21-per-axis grid on the Peano–Hilbert curve.
/// Every octree cell at depth d is one contiguous key range: the leading 3d
/// bits of the key are the position of that cell on the curve of depth d.
pub fn hilbert_key(cell: [u64; 3]) -> u64 {
    debug_assert!(cell.iter().all(|&x| x < 1 << BITS));
    hilbert(cell)
}

fn grid(position: [f64; 3], origin: [f64; 3], width: [f64; 3]) -> Result<[u64; 3], String> {
    let mut axes = [0; 3];
    for axis in 0..3 {
        let u = (position[axis] - origin[axis]) / width[axis];
        // Periodic callers wrap first. Gravity includes the upper endpoint.
        if !position[axis].is_finite() || !(0.0..=1.0).contains(&u) {
            return Err("partition site outside its finite box".into());
        }
        let cells = 1u64 << BITS;
        axes[axis] = ((u * cells as f64) as u64).min(cells - 1);
    }
    Ok(axes)
}

fn morton(axes: [u64; 3]) -> u64 {
    let mut key = 0;
    for (axis, q) in axes.into_iter().enumerate() {
        for bit in 0..BITS as usize {
            key |= ((q >> bit) & 1) << (3 * bit + axis);
        }
    }
    key
}

/// Skilling's axes-to-transpose transform (2004), adapted from this
/// project's 3D scheduling experiment 0858d9c9. Use the actual dimension
/// of the mesh so a 2D traversal never jumps across an out-of-plane octant.
fn hilbert<const D: usize>(mut axes: [u64; D]) -> u64 {
    for bit in (1..BITS).rev() {
        let mask = 1 << bit;
        let lower = mask - 1;
        for i in 0..D {
            if axes[i] & mask != 0 {
                axes[0] ^= lower;
            } else {
                let swap = (axes[0] ^ axes[i]) & lower;
                axes[0] ^= swap;
                axes[i] ^= swap;
            }
        }
    }
    // Gray encode, then interleave the transpose with axis zero first.
    for i in 1..D {
        axes[i] ^= axes[i - 1];
    }
    let mut correction = 0;
    for bit in (1..BITS).rev() {
        if axes[D - 1] & (1 << bit) != 0 {
            correction ^= (1 << bit) - 1;
        }
    }
    let mut key = 0;
    for bit in (0..BITS).rev() {
        for axis in axes {
            key = (key << 1) | (((axis ^ correction) >> bit) & 1);
        }
    }
    key
}

impl Partition {
    pub fn new(
        sites: &[Site],
        origin: [f64; 3],
        width: [f64; 3],
        ranks: NonZeroUsize,
    ) -> Result<Self, String> {
        Self::with_curve(sites, origin, width, ranks, Curve::Morton)
    }

    pub fn with_curve(
        sites: &[Site],
        origin: [f64; 3],
        width: [f64; 3],
        ranks: NonZeroUsize,
        curve: Curve,
    ) -> Result<Self, String> {
        Self::build(sites, origin, width, ranks, |axes| match curve {
            Curve::Morton => morton(axes),
            Curve::PeanoHilbert => hilbert(axes),
        })
    }

    /// Periodic xy mesh in a box starting at the origin. Sites have a common z.
    pub fn planar(
        sites: &[Site],
        lengths: [f64; 2],
        ranks: NonZeroUsize,
        curve: Curve,
    ) -> Result<Self, String> {
        Self::build(
            sites,
            [0.; 3],
            [lengths[0], lengths[1], 1.],
            ranks,
            |axes| match curve {
                Curve::Morton => morton(axes),
                Curve::PeanoHilbert => hilbert([axes[0], axes[1]]),
            },
        )
    }

    fn build(
        sites: &[Site],
        origin: [f64; 3],
        width: [f64; 3],
        ranks: NonZeroUsize,
        key: impl Fn([u64; 3]) -> u64,
    ) -> Result<Self, String> {
        if origin.iter().any(|v| !v.is_finite())
            || width.iter().any(|v| !v.is_finite() || *v <= 0.0)
        {
            return Err("invalid partition box".into());
        }
        let mut order = Vec::with_capacity(sites.len());
        let mut total = 0u128;
        for s in sites {
            if s.weight == 0 {
                return Err("zero partition weight".into());
            }
            total += u128::from(s.weight);
            order.push((key(grid(s.position, origin, width)?), s.id, s.weight));
        }
        order.sort_unstable();
        let mut owners = BTreeMap::new();
        let mut before = 0u128;
        for (_, id, weight) in order {
            // Midpoint of the work interval in curve order. Use checked integers
            // so the ownership map is independent of reduction and input order.
            let half = before
                .checked_mul(2)
                .and_then(|x| x.checked_add(u128::from(weight)))
                .ok_or("partition weight overflow")?;
            let rank = half
                .checked_mul(ranks.get() as u128)
                .ok_or("partition weight overflow")?
                / total.checked_mul(2).ok_or("partition weight overflow")?;
            if owners.insert(id, rank as usize).is_some() {
                return Err(format!("duplicate partition ID {id}"));
            }
            before += u128::from(weight);
        }
        Ok(Self { ranks, owners })
    }
    pub fn ranks(&self) -> NonZeroUsize {
        self.ranks
    }
    pub fn owner(&self, id: EntityId) -> Result<usize, String> {
        self.owners
            .get(&id)
            .copied()
            .ok_or_else(|| format!("unknown partition ID {id}"))
    }
    /// The image label distinguishes parallel/self faces in the geometry.
    /// Each canonical face index has precisely one writer, even for self images.
    pub fn face_owner(&self, left: EntityId, right: Option<EntityId>) -> Result<usize, String> {
        if let Some(right) = right {
            self.owner(right)?;
            self.owner(left)?;
            self.owner(left.min(right))
        } else {
            self.owner(left)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check_path<const D: usize>(depth: u32) {
        let side = 1u64 << depth;
        let mut path = (0..side.pow(D as u32))
            .map(|mut i| {
                let cell: [u64; D] = std::array::from_fn(|_| {
                    let x = i % side;
                    i /= side;
                    x
                });
                let bits = BITS - depth;
                let prefix = hilbert(cell.map(|x| x << bits)) >> (D as u32 * bits);
                (prefix, cell)
            })
            .collect::<Vec<_>>();
        path.sort_unstable();
        for (i, (key, _)) in path.iter().enumerate() {
            assert_eq!(*key, i as u64);
        }
        for pair in path.windows(2) {
            let distance: u64 = pair[0]
                .1
                .iter()
                .zip(pair[1].1)
                .map(|(&a, b)| a.abs_diff(b))
                .sum();
            assert_eq!(distance, 1, "disconnected Hilbert cells {pair:?}");
        }
    }

    #[test]
    fn hilbert_visits_each_square_and_cube_once_through_shared_faces() {
        for depth in 1..=4 {
            check_path::<2>(depth);
            check_path::<3>(depth);
        }
        assert_eq!(hilbert([0, 0, 0]), 0);
        assert_eq!(hilbert([(1 << BITS) - 1, 0, 0]), u64::MAX >> 1);
    }

    #[test]
    fn octree_cells_are_contiguous_key_ranges() {
        let mut state = 0x9e37_79b9_7f4a_7c15u64;
        for _ in 0..2000 {
            let cell: [u64; 3] = std::array::from_fn(|_| {
                state = state.wrapping_mul(0xd129_0ddb_53c4_3e49).wrapping_add(1);
                state >> (64 - BITS)
            });
            let key = hilbert_key(cell);
            for depth in 0..=BITS {
                let low = BITS - depth;
                let corner = hilbert_key(cell.map(|x| x >> low << low));
                assert_eq!(key >> (3 * low), corner >> (3 * low));
            }
        }
    }

    #[test]
    fn hilbert_rebalances_in_curve_order_and_keeps_canonical_faces() {
        // First-level traversal, with the most significant axis first.
        let octants = [0, 1, 3, 2, 6, 7, 5, 4];
        let mut sites = octants.map(|octant| Site {
            id: EntityId::new(0, octant),
            position: std::array::from_fn(|i| if octant & (4u64 >> i) == 0 { -1. } else { 1. }),
            weight: 1,
        });
        let ranks = NonZeroUsize::new(3).unwrap();
        let partition = |sites: &[Site]| {
            Partition::with_curve(sites, [-1.; 3], [2.; 3], ranks, Curve::PeanoHilbert).unwrap()
        };
        let initial = partition(&sites);
        assert_eq!(
            sites.map(|s| initial.owner(s.id).unwrap()),
            [0, 0, 0, 1, 1, 2, 2, 2]
        );
        sites[3].weight = 5;
        let weighted = partition(&sites);
        assert_eq!(
            sites.map(|s| weighted.owner(s.id).unwrap()),
            [0, 0, 0, 1, 2, 2, 2, 2]
        );
        sites.reverse();
        assert_eq!(weighted.owners, partition(&sites).owners);
        let (a, b) = (sites[0].id, sites[7].id);
        assert_eq!(weighted.face_owner(a, Some(b)), weighted.owner(b));
        assert_eq!(weighted.face_owner(b, Some(a)), weighted.owner(b));
        assert_eq!(weighted.face_owner(a, Some(a)), weighted.owner(a));
    }

    #[test]
    fn planar_hilbert_and_legacy_morton_have_distinct_quadrants() {
        let sites = [0, 1, 2, 3].map(|i| Site {
            id: EntityId::new(0, i),
            position: [(i % 2) as f64, (i / 2) as f64 * 2., 0.5],
            weight: 1,
        });
        let ranks = NonZeroUsize::new(4).unwrap();
        let legacy = Partition::new(&sites, [0.; 3], [1., 2., 1.], ranks).unwrap();
        let planar = |curve| Partition::planar(&sites, [1., 2.], ranks, curve).unwrap();
        assert_eq!(legacy.owners, planar(Curve::Morton).owners);
        assert_eq!(sites.map(|s| legacy.owner(s.id).unwrap()), [0, 1, 2, 3]);
        let h = planar(Curve::PeanoHilbert);
        assert_eq!(sites.map(|s| h.owner(s.id).unwrap()), [0, 3, 1, 2]);
    }

    #[test]
    fn curve_ties_use_ids_and_invalid_sites_are_rejected() {
        let ranks = NonZeroUsize::new(4).unwrap();
        let build = |sites: &[Site]| {
            Partition::with_curve(sites, [0.; 3], [1.; 3], ranks, Curve::PeanoHilbert)
        };
        let mut a = Site {
            id: EntityId::new(0, 2),
            position: [0.; 3],
            weight: u64::MAX,
        };
        let b = Site {
            id: EntityId::new(0, 1),
            position: [1e-10; 3],
            ..a
        };
        let tied = build(&[a, b]).unwrap();
        assert_eq!(tied.owner(b.id), Ok(1));
        assert_eq!(tied.owner(a.id), Ok(3));
        assert_eq!(tied.owners, build(&[b, a]).unwrap().owners);
        assert!(build(&[]).unwrap().owners.is_empty());
        assert!(build(&[a, a]).is_err());
        assert!(build(&[Site { weight: 0, ..a }]).is_err());
        for v in [f64::NAN, f64::INFINITY, -0.5, 1.5] {
            a.position[0] = v;
            assert!(build(&[a]).is_err());
        }
    }
}
