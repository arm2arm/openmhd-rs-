# Which forces does the deposition fit change?

20 December 2026 UTC · #15 · [Transport comparison](../LIVE.md)

Measure volume CIC and the transported fit at the **same** gas and
particle positions after the first adaptive block at 4³, 8³ and
16³ PM nodes. Follow all sixteen closing states
on the registered 8³ trajectory. Preserve the nonexpanding periodic
unit cube, G = 1, code units, γ = 5/3, binary64, capped Lloyd
motion, 2:1 gas caps and three dyadic force levels. Use
the quarter-box fast population. The fitted law drives the trajectory.
The two measured accelerations at each close are fresh evaluations.
Neither measurement replaces a kick.

Use the release example `adaptive-mpi serial new
owner-density-probe-live8-mixed-one FILE` with `live4`, `live8` or
`live16`. Change `one` to `end` for sixteen blocks. Use separate
one- and four-worker runs. Require identical traces and checkpoints.
Compare every FIT and DENSITY line with the corresponding archived
case. Preserve the existing restart fingerprint and acceptance checks.

## Independent comparison

Rebuild periodic gas polyhedra using independent bisector clipping.
Integrate exp(2π i k·x) over each cell and divide by its volume.
Use the instantaneous mass of that cell, uniform inside the cell.
Use exp(2π i k·x) directly at each dark matter point. Multiply
the conjugated transform by mass to deposit, apply 2 i k/|k|²
for the periodic unit-box Poisson acceleration and gather with
the original transform. Omit k = 0. Check the sign against a
single sinusoid and compare two quadrature orders. The exact
cell volume and first moments must also be reproduced.

Use **all 26 nonzero modes with max |kᵢ| ≤ 1** for the common
resolved band. This is the full band strictly below the 4³ Nyquist
boundary. Compare unweighted vector RMS errors for gas and particles
separately. Also compare the larger interior band max |kᵢ| < N/2
where N is the PM side. Do not compare larger-band errors as if the
target were fixed. Use both the raw CIC and transported gas weights,
ordinary point CIC for the dark matter and the same modes in
deposition and gathering. Keep gas and particle sources separate
as well as combined.

Check every full-grid acceleration against the actual Rust output
using all modes, with the original axis-wise Nyquist convention.
Require absolute discrepancies below 1e−10 in these accelerations,
net force and independent volume and quadrature comparisons.
Report the signed error change for both species, including any
degradation. This diagnostic can distinguish representation errors
from changes in energy. It cannot certify the short-range force,
total unfiltered force accuracy, collapse or expansion.
