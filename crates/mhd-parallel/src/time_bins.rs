//! Forecast work for one synchronized interval on a fixed face catalogue.
//! A face is evaluated once per interval of the faster neighbour. Charge it
//! to the same persistent ID as Partition::face_owner, including self images.
use crate::partition::EntityId;
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BinWork {
    bin: u8,
    owned_face_updates: u64,
}

impl BinWork {
    pub fn bin(self) -> u8 {
        self.bin
    }
    pub fn cell_updates(self) -> u64 {
        1 << self.bin
    }
    /// One unit per cell close and one per face exchange. This is an event
    /// count, not a model of clipping costs, global projections or retries.
    pub fn weight(self) -> u64 {
        self.cell_updates() + self.owned_face_updates
    }
}

/// Each input cell supplies a stable ID and a positive local step bound.
/// Faces index that array and occur once per geometric face, so distinct
/// periodic images can have identical endpoint pairs. Return in cell order.
/// Refine neighbours to a 2:1 step ratio, never coarsening a requested bin.
pub fn dyadic_work(
    width: f64,
    max_bin: u8,
    cells: &[(EntityId, f64)],
    faces: &[[usize; 2]],
) -> Result<Vec<BinWork>, String> {
    dyadic_work_streamed(width, max_bin, cells, faces.iter().copied())
}

/// Schedule directly from repeatable connectivity, without an endpoint array.
/// Each clone must replay the same faces, including every periodic image.
pub fn dyadic_work_streamed(
    width: f64,
    max_bin: u8,
    cells: &[(EntityId, f64)],
    faces: impl Iterator<Item = [usize; 2]> + Clone,
) -> Result<Vec<BinWork>, String> {
    if !width.is_finite() || width <= 0. || max_bin > 31 || cells.is_empty() {
        return Err("invalid time-bin interval, depth or empty cell list".into());
    }
    let mut ids = BTreeSet::new();
    let mut work = Vec::with_capacity(cells.len());
    for &(id, dt) in cells {
        if !ids.insert(id) || !dt.is_finite() || dt <= 0. {
            return Err("duplicate time-bin ID or invalid local timestep".into());
        }
        let bin = (0..=max_bin)
            .find(|&b| dt * f64::from(1u32 << b) >= width)
            .ok_or("synchronized interval requires a finer time bin")?;
        work.push(BinWork {
            bin,
            owned_face_updates: 0,
        });
    }
    // Validate even when there are no refinement passes (depth zero or one).
    let checked = faces.map(|[l, r]| {
        (l < cells.len() && r < cells.len())
            .then_some([l, r])
            .ok_or("unknown time-bin face endpoint")
    });
    // A refinement propagates at least one edge per pass and loses one
    // level per edge. No path of length max_bin can refine another cell.
    for _ in 1..max_bin {
        let mut changed = false;
        for pair in checked.clone() {
            let [l, r] = pair?;
            let (a, b) = (work[l].bin, work[r].bin);
            work[l].bin = a.max(b.saturating_sub(1));
            work[r].bin = b.max(a.saturating_sub(1));
            changed |= (work[l].bin, work[r].bin) != (a, b);
        }
        if !changed {
            break;
        }
    }
    for pair in checked {
        let [l, r] = pair?;
        let owner = if cells[l].0 <= cells[r].0 { l } else { r };
        let count = work[l].cell_updates().max(work[r].cell_updates());
        work[owner].owned_face_updates = work[owner]
            .owned_face_updates
            .checked_add(count)
            .filter(|&n| n <= u64::MAX - work[owner].cell_updates())
            .ok_or("time-bin work overflow")?;
    }
    Ok(work)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reversed_chain_propagates_refinement_and_counts_periodic_images_once() {
        let cells =
            [(4, 1.), (3, 1.), (2, 1.), (1, 0.125)].map(|(i, dt)| (EntityId::new(0, i), dt));
        let mut faces = [[0, 1], [1, 2], [2, 3], [3, 2], [3, 3]];
        let jobs = dyadic_work(1., 3, &cells, &faces).unwrap();
        assert_eq!(jobs.iter().map(|w| w.bin).collect::<Vec<_>>(), [0, 1, 2, 3]);
        assert_eq!(
            jobs.iter().map(|w| w.weight()).collect::<Vec<_>>(),
            [1, 4, 8, 32]
        );
        faces.reverse();
        assert_eq!(
            jobs,
            dyadic_work(1., 3, &cells, &faces.map(|[a, b]| [b, a])).unwrap()
        );
    }

    #[test]
    fn streamed_chain_restarts_each_pass_and_validates_even_at_depth_zero() {
        let cells = (0..7)
            .map(|i| (EntityId::new(0, i), if i == 6 { 1. / 64. } else { 1. }))
            .collect::<Vec<_>>();
        let chain = (0..6).map(|i| [i, i + 1]).chain([[6, 5], [6, 6]]);
        let work = dyadic_work_streamed(1., 6, &cells, chain).unwrap();
        assert_eq!(
            work.iter().map(|w| w.bin()).collect::<Vec<_>>(),
            [0, 1, 2, 3, 4, 5, 6]
        );
        assert_eq!(
            work.iter().map(|w| w.weight()).collect::<Vec<_>>(),
            [3, 6, 12, 24, 48, 160, 128]
        );
        for depth in [0, 1, 3] {
            for bad in [[0, 2], [usize::MAX, 1]] {
                let faces = [[0, 1], bad].into_iter();
                assert_eq!(
                    dyadic_work_streamed(1., depth, &cells[..2], faces).unwrap_err(),
                    "unknown time-bin face endpoint"
                );
            }
        }
    }

    #[test]
    fn crossing_a_dyadic_boundary_refines_or_rejects_the_interval() {
        let id = EntityId::new(0, 1);
        let below = f64::from_bits(0.25_f64.to_bits() - 1);
        let plan = |dt| dyadic_work(1., 3, &[(id, dt)], &[]);
        assert_eq!(plan(0.25).unwrap()[0].bin, 2);
        assert_eq!(plan(below).unwrap()[0].bin, 3);
        for dt in [0., f64::INFINITY, f64::NAN, 0.124] {
            assert!(plan(dt).is_err());
        }
        assert!(dyadic_work(1., 3, &[(id, 1.); 2], &[]).is_err());
        assert!(dyadic_work(1., 3, &[(id, 1.)], &[[0, 1]]).is_err());
        assert!(dyadic_work(1., 32, &[(id, 1.)], &[]).is_err());
    }
}
