//! Test the direct delivery path even on CI hosts without an MPI runtime.
use super::*;
use parallel::{
    halo::{FaceRoutes, HaloRows},
    layout::{Layout, LocalLayout},
    partition::Curve,
    reduction::Reductions,
};
use stage::{
    routing::CellPlan,
    stencil::{ReopenRoutes, Stencil},
};
use std::{cell::Cell, result::Result as StdResult};

struct Direct {
    rank: usize,
    size: NonZeroUsize,
    damage: Cell<bool>,
    drop_row: Cell<Option<&'static str>>,
}

impl Layout for Direct {
    fn rank(&self) -> usize {
        self.rank
    }
    fn ranks(&self) -> NonZeroUsize {
        self.size
    }
    fn partition_curve(&self) -> Curve {
        Curve::PeanoHilbert
    }
    fn local_face_routes(&self) -> bool {
        true
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
    {
        assert_eq!(self.size.get(), 1);
        LocalLayout(self.size).packets(owners, compute)
    }
    fn face_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &FaceRoutes,
        compute: F,
    ) -> StdResult<HaloRows<N>, String>
    where
        F: Fn(usize) -> StdResult<[f64; N], String> + Send + Sync,
    {
        assert_eq!(self.size.get(), 1);
        assert!(plan.send()[0].is_empty() && plan.recv()[0].is_empty());
        let mut rows = HaloRows::new();
        for &i in plan.kept() {
            rows.insert(i, compute(i)?);
        }
        if self.drop_row.get() == Some(stage) {
            assert!(rows.pop_first().is_some());
            self.drop_row.set(None);
        }
        if stage == "moving-closed-a" && self.damage.replace(false) {
            rows.first_entry().unwrap().get_mut()[0] += 0.125;
        }
        Ok(rows)
    }
}

impl Reductions for Direct {
    fn sum_words<const N: usize>(&self, rows: [i64; N]) -> [i64; N] {
        rows
    }
    fn maxima<const N: usize>(&self, rows: [f64; N]) -> [f64; N] {
        rows
    }
    fn broadcast_row(&self, rank: usize, _: &mut [f64]) {
        assert_eq!(rank, 0);
    }
}

#[test]
fn reopened_routes_match_all_curve_jobs_and_reject_stale_cuts() -> Result<()> {
    let sim = cloud(true, false)?;
    let other = cloud(true, false)?;
    let support = &sim.epoch.support;
    for size in [4, 96] {
        let size = NonZeroUsize::new(size).unwrap();
        let owners: Vec<_> = (0..64).map(|i| (7 * i + 1) % size.get()).collect();
        let curve = Curve::PeanoHilbert;
        let expected = stage::distributed::moment_owners(sim.geometry(), size, curve)?;
        let mut seen = vec![None; expected.len()];
        for rank in 0..size.get() {
            let layout = Direct {
                rank,
                size,
                damage: Cell::new(false),
                drop_row: Cell::new(None),
            };
            let (mut original, plan) = Stencil::mixed(&sim.epoch, &owners, &layout, |_, _| {})?;
            let (reference, _) = Stencil::for_rank(&sim.epoch, &owners, &layout, rank)?;
            let local = plan.local().to_vec();
            let stamp = *plan.signature();
            original.closing_key = Some([17; 32]);
            original.a.push([3.; 3]);
            original.phi.push([11.]);
            let routes =
                ReopenRoutes::capture(&sim.epoch, &original, CellPlan::Local(plan), curve)?;
            drop(original);
            let cut = FacePartition { rank, size, curve };
            let jobs = routes.jobs(support, cut, &local)?;
            assert_eq!(routes.inventory()[..2], [expected.len(), jobs.len()]);
            for &j in jobs {
                assert_eq!(seen[j].replace(rank), None);
            }
            let (s, CellPlan::Local(p)) = routes.open(&sim.epoch)? else {
                panic!("expected direct routes")
            };
            assert_eq!(s.gas, reference.gas);
            assert_eq!(s.trace_ids(), reference.trace_ids());
            assert_eq!(p.signature(), &stamp);
            assert!(s.a.is_empty() && s.phi.is_empty() && s.closing_key.is_none());
            assert!(routes.open(&other.epoch).is_err());
            assert!(routes.jobs(&other.epoch.support, cut, &local).is_err());
            assert!(
                routes
                    .jobs(
                        support,
                        FacePartition {
                            curve: Curve::Morton,
                            ..cut
                        },
                        &local
                    )
                    .is_err()
            );
            assert!(
                routes
                    .jobs(
                        support,
                        FacePartition {
                            rank: (rank + 1) % size.get(),
                            ..cut
                        },
                        &local
                    )
                    .is_err()
            );
            assert!(
                routes
                    .jobs(
                        support,
                        FacePartition {
                            size: NonZeroUsize::MIN,
                            ..cut
                        },
                        &local
                    )
                    .is_err()
            );
            assert!(routes.jobs(support, cut, &[usize::MAX]).is_err());
            assert_eq!(routes.jobs(support, cut, &local)?, jobs);
        }
        assert!(seen.into_iter().eq(expected.into_iter().map(Some)));
    }
    Ok(())
}

