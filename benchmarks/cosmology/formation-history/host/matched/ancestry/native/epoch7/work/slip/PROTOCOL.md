# Does the work term use the mass that crossed the face?

Registered on 1 January 2027 after the [omission test](../README.md).
Keep the existing gas and cosmology steps unchanged by default.
Probe the geometric volume correction separately from Riemann fluxes.
For this correction the conservative update uses the predicted density
of the donor on the accepted trial. Compare using that density in the
work calculation with the current estimate from the final cell.

In a reflecting unit cube use 512 perturbed sites, ideal gas with
γ = 5/3, dimensionless f64 states, smooth density and nonuniform
velocities. Advance one 0.01 step with collapsing mesh motion and
repeat on a fixed mesh. Independently sum the actual first mass
moment M = Σ m x at each end using Voronoi centres and the total
momenta P. For any spatially constant acceleration g, the work
correction should satisfy

    Σ lag = M(end) − M(start) − Δt (P(start) + P(end)) / 2.

This checks all three directions without reconstructing any face
flux. Wall mass flux is zero. Require a vector residual below 1e-12
in box units, mass error below 1e-12, and identical conservative
states, sites and swept-volume corrections between the two methods.
Require identical fixed-mesh lags. The moving control must exercise
nonzero volume corrections and show a discrepancy above 1e-12
with the final-density estimate to support the proposed mechanism.

Use REANA for compilation and tests. Run no large evolution based
on this test alone. This is a check of the discrete mass moment.
It cannot establish accuracy for spatially varying self-gravity,
periodic images, or the cosmological energy and gas profiles.

## Periodic and partition controls

Before a cosmological trial, use the same perturbed sites and time
step with periodic boundaries and collapsing motion. Apply a uniform
boost (8, −6, 4) so some sites wrap. Require the maximum per-cell lag
difference and mass difference below 1e-12 in box units, and total
mass drift below 1e-12. For the boosted case compare the serial
state and lags with the same calculation distributed over three
local test ranks. Require exact agreement on owned sites, conserved
states and lag vectors. The rank test uses the in-process transport
harness. A live MPI run is a separate check.

## One shared step from z = 1.5

If the controls above pass, measure the effect on both saved
[nonradiative boxes](../../README.md). Use one independent REANA
workflow per grid with 16 Rayon workers, 16 / 24 GiB for 32³ / 64³
and one thread per numerical library. Build on REANA with four
CPUs and 16 GiB. Keep the two original trajectories immutable.
Use the same periodic volume, units and gas-collapsing settings.
Check the z = 1.5 restart and ID digests, the initial files, and
a zero-duration restore in a private copy. Request a = 0.5 with
a zero wall-clock budget to stop after the first shared step.
Require exactly one new step, no retries and valid IDs.

Instrument only the temporary nonmagnetic flow routine. At each
gas substep clone the incoming gas, evaluate both work methods with
the same prepared states, step and accelerations, and require exactly
equal gas states and sites before posting work. Post **only the
default work** and discard the clone. Report the sum of absolute
per-cell changes divided by the sum of absolute default work,
summing over all substeps before division. Also report the signed
change and absolute change relative to the opening gas heat. Use
the stored scaled energy units throughout. Require finite values
and positive denominators. These are measurements with no fitted
cutoff. The single-step comparison cannot measure accumulation or
feedback on subsequent trajectories.
