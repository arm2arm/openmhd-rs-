# Follow-up to the first short nonlinear pilots

Registered on 26 December before testing the second discretisation. Keep
the [protocol](PROTOCOL.md), cases, perturbations and limits unchanged.
Version 1 (41a4584c) passed the Fourier, energy, restart and linear
controls. Both N = 12 magnetic seeds failed primitive recovery at about
t = 7.69. Both N = 16 seeds stopped too, at t = 9.53 and 9.94. The
nonmagnetic control finished t = 10. Only a small fraction of the
magnetic energy was in modes varying in y when these runs stopped.
Do not start their longer integrations.

In version 2 test an additional numerical flux of thermal energy from
higher to lower pressure on a shared face. Use 1/4 of the maximum
signal speed times the thermal energy density jump times
|P_left − P_right| / (P_left + P_right) from the two cell averages.
It vanishes at pressure balance and is quadratic in small differences.
This is a numerical regularisation. It conserves total energy across
each interface and supplies no positivity guarantee. Keep rejecting
invalid states without floors. Also pair conjugate Fourier modes at
the radial Nyquist frequency and reset the adaptive step proposal
at each output tick, including after a restart.

Repeat the prerequisite controls and short pilots. The long interval
stays conditional on passing the short pilots. Report stopped cases
even if a later method succeeds.

## Third discretisation

Registered before running version 3. In version 2 (21f6e72d) the coarse
minimum pressure at t = 7.5 rose from 0.048 to 0.61, while the minimum
density fell from about 0.40 to 0.045. Both seeds then stopped with
negative density at about t = 7.6. A pressure-only transfer does not
protect the mass update. Keep these results, including the finer pilots
still running at registration.

Replace that extra scalar heat flux with a conservative blend of the
limited high-order flux and a first-order local Lax–Friedrichs flux
from cell averages in the peculiar frame. Blend **all** gas fluxes
and the face electromotive term with the same weight. Use the larger
relative jump in pressure or density, scaled to reach full weight at
a factor of two contrast and squared below that. Exactly uniform
pressure and density leave the high-order method intact. Check
conservation across a jump, uniform flow, the direction of diffusive
mass transfer and all existing prerequisites before the same short
runs. Rerun the same two seeds and hydrodynamic control. Leave all
physical parameters and limits unchanged.

## Protecting smooth self-gravitating waves

Version 3 (c2658bf0) stopped at the work and heat preflight. The
positive cooling and positive gravitational work assertion failed.
Diffusing mass in a smooth density wave can move it uphill in the
potential even at rest. Do not run that version's channel or pilots.

In version 4 keep the paired flux blend for sharp features, with a
dead band for adjacent states that differ by at most 25% of the smaller
value. In terms of the relative jump s = |a − b| / (a + b), use
clamp((s − 1/9) / (1/3 − 1/9), 0, 1) squared. The amplitude of the
smooth gravity test is 10% and the factor of two fallback is unchanged.
Measure cooling and work separately before their joint assertion. Keep
the original tests, inputs, thresholds and stop rules.