#[test]
fn reopened_routes_retry_finite_damage_and_preserve_every_native_image() -> Result<()> {
    let layout = Direct {
        rank: 0,
        size: NonZeroUsize::MIN,
        damage: Cell::new(false),
        drop_row: Cell::new(None),
    };
    let (parent, tag) = MovingSteps3::from_checkpoint(&REFERENCE.initial)?;
    let mut run = parent
        .distribute_partitioned_gas(&layout, None)?
        .with_owner_rollback::<true>()?;
    assert!(run.enable_owner_slopes()?);
    let mut opening = false;
    let mut retried = false;
    for expected in &REFERENCE.mixed {
        if opening {
            let before = run.checkpoint_bytes(&tag)?;
            layout.damage.set(true);
            let failure = run.advance().unwrap_err();
            assert!(
                failure.to_string().contains("changed Lloyd opening halo"),
                "{failure}"
            );
            assert!(!layout.damage.get());
            assert_eq!(run.checkpoint_bytes(&tag)?, before);
            retried = true;
        }
        let (step, p) = run.advance_profiled(None)?;
        assert_eq!(p.reopened_routes.is_some(), opening);
        assert_eq!(p.clock_pairs, Some([p.sweep_global, 0, 0]));
        if let Some([total, local, bytes]) = p.reopened_routes {
            assert_eq!(local, total);
            assert!(local > 0 && bytes >= local * size_of::<usize>());
        }
        assert_eq!(step, expected.step);
        assert_eq!(run.checkpoint_bytes(&tag)?, expected.image);
        opening = step.event.synchronized;
    }
    assert!(retried && opening);
    run.set_cell_step_caps(vec![CLOSE_DT; 64])?;
    assert!(run.advance()?.event.synchronized && run.is_finished());
    assert_eq!(run.checkpoint_bytes(&tag)?, REFERENCE.final_image);
    Ok(())
}

#[test]
fn reopening_uses_the_magnetic_ring_for_caps_and_for_gathered_limits() -> Result<()> {
    for irregular in [false, true] {
        let sim = cloud(irregular, false)?;
        let epoch = &sim.epoch;
        let explicit = epoch.magnetic.samples().stencil_keys()?;
        let keys = explicit.first_ring()?;
        let n = sim.geometry().cells().len();
        let count = sim.geometry().faces().len();
        let open = || ClockFaces::opening(epoch, &keys);
        assert!(ClockFaces::opening(epoch, &explicit).is_err());
        assert!(open()?.share(&keys, n + 1).is_err());
        let mut caps = vec![1.; n];
        caps[n / 2] = 0.125;
        let mut limits = vec![2.; n];
        for veto in [false, true] {
            if veto {
                limits[0] = 0.25;
            }
            let dense =
                Schedule::from_limits(epoch, &limits, &caps, 1., ClockFaces::dense(epoch)).unwrap();
            let streamed = if veto {
                Schedule::from_limits(epoch, &limits, &caps, 1., open()?)
            } else {
                Schedule::from_bounds(epoch, caps.iter().copied(), 1., open()?)
            }
            .unwrap();
            assert!(streamed.mixed());
            assert_eq!(streamed.finest, MAX_BIN);
            assert_eq!(streamed.faces.storage(), [count, 0, 0]);
            assert!(
                matches!(&streamed.faces, ClockFaces::Shared {keys: held, ..} if Arc::ptr_eq(held, &keys))
            );
            assert_eq!(dense.faces.migration(), streamed.faces.migration());
            assert_eq!(dense.bins, streamed.bins);
            assert_eq!(dense.counts, streamed.counts);
            assert_eq!(dense.face_bins.counts, streamed.face_bins.counts);
            for tick in 1..=16 {
                for planes in [false, true] {
                    assert_eq!(
                        dense.face_counts(tick, 16, planes),
                        streamed.face_counts(tick, 16, planes)
                    );
                }
            }
        }
        caps[0] = 0.124;
        assert!(Schedule::from_bounds(epoch, caps.iter().copied(), 1., open()?).is_none());
    }
    Ok(())
}

