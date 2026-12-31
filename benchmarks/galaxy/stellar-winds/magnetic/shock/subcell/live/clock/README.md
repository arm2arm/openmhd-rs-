# Shorter steps reduce the tracked shock's pressure error

**At the finest clock, both tracked fluxes improved pressure,
density and entropy on all three quiet tiles relative to the native
solver.** The first two clocks still gave larger pressure errors
than native on every tile. At Courant 0.075 the mean absolute
pressure error was 0.939% for Area and 0.925% for Margin, compared
with 1.184% for native. On individual tiles the pressure improvement
ranged from 3.67% to 41.49%.

The [previous trial](../README.md) left a mean absolute pressure
error above 7.6% with either tracked flux. About half of the signed
integration deficit on those trajectories came from time sampling
on fixed cells. The rest came from the moving volume and the
interaction of shape and time. Both of the latter terms changed
sign at the intermediate clock.

![Central endpoint errors and three signed contributions to pressure as the Courant setting decreases](clock.png)

## Compare the same starts at three gas clock settings

The [registered comparison](PROTOCOL.md) uses quiet seeds 104729,
130363 and 155921 in that order. Each starts from its original
restart. The periodic gas-only box is 6 × 8h × 8h with N = 96,
h = 6/N, offsets up to 0.02 h, γ = 5/3, incident density and speed 1,
pressure 0.6, gravity 10⁻¹² and binary64 arithmetic. The shock
travels at s = 0.86851709. We changed the nominal gas steps per
outer interval from 4 to 8 and 16 as we reduced the Courant number.
This keeps the nominal outer interval per unit gas pace fixed.
Actual times, gas step counts and meshes still differ.

We measured each of the 128 original central labels at the first
accepted gas endpoint where s t / h ≥ 2. Travel ranged from 2.0001
to 2.0691 spacings. MAE means mean absolute error against the exact
conservative average on the **current** cell. Entropy is measured
as the difference of natural logs of p/ρ^γ. Density and pressure
are fractional. The table gives equal tile means. The step columns
run through the measured endpoint.

| Flux | Courant | Steps per tile | Mean step | Log entropy MAE | Density MAE | Pressure MAE | Signed pressure |
|---|---:|---|---:|---:|---:|---:|---:|
| Native | 0.30 | 28, 28, 33 | 0.004968 | 0.13084 | 7.843% | 0.527% | −0.527% |
| Native | 0.15 | 52, 56, 58 | 0.002621 | 0.13284 | 8.194% | 0.959% | −0.959% |
| Native | 0.075 | 107, 105, 109 | 0.001352 | 0.13323 | 8.340% | 1.184% | −1.184% |
| Area | 0.30 | 37, 40, 39 | 0.003772 | 0.03123 | 6.396% | 7.604% | −5.190% |
| Area | 0.15 | 50, 50, 50 | 0.002896 | 0.01313 | 2.570% | 2.960% | +1.410% |
| Area | 0.075 | 91, 90, 90 | 0.001599 | 0.00418 | 0.813% | 0.939% | −0.028% |
| Margin | 0.30 | 37, 39, 38 | 0.003833 | 0.03131 | 6.425% | 7.643% | −5.205% |
| Margin | 0.15 | 50, 50, 50 | 0.002893 | 0.01295 | 2.533% | 2.916% | +1.397% |
| Margin | 0.075 | 91, 91, 91 | 0.001595 | 0.00409 | 0.800% | 0.925% | −0.030% |

For both tracked fluxes all three MAEs fell on **every** tile at
both refinements. For native all three rose on every tile at both
refinements. The [per-tile changes](REPRODUCE.md#tables) keep all
18 increases. Across the 18 tracked comparisons with the native
run on the same tile and clock, every central entropy reduction
exceeded 20% and every increase on the other 384 labels stayed
below 0.005. At the finest level the central reductions ranged
from 96.55% to 97.43%. The other labels improved by 0.00674 to
0.00706 in absolute log entropy error.

## What changes in the integration remainder?

We evaluate each exact state on both the old and new polyhedron
at **both** times. Keeping the geometry fixed while changing time
gives a reference increment for a stationary cell. Averaging the
two such trapezoid errors gives the time term. Pairing geometry
and time in the actual endpoint samples introduces an interaction
term. The moving term compares the transport by moving faces
with the change of volume integrals holding time fixed.
The [three terms](PROTOCOL.md#separate-exact-reference-contributions)
sum to the old integration remainder. They are measured after
acceptance and have no influence on the fluxes.

Signed contributions in percentage points of exact endpoint
pressure are averaged over the same cells and tiles. The last
column is the mean absolute value **after** summing the three
terms within each cell.

| Flux | Courant | Time | Interaction | Moving | Signed sum | Mean absolute |
|---|---:|---:|---:|---:|---:|---:|
| Native | 0.30 | −3.927 | +0.254 | +0.024 | −3.649 | 8.022 |
| Native | 0.15 | −1.801 | +0.283 | +0.122 | −1.396 | 3.526 |
| Native | 0.075 | −0.773 | +0.015 | +0.001 | −0.757 | 1.325 |
| Area | 0.30 | −4.578 | −2.684 | −1.516 | −8.778 | 10.228 |
| Area | 0.15 | −1.791 | +0.793 | +0.389 | −0.609 | 3.435 |
| Area | 0.075 | −0.804 | +0.009 | −0.011 | −0.807 | 1.321 |
| Margin | 0.30 | −4.588 | −2.687 | −1.519 | −8.795 | 10.260 |
| Margin | 0.15 | −1.794 | +0.794 | +0.389 | −0.611 | 3.433 |
| Margin | 0.075 | −0.803 | +0.010 | −0.010 | −0.804 | 1.318 |

The intermediate signed sums conceal cancellation. At the finest
setting fixed-cell time sampling accounts for nearly all the
**signed** remainder. The final pressure also depends on the
initial state, paired face contributions, donor sweep and changes
between accepted steps. In native the positive face contribution
shrinks from 3.734 to 0.164 percentage points. It no longer offsets
most of the negative integration and initialization contributions.

The [crossing-time diagnostic](timing/README.md) tests quadrature
at locally predicted crossings and keeps the moving-face terms
visible. The current comparison changes the trajectory as the step
changes. It cannot establish a unique cause or a convergence order.

## Checks and boundaries

[Replay the records](REPRODUCE.md) for all 15 independent REANA
controls and 27 profiles. The nine original histories and restart
hashes matched exactly. All 1,761 gas steps completed without a
retry. The minimum outer-endpoint density and pressure were 0.25758
and 0.09529 or greater. Global changes in mass, momentum and energy
were at most 7.22 × 10⁻¹⁵, 2.29 × 10⁻¹⁵ and 3.62 × 10⁻¹⁴ in the
original normalization. The extra geometry residual was at most
1.91 × 10⁻¹⁴. The split closed at every step within 5.83 × 10⁻¹⁶
and cumulatively within 8.33 × 10⁻¹⁶ in h³ units. The [separate
swept-volume residual](../../../planar/REPRODUCE.md#verification)
reached 4.61 × 10⁻⁹ h³.

The [local model](../../METHOD.md) assumes two uniform symmetric
incoming streams and derives the jump at startup. The [two
integral-matched profiles](../../README.md) still fail the wider
screen. The [six undamped archive discrepancies](../../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../../DAMPING.md) remain. There is
no magnetic operator or spatial refinement here. The production
solver and every registered limit are unchanged.
