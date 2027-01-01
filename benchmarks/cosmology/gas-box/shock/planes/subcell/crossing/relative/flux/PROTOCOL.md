# A moving shock driven only by the two measured exterior tractions

Frozen on 30 December 2026 after the [moving-boundary comparison](../RESULTS.md).
The refitted solution recovered most of the sharp velocity variance but
violated material entropy and native impulse work. Keep every failure
and all thresholds. This is a separate, isolated boundary-value test
on the same six archived gas collisions. No live solver change.

## Fixed inputs and measured boundaries

Use the [same double-precision histories, equations of state and time
windows](../PROTOCOL.md). Repeat the prior observer digest, native
balance and score checks. Initialize the original ten-layer jump
**once** in the first frame on each side. Do not initialize again
at the second crossing. All later updates take only the two measured
boundary velocities and tractions, dt and the previous model state.
Do not reset an interior quantity to a later measurement.

Orient velocity u inwards. Across an equal-mass linear element of mass
m, with native work pressure P, the inner and outer edge tractions are

    Pᵢ = P − m(2 Δuᵢ + Δuₒ)/(6 dt)
    Pₒ = P + m(Δuᵢ + 2 Δuₒ)/(6 dt).

This is the consistent mass matrix on the two velocity increments.
Use the traction from the neighbouring element **outside** the patch
and the native midpoint velocity on that edge. Compare the equivalent
inside evaluation in impulse and energy units. The sum of patch
volume, momentum and energy changes must match

    dt (uL−uR, pR−pL, pR uR−pL uL)

within 1e−12 absolute. L is the inner edge, R the outer. The same
condition holds for the new model. The pressure reconstruction uses
the recorded strain stencil including immediate neighbours.

## Two finite volumes with one moving mass face

Store mass M, physical width H, inward momentum J and total energy E
for each gas component. Recover V = H/M, u = J/M, e = E/M − u²/2,
p = (γ−1)e/V, γ = 5/3. Use a compressive ideal-gas Riemann shock
running into U. With fᵢ(p) the velocity change on the usual ideal-gas
shock or isentropic rarefaction branch, solve

    fᴅ(p*) + fᵤ(p*) = uᵤ−uᴅ
    j² = [(γ+1)p* + (γ−1)pᵤ]/(2 Vᵤ).

Use the positive mass speed and require p* > pᵤ. Upstream and
postshock states must agree to 1e−12 in the shared moving-face flux

    F = (j, j V − u, j u + p, j(e+u²/2) + p u).

Add F to D and subtract it from U. Add the measured boundary rates
(0, uL, −pL, −pL uL) to D and (0, −uR, pR, pR uR) to U. Use
explicit trapezoidal integration with the measured boundary rates
fixed over this step. Require positive mass, volume, pressure and
heat in both stages. Recover the relative kinetic energy directly
from the two momenta. Check its decomposition with bulk kinetic
energy and thermal energies against Eᴅ + Eᵤ.

Each downstream parcel retains its own K = p V^γ while sharing the
component pressure and velocity. Store in material order (mass,
K^(1/γ)). At the new pressure p, all parcel volumes must sum to Hᴅ.
The newly swept parcel receives the remaining entropy coefficient

    K_new^(1/γ) = [Hᴅ pᴅ^(1/γ) − Σold mₖ Kₖ^(1/γ)] / ΔMᴅ.

Require a positive coefficient. Compare the new parcel entropy with
the old upstream entropy and the Riemann jump. Retain the upstream
component K obtained from its own conserved energy. Report changes of
both component averages and of the persistent and swept parcels.
Require no persistent or swept entropy decrease above 1e−12. No energy
floor or adjustment from the reference. Reintegrate parcels into the
original equal-mass layers by overlap. Check volume, momentum, heat,
variance and total energy closure at 1e−12. Record the mixed-layer
reversible floor and the [original pressure-only remap work test](../PROTOCOL.md)
unchanged. The explicit moving-face energy transport adds a diagnostic
of how much energy passes with swept mass. It cannot waive those tests.

## Candidate pressure and controls

For each predicted crossing test the previous guarded pressure law
using the Heun mass flux and flux-weighted postshock minus upstream
heat per mass. Use the stage mean upstream and shock pressures for
the bracket. Require contraction, positive pressure, the original
mixed-state thermal floor and opposite impulses with a midpoint work
residual ≤ 1e−12. Also test a monotone version. Accept the whole
guarded change only when it does not raise either of the integrated
absolute heat and pressure differences from the *predicted parcel
profile* on that interval. Otherwise retain native work. No exact
profile or future frame enters this limiter. Test both separately.

Before the histories, run independent controls of the manufactured
sharp trajectory, uniform boosts, a perturbed Riemann problem and
invalid states, a boundary impulse and energy inventory, and the
profile limiter including reversed corrections. Use concurrent
independent REANA workflows with one CPU, one thread and 2 GiB each.

Use the same two intervals, two sides, three sizes and two clocks.
Report every work error over full crossings, quarters, the true
interval and elsewhere. Compare all four spatial profiles and the
half-crossing variance with the original references. Retain the
previous strict tests including a closer midpoint variance, all
entropy and conserved-moment checks, lower summed absolute work
error and no absolute profile error increase above 1e−12 in every
comparison. Require at least one corrected true step in each pressure
trial. Both trial outcomes remain visible. Any unresolved discrepancy
in the underlying representation blocks live feedback, regardless
of a pressure-only result. Stop at these isolated tests.
