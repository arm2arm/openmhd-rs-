# Owner-local periodic geometry with derivative supports

Registered 15 December 2026 UTC. This isolates the supported geometry
needed for a moving epoch. The time integrator still consumes the
complete catalogue. Keep this comparison independent of acceptance of
any time step or physical solution.

Build the periodic unit cube in binary64 with the [irregular generator
fixture](SCALING.md) and trajectory windings (i mod 3 − 1, −1, floor(i/3)
mod 2) for zero-based ID i. Use equal weights and a Peano–Hilbert cut.
Run the local supported builder first and the full supported MPI builder
second in the same process, on the same input and team. All multi-rank
cases span both nodes with one core per worker. Use the existing
`large-geometry-budget` at both sizes. Run a small Cartesian control with
the same winding convention and a single-site periodic self-pair control
with idle ranks. Include the small all-pairs irregular path and indexed
8³ and 16³ paths, with a hybrid repeat at 8³. Require a passing one-rank
8³ comparison before launching the other layouts.

Every rank must compare its complete local catalogue with the subset
selected independently from the reference. Require exact agreement on
generator, central moments, volume, bounds, surface area, oriented
incidences, polygon coordinates, primary and fallback face quadrature
data and every supporting plane at every vertex. The only remapping
allowed is from the global ordered face list to the incident sublist for
the local incidence indices. The support and face endpoint ordinals
still address the full generator inventory. Check ranks with no cells
and both orientations of periodic self-pairs. Sum the cell counts once
and bound the sum of incident faces between one and two copies. Verify
the ordered summary and direct certificate byte counts. Stop a case
on any discrepancy.

Report resident records and received payload. The comparison retains
the patch during the full rebuild and uses a fixed order. No timing or
peak memory conclusion follows from this experiment. Keep the existing
solver path unchanged while this geometry is evaluated.

## Direct Cartesian construction

The first ten comparisons used a complete product construction followed
by selection on each rank. Repeat all ten after removing the temporary
global product mesh. Add a regular 16³ mesh with eight ranks and one
worker per rank and repeat with four ranks and two workers each. Require
all common cases to match the first archive per rank for all counts
and byte volumes. Retain the same controls on every rank and the same
time and memory exclusions. Test permuted site IDs, unequal gaps and
winding across three additional decompositions at unit-test scale.
