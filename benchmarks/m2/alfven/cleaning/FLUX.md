# W40 independent face-flux audit

15 December 2026 UTC. Registration before extracting flux comparisons.
Use the same six 8³ trajectories as the [advective potential replay](ADVECTIVE.md)
and [transport check](DONOR.md), retaining every original clock, native
output, predictor, gauge stream, and the separately recorded physical
induction target. Gas has γ = 5/3 in a periodic unit cube, with code
units, unit permeability and binary64 states. No new native solver
profile is introduced.

1. Reconstruct density, velocity, thermal pressure and B from each
   saved cell state. Fit all neighbour primitive samples with
   area-weighted affine SVD. Apply the nonsmooth gas limiter using the
   resolved-face stencil. On smaller faces use the two original cell
   states. Recompute the pressure weights from the resolved pressures.
2. Recover each periodic bisector's velocity from both sites, one
   common boost and its exact direction of separation. Use the same
   positive areas and exact collapsed-face recovery as the donor audit.
3. Independently solve the pressure-blended two-state induction
   problem in global vector coordinates. Project onto the tangent
   plane directly. Match the normal field across the interface and
   compute the fast outer signals. Check the physical intermediate
   states. The smooth W40 audit is restricted to regular HLLD fans
   with straddling outer waves. Stop on any degenerate or inadmissible
   state or unsupported fan instead of guessing a fallback. Include
   the two-wave HLL part of the pressure blend.
4. Use the signal-weighted magnetic and velocity completion, including
   the normal electromotive component. Restore the moving-face term
   and subtract the auxiliary velocity contribution. Independently
   interpolate the auxiliary velocity at the appropriate stage origin.
   Verify the area mean for each cell against the saved electromotive
   contribution. Scatter opposite induction fluxes, restore the guide
   frame and account for changing cell volumes. Check the physical
   induction derivative against the registered screen input.

For each stage bound the maximum absolute electromotive component
difference by 2e−12 and the induction derivative by 2e−11, allowing for
surface-to-volume amplification at this resolution. Require finite
numbers, positive input and reconstructed states, both oriented
incidences and full owner coverage. Check periodic integrated
conservation to 2e−12 before the volume term. Record controls omitting
normal completion, using pure HLL, omitting the auxiliary velocity or
ignoring the cell-volume rate. A control below threshold carries no
discrimination evidence.

Run analytic and corruption controls first. Require one accepted
stage pair from every trajectory and the complete screened checks
before reducing the full set. Retain all failed attempts. This
addresses the physical and electromotive parts of the W40 update.
The derivative of the moving curl, discontinuous states, full-period
accuracy and convergence remain separate checks.
