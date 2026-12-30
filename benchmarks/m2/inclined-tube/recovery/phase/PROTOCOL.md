# Does fractional cell travel explain the reversed axial trend?

Register a reduction on 30 December 2026 UTC at `0aef9d0ab` before
reading the intermediate histories. The [earlier comparison](../local-32/README.md)
already established the two endpoints. The printed axial estimate
rose under refinement and Local fell. Both endpoints align with the
mesh. Determine when the ordering appears, how much is associated
with phase within a cell, and whether it enters the induction target
or the recovery of the field as a curl.

## Histories

Use only the original [N = 16 Local](../runs.json),
[N = 32 Local](../local-32/runs.json) and two [Jump](../../magnetic-traces/runs.json)
paired archives. Use all 64 or 128 accepted Heun steps. Each
pair contains the coupled Drift reference. Keep the existing
[physical setup and limits](../PROTOCOL.md). These are scalar
records of intermediate fields. Full vector snapshots are available
at the start and end only. No new evolutions or solver changes.

Check original file hashes before reading. Independently parse
the initial and final vectors and remeasure energy, axial ratio,
mean field, three RMS divergences and normalized translation
error. Verify the archived results and all signed budgets within
10⁻¹⁰ in their original units. Retain the positivity, gas budget,
geometry, mean, CFL, pressure, target and solve checks. Match
the Drift series from both pairs at every accepted step. Verify
the Local target, raw curl and final metrics separately against
the stored frozen solves and check final field bytes. Reject
incomplete or misordered input.

For each observable at step i, split the signed change from the
previous accepted value to the induction target, then from that
target to the final field. Accumulate these as face and recovery.
For Local also separate the closest discrete curl from the
subsequent screening difference using the stored Fourier projection.
Use each grid's own initial mean squared field for energy and its
square root for the mean absolute component along (−1,0,2)/√5.

## Phase and time

At matched t = i/1024 compare coarse step i with fine step 2i for
i = 0…64. The translation in cell units is (s,s,2s) with
s = Nt. Record both x and z fractions. The reference motion is
uniform, with an entire cell traversal every 64 steps on either
grid. For each observable and signed contribution form the
straight chord through adjacent whole-cell boundaries. Separate
the fine minus coarse difference into the chord difference and
the difference of the two residuals from their chords.

At every matched time give a conservative envelope by taking the
smallest and largest residuals within each corresponding traversal
independently. At a shared boundary between two traversals include
both in this envelope. Count samples where even the upper envelope
stays negative. Report residual extrema for the single coarse and
both fine traversals. Also compare coarse step j with fine steps
j and 64+j, j = 1…64. These are equal fractional phases at unequal
times. Neither the chord split nor these extra comparisons isolate
causation. Curvature and changes to the field also enter the residual.

## Printed paths and independent checks

Use the [archived source vertices](../../figure-15/README.md), linear
interpolation for energy and logarithmic for the axial component.
Never extend a clipped line. Use the horizontal and vertical
half-stroke rule of [the page reader](../../figure15.py), converting
page widths to source points using the archived 0.60846 scale.
Require all four center estimates and eight limits at 1/16 to
match the previously extracted page within 10⁻⁶ in original units.

Report orderings at every mutually visible matched time and at
1/32, 3/64 and 1/16, including where the two printed strokes
are disjoint. The 33 axial readings sample printed line segments,
not 33 independent points. Record both the initial and later
contributions to the endpoint difference. Retain negative results,
translation penalties and any new failures. This cannot establish
a convergence rate or validate general magnetic transport.

Run software controls on REANA for phase alignment and bounds,
clipped logarithmic paths, time and budget arithmetic, and damaged
records. Then submit one workflow per archived pair and one for
the published paths concurrently. Use an independent final
comparison after all five verify. All cases use one CPU, one
library thread and 3 GiB.
