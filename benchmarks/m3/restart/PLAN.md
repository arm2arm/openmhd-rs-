# Rank changes with a pending moving mesh update

17 December 2026 UTC

The native reader checks the accepted parent and replays the pending
ticks before accepting the stored cell and face registers. With the
serial reader this happens in full on every process. Test reading the
file on one rank and replaying the ticks on the new Peano–Hilbert cut.
Keep the same native format, executable check and exact byte comparison.
The parent geometry remains replicated.

Use the [irregular Lloyd gas test](../../m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md)
and [initial conditions](../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
with the first ring, partitioned gas, owner rollback and a single
writer. This is periodic total-energy ideal MHD in a unit cube,
γ = 5/3, magnetic permeability one and binary64 arithmetic. Use
four windows and mixed dyadic clocks. The total times are 2⁻¹⁹
for 4³ and 2⁻²³ for 8³. There is no gravity or cell adaptation here.

## Checks before timing

Build one release executable with the large geometry budget. Test
the codec, moving replay and MPI library first. Keep BLAS and
OpenMP single-threaded. Use distinct physical cores per process
and worker. Start with a 4³ two-rank prefix and a four-rank restart
using a nonzero reader. Check against the same executable in serial.
A resealed edit of the last pending byte must fail collectively,
without a timeout or output file. Check an unavailable reader as well.

## Two-node comparison

* Run 8³ serial and uninterrupted on 96 ranks. Stop after the first
  two updates on eight ranks with two workers each, and separately
  on 96 ranks with one worker each. Require 128 cells with pending
  flux. Both files must agree with the serial digest and one another.
* Resume each file in the other layout. Compare the original per-rank
  reader with the collective reader on the same input. Run three
  pairs per layout, alternating order. Rotate the collective reader
  between the last rank, zero and the middle rank. Half the ranks
  run on each node. Request 16 GiB per node for each MPI job.
  Serialize the timed allocations explicitly because the Slurm
  partition allows overlapping requests even with exclusive jobs.
* Require all 14 remaining updates on every rank to reproduce the
  serial physical diagnostics and native digest at the corresponding
  absolute time, including the final checkpoint bytes. Require
  positive minimum density and pressure, maximum geometric closure
  error at most 10⁻¹², budget error at most 10⁻¹⁰ and projection
  residual at most 10⁻⁹. Check the active cell and pending counts
  at every step. The local ledger empties at synchronization.
  Reject failures before continuing to a dependent measurement.

## Interpretation

Measure elapsed time from MPI launch through exit and the maximum
rank time inside restart before the first normal step. Separate
reading, parent reconstruction, clock and partition setup, distributed
replay and verification. Also record peak process memory and received
application bytes. Include all successful pairs. Report medians and
individual measurements. A faster restart requires a lower median wall
time and a lower median restart time in the same layout. This test
does not establish general scaling, distributed storage of the accepted
state, long-term physical accuracy or qualification of all of M3.
