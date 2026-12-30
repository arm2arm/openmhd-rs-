# The location of the divergence increase depends on the operator

In the [coupled comparison](../rim-coupled/README.md), keeping
Local jumps only on the tube rim raised all three box RMS
divergences at both endpoints. **The increase was concentrated
on the rim only for the limited-face estimate at N = 32.**

* **Linear least squares and arithmetic faces.** On both grids
  and both endpoints the rim lowered the mean square. The
  remaining cells more than offset that decrease. On the fine
  grid at tick 12, for example, the rest contributed +63.12
  and the rim −34.55, leaving +28.57 in units of 10⁻¹².
* **Limited faces.** At N = 16, interior cells between the axis
  and rim accounted for 79.0% and 75.1% of the net increase.
  The rim contributed 17.4% and 20.9%. At N = 32 the rim
  accounted for 78.8% and 83.3%, despite containing about
  26.4% of the cells.

![Signed contribution of cells on the rim to the mean-square divergence change](shares.png)

## Signed changes at the two endpoints

These are the signed differences **Local on rim minus Local on
all faces** in mean squared divergence, multiplied by 10¹² in
squared code units. A negative share indicates cancellation.
The rim can offset more than the final net increase because the
rest can contribute more than 100%. Values are rounded separately.

| Grid / tick | Operator | Axis | Interior | Rim | Exterior | Total | Rim share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | LS | +0.39026 | +23.20198 | −1.21786 | +12.90088 | +35.27526 | −3.452% |
| 16 / 12 | Arithmetic | +0.39026 | +23.20198 | −1.21786 | +12.90088 | +35.27526 | −3.452% |
| 16 / 12 | Limited | −0.12833 | +102.37978 | +22.56697 | +4.81198 | +129.63040 | 17.409% |
| 16 / 13 | LS | +0.74308 | +46.35221 | −3.04267 | +25.89746 | +69.95008 | −4.350% |
| 16 / 13 | Arithmetic | +0.74308 | +46.35221 | −3.04267 | +25.89746 | +69.95008 | −4.350% |
| 16 / 13 | Limited | −0.23489 | +190.17380 | +53.03421 | +10.37814 | +253.35126 | 20.933% |
| 32 / 12 | LS | +6.25756 | +36.53881 | −34.55334 | +20.32309 | +28.56611 | −120.959% |
| 32 / 12 | Arithmetic | +6.25756 | +36.53881 | −34.55334 | +20.32309 | +28.56611 | −120.959% |
| 32 / 12 | Limited | +26.72845 | −0.52457 | +127.76783 | +8.08462 | +162.05632 | 78.842% |
| 32 / 13 | LS | +15.93123 | +70.28560 | −64.04948 | +39.88293 | +62.05028 | −103.222% |
| 32 / 13 | Arithmetic | +15.93123 | +70.28560 | −64.04948 | +39.88293 | +62.05028 | −103.222% |
| 32 / 13 | Limited | +25.35265 | +1.80900 | +258.22322 | +24.53713 | +309.92199 | 83.319% |

The groups use the same translated axis and radii as the
[face selection](../rim-history/PROTOCOL.md). Membership here is
by **cell center**, using the axis at the beginning of each common
interval. For tick 12 that means tick 11, and for tick 13 it
means tick 12. Each tick spans 1/1024 of a crossing. N = 32
takes two native steps in one common interval.

The periodic transverse radius uses the wrapped offsets
u = x + z/2 − 2t and v = y − t, each reduced to the nearest
periodic image. Its square is 4u²/5 + v². The four regions are
axis [0,1/16), interior [1/16,0.2375), rim [0.2375,0.3625) and
exterior [0.3625,∞).

## What the operators and weights measure

The [three stored operators](../../../../../crates/mhd-vector-pot/src/operators3.rs)
are the trace of a separate linear least-squares fit to the
magnetic field, the outward shared-face sum of the arithmetic
midpoint field divided by cell volume, and that face sum with
componentwise limited linear reconstruction. LS and arithmetic
agree to the displayed precision on these cubic cells. The
[reader](squares.py) uses the original signed columns separately.
It performs no new fit.

There is **no change in normalization** between the two treatments.
All cells have equal volume. Each term uses the full count C = 2N³.
The original RMS has no factor involving field strength, magnetic
energy or grid spacing. Regional changes add to the box change
in mean square. To obtain the RMS change, divide that sum by the
sum of the two box RMS values. Individual regional RMS differences
would not add to the box difference.

For one operator let L be the stored Local value and R the value
with Local only on the rim, with δ = R − L. For every cell group
compute the cross term Σ2Lδ/C and the positive term Σδ²/C. Their
sum gives the signed change Σ(R² − L²)/C for that group.

At N = 32 and tick 13, the rim cross term for LS is −65.79.
For limited faces it is +250.75. The squared differences are
much smaller at +1.74 and +7.48, respectively. The sign of
the cross term explains how the same cells offset one estimate
and raise the other.

The next table scales RMS changes by 10⁶ and the four mean-square
terms by 10¹². Rest means all cells outside the rim band,
including interior and axis cells.

