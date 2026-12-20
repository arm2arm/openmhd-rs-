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
