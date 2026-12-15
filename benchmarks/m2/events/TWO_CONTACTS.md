# Two transient Voronoi contacts in nonlinear ideal MHD

15 December 2026 UTC. Registration before the first measurements.
This is a separate M2 experiment. Retain the 69-cell S20 decisions,
including the registered area, clock, fluid and field tolerances.

## Geometry and fields

Use 128 generators in a periodic unit cube. Keep the 64 stationary
quarter-grid centres and add 54 asymmetric stationary points with
dyadic displacements. Use two groups of five sites with the S20
geometry at (¼, ¼, ¼) and (¾, ¾, ¾). Their depth exponent is 28.
The first moves along x, the second along y. The nominal times of
closest approach differ by one part in 1,024 of the macro interval.
Use the exact represented inputs for all contact decisions.

Use code units, binary64, magnetic permeability one, ideal gas γ = 5/3,
unit pressure and density with harmonic amplitudes 0.1, 0.07, 0.03.
Set the centroid potential amplitude to 0.001, initial φ to zero, gas
velocity to (0.2, −0.1, 0.05) and imposed B to (0.2, 0.1, −0.3).
Initialize the total energy with the stored field on each actual
cell. Use the periodic metric shared-face curl, resolved limiters and
the default screened induction correction. Specify zero uniform mesh
translation separately from the site deformation velocities. Fix the two affine motions
over a macro interval of 0.1. Use the existing guarded event clock.

## Order and failure conditions

1. Build with locked dependencies and Rust 1.85.1. Compare the original
   initialization against an explicit default and check nonuniform
   pressure closure, magnetic mean and restart on the metric profile.
2. Independently bound both positive transient intervals, exclude every
   competing image over each triangle and enclose both area integrals.
   Require disjoint contacts, relative interval width ≤ 0.001 and root
   uncertainty ≤ 0.0001 of the positive lower area integral. Recompute
   the complete set of face components by rational clipping of the
   stationary cells. Reject any cell reachable by both moving sites.
3. Before any fluid evolution, independently check the complete clock,
   its positive rounded witnesses, every face window and all three
   nested schedules. Check all 128 initial states and physical box sums.
   Reject any change in the initial words, mesh, times or executable.
4. Only after these checks pass, run levels 8, 9 and 10 separately.
   Preserve physical stages and reconstruct signed and absolute exchanges
   on common bins for the eight flux channels. Apply the original
   positivity, geometric, mean, conservation, energy and exposure checks
   on both contacts. Require the finest relative area error ≤ 1% on
   each, and both adjacent flux and state comparisons ≤ 1e−4. Report
   the actual differences on both pairs. Passing the tolerance alone
   cannot show a decreasing error. Require decreasing gas and magnetic
   endpoint differences for a convergence claim.

Each reference check has one CPU and 4 GiB. Each native case uses four
threads and 16 GiB. Allow 30 minutes for the clock and 12 hours per
physical branch. Keep each release conditional on prior checks. This
experiment makes no claim about an arbitrary number of moving sites,
state-dependent motion, the full-period waves or MPI.

## Preflight history

At `75e92216` the material test failed on nnewl2 and REANA because
resolved limiters require a separate uniform mesh velocity. The dependent
clock never started. The corrected input passes the zero vector explicitly.
The unsplit case remains a rejection test. All physical inputs and
thresholds are unchanged.

At `befd4e31` all five material tests passed on nnewl2. The 128-cell
initialization stopped before emitting any state. A tetrahedral volume
computed from the rounded vertices was negative. Use the validated
local face fan when available, as in the oblique-wave integration.
Require positive retained weights, the original cell volume tolerance
and the analytic box mass. Keep the 69-cell integration path unchanged.
