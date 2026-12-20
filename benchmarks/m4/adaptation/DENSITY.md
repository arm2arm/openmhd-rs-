# Mass-triggered edits during multilevel self-gravity

Registered 20 December 2026 UTC for #13, #14 and #15. This experiment extends the
[gas migration comparison](OWNERS.md) to a nonlinear initial density field,
three gravity bins and cell-integrated particle-mesh forces. It covers the
opening transient in a nonexpanding cube. It cannot qualify a collapse time,
an expanding solution, a tree correction or rank-local tessellation.

## Physical control

Retain the irregular periodic unit cube, 64 gas generators, 64 live particles,
γ = 5/3, pressure one, G = 1, total energy, binary64 and the magnetic field,
velocity and capped Lloyd motion from the [joint fixture](GRAVITY.md).
Evaluate the initial density at each cell centroid as
1 + 0.68 sin(2πx) + 0.16 cos(2πy) + 0.08 sin(2πz).
At each synchronization before a block, permit at most one mass-based edit.
Use the same lower and upper thresholds throughout, 0.36/64 and 1.45/64.
Prefer a merge when both are eligible. No action is required if neither is
eligible. Record the selected persistent IDs and explicitly count rapid
retirements of new cells.

Run 16 blocks of width 2⁻²⁰ in code units. Use [held pair forces](../gravity-clocks/held/README.md)
with three dyadic levels assigned by the persistent counter modulo three for
both species. Compare against level two everywhere. Recompute the level
catalogue and live volume-CIC gas weights on the current cell geometry,
with an 8³ spectral PM grid and point CIC for the particles. Within each
block use four gas windows, each with a 2:1 gas hierarchy. Migrate once per
window on the mixed-clock MPI path.

## Tests

Use the release `adaptive-mpi` example with arguments
`serial|1 new|CHECKPOINT owner-density-{mixed,fine}-{one,half,end} OUTPUT`.
The first stop is a single-block pilot. Require both pilots and a two-node
mixed pilot with exact serial recovery before longer comparisons. Check
the matched serial and four-rank mixed endpoints, an eight-block prefix
on two ranks followed by a four-rank restart, and a serial all-fine
gravity reference. Verify all five gas integrals across remaps and total
mass, momentum, and mechanical work over each block to 1e−10 in code
units. Reject nonpositive pressure or density, missed clocks, extra trials,
force reciprocity errors above 1e−10, GCL residuals above 1e−12 or
projection residuals above 1e−9. Require unique rank coverage, matching
migration counts, actual pending transfers, and at least two splits and
two merges for repeated edit coverage.

Measure PM potential energy as deposited energy less the particle
diagonal. Separate jumps at edits from evolution over each block.
Record maxima of the cell least-squares, arithmetic-face and limited-face
magnetic divergences before and after each edit and at each block end.
Report every threshold exceedance separately from integration, conservation
and restart checks. Keep the 1e−10 magnetic diagnostic from the
[crossed-wave controls](volume/work/flux/refine/fluid/cadence/motion/crossed/PLAN.md).
A successful transport check alone cannot qualify the field or the total
energy error.
