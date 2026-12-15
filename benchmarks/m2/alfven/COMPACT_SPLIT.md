# Compact quadratic curl in the split moving solver

Register before running the native comparison on 15 December 2026 UTC.
The independent Cartesian calculation at `2f4eda453abe794be8f824fc142424ccb93e7bae` predicts
a large error in the original four-width projection for the 8³ oblique
mode. Test the existing 2.5-width quadratic support throughout the
moving shared-face solver. Keep a separate method, trace and checkpoint
identifier. Retain the original B01 series and every previous verdict.

## Matched first interval

Compare the four-width projected profile against the 2.5-width projected
profile. The only parameter changed between the two runs is the support
radius for the magnetic curl. Keep its exact radius selection, smooth
weights and scaled quadratic QR. Differentiate the same face fit and
use its consistent transpose, normal diagonal and screened correction.
Include the one-sided Cartesian departure, new faces, moving geometry
and both Heun stages. Keep the donor, limiters, cleaning and gas
integrals fixed. Reconstruct the field from the corrected potential plus
the harmonic field at the opening and after the step.

Use the [original pilot](PROJECTED_SPLIT.md) and its twelve trace
requirements. Use both waves, three frames, the same regular periodic
unit cube of 512 cells and the same deformation catalogue. Use Rust
1.85.1, binary64, ideal MHD with γ = 5/3 and unit permeability, rounded
unit charts and portable wave arithmetic. Require the registered
catalogue and identical resolved gas limiters. Preserve the 128 cap,
level 8 clock, first interval, cell identities, initial gas, analytic
averages, polygons and event schedule. Each job has four CPU threads,
16 GiB and a 20-minute limit. Test the new operator and restart before
running the six pairs. Submit independent jobs concurrently within
available scheduler resources.

Require each original replay to reproduce the archived four-width
projected native stream byte for byte. Require each opening normalized
magnetic L1 to match the Fourier prediction within 2e−11, namely
0.6880787380570694 and 0.12929178843953332. Check every cell against its predicted magnetic
and potential components. Require positivity, scaled gas drift ≤1e−10,
scaled mean drift ≤1e−9 and frame agreement ≤1e−8. Require smaller
magnetic L1 in each matched compact case at both endpoints. Report
all raw RMS divergences and their changes. A worse divergence is a
limitation and rules out adoption on this evidence alone. Stop on any
failure of the registered first-step checks.

## Scope

A passing comparison permits further temporal, spatial and irregular
mesh tests. It cannot change the defaults or close the shared-face,
full-period, transport or topology requirements. Test smooth moving
geometry, a nonzero translation, checkpoint rejection on a changed
method and exact resumption independently of the first interval.

## Follow-up after the paired comparison

All 36 raw divergence comparisons increased, including on the opening
Cartesian mesh. Keep those results fixed. To distinguish the response of
the arithmetic-face diagnostic to the sampled analytic wave from its
response to reconstruction and evolution, replay both endpoints of all
twelve traces using the saved outward polygons. Verify each digest and
recompute the signed face area vector from a triangle fan. Check paired
incidences and per-cell closure. Require the arithmetic-face divergence
of the native field to match every recorded cell to 2e−11 in code units.

Apply the same operator to the analytic magnetic averages and to the
difference between the two fields. Report the volume-weighted RMS of
each, the cross term and the squared-norm identity. Require that the
per-cell linear identity and global squared-norm identity both hold
within 2e−11. This diagnoses the existing estimator. Keep all raw
divergences and acceptance criteria unchanged.
