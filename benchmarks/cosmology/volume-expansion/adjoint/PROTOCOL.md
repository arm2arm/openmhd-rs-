# Gravity paired with the motion of the gas volumes

Registered 27 December 2026 UTC for C2 before the calculation. This
is a frozen, instantaneous comparison. It uses saved geometries and
states, with a different and explicitly finite gravitational potential.
There is no evolution, pressure update, change of a trajectory or
qualification of a production solver.

## Question and inputs

In [the assignment replay](../ASSIGNMENT.md), motion of the gas weights
outweighed the signed PM transfer term by a factor of about 11. The
[width change](../SHAPE.md) supplied 56.1% of their signed motion work
in the expanding four-step example. The [magnetic histories](../magnetic/RESULTS.md)
also left a work defect. The earlier [laboratory flux](../../../m4/adaptation/volume/work/flux/PLAN.md)
paired just the central interpolation of momentum density with a
gas–particle cross force. Here we include motion of both faces of
each box, the changing normalization of its average density, and
gas self-gravity. Does the resulting exact power identity come at a
cost in force accuracy?

Authenticate the parent [manifest](../rows/provenance.json) and
[reader](../review.py) by SHA-256, replay all eight histories through
the parent checks and retain these five samples from the 30³ PM cases.

* Static uniform, two steps, boundary 0.
* Static and expanding offset, four steps, boundaries 0 and 4.

Rebuild the periodic boxes from generator plane bisectors in x-fast
ID order. Use the recorded comoving masses, pressures, gas velocities
q = p/m, particle coordinates and q. Unit comoving cube, G = 1,
γ = 5/3 and drift time dτ = dt/a² as [before](../PROTOCOL.md).
Hold a fixed at the sampled value. Report forces and derivatives of
unscaled U, multiplying both powers by a for the gravitational
contribution to the supercomoving energy equation. Explicit expansion
U da/dτ is outside this calculation.

Use both the archived velocity and a separate probe. Add
0.025 sin(2π(cₓ+cᵧ)) to gas qₓ, with c the volume centroid, leaving
particle velocities unchanged. This transverse variation exercises
relative transport even when the arithmetic normal face velocity and
mesh velocity agree on the plane-symmetric flow. Record the sum of
absolute face rates and absolute potential-weighted transfers as well
as signed sums. Do not equate either rate to a saved time-integrated
Riemann flux. Probe and archive results must be distinguishable.

## One reference interaction

Use a finite, continuous, translation-invariant periodic Fourier series.
For all integer vectors l with 0 < max |lᵈ| ≤ 12, set k = 2πl and

    K = −4π exp(−|k|² (1.5/30)²) / |k|²
    Wᵢ = exp(i k·cᵢ) ∏d sinc(kᵈ hᵢᵈ/2)
    M = Σᵢ mᵢ Wᵢ
    U = Σₖ K (|M|² − Σ_points mᵢ²)/2.

Here sinc(x) = sin(x)/x. The widths h are zero for points and zero
in the normal direction for surface averages. Include gas self terms.
Store separately the gas–gas, gas–point and diagonal-free point–point
contributions. Summing one representative of each ± pair doubles K.
The independent physical force on a body is the volume integral of
the field at **fixed shape**, mᵢ Σₖ k K Im(Wᵢ conj M). It requires no
face velocities or mass transport. This smooth force has no CIC
deconvolution, grid phase, spline or short-range component. It does
not reproduce the original TreePM force. Use the same interaction
for every method, including the point reaction.

## Three forces

