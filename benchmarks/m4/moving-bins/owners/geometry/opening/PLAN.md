# Distribute the opening of a mixed timestep window

14 December 2026 UTC · [Previous measurements](../README.md) · [Method](../../../METHOD.md)

In the 64-cell irregular case the four window openings took 74.79 s
of the 91.98 s advance. Measure predictive Lloyd tessellations, restaging
with new generator velocities and the smooth-path certificate separately.
Use the same scientific method, tolerances, fixed-incidence domain and
clock schedule as the [owner clipping control](../PLAN.md).

## Changes under test

* Select the layout curve on accepted generators once per opening.
  Before gas velocities and bins are known, assign one unit of geometric
  work per cell. Reuse this cut across Lloyd iteration, the fixed-support
  proof and any retries on the same parent. Keep the existing weighted
  cell ledger, separate face sweeps and the 15% commit policy unchanged.
* Use the exact owner clip for the fluid-advected prediction and each
  corrected prediction. Keep the validated parent support unchanged,
  and rebuild velocity-dependent operators and rates at the accepted
  sites. Preserve the existing rigid and product checks.
* Certify the same continuous interval against the same indexed paths
  and image budget. Assign each trajectory proof once, preserve the
  first permanent-ID failure, distinguish a negative certificate from
  an error and reject damaged or inconsistent replies collectively.
  MPI calls stay on the invoking thread.
* Keep the path optional. The parent, final support, tree and several
  field stages are still common to all ranks. Keep M3 open.

## Required comparisons on nnewl2

1. Build with locked dependencies. Test stale or corrupt replies, early
   event and budget refusal, rollback, retry and serial equivalence.
   Exercise one damaged MPI recipient before timing the two-node cases.
2. Run independent 8³ switching wave and plane-constrained gas controls
   and a 4³ jittered fluid Lloyd gas. Require exact serial scientific
   ticks, ledgers and final native checkpoints. Compare the existing
   clipped driver with distributed opening. Resume a pending checkpoint
   on a different rank count. Check all window and timestep decisions.
3. Keep the original bounds on geometric conservation (1e-12),
   absolute budget (1e-10) and projection residual (1e-9), require
   positive pressure and density and zero rejected trials. Measure
   geometry tasks, phase times, receive payload and peak memory.
   Report regressions and retain failure stops. No timing threshold
   determines physical acceptance.
