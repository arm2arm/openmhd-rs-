# Gravitational work on the accepted mass transfers

13 December 2026 UTC · M4 and C2 · #13, #14, #15, #66

The [grid experiment](../grid/README.md) isolated a gas residual on the
adaptive path, and a particle residual on the volume contact path. The
following test separates the effects of actual transport, geometry and
the force interpolation before changing any physical update.

## Accepted transfers

Record one signed history per periodic face key over a complete gravity
interval. A positive entry transfers mass, three momenta and total
energy from the canonical left to right owner. Count each committed
post including its geometric correction. Ignore the temporary predictors
of deferred flux. A positive swept volume enlarges the left cell. Sum
in the image chart of the trajectory. The shared-clock control uses the
accepted Heun quadrature and the same corrected sweeps as the fluid.
Return the history only with a successful closing kick. Leave the normal
step and restart format unchanged.

Require the per-cell changes in mass, volume, momentum and energy to
agree with the integrated transfers plus both kicks to 1e−10 in code
units. Reject a missing face, duplicate, wrong image or wrong count.
Check an injected failure of the last kick. Compare audited and ordinary
trajectories, including their checkpoints. Retain the previous independent
magnetic divergence checks, final pressures and normalized budgets.

Repeat the [periodic unit cube](../grid/PLAN.md) at the same G = 1,
γ = 5/3, ideal MHD, binary64, scale factor one, initial 64 Lloyd gas
cells and 64 live particles with four gravity steps of H = 2⁻²⁰.
Keep mixed clocks with edits at 4³, 8³ and 16³ PM resolution. At 8³
add equal gas clocks, no edits, the two signed boosts and the positive
boost restart. Run one process with four Rayon workers, one thread per
BLAS library and 6 GiB per case on nnewl2 and REANA after preflight.
Compare ordinary records to the previous archive, allow 1e−10 absolute
error for physical fields across builds and require a byte-identical
restart within a build. Report the boost responses in the grid frame.

## Product rule for gas

Evaluate the endpoint assignment rows on the **same mean nodal
potential**. Denote the two cell values by e₀ and e₁. Overbars denote
endpoint means. Let Fᵢⱼ be the integrated outgoing face mass including
the motion correction. The gas share of the potential change is

    Σᵢ m̄ᵢ Δeᵢ + Σᵢ<ⱼ Fᵢⱼ (ēⱼ − ēᵢ).

Use the mean of the two face centroids in a continuous periodic chart.
Let c denote a cell centroid and rᵢⱼ the offset from c̄ᵢ to that face.
The first moment of mass motion inferred from this quadrature is

    Dᵢ = m̄ᵢ Δcᵢ + Σⱼ Fᵢⱼ rᵢⱼ.

For the applied accelerations g and actual mechanical work W, report
the signed sum of three terms, all in the translating grid frame.

1. Kick work minus Σᵢ ḡᵢ · Dᵢ.
2. Σᵢ m̄ᵢ (Δeᵢ + ḡᵢ · Δcᵢ), measuring assignment changes relative to
   the work of translating a cell.
3. Σᵢ<ⱼ Fᵢⱼ (ēⱼ − ēᵢ + ḡᵢ · rᵢⱼ − ḡⱼ · rⱼᵢ), measuring the potential
   drop relative to extrapolation by the two endpoint-mean forces.

Require agreement with the earlier gas work residual to 1e−10, including
with the grid translating at the imposed velocity. This decomposition
depends on face quadrature. Its sum does not. As a sensitivity control
also use the midpoint of the two cell centroids on that periodic image.
Do not infer a unique force error from the split.

As a diagnostic only, allocate face work using one potential per shared
face. Test both the mean of the two cell values and the mean of their
linear extrapolations. Include the assignment term in each cell. At
fixed endpoint mass, momentum, magnetic field and volume replace gas
kick work by that allocation in a copy. Measure the pressure and entropy
proxy P/ρ^γ relative to the original local update and to the beginning
of the interval. Require the total allocation to equal minus the gas
potential change within 1e−10. Report losses even if global closure
passes. Do not feed any energy change back into the state.

## Particle check

Use the unboosted archived contact controls and the unboosted adaptive
paths. Compare each particle's actual kick work plus its potential
change, subtracting its own diagonal, to a straight drift through the
mean CIC potential of all other sources. Split at every grid plane and
integrate the gradient along each piece. Verify the line integral
against the endpoint potential difference within 1e−10. Separate the
effect of the gradient from the difference between mean kick work and
drift work. Measure the net impulse defect if the particle force alone
were replaced. Keep the existing reciprocal force and all defaults.
