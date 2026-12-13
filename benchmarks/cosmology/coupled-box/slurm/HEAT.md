# Thermal energy and spatial averaging

[Recheck the histories](review_heat.py) with
`python3 benchmarks/cosmology/coupled-box/slurm/review_heat.py`.
This reduction uses the stored x-plane means and the verified active
histories. No state is evolved or changed. Its exit code reports
reproducibility. The separate physical verdicts remain in
[the results](../RESULTS.md#active-infall-with-the-integrated-layer-model).

## How much heat is missing?

In the scaled gas variables, each plane has unit area, thickness 1/N,
mass m = ρ/N, momentum m q and energy m q²/2 + p/[N(γ−1)].
Transverse symmetry makes the plane reconstruction possible. Check
the sum against the saved total gas energy at every accepted step
to 10⁻¹⁰ of the initial gas energy. The minimum heat compatible with
nondecreasing entropy for initially uniform K₀ is

$$
Q_{\min}=\frac{K_0}{N(\gamma-1)}\sum_i\rho_i^\gamma,\qquad
K_0=\min_i\frac{p_i(0)}{\rho_i(0)^\gamma}.
$$

Let Q be the summed thermal energy and δ the cumulative signed
total-energy error after subtracting the expansion work. Compare
max(0, Qmin − Q) with the largest absolute cumulative error anywhere
on that history. Charge the entire error to gas heat in a separate
calculation, Q′ = Q − δ. Hold the density field, potential energy and
particle state fixed. Then max(0, Qmin − Q′) divided by gas kinetic
energy above its centre-of-mass motion is a necessary fraction of that
energy that would have to become heat to reach the bound. This neither
determines an admissible local update nor specifies a correction.
A ratio Q/Qmin above one can hide losses in individual cells.

## Compare the same physical volumes

At the initial, early and last common steps, pair adjacent fine planes
and sum their mass, momentum and total energy. Compare with the
aligned coarse cells. Both runs use the same physical softening,
reconstruction and clock. The particle count also changes with N.
Report the absolute difference in plane masses summed over the domain
and divided by total coarse gas mass. Report the RMS difference in q
with weights equal to the average of each pair of matched masses.

Averaging velocities affects the apparent heating. In a combined
cell, the two distinct velocities contribute additional unresolved
energy

$$
Q_{\rm var}=\frac{m_1 m_2}{2(m_1+m_2)}(q_1-q_2)^2.
$$

Check conservation and this identity to 10⁻¹¹. Keep the ratio of
native fine heat to coarse heat separate from the ratio after combining
cells. The increase from combining cells is velocity variance. It
provides no evidence of extra irreversible heating. Neither comparison
establishes a resolved shock or an order of convergence.
