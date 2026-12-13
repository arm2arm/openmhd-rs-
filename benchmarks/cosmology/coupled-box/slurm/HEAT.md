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

## Identify the local loss

[Reconstruct the work](review_local.py) with
`python3 benchmarks/cosmology/coupled-box/slurm/review_local.py`.
This second reduction uses the archived masses, momenta and positions.
It evaluates the layer potential independently of the Rust real-space
integrals. Sum paired positive and negative modes in the unit periodic
box, omit the mean, and apply −1/(π k²) to each mass coefficient for
G = 1. Each finite gas layer contributes sin(π k/N)/(π k/N) as a
source or target. A particle layer and an interface are points in x.
The multiplier for spline smoothing is the integral of
sin(2π k r)/(2π k r) over the normalized radial shell masses. Use
128 Gauss–Legendre nodes on each of the two polynomial pieces of the
[spline](../../../../crates/cosmology/examples/sheet-force.rs). Compare
256 with 512 positive modes.

Measure the rightward mass J at each face from cumulative changes of
mass to its left. Reflection fixes zero net transport at the periodic
seam and the central face. For one cell, let Fₗ, Fᵣ and V be the
endpoint averages of a times the potential on the left face, right
face and gas volume. The measured gas work splits exactly into

$$
W = \tfrac12(J_l+J_r)(F_l-F_r)
   +(J_l-J_r)\left[\tfrac12(F_l+F_r)-V\right].
$$

The first term uses the mean transported mass and the potential drop
across the cell. The second measures the difference between the average
face potential and the volume average. Recover the kinetic energy change
of the two gravity kicks from the initial and final gas velocities and
the volume acceleration N times the face potential drop at each
endpoint, using the original kick durations. Subtract that kinetic
energy change from W to get the gravity contribution to thermal energy.
Convert to K with N(γ−1)/ρ^γ at the new density. Subtract this change
before recovering the contribution of the fluid step, which includes
advection. Cumulative sums follow a fixed spatial plane, not a fluid
parcel. These diagnostics cannot predict a changed trajectory.

Check the recorded potential energy, face work, transported mass,
symmetry, recombined K and the work split to 10⁻¹⁰ in their recorded
units. Require a change below 10⁻⁷ in every cumulative contribution
under mode doubling. These are consistency checks on saved data only.
