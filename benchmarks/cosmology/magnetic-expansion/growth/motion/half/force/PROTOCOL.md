# Which species changes the initial acceleration?

30 December 2026 UTC. This is a follow-up to the [measured
growth response](../RESULTS.md). The sign of the final change
is already known. Use only archived initial rows. No measured
growth, inferred parameter or velocity enters the force estimate.

## Comparison

Compare the force at ε = 1/32 minus the force at ε = 1/16.
Check all 16 perturbed pairs for identical positions and masses.
At fixed N require equal starting acceleration across clocks,
fields and mesh choices for each softening. Reconstruct the
difference independently on all 2N³ targets at N = 8 and 16.
Use the mass enclosed between the two scaled radii in the
normalized cubic spline. Integrate each polynomial part with a
three-point Gaussian rule. Use nearest periodic images. The
Gaussian split and mesh terms cancel because both use a 4N
mesh and a cutoff of 12/(4N), larger than both support radii.
The largest radius, 2.8/16, is less than half the box.

Sum each distinct pair once and scatter opposite forces. Retain
same-species and cross-species contributions separately.
Require maximum component error below 10⁻¹² in code units against
the difference of the recorded accelerations, and net force
below 10⁻¹⁴. Report the RMS error relative to the force change.

For each of four target and source combinations, project the
longitudinal acceleration change onto −sin(2πx) with a factor
2(2π)/(N³ × 0.001). This measures the increment to the initial
linear compression source per input amplitude. The continuum
value is 1.5 times the change of spline response times the
source mass fraction. Report both signs and the source of any
reversal. The projection ignores nonlinear advection. No claim
about later kicks or the full growth error follows from it.

Use separate concurrent one-CPU, one-thread, 1 GiB REANA controls
for quadrature, periodic crossings, pair symmetry, spatial search
and mode normalization. Require all before reducing the archives.
No new physical runs or change to the original growth checks.
