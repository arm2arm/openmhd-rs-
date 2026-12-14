//! Two-node failure controls. Change one delivered halo on rank zero or
//! one outgoing cell rate before assembly. Every rank must reject the
//! trial and retain the correct synchronized or pending checkpoint.
#[path = "../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs"]
mod fixture;

use mhd_parallel::{
    RankTeam,
    halo::{HaloPlan, HaloRows},
    layout::Layout,
    partition::Curve,
};
use mhd_vector_pot::moving3::{Result, local_steps::MovingSteps3};
use mpi::{Threading, traits::*};
use openmhd_mpi::transport::MpiLayout;
use std::{cell::Cell, num::NonZeroUsize, result::Result as StdResult};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Fault {
    None,
    Face,
    Rate,
    History,
    Writer,
    Field,
    Gas,
    Fold,
    Moment,
}

struct Check<'a> {
    real: MpiLayout<'a>,
    fault: Cell<Fault>,
}

impl Layout for Check<'_> {
    fn rank(&self) -> usize {
        self.real.rank()
    }
    fn ranks(&self) -> NonZeroUsize {
        self.real.ranks()
    }
    fn partition_curve(&self) -> Curve {
        self.real.partition_curve()
    }
    fn agree(&self, bytes: &[u8]) -> StdResult<(), String> {
        self.real.agree(bytes)
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
    {
        let change = self.fault.get() == Fault::Rate;
        let mut rows = self.real.packets(owners, |i| {
            let mut row = compute(i)?;
            // Non-keyed rate packets are 96 bytes. Damage the clock
            // of cell zero only, on its unique producer.
            if change && i == 0 && row.len() == 96 {
                row[8] ^= 1;
            }
            Ok(row)
        })?;
        // Simulate one bad recipient, after the collective completed.
        if self.rank() == 1 {
            if let Some(first) = rows
                .first_mut()
                .filter(|p| p.starts_with(b"OPENMHD-RESTART"))
            {
                if matches!(
                    (self.fault.get(), first[16]),
                    (Fault::Field, 1) | (Fault::Moment, 2)
                ) {
                    first[32] ^= 1;
                }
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
        let mut rows = self.real.halo_rows(stage, plan, compute)?;
        if self.rank() == 0 {
            match (self.fault.get(), stage) {
                (Fault::Gas, "moving-gas")
                | (Fault::Fold, "moving-fold")
                | (Fault::Face, "moving-face")
                | (Fault::Writer, "output-faces") => {
                    rows.pop_first();
                }
                (Fault::History, "moving-history") => {
                    if let Some(row) = rows.values_mut().next() {
                        row[N - 1] = f64::NAN;
                    }
                }
                _ => (),
            }
        }
        Ok(rows)
    }
}

fn check(layout: &Check<'_>) -> Result<()> {
    let start = fixture::start("wave", "mixed", 8, 1. / 512., 4, [0.; 3])?;
    let parent = start.checkpoint_bytes(&[])?;
    let mut run = start.distribute_stencils(layout, None)?;
    for fault in [
        Fault::Gas,
        Fault::Fold,
        Fault::Field,
        Fault::Moment,
        Fault::Face,
        Fault::Rate,
    ] {
        layout.fault.set(fault);
        let rejected = run.advance().is_err();
        layout.agree(&[u8::from(rejected)])?;
        if !rejected || run.checkpoint_bytes(&[])? != parent {
            return Err("failed to roll back routed stage".into());
        }
    }
    layout.fault.set(Fault::None);
    run.advance()?;
    run.advance()?;
    let pending = run.checkpoint_bytes(&[])?;
    let mut serial = MovingSteps3::from_checkpoint(&pending)?.0;
    if serial.pending_cells() == 0 {
        return Err("missing pending flux".into());
    }
    let rank = layout.rank();
    let last = layout.ranks().get() - 1;
    if run.checkpoint_on_rank(&[], rank).is_ok()
        || run.checkpoint_on_rank(&[u8::from(rank == 0)], last).is_ok()
        || run.checkpoint_on_rank(&[], last + 1).is_ok()
    {
        return Err("writer mismatch accepted".into());
    }
    layout.fault.set(Fault::Writer);
    let rejected = run.checkpoint_on_rank(&[], 0).is_err();
    layout.agree(&[u8::from(rejected)])?;
    if !rejected {
        return Err("missing face accepted on output".into());
    }
    layout.fault.set(Fault::None);
    for writer in [0, last] {
        let b = run.checkpoint_on_rank(&[], writer)?;
        if b.as_deref() != (rank == writer).then_some(pending.as_slice()) {
            return Err("different writer checkpoint after failure".into());
        }
    }
    layout.fault.set(Fault::History);
    let rejected = run.rebalance().is_err();
    layout.agree(&[u8::from(rejected)])?;
    if !rejected || run.checkpoint_bytes(&[])? != pending {
        return Err("failed migration damaged the pending window".into());
    }
    layout.fault.set(Fault::None);
    run.rebalance()?;
    for _ in 0..2 {
        if run.advance()? != serial.advance()?
            || run.checkpoint_bytes(&[])? != serial.checkpoint_bytes(&[])?
        {
            return Err("serial comparison failed after retry".into());
        }
    }
    println!(
        "PASSED {} gas fold field moment face rate history writer retry",
        layout.rank()
    );
    Ok(())
}

fn main() {
    let (u, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = u.world();
    if support < Threading::Funneled || world.size() < 2 {
        world.abort(2);
    }
    let team = RankTeam::new(NonZeroUsize::MIN).unwrap_or_else(|_| world.abort(2));
    let layout = Check {
        real: MpiLayout::new(&world, team, true).with_curve(Curve::PeanoHilbert),
        fault: Cell::new(Fault::None),
    };
    if let Err(e) = check(&layout) {
        eprintln!("rank {}: {e}", world.rank());
        world.abort(1);
    }
}
