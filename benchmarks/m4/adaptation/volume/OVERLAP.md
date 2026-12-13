# Accounting for a gravity jump at a single cell edit

Follow-up to the [seven controls](PLAN.md) on 13 December 2026 UTC.
The first volume assignment replay found a maximum edit discontinuity
of 2.75 × 10⁻⁵ at 8³ with either live or disabled kicks. The following
is a diagnostic on those recorded states. It tests a possible cause
before changing the time integration or introducing any work source.

In the mesh with the extra generator each surviving cell is nested in
its original cell. For each survivor subtract its smaller integrated
row (cell volume times mean CIC weight) from its larger one. Call the
difference S. Require each overlap to be nonnegative to 10⁻¹², the
sum of all S to reproduce the integrated row of the extra cell,
the same surviving generator positions and the expected mass,
momentum and total energy transfers of the hydro remap to 10⁻¹⁰.

As an instantaneous control, keep donor density over every overlap.
After insertion the new cell therefore has a mass row equal to the sum
of S times the old density of each donor. After removal each receiver
keeps its pre-edit mass row and takes its S times the disappearing
density. Require the sums over nodes to match each new gas mass and
the aggregate row to preserve every grid mass, the deposited potential
energy and the particle forces at the edit to 10⁻¹⁰. Compare the
volume-averaged reconstruction on that very same geometry.

For a symmetric linear periodic Poisson solve, the energy difference
is the inner product of the mass change with the average of the
two node potentials. Apply that identity to the difference between
the cell-average reconstruction and the retained donor distribution.
Require it to predict the recorded energy jump to 10⁻¹⁰. Report the
change in particle forces, the number of transfers and the actual
residuals. A preserved instantaneous distribution does not define
how the mixed pieces should evolve during later hydro steps.
