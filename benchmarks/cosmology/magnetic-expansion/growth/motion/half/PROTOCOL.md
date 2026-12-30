# Sensitivity of magnetic growth to gravitational softening

30 December 2026 UTC, before the new runs. In the [product-grid
study](../product/RESULTS.md), refining the moving guide from
8³ to 16³ decreased gas error but increased dark matter error
from 0.052% to 0.144%. The fixed comoving softening ε = 1/16
is a candidate explanation. A [cold-mode comparison](../../../../coupled-box/SOFTENING.md)
isolated a continuum spline contribution. Test the warm magnetic
mode with direct gas and particle feedback.

## Controlled change

Use the exact product grid, initial amplitudes, HLLD reconstruction,
two gravity kicks, source splitting and 4N compensated TSC TreePM
of the [original experiment](../PROTOCOL.md), at both clocks,
on fixed and moving planes, with both fields. Select ε = 1/32
using `--fixed-product-e32` or `--planes-product-e32`. Distinguish
the new output and checkpoint tags and store the actual softening.
Require the same initial physical catalogue for both softenings and
reject a mismatch on restart. Retain the original ε = 1/16 controls
and reproduce a warm 8³ moving guide on 32 steps with the new build.
Require identical output to its archive before comparing new cases.

Keep every original decision including the unsoftened continuum
target. Before evaluating the change use the original spline
transfer W(k) for the diagnostic continuum prediction. Multiply
the common gravitational term by W(k) in both warm mode equations
and keep the pressure, magnetic and expansion terms. Require
256 and 512 integration intervals to agree within 10⁻¹¹ and
the analytic cold mode at both softenings to the same tolerance.
Use this prediction to compare signs and sizes. It excludes
discreteness of the two interleaved lattices and mesh assignment.
At 8³ the nearest initial gas and dark lattice sites are separated
by about 0.108 box lengths, beyond the smaller spline support of
0.0875. The finer grid may behave differently.

## Decision and ordering

Support a reduction of the 16³ dark growth error only if every
16³ clock, field and geometry improves in absolute error against
the original reference. Report regressions for either species and
at either resolution. Do not select defaults from this study.

Use one REANA job per independent case, one CPU and thread, 2 GiB
for Rust and 1 GiB for Python. Require formatting, targeted strict
Clippy, the example and reader controls and the independent spline
checks before the baseline replay and four 8³ nulls. Require these
before eight warm 8³ cases. Only after all eight pass may the eight
warm 16³ cases run. Keep the original limits on each case, including
the geometric, divergence, source, energy accounting and restart
checks. Stop escalation at any failed prerequisite.