| Grid / tick | Operator | RMS change | Rim cross | Rim square | Rest cross | Rest square |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | LS | +0.18420 | −1.25578 | +0.03792 | +36.24578 | +0.24734 |
| 16 / 12 | Arithmetic | +0.18420 | −1.25578 | +0.03792 | +36.24578 | +0.24734 |
| 16 / 12 | Limited | +0.37339 | +22.10361 | +0.46337 | +104.00305 | +3.06037 |
| 16 / 13 | LS | +0.36632 | −3.20179 | +0.15911 | +72.00873 | +0.98402 |
| 16 / 13 | Arithmetic | +0.36632 | −3.20179 | +0.15911 | +72.00873 | +0.98402 |
| 16 / 13 | Limited | +0.73545 | +50.97479 | +2.05942 | +188.79421 | +11.52284 |
| 32 / 12 | LS | +0.11328 | −34.99855 | +0.44521 | +61.91887 | +1.20058 |
| 32 / 12 | Arithmetic | +0.11328 | −34.99855 | +0.44521 | +61.91887 | +1.20058 |
| 32 / 12 | Limited | +0.43502 | +125.70892 | +2.05890 | +30.39594 | +3.89255 |
| 32 / 13 | LS | +0.24767 | −65.78680 | +1.73732 | +121.49717 | +4.60259 |
| 32 / 13 | Arithmetic | +0.24767 | −65.78680 | +1.73732 | +121.49717 | +4.60259 |
| 32 / 13 | Limited | +0.85116 | +250.74748 | +7.47574 | +36.11352 | +15.58525 |

## Sensitivity to the clock used for cell membership

The first four counts use the opening clock. The final three
columns show the rim population at the endpoint, the number
entering or leaving the rim, and the number changing any group.

| Grid / tick | Axis | Interior | Rim | Exterior | Endpoint rim | Rim changes | Any region changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | 112 | 1536 | 2144 | 4400 | 2160 | 16 | 16 |
| 16 / 13 | 112 | 1520 | 2160 | 4400 | 2160 | 32 | 32 |
| 32 / 12 | 864 | 12096 | 17312 | 35264 | 17344 | 352 | 384 |
| 32 / 13 | 896 | 12064 | 17344 | 35232 | 17216 | 384 | 416 |

Using the axis position at each **endpoint** instead preserves
the sign of every rim contribution and the conclusion about which
part dominates. The table uses the same signed whole-grid units.

| Grid / tick | Operator | Axis | Interior | Rim | Exterior | Total | Rim share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | LS | +0.39026 | +23.27995 | −1.29583 | +12.90088 | +35.27526 | −3.673% |
| 16 / 12 | Arithmetic | +0.39026 | +23.27995 | −1.29583 | +12.90088 | +35.27526 | −3.673% |
| 16 / 12 | Limited | −0.12833 | +99.95721 | +24.98954 | +4.81198 | +129.63040 | 19.278% |
| 16 / 13 | LS | +0.74308 | +46.21998 | −2.88070 | +25.86772 | +69.95008 | −4.118% |
| 16 / 13 | Arithmetic | +0.74308 | +46.21998 | −2.88070 | +25.86772 | +69.95008 | −4.118% |
| 16 / 13 | Limited | −0.23489 | +190.37943 | +51.43269 | +11.77403 | +253.35126 | 20.301% |
| 32 / 12 | LS | +8.07122 | +35.32705 | −34.42163 | +19.58947 | +28.56611 | −120.498% |
| 32 / 12 | Arithmetic | +8.07122 | +35.32705 | −34.42163 | +19.58947 | +28.56611 | −120.498% |
| 32 / 12 | Limited | +26.60113 | −0.03714 | +127.87227 | +7.62005 | +162.05632 | 78.906% |
| 32 / 13 | LS | +12.18540 | +72.28211 | −64.25177 | +41.83454 | +62.05028 | −103.548% |
| 32 / 13 | Arithmetic | +12.18540 | +72.28211 | −64.25177 | +41.83454 | +62.05028 | −103.548% |
| 32 / 13 | Limited | +25.69629 | +3.16903 | +257.90773 | +23.14894 | +309.92199 | 83.217% |

## Verification and limits

Both REANA controls and both independent grid reductions passed.
The four original compressed archives, the coupled frames and
both copies of each operator were checked. The reductions
reproduced all 24 original RMS values. Each binary64 divergence
was scaled to an integer using a common power of two. The grouped
cross terms and squared differences summed to the independent
whole-array difference of squares with **zero integer residual**
for all 24 operator, grid, endpoint and membership combinations.

The largest discrepancy from squaring the two rounded RMS
values and subtracting them on REANA was 5.58 × 10⁻²⁴ in squared
code units. A local replay reproduced every regional result and
RMS. In one secondary rounding diagnostic, the power operation
differed by one unit in the last place of a squared RMS value.
The [replay guide](REPLAY.md) records both numbers and how to
verify the sums independently.

This locates the measured differences. Each face has two owners,
and the projection and subsequent steps can affect cells beyond
the selected faces. These sums do not isolate the causal effect
of a particular face. The two grids and two short intervals do
not establish a convergence trend. The [Figure 15 comparison](../../FIGURE15.md)
and earlier failed limits remain open. No evolution, switch,
retuning or change of solver defaults was made.

See the [protocol](PROTOCOL.md), [workflow receipts](runs.json)
and complete records for [N = 16](n16.json) and [N = 32](n32.json).

The subsequent [pressure contrast experiment](../pressure-contrast/README.md)
uses only field values and face adjacency to select the jump.
It delayed the reversal by one tick, but all three divergence
estimates rose relative to Local on both grids.