#[test]
fn shared_clock_catalogue_preserves_every_subscription_and_refuses_changed_order() -> Result<()> {
    for irregular in [false, true] {
        let sim = cloud(irregular, false)?;
        let field = sim.epoch.magnetic.samples();
        let explicit = field.stencil_keys()?;
        let keys = explicit.first_ring()?;
        let dense = ClockFaces::Dense(
            field
                .mesh()
                .face_endpoints()
                .map(|f| [f.left, f.right.unwrap()])
                .collect(),
        );
        let n = sim.geometry().cells().len();
        let shared = dense.share(&keys, n)?;
        assert_eq!(shared.storage(), [dense.len(), 0, 0]);
        assert!(matches!(&shared, ClockFaces::Shared { keys: k, .. } if Arc::ptr_eq(k, &keys)));
        assert_eq!(dense.migration(), shared.migration());
        for (j, pair) in dense.pairs().enumerate() {
            assert_eq!(shared.at(sim.geometry(), j), pair);
        }
        assert!(dense.share(&explicit, n).is_err());
        assert!(dense.share(&keys, n + 1).is_err());
        let mut damaged = dense.migration().into_owned();
        damaged.rotate_left(1);
        assert!(ClockFaces::Dense(damaged).share(&keys, n).is_err());
        let missing = ClockFaces::Dense(dense.pairs().skip(1).collect());
        assert!(missing.share(&keys, n).is_err());
        for size in [4, 96] {
            let owners: Vec<_> = (0..n).map(|i| (7 * i + 1) % size).collect();
            for rank in 0..size {
                let reference = dense.incident(&owners, rank)?;
                let set = shared.incident(&owners, rank)?;
                assert_eq!(reference.ordinals, set.ordinals);
                for i in 0..n {
                    assert_eq!(reference.left(i), set.left(i));
                }
            }
        }
    }
    Ok(())
}

#[test]
fn pending_clock_catalogue_survives_migration_and_both_checkpoint_writers() -> Result<()> {
    let layout = Direct {
        rank: 0,
        size: NonZeroUsize::MIN,
        damage: Cell::new(false),
        drop_row: Cell::new(None),
    };
    let pending = &REFERENCE.mixed[1].image;
    let (parent, tag) = MovingSteps3::from_checkpoint(pending)?;
    let mut run = parent
        .distribute_partitioned_gas(&layout, None)?
        .with_owner_rollback::<true>()?;
    assert!(run.enable_owner_slopes()?);
    assert!(run.local_pending_cells() > 0);
    for expected in &REFERENCE.mixed[2..4] {
        let before = run.checkpoint_bytes(&tag)?;
        assert_eq!(run.rebalance()?, Migration3::default());
        assert_eq!(run.checkpoint_bytes(&tag)?, before);
        assert_eq!(run.checkpoint_on_rank(&tag, 0)?, Some(before));
        let (step, p) = run.advance_profiled(None)?;
        assert_eq!(step, expected.step);
        assert_eq!(p.clock_pairs, Some([p.sweep_global, 0, 0]));
        assert!(p.sweep_global > 0);
        assert_eq!(run.checkpoint_bytes(&tag)?, expected.image);
    }
    Ok(())
}

#[test]
fn streamed_ledger_keeps_pending_image_after_each_dropped_route() -> Result<()> {
    let layout = Direct {
        rank: 0,
        size: NonZeroUsize::MIN,
        damage: Cell::new(false),
        drop_row: Cell::new(None),
    };
    let pending = &REFERENCE.mixed[1].image;
    let (parent, tag) = MovingSteps3::from_checkpoint(pending)?;
    let mut run = parent
        .distribute_partitioned_gas(&layout, None)?
        .with_owner_rollback::<true>()?;
    assert!(run.enable_owner_slopes()?);
    assert!(run.local_pending_cells() > 0);
    for stage in [
        "moving-ledger",
        "moving-history",
        "output-cells",
        "output-faces",
    ] {
        layout.drop_row.set(Some(stage));
        if stage.starts_with("output-") {
            assert!(run.checkpoint_on_rank(&tag, 0).is_err());
        } else {
            assert!(run.rebalance().is_err());
        }
        assert!(layout.drop_row.get().is_none(), "unused fault {stage}");
        assert_eq!(&run.checkpoint_bytes(&tag)?, pending);
        assert_eq!(run.checkpoint_on_rank(&tag, 0)?.as_ref(), Some(pending));
    }
    run.rebalance()?;
    let (step, _) = run.advance_profiled(None)?;
    assert_eq!(step, REFERENCE.mixed[2].step);
    assert_eq!(run.checkpoint_bytes(&tag)?, REFERENCE.mixed[2].image);
    Ok(())
}
