//! Common two-rank input for geometry, sweep and field parity tests.
use super::{Boundary3, Domain3, Generator3, Image3};
use galaxy_types::{CellId, EntityId};

/// A periodic unit cube, with the low and high four z planes on ranks 0 and
/// 1 respectively. Generate only this rank's input. Counters are deliberately
/// sparse and above the exact integer range of binary64.
pub fn two_rank_sites(rank: usize) -> (Domain3, Vec<Generator3>) {
    assert!(rank < 2);
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let sites = (256 * rank..256 * (rank + 1))
        .map(|i| Generator3 {
            id: CellId::new(EntityId::new(554, (1 << 60) + 3 * i as u64)),
            position: [i % 8, i / 8 % 8, i / 64].map(|j| (j as f64 + 0.5) / 8.),
            winding: Image3::ZERO,
        })
        .collect();
    (domain, sites)
}
