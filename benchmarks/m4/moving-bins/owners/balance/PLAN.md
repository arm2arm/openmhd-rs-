# Moving cell ownership over multiple windows

14 December 2026 UTC · [Parent comparison](../README.md) · [M3](../../../../../docs/ROADMAP.md)

The earlier moving-owner example starts each mixed window with equal
weights. It requests a weighted migration at the first fine close even
if the previous schedule worked well. Keep that test and the public
manual API intact. Add a separate collective policy. This is a project
choice for the cell ledger. The face partition, gravity, clocks, MHD
method, serial checkpoints and numerical tolerances stay unchanged.

## Before running

* Weight cells by their scheduled closes, 2 to the bin power. Make a
  weighted Peano–Hilbert cut at startup and on a pending restart.
  At the next mixed window reuse the previous owners in persistent ID
  order. Recompute the rank totals using the new bins. Avoid sorting
  when the peak is at most 115% of the mean. This 15% threshold is an
  experimental parameter. No timing information controls the solution.
* Otherwise compare a fresh weighted cut at the current positions.
  Adopt only a strict improvement in peak work after charging an
  optional penalty per reassigned row at the busiest sender or receiver.
  Compare zero penalty and a deliberately prohibitive control. At a
  synchronization the complete parent already exists on every rank.
  A change in the next window's ownership requires no in-flight MPI
  row transfer. Separate logical owner changes from measured payload.
* Preserve rank-independent physical bytes. Validate the choice and
  cell catalogue collectively. Reject mismatched rank inputs. Check
  invalid or premature cap updates, threshold ties, losing proposals,
  empty ranks, rejected migrations and a restart with pending flux.
  A failed trial must leave the synchronized parent authoritative.

## Two-node comparison

Use one Rayon worker per MPI rank and the original 8³ wave and
Lloyd plane gas fixtures, EOS, units, periodic box, precision, motion
and end time 1/512. For four equal windows compare persistent
two-level clocks, four-level clocks and a reversal of the fast and
slow halves after the second window. The reversal changes the caps
only at synchronization. Use smaller and larger even rank counts
on nnewl2. Compare an uninterrupted serial trace, the original forced
migration, the adaptive policy, a pending checkpoint on fewer ranks
and its continuation. Include a high penalty on the switched case.

Require byte equality of the native final checkpoint and every available
tick digest and scientific diagnostic against serial. Require positive
density and pressure, no rejected trials, maximum absolute normalized
budget error ≤ 10⁻¹⁰, relative volume closure defect ≤ 10⁻¹² and
projection residual ≤ 10⁻⁹. Compare measured local commits to each
rank's predicted closes for complete windows, and check the global
sum against serial on every tick. A resumed partial window carries
only the remaining commits. Count policy decisions, actual sparse
rows and bytes. Check that the switched case exercises both acceptance
and rejection. Report elapsed time and per-rank work separately.
Shared-node timings including checkpoint verification cannot establish
a production speedup. This experiment leaves the global stages open.
