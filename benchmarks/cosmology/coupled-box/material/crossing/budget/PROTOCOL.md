# What the pressure jump leaves out

Retrospective analysis registered 27 December 2026 UTC, before
the reductions below. The [common-flank study](../refine/RESULTS.md)
did not find a joint ideal jump at any 128-layer sample. It left out
the two layers next to each pressure-drop peak. Check the actual
exchange of impulse and energy through that region. Independent
[localization controls](CALIBRATION.md) compare the entropy source
with the known fronts in the isolated collision. No physical
threshold or failure from the prior releases changes.

## Histories and windows

Use the released [64-layer](../relaxed/through-192.json) run at
clock 384 and [128-layer](../refine/through-192.json) runs at 384
and 768. Preserve their fixed gas labels, linear velocity elements,
unit comoving length, periodic gravity and supercomoving units.
Keep the original EdS factors and the same pressure and time
integrator. Authenticate all three complete histories, including
earlier solver identities and independent decisions.

Replay the budgets of every layer at every step. For comparisons use
the first shared output after a = 0.4 through a = 0.625. At each shared
boundary find the original largest outward log pressure drop on each
side. Compare two windows.

* The native window contains the two layers touching this face.
* The common mass window uses the two 64-layer labels and their
  four 128-layer children. Check initial mass nesting and boundary
  positions. This holds initial mass labels fixed across grids.
  The evolved spatial intervals can differ.

A missing positive drop leaves the window undefined. Keep any
insufficient-flank or incompatible ideal jump decision. Track the
same opening labels over both fine substeps at clock 768. At the end
of the interval report separately the change from choosing the new
labels on the **same** final state. A change of index is not a
material flux. All momentum signs are outward from x = 1/2.
Retain energy with its original sign.

## Exact material balance

Let D be the drift interval and K the sum of the two kick intervals.
In a layer with constant mass m, left and right velocity increments
du,dv, path-averaged gravity loads gL,gR and effective pressure P,
the left and right contributions to the consistent mass matrix give

    L = m(2 du + dv)/6 − K gL
    R = m(du + 2 dv)/6 − K gR
    T_left  = D P + L
    T_right = D P − R.

At a shared node the two estimates of T must agree. Sum the impulses
of a contiguous window using the outermost estimates. Its momentum
change is K Σ(gL+gR) + T_left − T_right. Energy uses the same impulses
times their respective nodal midpoint velocities, including gravity.
Check the change against the original internal energy and the exact
linear-element kinetic integral m(u²+uv+v²)/6. Decompose each T into
adiabatic secant pressure, extra compression pressure, and the signed
L or R correction. This correction includes inertia and the subtraction
of gravity already allocated to the volume.

Use the original positive quadratic compression rule per step,
r = (h1/h0)^(1−γ), Q = 2m max(0,(h0−h1)/D)²/(h0+h1).
The pressure increment is 2rQ/(1+r). Compute production as
m log1p[2Q(h0−h1)/((1+r) I0)] and check it independently against
the entropy ratios from pressure and density. Record every contribution
before any cancellations. Require finite positive thermodynamic states
and matching masses. Use the existing absolute 1e−11 for native
mechanical balances, including shared traction, and 1e−10 for
entropy ratios. Check the closure after reindexing at every common
interval to 1e−11. Report the largest residuals.

## Independent measurements

Apply the same [half-domain moments](CALIBRATION.md) to the irreversible
production of each step. Combine the two fine substeps using the
zeroth, first and second moments, including the displacement of their
centres. Record total production, production-weighted radius, RMS
width, the fraction inside each opening window, and the distance from
the opening pressure peak. Keep a zero total as undefined for ratios
and positions. For each contribution report signed sums and sums of
absolute **interval** changes. Do not equate time-integrated absolute
work to a net energy change. Keep the samples to expose cancellations.
Compare the same epochs and report the full post-fold interval and
the last quarter of the clock (j = 288 through 384). These geometric
diagnostics do not justify identifying an ideal shock.

Use one REANA workflow per synthetic control, one CPU, one thread
and 1 GiB apiece. Run independent controls together. Replay the
archived numerical data only after the controls pass. There are no
new physical evolutions in this analysis.
