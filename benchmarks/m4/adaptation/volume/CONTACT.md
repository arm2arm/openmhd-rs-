# Two PM assignments through the same changing contact

13 December 2026 UTC. This follow-up holds the original
[27-cell contact comparison](../../topology-clocks/GRAVITY.md) fixed.
Run `contact probe-centroid 8` and `contact probe-volume 8` on the same
locked release of the adaptive-gravity example. Use the same mixed
gas clocks, three contact refinements, 64 live particles, fixed scale
factor, 8³ cloud-in-cell gravity mesh and two H = 1/256 intervals.
Keep the original contact, positivity, momentum, mechanical work,
geometry, face replay, periodic mean and synchronized restart checks.
Use eight Rayon threads and one BLAS thread per independent case.
Repeat the adaptive mixed and restart comparison on this build.

Only the gas deposition and its transpose gather change. Keep the
particle kick, gas work and hydrodynamic terms fixed. Record both
potential conventions on both trajectories, including the full
deposited energy. For the centroid model also report the old pair
energy excluding every carrier diagonal. For both gas models report
the energy excluding just the particle diagonal. Check the original
centroid trajectory against the published mixed trace without
requiring an identical executable hash across builds.

At each of the three snapshots independently reconstruct both fields,
the centroid diagonal, gas volumes and tetrahedral force comparisons.
Require agreement with the applied acceleration, particle drift,
primitive pressure, mean field, work, mass and total momentum within
10⁻¹⁰ in unit box scales. Require the volume sampling RMS to fall with
refinement as in the [adaptive protocol](PLAN.md). Compare changes in
the sum of gas total energy, particle kinetic energy and potential
energy, on both trajectories with both diagnostics. Report the signed
residuals. There is no registered physical acceptance threshold for
this short test. Changing the gravity estimator can change the
residual even on an identical trajectory.
