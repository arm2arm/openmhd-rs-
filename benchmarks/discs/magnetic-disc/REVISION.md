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
