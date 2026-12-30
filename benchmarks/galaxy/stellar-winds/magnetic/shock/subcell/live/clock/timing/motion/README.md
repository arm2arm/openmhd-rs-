# Splitting the time integral on moving faces reduces shock errors

**On all six quiet gas histories, the split rule reduced the full
thermal integration error by 34–72% and the pressure-work error
by 79–85% relative to the whole-step rule.** Projected pressure,
density and log entropy improved on both the central and outer
labels on every tile. These are measurements on unchanged gas
histories. Feeding back the flux change could alter the mesh,
clock, reconstruction and subsequent evolution.

The [one-interval live preflight](feedback/README.md) now checks
feedback separately on seed 104729 through 0.636 cell spacings.

![Full thermal integration error, pressure-work error, projected pressure and entropy on the moving faces](motion.png)

## What changes when the face moves?

The [previous split rule](../README.md) predicted crossings on two
frozen endpoint polygons. Its full thermal error exceeded the
whole-step error on every tile. Here both rules follow the same
moving generators. At each sample we rebuild a Voronoi face, clip
it at the two inferred shocks and evaluate gas fluxes in the local
moving frame. The whole rule uses two Gauss samples. The split
rule uses two per interval between predicted crossings.

We change the flux **relative to a uniform postshock state**
on that same face. A single shared increment goes to the adjacent
cells with opposite signs. The original uniform transport and
donor sweep remain. The [algorithm](REPRODUCE.md#moving-face-calculation)
also differs from the frozen calculation in support, choice of
opening fit and prediction of crossing times. The measurements
cannot isolate any one of these changes.

| Model | Moving rule | Full mass MAE | Full thermal MAE | Work error, 16 panels | Work error, 32 panels |
|---|---|---:|---:|---:|---:|
| Area | Unchanged | 6.424% | 10.228% | 0.012365 | 0.012358 |
| Area | Whole | 2.223% | 2.614% | 0.005054 | 0.005057 |
| Area | Split | 0.826% | 1.092% | 0.000915 | 0.000910 |
| Margin | Unchanged | 6.449% | 10.260% | 0.014498 | 0.014487 |
| Margin | Whole | 2.225% | 2.613% | 0.005133 | 0.005137 |
| Margin | Split | 0.730% | 0.968% | 0.000835 | 0.000829 |

Full mass and thermal errors use the [complete integration remainder](../../PROTOCOL.md#separate-exact-reference-contributions)
and the linear reference kinetic-energy identity. We accumulate
each signed contribution before taking the mean absolute error
(MAE) on the central 128 labels. Mechanical work integrates pressure
times normal face velocity. Its error sums absolute differences per
selected face and step, divided by 512 h³. The unchanged work uses
the local trapezoid. Known shock pressures enter only the midpoint
references. The 16 and 32 panel estimates differ by at most
0.000047 in summed absolute work per tile. No ranking reversed.

## Projected cell states

We add the cumulative mass, three momentum and total energy
changes to the recorded endpoint once. Kinetic and thermal energy
are then recomputed. The projection includes the other contributions
to the actual gas error, which can cancel the integration remainder.
The pressure MAE below can therefore be much smaller than the full
thermal MAE above. Errors compare the projected state with the exact
conservative average in the same cell. The table gives equal means
over three tiles. Entropy is the difference of natural logs of p/ρ^γ.

| Model | Moving rule | Density bias | Density MAE | Pressure bias | Pressure MAE | Log entropy MAE |
|---|---|---:|---:|---:|---:|---:|
| Area | Unchanged | −4.029% | 6.396% | −5.190% | 7.604% | 0.031232 |
| Area | Whole | −1.182% | 1.954% | −1.387% | 2.280% | 0.009828 |
| Area | Split | +0.003% | 0.049% | −0.003% | 0.059% | 0.000246 |
| Margin | Unchanged | −4.040% | 6.425% | −5.205% | 7.643% | 0.031306 |
| Margin | Whole | −1.206% | 1.978% | −1.414% | 2.309% | 0.009948 |
| Margin | Split | +0.004% | 0.028% | −0.002% | 0.038% | 0.000137 |

All projections retained positive pressure and density. All 12
comparisons passed the [frozen screen](PROTOCOL.md) against their
own unchanged tracked endpoints. Central entropy MAE fell by
62.5–72.1% for whole and 99.17–99.58% for split, above the 20%
minimum. The other 384 labels improved by 0.00337–0.01400 across
the two rules, within the allowed increase of 0.005.

For context, the frozen split projections had about 4.20% pressure
MAE and 0.0176 entropy MAE. Split with moving faces improved all
three central errors on every tile. **Whole regressed relative to
frozen whole on seed 104729** for both models. Pressure MAE rose
by 0.070 and 0.089 percentage point, density MAE by 0.061 and 0.077
point and entropy MAE by 0.000313 and 0.000396 for Area and Margin.

## Scope and remaining risks

All six independent REANA controls and six replays passed. The
235 gas steps and earlier measurements through the final restart
matched exactly. The comparison uses 230 steps through each first
accepted endpoint at two shock spacings. The [coverage and checks](REPRODUCE.md#coverage-and-checks)
include faces that disappeared, lacked support or were absent at a
sample. No production defaults or acceptance limits changed.

The [local model](../../../../METHOD.md) assumes two uniform,
symmetric incoming streams. These gas-only trajectories at Courant
0.30 do not establish live stability, tracer transport, convergence
or magnetic shock accuracy. The native pressure MAE of 0.527% and
the much larger live tracked errors at this clock still stand in
the [step comparison](../../README.md). The [wider reconstruction
failures](../../../../README.md), [six archive discrepancies](../../../../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../../../../DAMPING.md) remain open.
