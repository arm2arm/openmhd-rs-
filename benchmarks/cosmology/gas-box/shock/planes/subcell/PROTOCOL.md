# Can an unresolved jump be reconstructed inside a single gas layer?

Frozen on 30 December 2026 after the [inertia control](../inertia/RESULTS.md)
missed the radius and total heat at a = 1.20. No change to a previous
diagnostic or bound. This is a read-only test of the available moments.
No reference is used in the estimator. Do not feed it into a live step
or run any new expanding case in this study.

## Conservative split of an observed state

Use mass coordinates, binary64 and γ = 5/3. Take three neighbouring
equal-mass intervals, downstream D, centre C and upstream U ordered
outwards from the symmetry plane. Use specific volume V, inward
velocity u, internal energy per mass e, and p = (γ−1)e/V. The pressure
must drop strictly through C by a factor at least two across the
stencil, volumes must increase strictly, velocities must rise with
uU > uD and uC bracketed, and eD > eU. Otherwise keep a single state.
No selection by known front position. For a compressive jump set

    f = (VU − VC) / (VU − VD)
    e'j = ej eC / (f eD + (1−f) eU), j = D,U.

Keep the bounding specific volumes. Use f of the mass in D and 1−f
in U. If either fraction ≤ 1e-12, keep the parent. Let k be the
available kinetic variance energy **per mass**. Limit the speed
difference to the minimum of

    uU−uD, (uC−uD)/(1−f), (uU−uC)/f, sqrt(2 k / (f(1−f))).

Set the two velocities to uC − (1−f) Δu and uC + f Δu. Keep any
unused k as unresolved kinetic energy. Never charge it to heat.
Reconstruct gas pressure from each piece's e and V. Require positive
pressure and volumes, nonnegative kinetic energy through roundoff,
and closure of mass fractions, volume, momentum, heat, kinetic and
total specific energy to 1e-12 absolute. This does not propose a
new discrete kinetic energy for the historical trajectories.

## Independent observation

Use the [replayed states](../sampling/provenance.json) at 2048 and
4096 layers, each at a = 1.20, 1.35 and 1.50. Check each checksum
and the stored rounded profile on its own resolution. The denominator
for front measurements remains the original 4096-layer profile.
On each side separately split the crossing 64-layer interval at
the **native** half-peak mass location. Integrate both parts by
fractional overlap in mass with the recorded constant fine states.
Report volume, mass, momentum, internal energy and kinetic variance
within each part. Require both parts together to recover the
one-interval sums to 1e-12. Decompose the variance into variation
within each part and the bulk difference between them.

Compare the local estimate of f with that independent split. In a
first diagnostic supply the exact coarse **primal** means and
variance. In the observable version use the velocity means of the
bounding dual intervals and the kinetic variance of a linear
velocity k = (uR−uL)²/24, with the same coarse widths and heat.
Report both estimates, the available energy and the energy needed
for the full inferred jump. Do not infer latent energy from the
reference for the observable version. This is a test of resolution,
without changing the historical position or jump tests.

## Isolated shock and decision

Use the [six verified gas collisions](../../../../coupled-box/material/collision/strain/velocity/RESULTS.md).
The upstream state has ρ = 1, p = 3/5 and inward u = 9/8. The two
shocks move out at 7/8. The gas behind them has ρ = 16/7, p = 57/20
and u = 0. Check the four ideal-gas relations for mass, momentum,
energy flux and entropy increase first. In unit-area mass coordinates
the downstream fraction of interval i from the plane at t is
clamp(2Nt−i,0,1). Its exact specific work in a step is the change
in this fraction times eD−eU. For a complete crossing the energy
jump equals (pD+pU)(VU−VD)/2.

Use N = 64, 128 and 256 at rates 16 and 32. Require the registered
input hashes, all original [balance checks](../../../../coupled-box/material/collision/balance.py)
and 33 complete pairs per run. Score each side separately on the
32 positive saved times j/256, j = 1…32. Include the whole inner
5/16 of the unit mass on each side, safely inside the undisturbed
domain. Sum absolute error integrated in material mass, splitting
at every true and reconstructed edge. Report density, velocity,
pressure and specific heat errors of the parent and of the observable
split. This material comparison is additional to the original
Eulerian errors. Use the actual nearest neighbours. Keep the
innermost cell unchanged where an inner neighbour is unavailable.

On each of the 32 steps ending at those times, form the same split
from the midpoint volumes, mean specific thermal energies and
midpoint nodal velocities. Where the central layer contracts,
the split is supported, its downstream entropy proxy pV^γ is
at least its upstream value and the resulting heat exceeds or
equals reversible compression, try P* = (p'D+p'U)/2. Else use
the original pressure work. Record every fallback. Apply the
pressure difference only in the audit. It gives opposite trial
impulses ±dt δP and heat −δP Δwidth. Require the residual of these
three changes against the measured midpoint velocities ≤1e-12 in
absolute energy. This is a fixed-path work check. It cannot certify
the dynamics or finite-step kinetic energy after feedback.

Require four independent controls before the observations and
collisions. Check the exact jump fluxes, exact sharp splits and
work at fractions 1/8, 1/4, 1/2, 3/4, 7/8 with translations,
absent jumps and insufficient variance, and splitting/recombining
manufactured fine masses at fractional boundaries. Run all controls
and then all twelve independent cases in separate concurrent REANA
workflows, one CPU, one thread and 2 GiB each. Preserve all failures.

Advance only if all closure and consistency checks pass, the observable
split is supported at every 4096-layer crossing on both sides, and
**each** isolated history on **both** sides has at least one corrected
true crossing, strictly lower summed absolute work error and no
increase beyond 1e-12 in any of the four integrated profile errors.
Show the pressure changes on cells away from the true crossing too.
A failed condition blocks feedback. Even a pass is a reason for a
separate registered isolated live test only. Do not change any C2 gate.
