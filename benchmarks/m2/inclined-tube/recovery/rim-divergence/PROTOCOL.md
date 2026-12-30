# Where does the extra RMS divergence occur?

Frozen 30 December 2026 UTC at `e3e348914`, after observing the
[box RMS differences](../rim-coupled/README.md) but before
examining regional differences. This is a descriptive replay for
issue #9. Keep the prior limits, controls and observed failures.
No new states, fits, thresholds for physical agreement or changes
to face selection.

## Observations

Compare the two coupled paths that start at tick 11 with the
same Local field and conserved gas. Use all saved endpoint cells
at ticks 12 and 13 on N = 16 and 32. The only two rules are Local
everywhere and Local only on the rim. Use all three original
signed operators in the stored order. Verify the compressed
archives and individual frames by SHA-256, native step numbers,
cell count, both copies of the operators and original box RMS
for each rule. Require the initial paired states to be identical.

Classify cell centers relative to the advected axis at the
beginning of each common interval, the time used to classify face
centroids in the applied rule. Repeat with the axis evaluated at
the endpoint as a sensitivity check. The original periodic bins
are axis [0,1/16), interior [1/16,0.2375), rim [0.2375,0.3625)
and exterior [0.3625,∞). Use the same whole-grid denominator
for every term. Check each assignment by independent integer
squared distances on the two dyadic grids. Count any changes
of membership. This locates divergence in cells. A face's
two neighboring cells can occupy different bins.

## Signed sum and closure

Write L and R for the stored divergences on Local and the rim
rule, δ = R − L and C = 2N³. Measure Δ = Σ(R² − L²)/C.
For each region accumulate the two terms Σ2Lδ/C and Σδ²/C.
Use integers after exact common power-of-two scaling of the
saved binary64 values. Require exact equality to the separate
whole-array sums of squares before restoring units. Also
reproduce the saved floating-point RMS values in their original
order. Report the difference from subtracting the two rounded
RMS squares and the change in RMS itself.

Report all signed contributions as shares of Δ when nonzero,
including any negative shares or cancellation above 100%. Compare
rim with the complement and record which is larger, including
ties. The original RMS has no division by the changing magnetic
energy or local field magnitude. Record grid and regional counts
to distinguish whole-grid weights from per-region averages.
The two endpoint clocks are separate observations. Do not assign
causality to a cell group using this decomposition.

## Replay order

First run independent REANA controls of signed closure with
cancellation and of radial membership. After both pass, run one
archival reduction per grid concurrently, one CPU, one thread
and 3 GiB apiece, command timeout 300 seconds. Stop on any
failure and preserve the failed observation. Recover any missing
transfers under the original workflow IDs.
