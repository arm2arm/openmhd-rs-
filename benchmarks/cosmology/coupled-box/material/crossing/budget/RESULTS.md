# Most entropy production lies beside the pressure peak

On 128 layers the two cells touching the steepest outward pressure
drop accounted for **89% of the post-fold entropy production** on
each side and 93% in the last quarter of the clock. Those are the
cells omitted from the earlier flank comparison. The retained
[ideal jump failures](../refine/RESULTS.md) still apply. The
measurement locates a finite region of compression and dissipation.
It does not establish a shock speed or a single ideal discontinuity.

## Calibration against the known collision

The [calibration](CALIBRATION.md) uses 33 single-step pairs per
[Mach-two collision](../../collision/RESULTS.md). The last nine
pairs give a free-intercept fit to the radius of the entropy source
at the step midpoint. The exact speed is 0.875. Each entry gives
rate 16 / rate 32. Left and right were measured separately and agree
to the precision shown.

| Layers | Fitted outward speed | RMS position error | Mean RMS width |
| ---: | ---: | ---: | ---: |
| 64 | 0.876435 / 0.876425 | 0.004296 / 0.004295 | 0.006670 / 0.006671 |
| 128 | 0.873264 / 0.873295 | 0.002448 / 0.002444 | 0.003898 / 0.003895 |
| 256 | 0.874946 / 0.874957 | 0.001214 / 0.001212 | 0.002388 / 0.002380 |

The centroid lay ahead of the exact front on all nine late pairs
in every run. Positions and widths improved with refinement. The
speed error increased at 128 layers before decreasing at 256.
The largest mismatch in the mass-weighted log entropy increment was
2.44 × 10⁻¹⁷ or less over all 198 pairs. These sparse samples cannot
be summed to give a full history.

## Entropy in the expanding sheet

There are 187 common intervals from a = 0.40002904 to 0.625.
The last 96 start at a = 0.49704421. Each row describes **one
half** of the unit comoving line. The two sides agree to the digits
shown. A is the sum of m Δlog K over the half. The radius and RMS
width weight all production together, including the motion of the
centroid and the finite thickness of each layer.

| Layers / clock | Interval | A | Radius | RMS width | Native share | Common mass share |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 64 / 384 | Full | 0.00277975 | 0.020493 | 0.007090 | 80.65% | 80.65% |
| 128 / 384 | Full | 0.00234817 | 0.015203 | 0.003627 | 89.07% | 91.97% |
| 128 / 768 | Full | 0.00234898 | 0.015207 | 0.003627 | 89.05% | 91.97% |
| 64 / 384 | Late | 0.00215403 | 0.019948 | 0.005783 | 87.84% | 87.84% |
| 128 / 384 | Late | 0.00209160 | 0.014909 | 0.002719 | 93.45% | 95.94% |
| 128 / 768 | Late | 0.00209237 | 0.014912 | 0.002720 | 93.42% | 95.95% |

Every opening and closing pressure peak was defined. The native
window follows its two adjacent layers over the interval. The
common mass window follows the two coarse layers or their four
children, whose evolved positions can differ between grids. The
768 clock keeps the same opening labels through both substeps.
Refining both species at clock 384 reduced A by 15.53% over the
full period and 2.90% late. Doubling the clock at 128 layers
changed each by less than 0.04%. In the last common interval the
production centroid lay 0.00285 outside the opening native peak on
64 layers and about 0.00126 inside on 128 layers.

Across the original 188, 188 and 375 post-fold boundaries per side,
the three runs retained respectively 66, 85 and 168 disjoint entropy
ranges, 115, 103 and 207 incompatible jumps and 7, 0 and 0 inseparable
flanks. None supported a common jump. The last boundary closes an
interval and therefore does not enter the opening counts.

## Momentum and energy of the selected gas

Each entry below is a signed sum **per side** in units of 10⁻⁶ of
the corresponding [supercomoving quantity](../../PROTOCOL.md).
Momentum is positive outward. Energy includes thermal and linear
element kinetic energy. The correction accounts for nodal inertia
and removes gravity already counted in the volume. Reselection
compares two sets of labels on the same closing state.

| Window at 128 / 768 | Quantity | Gravity | Adiabatic | Compression | Correction | Reselection | Net change |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native, full | Momentum | −9.001 | 46.541 | 18.654 | 53.992 | −119.302 | −9.116 |
| Common, full | Momentum | −21.284 | 76.471 | 32.792 | 27.047 | −127.189 | −12.162 |
| Native, late | Momentum | −4.155 | 37.920 | 17.397 | 44.738 | −106.725 | −10.824 |
| Common, late | Momentum | −9.986 | 64.855 | 28.820 | 21.353 | −109.247 | −4.205 |
| Native, full | Energy | 0.616 | −0.761 | 1.405 | −3.875 | 4.318 | 1.703 |
| Common, full | Energy | 1.886 | −2.010 | −1.222 | −1.207 | 6.507 | 3.953 |
| Native, late | Energy | 0.342 | −0.660 | 1.357 | −3.359 | 3.819 | 1.499 |
| Common, late | Energy | 1.064 | −1.627 | −1.051 | −0.900 | 5.459 | 2.946 |

Gravity supplied inward impulse and positive work. Over the late
native intervals the opening gas gained 95.90 in outward momentum
before nine changes of labels contributed −106.73. The absolute
interval changes summed to 183.64 against a net −10.82. At clock
384 on the same grid the corresponding net was −10.84. The sign
of compression work at the window boundaries changes with the
window even though entropy production is nonnegative in every
layer. Energy transport through the edges and heat generated inside
the region measure different things.

## Replay

The [six localization controls](localization-controls/provenance.json)
and [seven exchange controls](controls/provenance.json) passed
separately on REANA. The [reader](budget.py) verified the pinned
[64-layer](../relaxed/through-192.json) and
[128-layer](../refine/through-192.json) histories and the original
decisions. Across 1,536 native steps the largest shared traction
mismatch was below 1.60 × 10⁻¹⁷. The moving windows closed to
1.60 × 10⁻¹⁷ in momentum and 1.13 × 10⁻¹⁸ in energy. Per-layer
log entropy discrepancies stayed below 5.86 × 10⁻¹⁶.
The earlier [iteration stop](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
remains on record. No new evolution or physical gate was introduced.

From this directory run `python3 -B budget.py` with the Python
standard library. The [complete reduction](results.json) retains
all intervals, both sides, the signed and absolute sums, residuals
and source hashes under the original [protocol](PROTOCOL.md).
