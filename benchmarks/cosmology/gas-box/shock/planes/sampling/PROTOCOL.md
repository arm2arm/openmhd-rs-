# How much front displacement comes from observing a coarse layer?

Registered 29 December 2026 UTC at 46a15017a. Measurement only.
Keep all [earlier failures](../RESULTS.md), all original limits and
the rounded 4096-layer row as the denominator, even for the 2048
cross-check. No new candidate evolution or estimator-based verdict.

## Recover the missing values

The archive at 2df090b16 contains ten epochs of 16 six-significant-
digit bins per side plus scalar diagnostics. The 64-layer staggered
restriction alone needs 32 widths and 33 bounding velocities per side.
Splitting those archived bins or fitting a velocity profile is
underdetermined. Use the unchanged archived reference.py and
profile.layers, recording the generator outputs before binning at
1.20, 1.35 and 1.50. This is a deterministic replay of the original
reference with all ten output stops, including the seven earlier ones.
Use all the original masses, edges, gas velocities and total energies.
Do not infer a velocity from the moving widths.

On REANA check source hashes, Python, NumPy and a 32-layer replay
against the stored profile first. Then independently replay 2048 and
4096 concurrently. One CPU, 2 GiB and one thread each including BLAS,
OpenMP and Rayon. Bound each replay by 1800 seconds. Save full rows
and compare every scalar and bin to its archived value after the
original rounding. Require equality at the epochs used or report the
differences and restrict any result to a labelled sensitivity study.
Never identify raw values from a replay as the lost native bytes.
A missing epoch remains missing. Do not select a different reference.
A partial replay may only support a partial diagnosis.

## Restriction

Use periodic mass coordinates, including the two faces on the symmetry
planes. For N = 32, 64, 128 and each replay divide the gas into N equal
mass intervals with the same phase as plane-work. Sum true widths,
mass, momentum, heat, kinetic energy and mass times log entropy on the
primal cells. Separately sum momentum over each full equal-mass dual
interval, centred on a boundary (half of each neighbouring primal
interval), using source gas cell averages. The lengths divide exactly.
The resulting dual velocity has the same mass and location as the
plane-work degree of freedom. Average its two boundary values for
each diagnostic cell. Carry the unresolved kinetic variance separately,
without thermalizing it. Check global volume, mass, momentum, internal
and total energy closure to 1e-12 absolute and nonnegative variance to
roundoff. Also repeat with direct primal momenta to isolate the extra
effect of staggering. The reference has no native face momentum and
the dual integration is an explicit projection choice.

Call the unchanged profile.half on each side and average as in cold.py.
Compare to the native fine-layer diagnostic (including side asymmetry)
and to each archived cold trajectory. Check all 16 projected profile
bins against fine bins and retain velocity smoothing differences.
Report the signed radius and mass errors, gas jump proxy, crossing
bracket, strongest inward speed and local widths, velocities and heat
in the two layers either side of the reference crossing interval.
Measure the 10% to 90% rise of the inward speed relative to its own
peak by the same inward scan and linear centre interpolation. Report
the width in mass and radius, including unresolved crossings. Quantify
how far the restricted states alone are from the fixed front limit and
the residual evolved minus restricted in units of the original radius.
Separate the fixed-mass component using the existing piecewise-uniform
boundary interpolation at the same archived mass. Compare both clocks
at 64. Use 2048 to estimate reference sensitivity, never to shift the
limit. No 128³ execution. Any subsequent numerical experiment needs a
separate justification, registration and preflight.
