//! Deterministic owner selection for one complete dyadic schedule.
//! Face solves have their own partition. Cell work may also charge the
//! scheduled intermediate derivative and physical magnetic predictions.
use super::*;
use std::num::NonZeroUsize;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Charge {
    Closes,
    WithPredictions,
}

impl Charge {
    pub(super) fn units(self, bin: u8, finest: u8) -> u64 {
        let closes = 1_u64 << bin;
        match self {
            Self::Closes => closes,
            Self::WithPredictions => {
                let intermediate = (1_u64 << (finest + 1)) - 1;
                closes + 2 * intermediate
            }
        }
    }
}

/// Opt-in policy for mixed moving windows. Values are integer work units.
/// No decision depends on wall time or the order of parallel reductions.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BalancePolicy3 {
    /// Try a new partition only if peak work exceeds mean work by
    /// strictly more than this percentage.
    pub imbalance_percent: u32,
    /// Extra work units per owner change on the busiest sender
    /// or receiver. Use zero for a replicated synchronization parent.
    pub change_cost: u32,
}

/// Work forecast over the full window, including any elapsed ticks
/// after a restart. The prediction-aware assembly path counts both
/// intermediate magnetic rows per cell in addition to closes. Other
/// policies count only closes. Changed owners are logical assignments at a
/// synchronization boundary, not rows sent by a mid-window migration.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BalanceReport3 {
    pub total: u64,
    pub local: u64,
    pub peak: u64,
    /// None for a cold start or a new ID catalogue.
    pub previous_peak: Option<u64>,
    /// None if the old cut was below threshold or there was no old cut.
    pub candidate_peak: Option<u64>,
    pub candidate_changes: usize,
    pub candidate_peak_changes: usize,
    pub changed: usize,
}

pub(in super::super) struct Placement {
    pub rank: usize,
    pub routed: bool,
    pub(super) charge: Charge,
    pub delivery: Delivery,
    pub policy: Option<BalancePolicy3>,
    /// Only a synchronized mixed window can supply the next placement.
    pub previous: Option<([u8; 32], Vec<usize>)>,
    pub committed: usize,
}

impl Placement {
    pub(super) fn initial(rank: usize, policy: Option<BalancePolicy3>, routed: bool) -> Self {
        Self {
            rank,
            routed,
            charge: Charge::Closes,
            delivery: Delivery::Faces,
            policy,
            previous: None,
            committed: 0,
        }
    }

    pub(in super::super) fn accept(&mut self, map: &mut CellMap, synchronized: bool) {
        self.committed = map.committed;
        if synchronized && self.policy.is_some() {
            self.previous = Some((map.ids, std::mem::take(&mut map.owner)));
        }
    }
}

fn loads(sites: &[Site], owners: &[usize], ranks: usize) -> Result<Vec<u64>> {
    if sites.len() != owners.len() {
        return Err("unmatched moving ownership catalogue".into());
    }
    let mut load = vec![0_u64; ranks];
    for (site, &rank) in sites.iter().zip(owners) {
        let w = load.get_mut(rank).ok_or("invalid moving rank")?;
        // At most 2^53 owners, each with <= 8 closes and 2*15 rows.
        *w += site.weight;
    }
    Ok(load)
}

fn changes(old: &[usize], new: &[usize], ranks: usize) -> (usize, usize) {
    let mut outgoing = vec![0; ranks];
    let mut incoming = vec![0; ranks];
    for (&a, &b) in old.iter().zip(new) {
        if a != b {
            outgoing[a] += 1;
            incoming[b] += 1;
        }
    }
    (
        incoming.iter().sum(),
        *incoming.iter().chain(&outgoing).max().unwrap(),
    )
}

pub(super) fn choose(
    policy: BalancePolicy3,
    rank: usize,
    ranks: NonZeroUsize,
    sites: &[Site],
    previous: Option<&[usize]>,
    propose: impl FnOnce() -> Result<Vec<usize>>,
) -> Result<(Vec<usize>, BalanceReport3)> {
    let n = ranks.get();
    let mut report = BalanceReport3 {
        total: sites.iter().map(|s| s.weight).sum(),
        local: 0,
        peak: 0,
        previous_peak: None,
        candidate_peak: None,
        candidate_changes: 0,
        candidate_peak_changes: 0,
        changed: 0,
    };
    if let Some(old) = previous {
        let load = loads(sites, old, n)?;
        let peak = *load.iter().max().unwrap();
        report.previous_peak = Some(peak);
        report.local = load[rank];
        report.peak = peak;
        if u128::from(peak) * n as u128 * 100
            <= u128::from(report.total) * (100 + u128::from(policy.imbalance_percent))
        {
            return Ok((old.to_vec(), report));
        }
    }
    let next = propose()?;
    let load = loads(sites, &next, n)?;
    let peak = *load.iter().max().unwrap();
    if let Some(old) = previous {
        let (count, busiest) = changes(old, &next, n);
        report.candidate_peak = Some(peak);
        report.candidate_changes = count;
        report.candidate_peak_changes = busiest;
        let cost = u128::from(peak) + busiest as u128 * u128::from(policy.change_cost);
        if cost >= u128::from(report.peak) {
            return Ok((old.to_vec(), report));
        }
        report.changed = count;
    }
    report.local = load[rank];
    report.peak = peak;
    Ok((next, report))
}

