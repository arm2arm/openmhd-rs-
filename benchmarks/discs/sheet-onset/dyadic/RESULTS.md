# The shorter steps reach six, with failed energy budgets

**All twelve runs reached Ωt = 6. Sixteen of the 84 windows failed
the energy limit.** The failure affects both added wave patterns,
both gases and both starting steps over [4,5] and [5,6]. Four of those
windows also failed the pressure check. The [release rule](PROTOCOL.md)
stopped the study before 12 and 18. The late transport verdict is
unmeasured. Nothing here establishes saturation.

## What changed at the earlier stopping points

The runs starting at 1/256 reproduced every compared sample from
the [fixed-step study](../RESULTS.md) exactly and stopped at the
same first failed trial. Here each failed attempt left identical
checkpoint bytes and the next trial halved the step. The runs
starting at 1/512 were independent. Every rejection occurred at
the second evaluation, when the combined cost exceeded 0.9.

| γ | Seed | Rejected trials from 1/256 | Accepted steps | Rejected trials from 1/512 | Accepted steps |
|---|---|---:|---:|---:|---:|
| 2 | axis | none | 1,536 | none | 3,072 |
| 2 | lead | 1083, 1507 | 2,474 | 2589 | 3,556 |
| 2 | phase | 1082, 1506 | 2,477 | 2587 | 3,558 |
| 5/3 | axis | none | 1,536 | none | 3,072 |
| 5/3 | lead | 1158, 1537 | 2,294 | 2694 | 3,451 |
| 5/3 | phase | 1159, 1536 | 2,293 | 2694 | 3,451 |

The eight nonaxisymmetric runs finished with Δt = 1/1024. The
largest accepted cost was 0.89997781 and the largest accepted
combined rate was 847.978 or less. The [reader](dyadic.py) checked
98,334 stages from 32,770 accepted steps and twelve rejected
attempts. It verified 1,164 output samples and the 12 final
checkpoint digests. The largest initial or final discrepancy in
the direct reconstruction of stored observables was below 1.0 × 10⁻¹⁴.
The conservation residual stayed below 4.45 × 10⁻¹⁵ per area, and
the gravity work residual below 1.75 × 10⁻⁸ per area.

## Why the longer runs were withheld

The original mean gravitational stress was negative over [3,4].
It turned positive while the gas was rapidly gaining energy.
The table uses the 1/256 start. R and Gxy are mean Reynolds and
gravitational stresses. The final three columns normalize signed
energy rates by the cooling rate C. The residual is storage plus
cooling minus shear power. The blend is the measured shear power
of the applied flux minus that of the clamped Riemann flux before
the low-order contribution.

| γ | Seed | Interval | R | Gxy | Storage/C | Residual/C | Blend/C |
|---|---|---|---:|---:|---:|---:|---:|
| 2 | lead | 4–5 | 0.11009 | 0.08962 | 15.76018 | 0.13824 | 0.10334 |
| 2 | phase | 4–5 | 0.11009 | 0.08962 | 15.76023 | 0.13816 | 0.10341 |
| 5/3 | lead | 4–5 | 0.09994 | 0.08655 | 10.43966 | 0.14787 | 0.12870 |
| 5/3 | phase | 4–5 | 0.09993 | 0.08655 | 10.43954 | 0.14781 | 0.12872 |
| 2 | lead | 5–6 | 0.06284 | 0.10449 | 5.85095 | 0.17208 | 0.15560 |
| 2 | phase | 5–6 | 0.06285 | 0.10449 | 5.85109 | 0.17209 | 0.15561 |
| 5/3 | lead | 5–6 | 0.06912 | 0.12563 | 5.39393 | 0.22615 | 0.20133 |
| 5/3 | phase | 5–6 | 0.06914 | 0.12564 | 5.39459 | 0.22609 | 0.20131 |

The blend contributed 74.75–90.42% of the signed residual over
the sixteen failed windows. Removing a measured term on a stored
trajectory cannot predict how a different flux would evolve.
For γ = 2 over [4,5], mean pressure divided by (γ−1)βC exceeded
one by 0.001075 to the displayed precision. Both phases and both
starting steps missed the strict 0.001 limit. The earlier intervals,
the radial controls and **all** [0,6] averages passed. An average
over all six units hides the short failures.

Over [5,6], changing the initial step altered the means of Q,
α, pressure-weighted α and R + Gxy by less than 3.81 × 10⁻⁸,
8.02 × 10⁻⁹, 6.91 × 10⁻⁹ and 8.34 × 10⁻⁹ respectively. Both
clocks eventually use the same step on the leading waves, so
these differences provide no independent late-time convergence test.

## Replay

The [43 receipts](rows/provenance.json) include 17 library controls,
nine example controls, five reader controls and twelve separate
REANA histories on the executable from `cf2a681b67`. Each solver
process returned zero. To reproduce the [failed decision](through-6.json)
from this directory use

```sh
python3 -B dyadic.py rows --through 6 > /tmp/sheet-dyadic-six.json
test "$?" -eq 1
cmp /tmp/sheet-dyadic-six.json through-6.json
```

The expected status 1 belongs to the numerical comparison. The
four earlier fixed-clock failures remain archived separately.
