# Where the first fluid step loses entropy

All twelve [paired-impulse cases](../paired-impulse/RESULTS.md) still
fail the original local entropy bound. The closing kick leaves almost
no heat. Two effects remain in the fluid step.

* In the limited-linear runs the worst plane touches the periodic seam.
  The gas there expands. Even the exact **initial** flux of a smooth
  isentropic flow gives a negative rate for the unresolved kinetic
  energy in that plane. The stored initial energy has no reserve for
  this change. Most of the measured drop in the cell entropy proxy has
  this scale and sign. The same explanation fits the 8³ Drift minimum.
* At 16³ and 32³ the worst Drift planes are closer to the centre.
  The measured conservative transport departs from the smooth initial
  fluxes by enough to account for 88% and 89% of the respective drops.
  A change in the momentum term more than offsets the changes in energy
  and mass. These differences survive time refinement.

The measurements below are from the first update of the 384-interval
clock. The four contributions sum to the signed change K/K₀ − 1 at the
minimum, up to rounding. Plane indices start at zero. Reflection gives
the same minimum on the other half of the box.

| Reconstruction | N | Plane | Velocity variance | Density convexity | Transport difference | Finite-step terms | Measured change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 1 | −1.1420e−4 | −2.5431e−6 | −4.7894e−6 | +4.8272e−6 | −1.1670e−4 |
| Drift | 16 | 6 | −1.0336e−4 | +2.8240e−5 | −5.8024e−4 | −6.1486e−6 | −6.6151e−4 |
| Drift | 32 | 13 | −3.3392e−5 | +1.3290e−5 | −2.1388e−4 | −7.5471e−6 | −2.4153e−4 |
| Limited linear | 8 | 0 | −2.9337e−4 | −2.3880e−7 | +3.2763e−5 | −2.6261e−7 | −2.6110e−4 |
| Limited linear | 16 | 0 | −7.8657e−5 | −1.4294e−8 | +4.4666e−6 | −3.7329e−7 | −7.4578e−5 |
| Limited linear | 32 | 0 | −1.9994e−5 | −8.8389e−10 | +1.0365e−6 | −4.4459e−7 | −1.9403e−5 |

The 16³ Drift transport difference has mass, momentum and energy terms
+2.571e−4, −1.323e−3 and +4.854e−4. At 32³ they are +6.135e−5,
−5.308e−4 and +2.556e−4. These individual terms use the box frame and
must be considered together. They measure **net flux differences across
a plane**, without identifying a particular face, limiter or Riemann
branch.

The ratio of fine to coarse change per unit drift time at the worst
plane ranges from 0.9896 to 0.9976. The transport difference includes
the finite-time departure from the instantaneous smooth reference.
As a sensitivity check, fit its two recorded values to c₁ Δτ + c₂ Δτ².
For Drift at 16³ and 32³, c₁ times the fine duration gives −5.849e−4
and −2.191e−4. The two samples suggest a leading spatial discrepancy.
They cannot establish a convergence order.

## Reproduce the reduction

From the repository root, with NumPy installed, run

```sh
python3 -B benchmarks/cosmology/coupled-box/entropy-projection/reduce.py
```

[The reader](reduce.py) checks the [paired CSV hashes](../paired-impulse/rows/provenance.json),
replays the original [paired checks](../paired-impulse/check.py) and
reads only the first two rows of the corresponding unmodified histories.
It uses the independent [Fourier layer potential](../slurm/HEAT.md#identify-the-local-loss)
to recover the opening and closing velocities from the unmodified run.
The net fluid energy increment equals the unmodified total change less
the face work. The original and paired runs have the same fluid step.
These operations reconstruct its mass, momentum and energy changes
without taking another step. A successful replay verifies the accounting.
It retains all twelve failed physical verdicts.

All calculations use the [original crossing units and conditions](../CROSSING.md),
γ = 5/3, comoving plane volume V = 1/N and binary64 arithmetic. Write
m, q and p for the initial plane mass, mass-weighted canonical velocity
and pressure. Let U = Vp/(γ−1), h = γU/m and K = p/(m/V)^γ.
The [initializer](../../../../crates/cosmology/examples/coupled/crossing.rs)
integrates mass and momentum in the uniform mass label u. It sets
p = K₀(m/V)^γ and E = U + m q²/2. For the smooth initial profile,

    x(u) = u + D sin(2πu)/(2π),     D = 0.25/0.4,
    v(u) = √0.25 (x(u) − u),        ρ(u) = ρmean / (dx/du),
    P(u) = K₀ ρ(u)^γ.

The smooth cell energy exceeds E by two positive integrals,

    S = ∫ ρ (v−q)²/2 dx,           C = ∫ P/(γ−1) dx − U.

For example, at the limited-linear minimum S/U is 10.83%, 2.82% and
0.711% for N = 8, 16 and 32. The numerical initialization deliberately
sets the energy from the plane averages. It does not contain S or C.
A change in either integral may therefore appear in the inferred heat
even when the continuum entropy of each parcel is constant.

Evaluate the instantaneous smooth Euler flux of mass, momentum and
energy at both edges. Let M′, J′ and E′ denote left minus right flux.
The tangent to energy above the adiabatic minimum is

    T = E′ − q J′ + (q²/2 − h) M′ = S′ + C′.

For C′, take the left minus right internal energy flux Pv/(γ−1),
subtract ∫P dv and subtract h M′. For S′, take the left minus right
kinetic energy flux including pressure work, v(ρv²/2 + P), add ∫P dv
and subtract q J′ − q² M′/2. The pressure work cancels. Calculate
both integrals directly in u. The first two table contributions are
S′ Δτ/U and C′ Δτ/U. This is a derivative of the **energy excess**
about the smooth initial profile, scaled by the stored plane heat.
It is neither the entropy derivative of a gas parcel nor a prediction
of an evolved continuum state.

For the transport column replace the three flux-derived changes in
T Δτ by the measured hydro increments Δm, ΔJ, ΔE, subtract T Δτ and
divide by U. For the exact finite-step balance let qₐ and qᵦ be the
velocities just before and after the fluid step, m₁ the final mass
and r = (m₁/m)^γ. Add the opening velocity adjustment and subtract
the two convex remainders,

    (qₐ−q) [(qₐ+q) Δm/2 − ΔJ] / U
      − m₁ (qᵦ−qₐ)²/(2U) − [r−1−γ Δm/m].

Divide the resulting sum by r to get ΔK/K₀. The last table contribution
includes this change in normalization. Across every plane and both
clocks the maximum discrepancy from the paired measurement was below
8.0e−13. Doubling the potential from 256 to 512 positive modes changed
the individual terms by less than 8e−15. Increasing the label quadrature
from 16 to 32 Gauss–Legendre nodes changed the reference quantities by
less than 6e−16.

A discriminating follow-up would compare the **initial** reconstructed
mass, momentum and energy fluxes at both faces of Drift planes 6 and 13
with these smooth values. It should also track advected entropy separately
from heat inferred by subtracting resolved kinetic energy. This analysis
does not modify the solver, lower the entropy bound, establish cooling
of individual parcels or justify continuing to the fold.
