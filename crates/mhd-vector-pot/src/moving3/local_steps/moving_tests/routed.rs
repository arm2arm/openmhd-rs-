//! Exercise collective errors without requiring a multi-process unit harness.
use super::*;
use parallel::{
    halo::{HaloPlan, HaloRows},
    layout::{Layout, LocalLayout},
};
use std::{cell::Cell, result::Result as StdResult};

struct Fault(Cell<&'static str>);

impl Layout for Fault {
    fn rank(&self) -> usize {
        0
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::MIN
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
    {
        let mut rows = LocalLayout(self.ranks()).packets(owners, compute)?;
        // A non-keyed rate is two indices, eight f64s and two counts.
        if rows.first().is_some_and(|p| p.len() == 96) {
            match self.0.get() {
                "cell identity" => rows.swap(0, 1),
                "cell finite" => rows[0][16..24].copy_from_slice(&f64::NAN.to_le_bytes()),
                "cell count" => rows[0][80..88].copy_from_slice(&u64::MAX.to_le_bytes()),
                _ => (),
            }
        }
        Ok(rows)
    }
    fn halo_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &HaloPlan,
        compute: F,
    ) -> StdResult<HaloRows<N>, String>
    where
        F: Fn(usize) -> StdResult<[f64; N], String> + Send + Sync,
    {
        let mut rows = LocalLayout(self.ranks()).halo_rows(stage, plan, compute)?;
        match (stage, self.0.get()) {
            ("moving-face", "missing") | ("moving-history", "lost") => {
                rows.remove(&0);
            }
            ("moving-face", "clock") | ("moving-history", "late") => {
                rows.get_mut(&0).unwrap()[1] += 1.
            }
            ("moving-history", "flux") => rows.get_mut(&0).unwrap()[5] += 0.5,
            ("moving-history", "metric") => rows.get_mut(&0).unwrap()[14] = f64::NAN,
            _ => (),
        }
        Ok(rows)
    }
}

#[test]
fn routed_history_migrates_both_metrics_and_flux_and_restarts() -> Result<()> {
    let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
    for motion in [MeshMotion3::Prescribed, MeshMotion3::Planes(LLOYD)] {
        let mut serial = mixed(cloud(false, true)?, motion, DT)?;
        let start = serial.checkpoint_bytes(b"faces")?;
        let mut run = MovingSteps3::from_checkpoint(&start)?
            .0
            .distribute_routed(&layout, None)?;
        while !serial.is_finished() {
            let event = serial.advance()?;
            assert_eq!(run.advance()?, event);
            let bytes = serial.checkpoint_bytes(b"faces")?;
            assert_eq!(run.checkpoint_bytes(b"faces")?, bytes);
            if !event.event.synchronized {
                assert_eq!(run.local_face_samples(), 192);
                run.rebalance()?;
                assert_eq!(run.checkpoint_bytes(b"faces")?, bytes);
                run = MovingSteps3::from_checkpoint(&bytes)?
                    .0
                    .distribute_routed(&layout, None)?;
            } else {
                assert_eq!(run.local_face_samples(), 0);
            }
        }
    }
    Ok(())
}

#[test]
fn bad_routed_advance_and_history_preserve_the_right_checkpoint() -> Result<()> {
    let layout = Fault(Cell::new(""));
    let make = mixed(cloud(false, false)?, MeshMotion3::Prescribed, DT)?;
    let parent = make.checkpoint_bytes(&[])?;
    let mut run = make.distribute_routed(&layout, None)?;
    for fault in [
        "missing",
        "clock",
        "cell identity",
        "cell finite",
        "cell count",
    ] {
        layout.0.set(fault);
        assert!(run.advance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, parent);
    }
    layout.0.set("");
    run.advance()?;
    run.advance()?;
    let pending = run.checkpoint_bytes(&[])?;
    assert!(run.local_pending_cells() > 0);
    for fault in ["lost", "late", "flux", "metric"] {
        layout.0.set(fault);
        assert!(run.rebalance().is_err(), "{fault}");
        assert_eq!(run.checkpoint_bytes(&[])?, pending);
    }
    layout.0.set("");
    let mut serial = MovingSteps3::from_checkpoint(&pending)?.0;
    while !run.is_finished() {
        assert_eq!(run.advance()?, serial.advance()?);
    }
    assert_eq!(run.checkpoint_bytes(&[])?, serial.checkpoint_bytes(&[])?);
    Ok(())
}
