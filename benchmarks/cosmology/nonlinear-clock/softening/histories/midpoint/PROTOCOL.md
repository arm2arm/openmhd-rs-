# Does one neighbour's new clock explain the response at fixed PM times?

30 December 2026 UTC, following `522fb0e2a` for issue #66.
In the [earlier measurements](../link-traces/RESULTS.md), halving
the PM cap from the same material changes q most on ID **246757**
at a = 0.5946035575013605. Its own assigned width stays fixed.
The short impulse changes by 0.03509 km/s and the mesh impulse by
0.00103 km/s. Test how much of the response comes from refreshing
the neighbour clocks at the new midpoint.

## Keep the state and time boundaries fixed

Use the [same coarse snapshot and prior cases](../link-traces/windows.json).
Keep all 64³ collisionless particles, the periodic 100 comoving Mpc/h
cube, Gaussian-split direct TSC on a 512³ mesh, spline ε = 0.02 comoving
Mpc/h, binary64, background and integration rules, maximum bin 12 and
the same 19 trace IDs. Use two PM intervals with Δ ln a capped at
0.00125 through a = 0.5960919260806461. Keep the same PM integration
times and recompute all forces from the actual positions. Use the same
opening bin rule in every first half. Vary only the second choice of
short-range clocks or the stated η for a reference.

On base η = 0.00125, record the initial bins and the bins the solver
would assign at the midpoint. For 246757 find every direct neighbour
inside the periodic short-force cutoff at the midpoint whose **pair**
bin changes. This is the maximum of the two particle bins. Require the
target's own bin to be unchanged. Select the neighbour giving the largest
norm of its instantaneous softened short acceleration on 246757, breaking
an exact tie by smaller ID. Select before the second half, with identical
inputs on every base case. If no pair changes, report this and omit
the two single-ID cases. Modify the selected particle's clock on **all**
its interactions. Every pair still receives equal and opposite impulses.

| Case | η | Assignment at midpoint |
| --- | ---: | --- |
| refresh | base | Recompute all bins |
| joint | base / 4 | Recompute all bins |
| hold | base | Retain every first-half bin |
| only | base | Recompute just the selected neighbour's bin |
| except | base | Recompute all except that neighbour |
| finer | base / 16 | Recompute all bins |
| finest | base / 64 | Recompute all bins |

## Execution order and checks

Use a disposable build of the exact source at `522fb0e2a`. Keep the
clock intervention out of production binaries. Archive the overlay and
its application instructions. No long trajectory or changed tolerance.

1. Run separate concurrent REANA workflows for deterministic selection,
   intervention masks, the unmodified step and reciprocal kick controls.
   Use one CPU, one thread and 2 GiB per control. Stop on failure.
2. Run refresh and joint concurrently. Require every ordinary native
   file and both sparse CSVs to reproduce the archived `s2-fine` and
   `s2-joint` cases byte for byte. Require 246757's base opening and
   midpoint bin to be two and its width to be 0.0003125 within roundoff.
   Stop on mismatch.
3. Run all remaining ready cases concurrently. Use one fresh REANA
   workflow per case with eight CPUs, eight Rayon workers, OpenMP and
   BLAS limited to one, 20 GiB and a maximum solver runtime of 900 s.
   Require exact full midpoint snapshot equality and matching first
   halves for every base case. Verify per-particle intervention masks
   and complete bin populations. Reapply the [sparse checks](../link-traces/PROTOCOL.md)
   with the expressly assigned second bin in intervention cases.
   Require unchanged mass and IDs, normalized total momentum drift
   below 10⁻¹⁰ and exact endpoint agreement with the native traced rows.

## Measurements

Compare q = a v (km/s), periodic x (comoving Mpc/h), short and PM
impulses as vectors on 246757 and the full cohort. Use the archived
`a2-coarse` as the one-PM-step baseline. Separate refresh minus coarse
into refresh minus hold and hold minus coarse. The latter also changes
the number of PM kicks and the first-half clock schedule. It cannot
isolate the PM force. Compare only minus hold and refresh minus except
to refresh minus hold. Report the two residual norms and the residuals
relative to the full change where nonzero. Identify any interaction
between the selected particle's change and all other changes.

Compare the endpoints with finest at identical PM times and show
successive local refinements. A finer local reference can still have PM,
force, sampling and integration errors. Do not rank solvers, change a
criterion, use a selected particle as a global test, or infer a cause
for the unsaved history. The [failed halo count](../RESULTS.md) stands.
