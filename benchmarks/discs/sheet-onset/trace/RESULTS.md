# The trace sensor resolves the short energy failures

**All 84 energy checks passed. Four pressure checks failed.**
The [registered comparison](PROTOCOL.md) stops at Ωt = 6. The four
failures occur between 4 and 5 for γ = 2 with either leading wave
and either starting step. The stored energy was still changing
rapidly. This result leaves saturation and the late transport
comparison unmeasured.

## What changed in the evolution

The opt-in flux sensor uses the jump left between the reconstructed
states on each face, capped by the neighbouring cell contrast.
The [cell-based runs](../dyadic/RESULTS.md) failed the energy limit
in all sixteen leading-wave windows between 4 and 6. The new
trajectories meet the same 10% limit in all sixteen. The table
gives signed rates divided by cooling C for the 1/256 start. The
residual is storage plus cooling minus shear power. Blend is the
measured contribution from mixing in the low-order flux.

| γ | Wave | Ωt | Old blend/C | New blend/C | Old residual/C | New residual/C |
|---|---|---|---:|---:|---:|---:|
| 2 | lead | 4–5 | 0.10334 | 0.01462 | 0.13824 | 0.06209 |
| 2 | phase | 4–5 | 0.10341 | 0.01468 | 0.13816 | 0.06233 |
| 5/3 | lead | 4–5 | 0.12870 | 0.01452 | 0.14787 | 0.05759 |
| 5/3 | phase | 4–5 | 0.12872 | 0.01451 | 0.14781 | 0.05720 |
| 2 | lead | 5–6 | 0.15560 | 0.02051 | 0.17208 | 0.04204 |
| 2 | phase | 5–6 | 0.15561 | 0.02051 | 0.17209 | 0.04207 |
| 5/3 | lead | 5–6 | 0.20133 | 0.03991 | 0.22615 | 0.07222 |
| 5/3 | phase | 5–6 | 0.20131 | 0.03999 | 0.22609 | 0.07289 |

Across both clocks in [5,6], the mean Q rose by 0.01777–0.02152
relative to the old sensor. Gravitational stress rose by
0.000546–0.001085 and Reynolds plus gravitational stress by
0.001199–0.005336. Changes in mean α ranged from −0.000661 to
+0.001194 and in pressure-weighted α from −0.000183 to +0.001851.
Storage supplied a positive energy rate of 5.33–5.71 times C.
The [paired measurements](results.json) include the preceding
windows and six-unit averages.

## The remaining pressure discrepancy

The registered mean pressure divided by (γ−1)βC exceeded one by
0.00110768–0.00110824 in the four failed windows, above the strict
0.001 bound. The original lead run from 1/256 had a smaller
discrepancy of 0.00107523 in that window. The full [0,6] averages
pass and would conceal this failure.

The [sampling diagnostic](sensitivity.py) applies the [earlier
quadratures](../dyadic/SAMPLING.md) to all 97 samples per trajectory.
Storage, integrated cooling and all endpoints stay fixed. Only the
first row determines the outcome. The other rows describe sensitivity
to the placement and weights of the samples.

| Rule | Intervals per unit | Largest absolute pressure discrepancy | Largest absolute residual/C | Pressure values ≥ 0.001 in magnitude | Energy values ≥ 0.1 in magnitude |
|---|---:|---:|---:|---:|---:|
| Trapezoid | 16 | 0.00110824 | 0.072888 | 4 | 0 |
| Trapezoid | 8 | 0.00431079 | 0.110808 | 16 | 4 |
| Simpson | 16 | 0.00004086 | 0.071181 | 0 | 0 |
| Simpson | 8 | 0.00069314 | 0.065520 | 0 | 0 |

The [reweighted results](sensitivity.json) show strong sensitivity
to the output cadence. A new measurement needs finer independent
pressure samples before longer runs. The registered result stays
failed.

## Clock and replay

The twelve new histories took 32,882 accepted steps and rejected
twelve trials, all at the second stage. The largest accepted combined
cost was 0.899880 to six decimal places. Rollbacks preserved native
checkpoint bytes. The leading waves all finished at 1/1024, so
the two starts do not establish independent late-time convergence.
The conservation residual stayed below 4.45 × 10⁻¹⁵ per area, and
the gravity work residual below 1.87 × 10⁻⁸ per area. Initial and
final direct reconstructions agreed within 10⁻¹⁴.

All four radial controls and the two repeated cell-sensor trajectories
matched the earlier physical records exactly. Both cell-sensor
repeats reproduced both failed energy windows. The [54 receipts](rows/provenance.json)
include 22 library tests, nine example tests, nine reader tests and
fourteen separate REANA trajectories. The release executable came
from `2026a52cea`. All processes returned zero. The primary numerical
reader returns 1 for the recorded failures. From this directory use

```sh
python3 -B compare.py rows > /tmp/trace-six.json
test "$?" -eq 1
cmp /tmp/trace-six.json results.json
python3 -B sensitivity.py rows | cmp - sensitivity.json
```
