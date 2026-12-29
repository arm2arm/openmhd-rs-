# Common strain reduced some errors but one shock calculation stopped

**The six-case release failed.** At 256 layers and rate 16 the
Picard iteration exhausted its 32 trials on step 1,258 of 4,096.
The [six original collisions](../RESULTS.md) with local dissipation
remain complete. The [strain law](PROTOCOL.md) stays experimental.
There is no release for the expanding sheet.

A [later form of the law](velocity/RESULTS.md) found that rounding caused
the stop, and it completed all six cases. This page keeps the original failure.

## The incomplete history

The last accepted boundary was at t = 0.038360595703125.
The [native output](../../../../../RAW_OUTPUTS.md) contains all
1,257 accepted step summaries and 20 saved states. The last saved
state is at step 1,152. Through the accepted prefix the largest
total energy error was 9.33 × 10⁻¹⁵ or less. Pressure stayed above
0.05957, the smallest entropy ratio was 0.9999999999999992, and
the ten reconstructed pairs had local work errors below
4.33 × 10⁻¹⁹. No accepted step took more than eleven iterations.

The failed trial did not produce the next state or an iteration
trace. The archive cannot distinguish slow convergence, a cycle
due to rounding or another cause. The separately scheduled rate-32
history does not fill the missing endpoint.

## Five completed histories

Both outward speeds agree to the digits shown. The exact speed
is 0.875. Displacement is positive outward from the exact position
at t = 1/8. The three integrated absolute errors use [5/16,11/16].
The final column counts joint left and right pressure-jump overlaps
among 32 samples. An overlap alone cannot establish the exact jump.

| Layers | Rate | Speed | Displacement | Density L₁ | Pressure L₁ | Velocity L₁ | Both sides |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | 0.876160 | 0.0016058 | 0.018292 | 0.028197 | 0.015974 | 25 |
| 64 | 32 | 0.876158 | 0.0016059 | 0.018297 | 0.028204 | 0.015972 | 25 |
| 128 | 16 | 0.875049 | 0.0007986 | 0.009860 | 0.016126 | 0.008009 | 30 |
| 128 | 32 | 0.875050 | 0.0007987 | 0.009857 | 0.016122 | 0.008010 | 30 |
| 256 | 32 | 0.874897 | 0.0003931 | 0.005364 | 0.008769 | 0.004418 | 31 |

At rate 32 all three errors fell with grid refinement. At 256 layers
the errors fell by 23.54%, 21.96% and 11.53% relative to the original
law, but the speed was farther from the exact value. At 64 and
128 layers the pressure error increased relative to the local law.
Doubling the rate at 64 layers increased both density and pressure
errors. At 128 it decreased both and raised the velocity error.

## Entropy and pressure oscillations

The exact mass-weighted log K increase is 0.09017350.
The pressure total variation across both shocks is 4.5 in the
piecewise constant solution. The two variation columns below use
the same spatial window in each simulation. The last two columns
use the inner [7/16,9/16] plateau of the strain calculation.

| Layers | Rate | Δ log K | Variation, local | Variation, strain | Plateau pressure range | Peak absolute layer velocity |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | 0.08989230 | 5.199 | 5.854 | 0.07501 | 0.003626 |
| 64 | 32 | 0.08989290 | 5.193 | 5.855 | 0.07490 | 0.003621 |
| 128 | 16 | 0.09000213 | 6.009 | 6.865 | 0.07333 | 0.002625 |
| 128 | 32 | 0.09000222 | 6.027 | 6.863 | 0.07321 | 0.002675 |
| 256 | 32 | 0.09005166 | 9.575 | 7.626 | 0.04230 | 0.004905 |

At 256 layers and rate 32 the log K increase was 0.135% below
the analytic value. The local law gave 0.191% above. The strain
law's pressure variation still grew from 5.855 to 7.626 as the
grid was refined at that rate. The decreasing integrated pressure
error does not imply decreasing variation.

## Reproduce the failed decision

The [reader](stopped.py) verifies the [58 controls](release.py),
the original six-case decision, the common Linux build at
`f9d109ce46`, the [receipts](rows/provenance.json), both digests per
history, the five complete balances and the partial prefix. The
[decision](stopped.json) includes the pressure extrema, heat,
two-sided records, signed differences and all five available grid
and time comparisons. Python 3.9 and 3.12 returned identical bytes.
From this directory the reader must print the record and exit 1.

    python3 -B stopped.py > /tmp/openmhd-strain-stop.json
    test "$?" -eq 1 && cmp /tmp/openmhd-strain-stop.json stopped.json

The complete-release reader still requires six normal terminations.
No control, numerical limit, pressure coefficient or clock changed.