#[cfg(test)]
mod tests {
    use super::*;
    use parallel::partition::EntityId;

    const POLICY: BalancePolicy3 = BalancePolicy3 {
        imbalance_percent: 15,
        change_cost: 0,
    };

    #[test]
    fn charge_counts_only_intermediate_rows_in_the_full_schedule() {
        for finest in 1..=3 {
            let ticks = 1_u64 << (finest + 1);
            for b in 0..=finest {
                let writes = (1..=ticks).filter(|k| k % (ticks >> b) == 0).count() as u64;
                assert_eq!(Charge::Closes.units(b, finest), writes);
                assert_eq!(
                    Charge::WithPredictions.units(b, finest),
                    writes + 2 * (ticks - 1)
                );
            }
        }
    }

    #[test]
    fn stationary_magnetic_work_changes_the_recut_decision() -> Result<()> {
        // Old cut has 14 fast owners on one rank and 16 slow on the other.
        // Closes are 28 vs 16. Adding six rows per owner gives 112 vs 112.
        let old: Vec<_> = (0..30).map(|i| usize::from(i >= 14)).collect();
        let ranks = NonZeroUsize::new(2).unwrap();
        let mut rows = sites(30);
        for (i, s) in rows.iter_mut().enumerate() {
            s.weight = Charge::Closes.units(u8::from(i < 14), 1);
        }
        let (_, decided) = choose(POLICY, 0, ranks, &rows, Some(&old), || {
            Ok((0..30).map(|i| usize::from(i >= 11)).collect())
        })?;
        assert_eq!(
            (decided.previous_peak, decided.peak, decided.changed),
            (Some(28), 22, 3)
        );
        for (i, s) in rows.iter_mut().enumerate() {
            s.weight = Charge::WithPredictions.units(u8::from(i < 14), 1);
        }
        let (kept, r) = choose(POLICY, 0, ranks, &rows, Some(&old), || {
            panic!("unnecessary recut")
        })?;
        assert_eq!((r.total, r.peak, r.changed), (224, 112, 0));
        assert_eq!(kept, old);
        Ok(())
    }

    fn sites(count: usize) -> Vec<Site> {
        (0..count)
            .map(|i| Site {
                id: EntityId::new(1, i as u64),
                position: [0.; 3],
                weight: 1,
            })
            .collect()
    }

    #[test]
    fn exact_threshold_reuses_without_sorting() -> Result<()> {
        let old: Vec<_> = (0..40).map(|i| usize::from(i >= 23)).collect();
        let ranks = NonZeroUsize::new(2).unwrap();
        let (actual, r) = choose(POLICY, 1, ranks, &sites(40), Some(&old), || {
            panic!("a 15% excess must not recut")
        })?;
        assert_eq!(actual, old);
        assert_eq!((r.total, r.local, r.peak), (40, 17, 23));
        assert_eq!(
            (r.previous_peak, r.candidate_peak, r.changed),
            (Some(23), None, 0)
        );
        Ok(())
    }

    #[test]
    fn new_bins_need_a_strict_net_gain() -> Result<()> {
        let mut jobs = sites(4);
        jobs[0].weight = 4;
        jobs[1].weight = 4;
        let ranks = NonZeroUsize::new(2).unwrap();
        let old = [0, 0, 1, 1];
        // Move two cells, reducing the peak by three closes.
        let candidate = || Ok(vec![0, 1, 0, 1]);
        for cost in [0, 2, 3, u32::MAX] {
            let policy = BalancePolicy3 {
                change_cost: cost,
                ..POLICY
            };
            let (selected, r) = choose(policy, 1, ranks, &jobs, Some(&old), candidate)?;
            assert_eq!(
                (r.total, r.previous_peak, r.candidate_peak),
                (10, Some(8), Some(5))
            );
            assert_eq!((r.candidate_changes, r.candidate_peak_changes), (2, 1));
            if cost < 3 {
                assert_eq!(selected, candidate()?);
                assert_eq!((r.peak, r.local, r.changed), (5, 5, 2));
            } else {
                assert_eq!(selected, old);
                assert_eq!((r.peak, r.local, r.changed), (8, 2, 0));
            }
        }
        let (kept, r) = choose(POLICY, 0, ranks, &jobs, Some(&old), || Ok(vec![0; 4]))?;
        assert_eq!(kept, old);
        assert_eq!((r.candidate_peak, r.changed), (Some(10), 0));
        Ok(())
    }

    #[test]
    fn idle_ranks_and_invalid_owners() -> Result<()> {
        let ranks = NonZeroUsize::new(8).unwrap();
        let jobs = sites(2);
        let (old, r) = choose(POLICY, 7, ranks, &jobs, None, || Ok(vec![0, 4]))?;
        assert_eq!((r.local, r.total, r.peak, r.previous_peak), (0, 2, 1, None));
        let (kept, r) = choose(POLICY, 7, ranks, &jobs, Some(&old), || Ok(vec![3, 7]))?;
        assert_eq!(kept, old);
        assert_eq!((r.candidate_changes, r.changed), (2, 0));
        assert!(choose(POLICY, 0, ranks, &jobs, None, || Ok(vec![0, 8])).is_err());
        assert!(choose(POLICY, 0, ranks, &jobs, Some(&[0]), || Ok(old.clone())).is_err());
        Ok(())
    }
}
