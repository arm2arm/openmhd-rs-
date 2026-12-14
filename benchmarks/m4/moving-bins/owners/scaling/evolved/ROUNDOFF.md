# The 32³ geometric conservation stop

14 December 2026 UTC · [Registered comparison](PLAN.md) · [Volume correction contract, S14](../../../../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md)

The original release `c7d1683030aa7aaccc19a699b01ff4791c134394`
passed eight runs on 8³–24³. The four-window 32³ run stopped after
the fourth tick. The next interval reported `UnclosedCell` for owner
0 with a relative residual of 1.1387743712450099e−12. No 32³
half-step run was submitted. Preserve the earlier outputs separately.

## Diagnosis before changing the volume calculation

Every face contributes an equal and opposite volume change. The graph
correction grounds the first owner, so any nonzero total of the
endpoint volume differences accumulates at that owner up to additional
roundoff and solve error. The compatibility check for the whole graph
can pass even when that residual exceeds 1e−12 of one cell.

[Independent integer reconstruction](roundoff.py) on REANA used only
the generators and the clock. It predicts 1.138774032624475e−12 at
the fifth tick, without a face velocity or a linear solve. This is
the only excursion in the two schedules' 48 geometric substeps. With
exact widths and a single rounding of each volume the largest such
ratio is 6.24e−14. These are geometric predictions. They do not prove
a coupled result.

## Candidate and required checks

Use the exact dyadic gaps between neighboring generator planes,
including the periodic seam. Form the sum of the two adjacent half
gaps in each direction and then the product of those three widths.
Round once to nearest binary64, ties to even, for the volume published
by the Cartesian-product builder. Retain the existing face polygons,
centroids, motion rates and shared graph correction. Do not subtract
a volume defect mean or edit a volume after geometry publication. Keep
the compatibility bound, the check of every cell including the anchor
and the 1e−12 closure limit.

1. Exercise both periodic seams, a one-plane direction, a case with
   demonstrable double rounding, and the original 32³ moving failure
   in Rust. Recreate both endpoint geometries of tick five. Compare
   with the old calculation, verify the Euler and Heun sweeps and
   retain the earlier rigid 32³ stop test. Require formatting, strict
   Clippy and the locked mesh tests.
2. Repeat the [original protocol](PLAN.md) on one new release with
   the same controls and stops. Repeat the earlier eight successful
   cases. Check maximum component differences of returned physical
   fields, including volume-normalized conserved components, within
   1e−8 on these short comparisons. Record any changed results.
3. Preserve the build, replay and timing evidence. These controls
   apply to a complete periodic Cartesian product. They cannot qualify
   a general unstructured mesh or a full wave period.
