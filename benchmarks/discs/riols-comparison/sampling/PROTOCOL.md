# How representative is the last dust picture?

This retrospective comparison fixes the reduction before calculating the
new window statistics. The [published local analysis](../README.md), the
[profile protocol](../profiles/PROTOCOL.md), the last centroid heights and
the layer table were already known. There is no new acceptance limit.

## Matched samples

Use the [original windows](../../dust-layers/PROTOCOL.md). Take E, F, D
and G at Ωt = 100–200 and D and W at 50–100. The first four boxes are
20 × 20 × 6, W is 40 × 40 × 6, and all have β = 10. Heights are in units
of the initial isothermal scale height. Verify the parent SHA-256 inventory
and its compressed inputs before reading. Retain the last of consecutive
restart duplicates with identical physical records, ignoring only elapsed
wall time. Require complete histories from 0 through 200 (W through 100)
at 0.1 spacing and the original six layer rows. Pin the [history writer](../../../../crates/galaxy-sim/examples/disc.rs),
[layer reducer](../../dust-layers/layers.py), [map builder](../../../../paper/final/figures/make_layers.py)
and [raw maps](../../../../paper/final/data/dust-sides.npz).

At each time the history records gas and dust column masses Σ and
mass-weighted centroid RMS distances h from z = 0. For each species on a
set S of simultaneous rows use

    H(S)² = ∑(Σ h²) / ∑Σ
    R(S) = H_d(S) / H_g(S).

This combines second moments before taking the square root. Also report
the arithmetic mean, population standard deviation and range of the
instantaneous h_d/h_g, since a mean of ratios can differ from R. Include
both endpoints with equal weight to match the arithmetic picture average
in layers.py. This is a finite-sample comparison, not a time integral.
Use the final row, all rows (1001 or 501), and the actual picture times
every 2 (51 or 26). Split the dense series into two equal-duration halves
including the midpoint in each. Report second minus first. Serially
correlated samples and a single split do not establish stationarity.

## Contrasts

For both H and R decompose the signed endpoint minus tabulated layer
difference into endpoint minus dense, dense minus picture cadence, and
picture cadence minus the layer table. The first measures endpoint
selection, the second temporal sampling. The last compares identical
timestamps with different spatial estimators. It includes the effect of
cube spreading, walls, 0.1 bins and rounding of the archived inputs.
Centroid heights are printed to five decimal places, layer results to
six significant digits and the original pictures used binary32 fields.
Use the printed ratio column directly. Report W relative to D at 50–100
for each estimator. Retain the original failed width and W energy checks,
and G's unresolved upper limit. No run measures numerical convergence here.

For E, F, D and G at 200, reconstruct the dust map's column, RMS and
first crossings independently under the [profile convention](../profiles/PROTOCOL.md)
on the native 60 height bins. Enforce the existing 10⁻⁶ relative column
check. Compare map RMS to simultaneous centroid dust RMS and the mean
crossing distance to both dust RMS measures. Keep missing crossings null.
The map time comes from the builder. A projected dust crossing and a
centroid RMS gas height cannot supply the simultaneous Gaussian gas fit.
Leave the paired Eq. 23 ratio and Eq. 25 dust velocity covariance null.
The historical pictures store only gas velocity. The separate short flux
controls do not sample these turbulent windows.

## Reproduction

Run `python3 -B sampling.py` here for JSON on stdout. An invalid archive
returns status 2. Use Python 3.9+ and the standard library. For each
synthetic control stage only sampling.py and test_sampling.py on REANA
with one CPU, one thread and 1 GiB and run
`python3 -B test_sampling.py Sampling.test_NAME -v`.
