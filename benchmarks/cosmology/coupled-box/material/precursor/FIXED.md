# Compare the same physical volumes before the fold

This comparison of the [material reference](PROTOCOL.md) with the
[original fixed layers](../../shock-profile/README.md) is diagnostic.
Keep the earlier loss of entropy and the failures to measure the
shock. Test how much the gas profiles differ at recorded boundaries.
The numerical methods use different velocity representations,
forces during a step and thermodynamic updates. Their difference
cannot isolate one of those choices.

## Which states to compare

Use the unpaired integrated spline force at comoving softening 1/16.
Take Drift and limited linear on 16³ and 32³ for both the 192 and
384 clocks. Verify the three historical archive hashes, both
segments and their restarts. The earlier failed 8³ trajectories
have no material partner. There is no matched 64³ fixed history.
Use only a released [precursor stage](PROTOCOL.md#release-order)
and verify its output hashes. Compare the initial states plus the
recorded common boundaries at 48 and, if released, 98 on the 192
clock. On the finer clock use twice the step numbers. No interpolation
in time and no adjustment to match peak densities.

## What survives averaging

The fixed volumes are the N regular slabs of the unit periodic box.
For each intersection of length ℓ with a material layer of uniform
density ρ and pressure P, evaluate its linear velocity at both ends
of the overlap. Write these canonical velocities as qL and qR. The
contributions to the bin are

    M = ρ ℓ
    J = M (qL + qR)/2
    I = P ℓ/(γ − 1)
    T = M (qL² + qL qR + qR²)/6
    S = M log[(P/ρ^γ)/K₀].

Split overlaps at the periodic seam. Sum these integrals and check
their totals before forming density NM, pressure N(γ−1)I, mean
velocity J/M and resolved entropy change S/M in each bin. Retain
T − J²/(2M) separately. Adding that velocity variance to the heat
would change the inferred pressure and entropy.

Report differences as material minus fixed. Use the same density
and log-entropy norms as the [profile replay](../../shock-profile/PROTOCOL.md).
Compare the absolute total momentum differences in units of gas
mass times 0.018, the signed half-box momenta and the absolute
internal energy differences relative to fixed total heat. Include
the initial differences before interpreting the later ones.
Preserve the historical entropy statistics and ordered dark matter
spacing. No discrepancy threshold or new physical qualification
is defined here.

## Execution

Run each Fixed method separately on REANA with fixed.py and
test_fixed.py staged flat. Request one CPU and thread, including
BLAS, OpenMP and Rayon, and 1 GiB. Keep all receipts. After those
controls and the corresponding material stage pass, run the
appropriate reduction here.

~~~sh
python3 -B test_fixed.py Fixed.test_NAME -v
python3 -B fixed.py rows --through 48
python3 -B fixed.py rows --through 98
~~~
