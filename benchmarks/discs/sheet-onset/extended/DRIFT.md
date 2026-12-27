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

## What changed during the second interval

The table uses the leading perturbations at 64 samples per unit.
The ranges cover both phases and both starting steps. Their close
agreement does not measure the effect of spatial resolution.

| γ | α_w in [6,12] | α_eq | Mean Q | Change in α_w / α_eq between halves |
| --- | ---: | ---: | ---: | ---: |
| 2 | 0.0097590 to 0.0097621 | 1/90 | 1.90059 to 1.90062 | −0.9989 to −0.9988 |
| 5/3 | 0.018121 to 0.018124 | 0.02 | 1.55908 to 1.55912 | −0.8398 to −0.8381 |

For γ = 2, the stress coefficient was 12.14% to 12.17% below the
steady prediction. Release of stored energy accounted for 11.69 to
11.71 percentage points. The signed residual term accounted for
another 0.45 to 0.46 points. For γ = 5/3 the shortfall was 9.38%
to 9.40%, with 8.71 to 8.73 points from storage and 0.66 to 0.67
from the residual. In both gases the cooling-law term contributed
less than 0.00004 percentage points in magnitude.

From the first half to the second, mean pressure dropped by about
4.5% for γ = 2 and 5.6% for γ = 5/3 relative to its interval mean.
Mean Q dropped by about 3.4% and 3.2%. The stress changes within
the interval were much larger than the gaps between the six-unit
averages and the steady predictions.

All four [analytic controls](drift-controls/provenance.json) passed
on REANA. Each used a single CPU, one thread and 1 GiB, with
`python3 -B test_drift.py Drift.test_NAME -v`. The controls check
constant stress, time and pressure weighting, signs and exclusion
of incomplete or repeated intervals.

## What changed during the third interval

The [complete record](drift.json) covers all 72 disjoint intervals
and sampling choices from the twelve longest histories. The same
selection of leading perturbations gives the following measurements
in [12,18].

| γ | α_w | Mean Q | Change in α_w / α_eq between halves | Difference from α_eq |
| --- | ---: | ---: | ---: | ---: |
| 2 | 0.004036 to 0.004041 | 1.73763 to 1.73771 | +0.2247 to +0.2295 | −63.68% to −63.63% |
| 5/3 | 0.016304 to 0.016401 | 1.45325 to 1.45383 | +0.5336 to +0.5673 | −18.48% to −18.00% |

For γ = 2, the release of stored energy accounted for 63.55 to
63.60 percentage points of the shortfall. For γ = 5/3 it accounted
for 17.47 to 17.95 points. In both sets the coefficient rose within
the interval while mean Q fell. The mean over the third interval
was lower than over the second for both gases. The radial controls
failed the [energy requirement](RESULTS.md#radial-controls).
These finite-window differences remain diagnostic. Run
`python3 -B drift.py` from this directory to reproduce them.
