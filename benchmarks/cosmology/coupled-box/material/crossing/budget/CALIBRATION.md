# Where does the collision produce entropy?

This retrospective control fixes the estimator before reducing the paired
states. The [collision solution and pressure-front results](../../collision/RESULTS.md)
are already known. No new physical threshold is introduced. An entropy
production centroid can follow a broad compression or several dissipation
sites. Agreement here cannot identify a shock in the expanding calculation.

## Geometry and weights

Use all layers in the appropriate material half of the unit line without
a spatial window, peak selection or density cutoff. At each step midpoint
take the mean of each unwrapped face's old and new position. The central
face is x = 1/2. Allow 10⁻¹⁰ in the positions of that face and the periodic
seam, following the original reflection check. For layer i use width hᵢ,
outward distance dᵢ of the geometric centre from 1/2 and nonnegative
production wᵢ = mᵢ Δlog Kᵢ. Return

    A = Σ wᵢ
    center = Σ wᵢ dᵢ / A
    rms² = Σ wᵢ [(dᵢ − center)² + hᵢ²/12] / A.

The last term is the exact variance of uniform deposition within each
midpoint layer. The peak is the zero-based global index with greatest
integrated production. Break ties in favour of the smaller radius.
A zero total retains the amount and leaves all other fields null.
Do not reflect one side onto the other or average their measurements.

## Analytic control

Use the [original six collisions](../../collision/PROTOCOL.md) at
N = 64, 128 and 256 with RATE = 16 and 32. Require the pinned receipt
inventory, compressed and native hashes, solver identity and the original
[balance audit](../../collision/balance_da41b153be.py). Retain exactly 33 paired
steps in each case, the first step and those ending at k/32 of the run
for k = 1,…,32. Each pair spans the single interval immediately before
that endpoint. These samples do not constitute a time integral.

Evaluate each weight from the accepted width change with the original
compression law and each layer mass m = 1/N. For r = (h₁/h₀)^(1−γ),
initial internal energy I₀ and quadratic heat H, use
m log1p(2H/[(1+r)I₀]). This avoids subtracting nearly equal entropies
or clipping small negative differences. Check the summed prediction
against the change of mass-weighted log K from the saved states to the
original absolute tolerance 10⁻¹⁰.

Use Δt = 1/(8 N RATE) and t = (j−1/2) Δt for step j. Compare each
radius to (7/8)t and each RMS width to the zero width of the exact
discontinuity. Retain the first step and early transients even if the
wave is closer to the centre than the measurement width. Estimate
outward speed separately per side by unweighted least squares of
center against t with a free intercept on the nine pairs **ending**
from 3/32 through 1/8 inclusive, the original speed interval. Leave
the estimate null if any of these nine centres is undefined. Retain
signed position and speed errors, late RMS position error and late
mean width. The exact solution enters comparisons only.

## Replay

From this directory use `python3 -B localize.py ../../collision`. The same
calculation is available through `localize.calibration(collision_directory)`.
Stage only localize.py and test_localize.py for the individual synthetic
controls, using one CPU, one thread and 1 GiB per REANA workflow.
Run each as `python3 -B test_localize.py Localization.test_NAME -v`.
All computations use the Python 3.9+ standard library.
