# Solve the material pressure impulse with the induced nodal motion

Frozen on 30 December 2026 after [the boundary-flux comparison](../RESULTS.md).
The full projection failed both the single-layer thermal floor and
the face-work limit. The less restrictive pressure law failed both
heat and pressure profiles. Preserve every negative result. Do not
execute a trajectory with any altered endpoint. This is a separate
one-step test at every old state in the original six histories.

## Inputs and ordering

* Use the original periodic ideal gas, γ = 5/3, unit area, equal layer
  mass m = 1/N, N = 64, 128 and 256, rates R = 16 and 32, dt = 1/(8NR).
  Keep both sides and both complete successive crossings separately.
  Use double precision. Check the original history digests, measured
  transitions, native balances and native work and profile scores.
* Recompute the implicit strain-velocity solution from each **old**
  archived state with the unchanged Rust collision solver. Require
  agreement with all archived final x, q and thermal energies to
  10⁻¹². Only this independent unmodified solve supplies provisional
  endpoints. The recorded next state and the analytic reference
  serve only comparisons.
* Start the [flux predictor](../PROTOCOL.md) once per side. Take its
  exterior tractions from the provisional solve and retain all positive
  state, entropy, shock flux, overlap and conservation checks. Require
  the previous crossing totals and failure counts for the full
  projection and both pressure trials to reproduce within 10⁻¹²
  absolute or exactly for counts. Track mixed thermal and projected
  work failures separately. The predictor supplies no displacement,
  momentum, heat or kinetic energy to the accepted layer solution.
* On the predicted swept intervals use precisely the existing limited
  pressure proposals. Each requires compression, positive pressure in
  the upstream to postshock bracket, reversible work and a nonincrease
  of both integrated heat and pressure differences from the predicted
  parcel profile. Use the existing Heun mass-flux-weighted thermal
  jump times the swept mass as a requested work W. Carry the proposals
  of both sides in a single periodic solve.

## Native coupled solve

For an active layer recompute the required pressure with trial widths

    P = W/(h₀ − h₁),    x₁ = x₀ + dt (q₀ + q₁)/2.

All other forces use the original strain stencil at the **same**
trial velocities and widths. Include both neighbours when updating
that stencil. Starting with the provisional velocities, solve

    m(δqᵢ₋₁ + 4 δqᵢ + δqᵢ₊₁)/6 = dt (Pᵢ₋₁ − Pᵢ).

Use the original cyclic Cholesky operator. Stop when the largest
velocity change between iterates is at most 5 × 10⁻¹³ within 32
iterations. Require positive finite states and loads throughout.
Reject the proposed set atomically on loss of compression, pressure
bracket or reversible floor, or if the new endpoints fail either
local profile guard against the provisional endpoint. Keep each
reason and use the provisional state for such an interval in time.
No clipping, fitted factor or partial step. A convergence, positivity,
symmetry, conservation or input failure is fatal to the proof.
When no changes are proposed retain the provisional solution.

Use the same pressure in both opposite impulses and the thermal
update I₁ = I₀ − P(h₁−h₀). Do not install a target heat separately.
Recover the positive dissipative pressure from P less the reversible
secant and the original entropy factor. Validate compression-only
dissipation and the material floor in every cell. Apply all original
[native limits](../../../../../../../../coupled-box/material/collision/balance.py),
including local energy error at most 10⁻¹⁴, entropy ratio and its
prediction within 10⁻¹⁰, drift, inertia, momentum and energy to
10⁻¹¹ and reflection to 10⁻¹⁰. Additionally check per-layer
reversible specific energy, entropy loss, shared traction impulses,
work at the new midpoint velocity, layer and global energy changes
and the actual changed impulses to 10⁻¹². Establish each layer's
energy balance using its own consistent linear-element kinetic
energy and the tractions on its endpoints. A single pressure times
the old midpoint velocity is insufficient when velocity also changes.

## Proof and rejection criteria

Before scoring, independently test the cyclic solver on an unchanged
step, a nonzero coupled compression with translations, an inadmissible
request and the previous limiter. Retain the native opposite impulse
and velocity-strain tests. One REANA workflow per independent control
or history, concurrent within stages, one CPU, one thread and 2 GiB.
A prerequisite release build may use four CPUs and 16 GiB. Keep
source, compiler and output digests.

Score the accepted material state with the original analytic reference
and overlap measure. Require strictly lower summed absolute work
error, at least one changed true step, strictly closer half-crossing
kinetic variance **in the native layer itself**, and no increase
above 10⁻¹² absolute in any of density, velocity, heat or pressure
profile errors in every comparison. Keep the predictor variance and
projected failures visible. Check true and other intervals, all four
quarters, changes and rejections, including neighbours. A failure
blocks promotion. Even success here cannot waive earlier projection
failures, authorize live updates or change any solver default.
