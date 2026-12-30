# Carry relative velocity and a moving material boundary through two crossings

Frozen on 30 December 2026 after the [full crossing study](../RESULTS.md).
The native linear velocity at mid-crossing contained 14.54–15.01% of
the sharp kinetic variance. The material trial failed work in all 24
comparisons. Neither those limits nor those failures change.

This is a read-only replay on the [six dense histories](../rows/cases.json).
Use the original periodic, isolated, unit-area gas collision with equal
masses m = 1/N, γ = 5/3, double precision, N = 64, 128 and 256, R = 16
and 32 and dt = 1/(8NR). Require the archived compressed and raw
observer hashes, all native frames and transitions and the original
balance checks. Reproduce the per-window native work and four profile
error totals to 1e−12 from the dense frames. No new evolution, feedback,
magnetic field, expansion, parameter fit, tuning or change of defaults.

## Conservative patch

Use the original inner 5/16 mass on each side. Orient u inward and index
outwards from the symmetry plane. At the first frame locate the largest
outward pressure drop pᵢ−pᵢ₊₁ among faces supporting five layers on
each side. Use the first in case of a tie. Fix this patch of ten
intervals for the entire history. Use the average specific volume
of the first two layers as the initial downstream value, and that of
the last two as the upstream value at each frame. Require compression
in the flank volumes and velocities and a pressure drop by at least
two across the initial flank means. No reference speed, location,
jump or crossing phase may enter the fit.

Let f be the downstream mass fraction in the patch. Initially use
f = (Vᵤ − V̄)/(Vᵤ − Vᴅ), where V̄ is the patch mean volume per mass.
Compute the observed mean momentum per mass ū and mean total specific
energy Ē with the original piecewise-linear kinetic energy, including
the variance within each layer. The two constant states obey

    r = pᴅ / pᵤ = [(γ+1)Vᵤ − (γ−1)Vᴅ] / [(γ+1)Vᴅ − (γ−1)Vᵤ]
    j² = (pᴅ − pᵤ)/(Vᵤ − Vᴅ)
    w = uᵤ − uᴅ = j(Vᵤ − Vᴅ)
    uᴅ = ū − (1−f)w        uᵤ = ū + fw
    Ē − ū²/2 = [f r Vᴅ + (1−f)Vᵤ] pᵤ/(γ−1) + f(1−f)w²/2.

Use the positive solution. The last equation is linear in pᵤ. Recover
e = pV/(γ−1) in each state. Advance the same material boundary by
f₁ = f₀ + j₀ dt/(10m). Keep the upstream volume observation and infer
Vᴅ = [V̄ − (1−f)Vᵤ]/f on later frames. Recover velocities and pressures
from the new observed conserved moments. Never reset f to the reference
or a newly detected front.

Require 0 < f < 1, positive heat, volume and pressure, the compressive
shock branch, increased parcel entropy across the jump, and closure
within 1e−12 of the three shock relations and all patch moments. Record
kinetic change and heat change separately. The total must close. For a
layer with downstream fraction g, retain g(1−g)w²/2 as kinetic energy
per mass. No change in the energy of the parent patch is allowed.

## Three distinct measurements

1. **Conservative representation.** Integrate both constant states by
   material overlap in each layer. Use original states elsewhere. Measure
   the profile and actual signed heat increments of this representation.
   For volume, momentum and total energy, accumulate the differences
   from the native layer integrals from the inner edge. Prefix sums
   define internal face transfers, equal and opposite in the two
   neighbours and zero to 1e−12 on the outer edge. On every step check
   the difference of these transfers between the two frames. Report
   the largest absolute mismatch δE − u_face δI at the measured native
   midpoint face velocity and the largest volume transfer. Require the
   work mismatch ≤ 1e−12 before considering any pressure implementation.
   Count violations of the mixed layer reversible floor and decreases
   of parcel entropy on persistent and crossing mass. Require no losses
   beyond 1e−12 for the representation. A conservative remap alone does
   not meet these thermodynamic and face-work tests.

2. **Frozen jump transport.** For a diagnostic propagate the old states
   and j over a step before matching the new patch moments. Integrate
   u, p, pu at each mass boundary, splitting at the predicted crossing
   time. With inward u, the volume change is the inner minus outer
   velocity integral, and momentum and total energy use outer minus
   inner. Require 1e−12 closure for every layer, including the kinetic
   variance. Report its work errors separately from the refitted path.

3. **Guarded pressure test on the native path.** On intervals swept by
   the predicted front use its exact frozen-state thermal increment
   W = m(g₁−g₀)(eᴅ−eᵤ). Try P = W/(h₀−h₁) for the *measured* widths.
   Require contraction, positive pressure bracketed by the fitted
   pᵤ and pᴅ, and the original mixed reversible floor on native thermal
   energy. Fall back to the original pressure otherwise and count each
   reason. Require positive trial heat, equal and opposite impulses
   ±dt δP and work residual ≤ 1e−12 against the measured midpoint
   boundary velocities. Score the changed heat and pressure on the
   native new state with original density and velocities. This
   independent single-step trial never installs the remapped state.

## Release test

Before the six cases require independent REANA controls of the exact
sharp solution through two crossings, translated velocities, the
conservative transfer and its pressure-work discriminator, and rejection
of invalid or unsupported shocks. One workflow per control or history,
concurrent waves, one CPU and thread, 2 GiB. Keep every failure.

Use the [previous exact references, times and errors](../PROTOCOL.md).
Compare the same two intervals on both sides separately for each N
and R. Integrate density, velocity, heat and pressure errors over
material mass, splitting at both true and fitted edges. Sum absolute
errors over every positive step in that crossing. Report the work
change on the true interval, elsewhere and by phase quarter. Report
the inferred and exact midpoint variances and location error. Require
all closure and entropy checks, lower total work error and no increase
above 1e−12 in any of the four profile errors for **both** the remap
and the native trial in **every** comparison. Require at least one
corrected true step per crossing and a strictly closer midpoint
variance than native in the remap. A failure blocks feedback. Even a
pass only motivates a separately registered isolated test.
