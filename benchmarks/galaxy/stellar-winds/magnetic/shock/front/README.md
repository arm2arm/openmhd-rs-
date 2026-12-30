# Upstream pressure on the central side reverses the early flux

**The first large, repeatable sensitivity is the pressure supplied
by the central cells on faces the shock has yet to reach.** On all
six tiles, replacing that pressure alone restores the direction of
the first reversed upstream mass transfer. In the main window the
same substitution reduces the sum of absolute upstream face errors by
69.6–81.1%. Replacing the complete inner state reduces it by 95.1–97.2%.
Replacing the complete outer state fails on every tile.

This is a fixed-trajectory diagnostic. Every replacement uses the
known planar solution. **Pressure alone overcorrects the wider
interval**, so these results do not support changing the live flux.

![Live and substituted upstream transfers during the first sign reversal on each tile](reversal.png)

## First reversal

The [previous exchange study](../exchange/README.md) found a central
mass deficit followed by a recovery. We now distinguish faces wholly
upstream, faces cut by the analytic front and faces wholly downstream.
The two original central columns define the inner side. Positive
transfer enters these 128 labels. All transfers use incident density
1 and a group volume of 128 h³. Errors subtract the exact instantaneous
flux integrated over the actual moving polygons, with each stage
weighted by half its timestep.

The [descriptive timing check](TIMING.md) finds the first old or new
evaluation at which the upstream faces together send mass outward
against an inward reference. All six first occurrences are at a
new-mesh prediction. The table averages the three tiles of each mesh.
The travel ranges are in initial spacings.

| Mesh | Shock travel | Reference | Live | Replace inner pressure | Replace inner state |
| --- | ---: | ---: | ---: | ---: | ---: |
| ±0.20 h | 0.3171–0.3356 | +0.00889 | −0.00085 | +0.00776 | +0.00924 |
| ±0.02 h | 0.2780–0.2783 | +0.01257 | −0.00569 | +0.01084 | +0.01257 |

Summing both evaluations of each gas step also shows a reversal
on every tile. The first reversed whole steps end at 0.3171–0.3797
and 0.2780–0.2783 spacing respectively. Pressure substitution restores
inward transfer there too. No minimum magnitude was imposed.

## Which side matters?

The [registered comparison](PROTOCOL.md) uses whole steps beginning
at 0.30 ≤ s t/h < 0.55. For the two meshes, the actual endpoints
averaged over seeds span 0.325–0.573 and 0.346–0.584. On **every**
tile the upstream faces have the same net error sign as all faces
and account for over half the sum of absolute errors. The class
shares range from 53.6% to 54.2% on the original mesh and from
71.6% to 73.2% on the quiet mesh.

| Mesh | Face class | Signed error | Sum of absolute errors |
| --- | --- | ---: | ---: |
| ±0.20 h | Upstream | −0.06431 | 0.06431 |
| | Cut | −0.01438 | 0.04759 |
| | Downstream | +0.00742 | 0.00748 |
| ±0.02 h | Upstream | −0.10578 | 0.10578 |
| | Cut | −0.00256 | 0.01804 |
| | Downstream | +0.02269 | 0.02269 |

Upstream signed and absolute errors nearly agree in magnitude. The
direction therefore survives face-level cancellation. In this
window the exact upstream transfer is +0.05468 and +0.08958. The
live flux gives −0.00963 and −0.01620. Replacing just the inner
pressure gives +0.04328 and +0.05769. Replacing the outer state
leaves the direction wrong at −0.01288 and −0.01560.

![Class contributions and absolute upstream errors after changing a single side or input variable](front.png)

A flag requires at least a 20% reduction in both the magnitude of
the signed sum and the sum of absolute errors on **each** tile.
The next table gives the range over the six upstream comparisons.
Positive numbers are improvements. Each row makes an independent
substitution and the effects are nonlinear.

| Exact input substituted | Net error reduction | Absolute error reduction | Tiles passing |
| --- | ---: | ---: | ---: |
| Inner state | 96.1–98.1% | 95.1–97.2% | 6/6 |
| Outer state | −5.3 to +0.6% | −5.3 to +0.6% | 0/6 |
| Inner pressure | 69.6–82.4% | 69.6–81.1% | 6/6 |
| Outer pressure | −24.0 to −20.9% | −24.0 to −20.9% | 0/6 |
| Inner normal velocity | 35.1–49.3% | 35.1–49.3% | 6/6 |
| Outer normal velocity | 29.4–36.5% | 29.4–36.5% | 6/6 |
| Inner density | 5.4–9.6% | 5.4–9.6% | 0/6 |
| Outer density | −6.1 to −4.8% | −6.1 to −4.8% | 0/6 |

For upstream gas the exact pressure is 0.6. Area-time weighted mean
inner pressures reach 1.512 and 1.649, compared with outer pressures
0.839 and 0.907. Both sides underestimate the inward normal velocity.
The errors are −0.190 and −0.353 for the inner state and −0.169 and
−0.250 for the outer state, in incident speed units. The outer
velocity and pressure substitutions act in opposing directions.
This helps explain why the full outer substitution has little effect.

In the earlier interval, with step starts before 0.30 spacing, the
inner pressure is the **only single field** that passes on all six
tiles. It cuts upstream absolute error by 78.1–85.0%. The full inner
state passes too. In the main window these two and both normal
velocities pass on all faces pooled. For cut faces only the complete
inner state passes. For downstream faces the complete inner state
and both normal velocities pass.

## Why the wider interval matters

The upstream deficit partly cancels the later downstream surplus.
For all faces over 0.30 ≤ s t/h < 0.65 the live signed errors are
−0.03207 and −0.00819. Replacing only the inner pressure moves
them to **+0.06211 and +0.06486**, even as the sum of absolute
errors falls by 39.8–43.3% across the tiles. The recovery interval
starting at 0.55 spacing is more sensitive to normal velocity. Both
normal velocity substitutions pass there and pressure alone fails.

Only the **complete inner state** passes both wider-window criteria
on every tile. Net errors fall to +0.00443 and −0.00102. Absolute sums
fall from 0.16614 and 0.22397 to 0.01633 and 0.00791 respectively.
These comparisons hold mesh motion and state predictions fixed.
An evolved change could alter both.

## Next decision

The [pressure handoff](../pressure/README.md) now measures these
terms separately. The accepted update drives the pressure rise.
The limited slope underestimates the drop from the mixed cell to
its upstream surface. The exact pressure ratio improves the early
flux and fails the wider pooled comparison.

### Original question

Locate the source of the large inner pressure supplied to HLLC.
Its upstream excess is zero to rounding on the initial old mesh,
+0.0083–0.0180 at the first new prediction and +0.167–0.369 at
the next old evaluation of the same mesh. This sharp change includes
the accepted cell update and refreshed reconstruction. Trace the
cell-centred pressure, temporal predictor and limited spatial increment
separately across that handoff, before considering a solver change.
The initial transfer itself has a small positive error even where
the pressure agrees exactly. The pressure finding concerns the
subsequent reversal.

This is the [short gas control](../planar/PROTOCOL.md) with γ = 5/3,
incoming density and speed 1, pressure 0.6, s = 0.86851709, N = 96
and h = 6/N. It uses 6,144 moving Voronoi cells, a periodic 6 × 8h × 8h
box, dimensionless binary64 gas and the same three seeds at both
offsets. The [replay guide](REPRODUCE.md) covers all 11 REANA workflows
and 174,712 boundary evaluations. The [prior flux failures](../exchange/README.md),
[undamped discrepancies](../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../DAMPING.md) remain. There is no magnetic
field in these runs and no new convergence qualification.
