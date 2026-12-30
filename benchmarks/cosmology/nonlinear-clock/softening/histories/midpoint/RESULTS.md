# A neighbour doubles the pair timestep during a close approach

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**One particle's clock accounts for nearly all the midpoint response
of ID 246757 in this interval.** The neighbour, ID 246758, approaches
from 26.17 to 8.03 comoving kpc/h as the pair crosses the 20 kpc/h
softening scale. At the midpoint the neighbour's bin drops from 3 to
2, doubling the pair interval. Changing only this bin reproduces the
target's full change in canonical momentum to a **0.0202% vector
residual**. Holding just this bin fixed improves the target's position
and momentum relative to the finest local reference.

This is a controlled result on one short interval from the
[earlier trajectory study](../link-traces/RESULTS.md). The target
belongs to the critical link of the 742 halo pair in the final local
run. The intervention uses the original **coarse** input at a = 0.59460.
The [full history comparison](../RESULTS.md) still passes 144/144 power
comparisons and fails one of 24 halo counts, 35 versus 42 in the
256–511 bin. No production rule or limit changed.

## Which pairs change clock?

We split the same coarse interval into two particle-mesh (PM) steps,
each spanning Δ ln a = 0.00125. The first step is identical in all four
base cases. All 19 tracked particles would keep their own bin at the
midpoint. The solver would change 3,049 other clocks, speeding up 1,602
and slowing 1,447. Of these, just two change a pair clock with the
target inside the short-force cutoff. Pairs use the faster particle's
clock and exchange reciprocal kicks.

| Neighbour | Start distance (kpc/h) | Midpoint distance (kpc/h) | Pair bin | Pair width in ln a |
| ---: | ---: | ---: | --- | --- |
| 246758 | 26.17 | 8.03 | 3 → 2 | 0.00015625 → 0.0003125 |
| 238503 | 236.81 | 242.90 | 2 → 3 | 0.0003125 → 0.00015625 |

The [registered selection](PROTOCOL.md) picked 246758 by the largest
instantaneous short acceleration on the target, 28.3 times the other
[changed neighbour's](neighbours.tsv). The [relative displacement](encounter.tsv)
of 246758 over the first half is 19.48 comoving kpc/h, or 0.122 ε
per assigned interval on average. Scaling by the new width gives
0.243 ε. That last number extrapolates the first-half motion. It
does not measure the second-half drift or the minimum separation.

## Change one particle's bin in the second half

The following cases have the same midpoint catalogue, the same PM
times and the same forces at the midpoint. They recompute all later
forces at the actual positions. The selected change applies to **all**
interactions of 246758. We compare to keeping every opening bin for
both halves. Position is comoving. Momentum per unit mass is q = a v.

| Applied bin updates | Target Δx (pc/h) | Target Δq (km/s) | RMS Δq across 19 IDs (km/s) |
| --- | ---: | ---: | ---: |
| All 3,049 | 3.8435 | 0.0313991 | 0.00720474 |
| Only 246758 | 3.8409 | 0.0313999 | 0.00720493 |
| Other 3,048 only | 0.0031 | 0.0000244 | 0.00001689 |

Updating all bins changes short kicks by 0.0314062 km/s and mesh kicks
by 0.00000809 km/s on the target. For comparison, the difference
from the original **one-step** result is 0.0342593 km/s with the
usual midpoint refresh and 0.0034135 km/s when all bins are held.
The latter comparison also changes PM times and the first schedule.

![Changes in canonical momentum on the target and across the cohort](midpoint.svg)

Subtract the vectors before taking norms. With only 246758 updated,
the target's residual relative to updating all bins is 0.00000635 km/s,
or 0.0202% of the full response. With every other bin updated, the
residual relative to holding all bins is 0.00002445 km/s, or 0.0779%.
The effect of switching 246758 changes by 0.00002641 km/s depending
on what the other clocks do. That interaction is 0.0841% of the full
response. Across the 19 IDs the three ratios are 0.222%, 0.234% and
0.0841%. The [complete table](changes.tsv) includes position, short
and PM terms.

## Does postponing the slowdown help?

Keeping the PM times fixed, reduce η from 0.00125 in factors of four.
For the target each change halves its assigned local interval. The
successive position differences are 3.139, 0.781 and 0.195 pc/h.
The q differences are 0.01984, 0.004937 and 0.001233 km/s, falling
by factors of 4.019 and 4.005.

| Comparison to η/64 | Target Δx (pc/h) | Target Δq (km/s) | RMS Δx (pc/h) | RMS Δq (km/s) |
| --- | ---: | ---: | ---: | ---: |
| Base, refresh all | 4.114 | 0.02601 | 1.219 | 0.01735 |
| Base, defer only 246758 | 0.586 | 0.02115 | 0.785 | 0.01700 |
| η/4, refresh all | 0.976 | 0.00617 | 0.289 | 0.00412 |
| η/16, refresh all | 0.195 | 0.00123 | 0.058 | 0.00082 |

Deferring the single slowdown reduces the target's position difference
by 85.8% and q difference by 18.7%. Across the 19 IDs the reductions
are 35.6% and 1.99%. The small cohort improvement in q limits the
case for a general change. The finest local result still shares the
same PM timing and force law.

A bounded next test would defer a proposed pair slowdown for one PM
interval when the pair approaches from outside ε to inside it. Test
that rule on other encounters with matched references, an outgoing
control, reciprocal kicks and a count of the extra work. The current
single-particle experiment does not test such a general rule or
establish which earlier encounters caused either final halo join.

All [six Rust controls](controls.json), [two baseline runs](baselines.json)
and [five conditional runs](interventions.json) verified on REANA.
Both baselines matched every original native file and both trace CSVs.
All 266 selected particle steps reconciled exactly. Normalized net
momentum drift was at most 7.52 × 10⁻¹⁸. The [encounter registration](PAIR.md)
and [replay instructions](REPLAY.md) identify the source, inputs, job
settings, bin inventories and archived vector measurements.

The [two-epoch geometric experiment](../approaches/RESULTS.md)
subsequently tested a one-interval delay on 20 disjoint approaches
and eight departures, with the original pair excluded from the sample.
