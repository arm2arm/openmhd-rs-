# Does splitting at predicted shock crossings recover the time integral?

Freeze the [clock comparison](../README.md) at `6d4d693c7`. Keep its
limits, failed comparisons and implementation defaults. The archive
retains integrated reference terms and endpoint gas states but lacks
the polygons at each time. Replay only the six original quiet-mesh
Area and Margin cases (Courant 0.30) to obtain the missing geometry.
No modified evolution. Require identical histories from START through
ok after removing only the extra measurements, including all clock,
state, flux and integration records and both restarts.

## Measurement

Measure every face touching the four tracked pairs at both ends of
each accepted step. Fit the same [local model](../../../METHOD.md)
from the initial detections with the estimator of the current run.
Freeze each endpoint polygon in turn. Use each endpoint fit and its
drift to predict the two shock positions over the whole step. Use
only the local states, inferred speed, elapsed time and native
geometry. Exclude true shock positions, normal, speed and benchmark
label information from that prediction.

Compute the inward stationary Euler flux with the joint reconstructed
states. Compare two-point Gauss integration over the full step
with two-point Gauss integration over each interval between predicted
vertex crossings of either shock. Keep the same piecewise-constant
gas and local plane in both. Unsupported faces receive zero change.
Keep actual moving-face and sweep contributions fixed. For each
endpoint geometry subtract the trapezoid on that same frozen
geometry. Average the two changes and multiply by the step length.
Compute one signed increment per shared face and scatter opposite
signs. Check area, first moments, signs, weights and energy at
10⁻¹⁰ in the existing units. Report support, crossings and failures.

For signed and absolute mass and thermal errors on the central
128 labels, first test against only the [frozen term A](../PROTOCOL.md#separate-exact-reference-contributions).
Use the same linear kinetic change with the diagonal reference
velocities. Report the residual against the full integration term
A+B+C too. The algebraic removal of exact A is a diagnostic only
and supplies no candidate data. Retain all errors and any increases.

As a separate sensitivity calculation add each accumulated change
in the five conserved quantities once to the archived endpoint.
Recompute the kinetic and thermal energy from the resulting mass,
momentum and energy. Require positive density and pressure, report
invalid projections and retain the original eligibility conditions
for comparing each projection to its own unmodified tracked endpoint.
Show central log entropy MAE, signed and absolute density and pressure
errors, and change on the other 384 labels. Apply the 20% reduction
and 0.005 neighbour bounds separately to each tile. A projection
does not qualify an evolved method or change any earlier result.

## Execution

Run the fifteen [clock preflights](../PROTOCOL.md), separate aligned
and oblique quadrature controls with known area integrals, and paired
read-only checks on each tracked method. Require the complete control
set before launching the six short replays. Use an independent
REANA workflow per case with four CPUs, 4 GiB, four Rayon workers,
one Rust harness thread and one thread each for BLAS and OpenMP.
Submit ready cases concurrently. No long validation.
