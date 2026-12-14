# Which modes appear when the force grid doubles?

14 December 2026 UTC · [Plan](PLAN.md) · [Prediction](sampling.py) · [Independent check](test_sampling.py)

The [earlier static comparison](../README.md#a-separate-check-on-the-moving-faces)
assumed a smooth cosine density sampled at every force node. Here the
same 8³ particles supply both force grids. On the 16³ grid only even
nodes carry mass at the initial instant. This matters even in a
perfectly regular particle lattice.

## Prediction at the initial instant

In each direction the fine nodal density contains a factor
1 + (−1)ʲ. Thus the original Fourier coefficients at kₓ = 0, ±1
have copies translated by every nonzero corner of {0, 8}³. Fold
frequencies modulo 16. The Poisson potential of each nonzero mode
is the density coefficient multiplied by −1/(π |k|²) in the unit
cube with G = 1. Summing the powers of the extra modes gives
**17.6928% relative RMS potential error** against the analytic
cosine sampled at sixteen nodes. This compares nodal potentials
before gathering either force. The corresponding contribution
on the 8³ grid is zero.

For planes normal to x the transverse Nyquist factors integrate to
zero. Both gas grids span an even number of fine force intervals in
y and z. The pure longitudinal Nyquist term is constant on gas
boundaries and cancels in the sum of density jumps. The remaining
copy is a cosine with kₓ = 7 and amplitude 1/49 of the fundamental
potential. It agrees in phase with the fundamental at every gas
boundary but differs inside the cells.

Write n for the number of gas cells along x, m for the force nodes,
w = m/n, and θ = 2πk/m. For a cosine with unit value at the
boundary the mean of the two neighboring gas-cell averages is

    C(k) = [1/2 + Σⱼ₌₁…w−1 cos(jθ) + cos(wθ)/2] / w.

This trapezoid sum integrates the piecewise linear CIC interpolant
exactly. For the linear trial multiply C by 1 + sin²(πk/n).
With s = sin(π/n)/(π/n), the initial motion term per unit time is
(1/8) × 0.12 × 0.25 × s² times the sum of (1 − C(k))/k² for k = 1
and, only on the fine force grid, k = 7.

| Gas side | Force side | Smooth k = 1 | Additional k = 7 | Particle source |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 8 | +287.762 | 0 | +287.762 |
| 4 | 16 | +174.396 | +64.347 | +238.743 |
| 8 | 8 | +76.375 | 0 | +76.375 |
| 8 | 16 | −67.185 | +75.606 | +8.422 |

The table shows the linear reconstruction at translation speed 1/8.
Rates are in 10⁻⁶ code energy units per unit time. For stationary
generators this term vanishes. The small positive final entry is
the difference of two larger terms of opposite sign. It cannot
establish an improvement in the force or energy accuracy.

REANA checked these predictions against direct CIC deposition, an
independent Fourier calculation and slab integration to 1e−12
absolute error. Substituting the smooth rate for the sampled rate
failed as intended. This prediction concerns the initial alignment
only. Subsequent particle displacements change the assignment.
