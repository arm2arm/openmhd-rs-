# Does a material entropy budget survive a full crossing?

Registered 30 December 2026 after the [endpoint trial](../RESULTS.md)
failed. All previous limits and failures stand. This is a fixed-path
test of an alternative pressure estimate on the same isolated Mach-two
gas collision. No altered pressure enters the solver. No expansion,
gravity, magnetic field, production change or long run is authorised.

## Recover a continuous window

Use the six [original velocity-strain histories](../../../../../coupled-box/material/collision/strain/velocity/RESULTS.md).
N is 64, 128 or 256 and rate R is 16 or 32. The original periodic
unit box has unit area, equal mass m = 1/N, γ = 5/3 and binary64
states. The upstream and downstream states are the [same as before](../PROTOCOL.md).
Restart the original Rust collision method from archived step NR/2,
at t = 1/16, with its original dt = 1/(8NR). Observe **every step**
through NR/2 + 8R, covering exactly two adjacent mass intervals on
each side of the symmetry plane. Both window ends are saved at every
resolution. No state interpolation.

Require the original packet checks and all 33 archived balance pairs
per history. Match each repeated STEP and every common FRAME byte
for byte. Apply the original balance reader to every new pair and
frame, including the kinetic energy of the piecewise linear velocity,
reflection, positivity, momentum and energy limits. Require six
complete windows. Stop on any missing or changed history.

## Physical budgets on measured paths

Use exactly the [local observable reconstruction](../piece.py) and the
previous material domain 5/16 on each side. The two components are
ordered from downstream to upstream. Define s = ln(p V^γ / (3/5)).
Report f sD + (1−f) sU separately from the mixed-state value, and
kinetic energy per mass separately as bulk, between and within the
two components. Report the exact Mach-two mixture on each crossing
layer for comparison only. Keep the two signed entropy increments
of the persistent material, and the increment of newly shocked mass.
Verify mass, volume, momentum, heat, variance and total energy closure
to 1e−12 absolute. Track the observed change in kinetic energy and
heat of both pieces, including mass transferred between them.

Score the original native work, the previous midpoint pressure rule
and the following local candidate. It uses old, midpoint and new
states on the unmodified path, never the exact position or jump.
Require three supported reconstructions, contraction, f1 > f0,
and Kd ≥ Ku at midpoint for K = p V^γ. Divide material mass into

| Mass | Motion | Entropy change |
| ---: | --- | ---: |
| f0 | D to D | 0 |
| f1−f0 | U to D | ln(Kd/Ku) at midpoint |
| 1−f1 | U to U | 0 |

For each piece prescribe e1 = e0 (V0/V1)^(γ−1) exp(Δs).
Sum this endpoint heat by mass. The implied work pressure is
P = (e1−e0)/(V0−V1) using the interval means. Require it to be
positive and bracketed by the midpoint component pressures. Retain
the existing mixed-state reversible-compression guard. Otherwise use
the native work and record the reason. Tabulate the unguarded value
as a diagnostic. Check that the retained pieces have positive heat
and no entropy loss (roundoff 1e−12), that their weighted heat equals
the pressure work, and that heat plus kinetic energy reproduces the
trial total. Both endpoint velocities and the leftover variance
come from the measured reconstruction. Charge no kinetic energy
to heat. Use opposite impulses ±dt δP on the two bounding nodes,
with heat −δP Δwidth. Require absolute work residual ≤ 1e−12
against measured midpoint velocities. Report the nodal kinetic
energy change of the whole native box against its total heat change.
These identities do not test feedback.

## Tests and decision

Before cases require the Rust release observer build, existing collision
grid, pairwise impulse and velocity-strain boost tests, the earlier
algebra controls, and independent manufactured controls for the
complete sharp trajectory (including late mean entropy decrease),
entropy transfer under a velocity translation, and degenerate or
unsupported stencils. One independent job per case, including tests,
concurrent waves on REANA. Use a single thread and 2 GiB for each
case, four CPUs and 16 GiB for the build. Retain all errors.

Evaluate absolute errors integrated in mass and summed across steps.
Use the previous density, velocity, heat and pressure profile integration
at every positive step in the window, including the actual three
trial heat pieces where present. Keep the split endpoint profile where
work falls back. Compare exact work from the downstream mass swept in
each step. Break down work on the true interval, elsewhere and by
quarters of crossing phase. Check both crossings and both sides of
every history separately. Require all closures, at least one corrected
true transition per crossing, **strictly** lower total absolute work
error and no increase beyond 1e−12 in any of the four profile errors.
Show the same comparisons for the previous midpoint estimate. No
averaging across failures. Even a pass warrants a separately registered
isolated feedback proposal only. The previous sparse failures remain.
