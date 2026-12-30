# Predicted shock crossings recover most of the fixed-cell time error

**Splitting the quadrature at predicted crossings reduced the
fixed-cell pressure contribution by 84.3–91.2% on six quiet
trajectories.** In the full integration budget, however, the split
rule left **3.3–10.7% more** mean absolute pressure error than
ordinary two-point Gauss quadrature on **every** trajectory.

Both estimates improved the projected gas state relative to the
unchanged tracked endpoint. The original pressure discrepancy
remains important. The projected central pressure errors average
about 4.2–4.35%, compared with 0.53% for the [original native
solver](../README.md) at the same clock. These are sensitivities
on archived trajectories. Neither correction drove a new evolution.

![Timing and full integration residuals alongside projected state errors for both tracked models](timing.png)

## What was measured

The [earlier comparison](../README.md) separated the integration
remainder into a time term A on fixed endpoint cells, an interaction
B between geometry and time, and a moving-volume term C. Here we
test a local estimate of the change needed to cancel **A**. We
leave B and C in place.

On each of the two frozen face polygons, the [Area or Margin
model](../../../METHOD.md) predicts when each shock reaches a vertex.
The **whole** rule uses two Gauss points over the gas step.
The **split** rule uses two on each interval between predicted
crossings. Both integrate the same stationary Euler flux and
subtract the original trapezoid on that polygon. Each correction
uses opposite signs in adjacent cells. The [algorithm](REPRODUCE.md#local-time-integration)
uses the initial gas and actual geometry. Only the diagnostic
**exact** row removes the archived A directly.

For each of three seeds we sampled the central 128 labels at the
first accepted endpoint past two shock spacings. The following
table gives mean absolute errors as percentages of the exact mass
or thermal energy at that endpoint. Signed changes accumulate
before the absolute values are taken. Thermal energy here uses
the [reference velocity identity](../../../../planar/REPRODUCE.md#integrals-and-power-balance).

| Model | Rule | Fixed mass | Fixed thermal | Full mass | Full thermal |
|---|---|---:|---:|---:|---:|
| Area | Unchanged | 4.847% | 7.495% | 6.424% | 10.228% |
| Area | Whole | 1.277% | 1.729% | 3.872% | 4.267% |
| Area | Split | 0.621% | 0.839% | 3.691% | 4.451% |
| Area | Exact | 0 | 0 | 3.588% | 4.292% |
| Margin | Unchanged | 4.867% | 7.521% | 6.449% | 10.260% |
| Margin | Whole | 1.266% | 1.731% | 3.821% | 4.189% |
| Margin | Split | 0.588% | 0.793% | 3.658% | 4.401% |
| Margin | Exact | 0 | 0 | 3.593% | 4.299% |

Exact removal still leaves about 4.3% in full thermal error.
The whole rule leaves a positive signed fixed-cell residual of
+0.431 percentage point in both models. It partly cancels the
negative mean B+C of −4.20 and −4.21 points. The split residual
falls to +0.010 and +0.004 point. This explains why ranking the
methods by the fixed-cell time term alone is misleading. Full
mass error also increased with splitting relative to whole on
seed 104729 in both models.

## Endpoint sensitivity

Here we add the cumulative mass, three momentum and total energy
changes once to each recorded cell and **recompute** its kinetic
and thermal energy. All projections retained positive density
and pressure. Signed fractional errors and mean absolute errors
(MAE) use exact conservative cell averages. The last column is
MAE of the difference of natural logs of p/ρ^γ.

| Model | Rule | Density bias | Density MAE | Pressure bias | Pressure MAE | Log entropy MAE |
|---|---|---:|---:|---:|---:|---:|
| Area | Unchanged | −4.029% | 6.396% | −5.190% | 7.604% | 0.03123 |
| Area | Whole | −3.562% | 3.698% | −4.182% | 4.339% | 0.01849 |
| Area | Split | −3.479% | 3.564% | −4.105% | 4.201% | 0.01760 |
| Margin | Unchanged | −4.040% | 6.425% | −5.205% | 7.643% | 0.03131 |
| Margin | Whole | −3.569% | 3.706% | −4.190% | 4.349% | 0.01853 |
| Margin | Split | −3.487% | 3.566% | −4.115% | 4.204% | 0.01761 |

All 12 projected comparisons pass the [frozen entropy screen](PROTOCOL.md)
relative to their own unmodified **tracked** endpoints. Central
entropy MAE fell 22.5–71.6% for whole and 27.9–69.5% for split.
The other 384 labels improved by 0.00029 to 0.00297 across the
two rules, within the allowed increase of 0.005. Compared directly
with whole, split worsened all three projected MAEs for both models
on seed 104729. The other two seeds improved. The [replay](REPRODUCE.md)
retains each increase, denominator and pairing.

## Coverage and limitations

All 19 independent REANA controls and six replays passed. The
235 accepted gas steps, all earlier measurements and both restart
digests per case matched the archive. Of 2,067,305 incident face
evaluations, 1,973,669 had local support. The remaining 93,636
received zero change. We counted 188,705 distinct internal crossing
times over 69,121 face evaluations. Maximum closure and reversal
residuals were below 1.23 × 10⁻¹⁴. The old 10⁻¹⁰ limits remain.

These are the quiet gas-only cases at Courant 0.30 with four
nominal gas steps per outer interval, seed offsets up to 0.02 h,
periodic box 6 × 8h × 8h, h = 6/96, binary64 and γ = 5/3. Incoming
density and speed are 1, pressure is 0.6 and gravity is 10⁻¹².
The clock, trajectories, native swept-volume correction, magnetic
limitations and production defaults are unchanged. The [earlier
wider reconstruction failures](../../../README.md), [six undamped
discrepancies](../../../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../../../DAMPING.md) remain.

The [moving-face replay](motion/README.md) follows the generator
motion between the two meshes. It compares mechanical work and the
full integration error using the same archived gas histories. Both
measurements leave live gas and magnetic stability untested.
