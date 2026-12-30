# Separate field evolution from nonlinear diagnostics

Supplement registered after the arithmetic reader controls and before
collecting any [magnetic-trace trajectory](PROTOCOL.md). Keep the
original comparison and its four outcomes unchanged. Reuse the same
saved fields at t = 1/16. No additional evolutions or fitted parameters.

Both observables are nonlinear, including the mean absolute value of
the axial field. Even a perfectly additive change in B need not yield
additive scalar changes. Form a diagnostic field S by adding the Mean
and Jump fields and subtracting Drift at each cell. For each observable
Q, split the registered interaction into two terms.

1. Field evolution contributes Q(Both) − Q(S).
2. The nonlinear measurement contributes Q(S) − Q(Mean) − Q(Jump)
   + Q(Drift).

Report both signed contributions, the RMS field difference between
Both and S normalized to the initial RMS, and the same RMS measure
for each single change relative to Drift. S is an arithmetic
construction and has no status as a fifth trajectory. Verify exact
hashes, grid, frame order and the full reference fields from all three
pairs. Recompute the four registered endpoint diagnostics and both
interactions to 10⁻¹¹ absolute in normalized units or fail.

Run positive and negative reader tests and then each independent
grid reduction separately on REANA at one CPU and 3 GiB apiece.
Use one harness and ancillary library thread throughout.