Use each oriented face i → j once, with area A and normal n. A bar on
a potential denotes the mean over the cell. Φf is the mean over the
common face. The instantaneous normal speed s is the mean of the two
generator-plane speeds. Each plane speed is the volume-weighted mean
of the normal velocities on that plane, as in the zero-Lloyd product
mesh. Let ρᵢ = mᵢ/Vᵢ and ρL be the logarithmic mean of the two densities
(with its equal-value limit). Define

    J = A ρL ((qᵢ+qⱼ)·n/2 − s)
    dmᵢ/dτ = −J,   dmⱼ/dτ = +J          per face
    B = ρᵢ(Φf−Φ̄ᵢ) − ρⱼ(Φf−Φ̄ⱼ)
    Dgas = Σ_faces [(Φ̄ⱼ−Φ̄ᵢ) J + A B s].

The second term differentiates the normalized volume integrals with
fixed masses. It follows by moving the boundary of each cell and
subtracting the derivative of its volume denominator. For gas self
interaction symmetry cancels the 1/2 in U. Add the particle derivative
Ddm = −Σ_points q·Fphysical and set D = Dgas + Ddm. The mass rate is
the reversible logarithmic-mean transport used here as a test field.
It omits numerical mass diffusion and pressure-driven Riemann fluxes.

1. **Physical** uses the direct integrated field for every body.
2. **Laboratory** keeps the two physical self forces. For the cross
   term only use −Σ A (Φ̄ⱼ−Φ̄ᵢ) (ρᵢqᵢ+ρⱼqⱼ)·n/2 as gas power in the
   particle potential. Its transpose reaction deposits −A n (ρᵢ+ρⱼ)/2
   on i and the opposite on j, convolves by K and gathers at points,
   multiplying by the point mass. This is the constant reconstruction
   in [adjoint.rs](../../../../crates/cosmology/src/mesh/volume/adjoint.rs)
   adapted to this kernel.
3. **Moving** uses F = −∂D/∂q at fixed geometry and mass. Scatter
   −A ρL (Φ̄ⱼ−Φ̄ᵢ)n/2 to both cells. Scatter the coefficient
   −A[B−ρL(Φ̄ⱼ−Φ̄ᵢ)] through the transpose of the plane-speed average,
   including its volume weights. Use the full gas and particle
   potentials for gas and retain the physical particle force.

Compare signed a(Σ q·F + D) separately for each interaction and total.
Record net force, gas and particle powers, signed mass and shape rates,
absolute sums, gas/particle maximum acceleration differences and
mass-weighted acceleration RMS against the physical force. Report
relative RMS where the reference is resolved. Preserve disagreements.
An exact identity can coexist with a poor spatial force approximation.

## Checks and boundaries of interpretation

Independently differentiate each U by symmetric displacements of the
planes and points and linear mass changes at the frozen rates. Compare
the Richardson combination (4 D(h/2) − D(h))/3, h = 2⁻¹⁰ in τ, to D.
These are virtual displacements, with no fluid or force step. Check
the laboratory gas identity, moving power, net momentum rate of all
three methods, and invariance under the common velocity addition
(1/8, −1/4, 1/16). For the moving force check that a hypothetical
impulse a 2⁻¹² F with the exact kinetic energy difference as work
leaves pressure and log(P/ρ^γ) unchanged locally. This last algebra
tests a source at fixed volume and mass. It says nothing about entropy
transport through moving faces. No deficit is added to thermal energy.

Use absolute 2 × 10⁻¹¹ for the independent directional derivative
and 10⁻¹² for algebraic identities in box units. Suppress relative
force ratios when the physical RMS is ≤ 10⁻¹². Require active probe
transport and finite values. These are arithmetic checks. No bound
on the force discrepancy or physical acceptance decision is set.
A skew Voronoi face would additionally need the surface moment of
Φ times the spatially varying normal speed. The plane result does not
test that case, changes of topology, shocks or magnetic transport.

Run every method separately on REANA with one CPU, one thread and
1 GiB, staging only adjoint.py and test_adjoint.py. After these pass,
replay the stored parent data here with the standard library, Python
3.9 or newer.

```sh
python3 -B test_adjoint.py Adjoint.test_NAME -v
python3 -B adjoint.py ../rows
```
