# Does the failed count reflect the same mass differences around the same objects?

Registered 30 December 2026 UTC after `af294524f` for issue #66.
This is a diagnostic on existing files. The [full history verdict](../RESULTS.md)
and [matched decision](../../../MATCHED.md) are known. Prior local
work at `84baaa9aa` and `3781b9690` identified seven reciprocal entries,
two contributor pairs and strong internal velocity sensitivity on the
affected edge. Do not select a new clock, change a halo finder, adjust a
threshold or count the following post hoc comparisons as qualifications.

## Original decisions and external reference

Use the native 12 adaptive trajectories and three pinned GADGET-4
catalogues (base, time and force), ordered by the same 64³ particle IDs
in the 100 comoving Mpc/h cube. Check the original receipts, clocks,
initial state, particle IDs, masses and hashes. Reapply [the existing
reader](../full.py) at all three epochs with the original 512³ mesh,
periodic friends-of-friends groups at 0.2 initial mean spacings, retained
cut of 64, four direct power bands, resolution floors and tolerances.
Require reproduction of its failed verdict including the unique missed
count. Reproduce the adaptive joint versus GADGET-force matched decision
at ε = 0.01 comoving Mpc/h and check the archived GADGET controls.

For context compare every trajectory to the same GADGET-force reference
using the original matched thresholds (5% power, coherence 0.98, both
final bins with reference floor 20, minimum radius two cells, tolerance
max(15% of reference, square root of reference)). Use the existing
estimators and membership accounting. GADGET remains at its original
softening, so the two outer comparisons also vary the force law.
The historical joint comparison alone is the registered match.
All runs share one phase realization. Keep every failure visible.

## Where the particles go at a = 1

Use the actual coarse ε = 0.02 groups. For each of its 128–511 groups
find a counterpart independently in all 15 final catalogues by largest
common ID count, breaking ties by smallest leader ID. Include groups
below 64 as alternatives. Record the reverse choice, ties and common
IDs. Verify both registered count bins, the seven reciprocal entries
into [256,512) from below and the fate of all original occupants.
For each of those seven, repeat with the local target as anchor to check
whether the choice affects the GADGET counterpart. Check where each
of the two second contributors ends up. Keep all particle matches
distinct from a time-dependent merger inference.

Use a separate spatial diagnostic with no new tolerance. In each
calculation centre the same coarse ID set on its componentwise median,
unwrapping each coordinate by nearest image about the first ID, then
wrap the centre and record the maximum extent. Use the existing bin's
nominal radius R = L [3 × 256/(800π N)]^(1/3), enclosing a mean density
200 times the box mean for 256 equal masses. Count **all** particles
out to R/2 and R inclusive, using minimum-image distances. Also count
at R around the unmoved coarse centre. These are overlapping apertures
of fixed radius, independent of FoF assignment, with no background
subtraction. Report count times the immutable particle mass in
10¹⁰ solar masses/h. This does not estimate a virial mass.

For coarse → local record how many IDs gained and lost by the FoF
match are inside R in the grouping where they belong. Reconcile the
signed changes. Compare shifts in FoF and aperture counts for the seven,
the other 128–255 groups, and the 256–511 originals. Report both median
absolute changes and signed totals, never interpreted as an exclusive
mass sum. Keep the two joins separate from the five individual crossings.
Retain per-object measurements for the two GADGET refinements to show
reference variability.

## Execution

Use the earlier verification and original comparison routines for
local read-only processing of the archived particle files. Register
before reducing new object and matched statistics. First run synthetic
controls for ties, reciprocity, periodic centres, aperture boundaries
and member balances as separate concurrent REANA jobs, one CPU, one
thread and 1 GiB each. Independently validate the 15 final aperture
inventories against a second implementation on REANA with the original
binary64 coordinates, ordered IDs and anchor sets, one workflow per
catalogue, each one CPU, one thread and 2 GiB. Require exact agreement.
Stop interpretation on discrepancies. No new integration or change to
the [registered four-clock requirement](../PROTOCOL.md).
