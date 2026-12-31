# Live split quadrature passes the quiet two-spacing entropy screen

**Both methods passed on all three seeds against native gas and
their own unchanged tracked controls.** Mean central pressure error
fell from 7.604% to 0.0511% with Area and from 7.643% to 0.0162%
with Margin. Native pressure error was 0.527%. The older comparison
with instantaneous face fluxes **worsened** for both methods.

This is a short gas-only result for a symmetric planar impact on a
quiet moving mesh at one resolution. The magnetic shock and wider
meshes remain unqualified. Production defaults and limits are unchanged.

![Pressure, density and log entropy errors at two spacings and the instantaneous face-mass discrepancy in the earlier wide window](two.png)

## Two-spacing decision

The [six new live runs](rows/profiles/) use the same [split correction](../README.md#how-the-change-enters-the-solver)
at every accepted gas step. Each trajectory starts from its tile's
archived restart. It chooses its own steps and moves its own cells.
We sample at the first accepted endpoint with shock travel s t/h ≥ 2.
The table reports mean absolute error (MAE) against exact conservative
averages on the current cell, weighted equally by label and tile.
Pressure and density errors are fractional. Log entropy is the
difference of natural logs of p/ρ^γ.

| Gas flux | Central density MAE | Central pressure MAE | Central log entropy MAE | Other density MAE | Other pressure MAE | Other log entropy MAE |
|---|---:|---:|---:|---:|---:|---:|
| Native | 7.843% | 0.527% | 0.130841 | 2.007% | 2.487% | 0.011100 |
| Area unchanged | 6.396% | 7.604% | 0.031232 | 2.084% | 2.415% | 0.010526 |
| Area split | 0.0431% | 0.0511% | 0.000241 | 0.0340% | 0.0395% | 0.000171 |
| Margin unchanged | 6.425% | 7.643% | 0.031306 | 2.406% | 2.791% | 0.012147 |
| Margin split | 0.0103% | 0.0162% | 0.000103 | 0.0459% | 0.0533% | 0.000232 |

All **12 paired entropy comparisons** passed the [frozen conditions](PROTOCOL.md).
The nearest 128 labels had to improve by at least 20%. The other
384 labels could worsen by at most 0.005. Each row gives the
central reduction and signed change for the other labels.

| Method | Seed | Gas steps to sample | Travel in h | Against native | Against unchanged |
|---|---:|---:|---:|---:|---:|
| Area | 104729 | 26 | 2.0165 | 99.85%, −0.01115 | 99.31%, −0.01400 |
| Area | 130363 | 26 | 2.0252 | 99.79%, −0.01114 | 99.21%, −0.00729 |
| Area | 155921 | 25 | 2.0279 | 99.81%, −0.01049 | 99.17%, −0.00978 |
| Margin | 104729 | 26 | 2.0143 | 99.94%, −0.01101 | 99.72%, −0.01263 |
| Margin | 130363 | 26 | 2.0235 | 99.91%, −0.01108 | 99.67%, −0.00935 |
| Margin | 155921 | 26 | 2.0261 | 99.92%, −0.01052 | 99.63%, −0.01377 |

All 72 comparisons of endpoint MAE favored the split rule. Margin has smaller
central errors on average. Area has smaller errors on the other
labels. Actual gas steps to the sample ranged from 28 to 33 for
native and 37 to 40 for unchanged tracking. Step counts alone cannot
establish speedup given the extra moving polygon calculations.

## The earlier face discrepancy grows

For steps starting at 0.30 ≤ s t/h < 0.65 the historical estimator
sums absolute mass differences over boundary faces, in units of
128 h³ at unit density. Its mean increased on every tile.

| Gas flux | Upstream | Cut | Downstream | All |
|---|---:|---:|---:|---:|
| Area unchanged | <0.000001 | 0.000205 | 0.000002 | 0.000207 |
| Area split | 0.006818 | 0.000333 | 0.006502 | 0.013654 |
| Margin unchanged | <0.000001 | 0.000191 | <0.000001 | 0.000191 |
| Margin split | 0.006850 | 0.000332 | 0.006536 | 0.013718 |

The legacy comparison samples an instantaneous reference at each
end of the step. The split rule adds a share of the **time integral**
to both endpoint rows. A face can be wholly upstream at one end and
downstream at the other while the shock passes through it. The two
rows can differ from their instantaneous targets even when their sum
improves the update. The trajectories, step lengths and faces also
differ. The [four windows](REPRODUCE.md#exports) keep all increases.

The small pressure biases reflect cancellation. In percentage points
of exact central pressure, Area split had −0.59293 from initialization,
+6.47771 from face terms, +0.00058 from the donor correction and
−5.89180 from integration. The signed result was −0.00644%. Margin
split gave −0.00583%. The [time-integrated comparison](integrated/README.md)
subsequently measured smaller errors in accepted transfers for both
methods, with increases in the short recovery window.

## Live evolution versus the earlier projection

The [earlier projections](../../README.md) held trajectories fixed.
Live central pressure MAE fell relative to those estimates on all
six tiles. **Ten of 36 projected comparisons worsened.** Area on
155921 had 0.0000108 more central log entropy error. All three
other-label errors rose for Area on 130363 and 155921 and Margin
on 104729. The largest such pressure increase was 0.00353 percentage
point. Sample times differ by up to 0.00215 and individual cell
centroids along the shock axis differ by up to 0.292 h.

All six REANA cases completed without retries. The first seven steps
and first outer restart on 104729 reproduced both live preflights.
[Replay the measurements](REPRODUCE.md) for all 167 gas steps,
including the 12 after sampling. The [failed reconstructions](../../../../../../README.md),
[six archived discrepancies](../../../../../../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../../../../../../DAMPING.md) remain.
