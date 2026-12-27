# How much of the stress difference comes from energy storage?

Recorded on 27 December 2026 UTC after the twelve-unit results and
before the eighteen-unit group finished. This reduction uses only
the recorded [extension](PROTOCOL.md). It sets no stationarity or
saturation limit and keeps all earlier decisions.

Use the longest complete group. Take the twelve trajectories once
each. Keep both phases, both starting steps, both gases and the
radial controls separate, at 32 and 64 samples per unit. For each
disjoint six-unit interval, reduce the first three and last three
unit windows separately, then check their combined mean against
the entire interval. The equal durations give each unit weight 1/6.
Average each stress and pressure before forming the weighted α.
Record the time mean of the instantaneous α separately.

Use the [stress normalization](../../sheet-stress/PROTOCOL.md).
With total mean stress T, mean pressure P, shear S = 1.5, β = 20,
and zero magnetic field, the steady prediction is

    α_w = T / (1.5 γ P)
    α_eq = 4 / [9 γ (γ − 1) β]
    α_w / α_eq = S T / C_law
    C_law = P / [(γ − 1) β].

The measured cooling rate C and energy change rate D give the
recorded residual R = D + C − S T. Separate the three signed
contributions to the fractional difference,

    α_w / α_eq − 1 = D / C_law − R / C_law + (C − C_law) / C_law.

The residual includes numerical flux and quadrature effects. It
cannot be attributed to physical transport. Check algebra and
window recombination to an absolute or relative 10⁻¹¹, as in the
[energy reconstruction](../../sheet-balance/PROTOCOL.md).
Use the same second-half minus first-half changes in pressure,
Q, stress components and α_w. Divide pressure and Q changes by
their full-window means and the α_w change by α_eq. Report the
signs. A coefficient near its steady prediction in one window
cannot establish saturation.
