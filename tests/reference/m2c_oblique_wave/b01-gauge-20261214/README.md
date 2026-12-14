# Gauge and mean field through a quarter period of deforming Alfvén waves

14 December 2026 UTC · [Measurement and provenance](verification.json) ·
[Prior 15-window audit](../c02-b01-rounded-gauge-incremental-w15-20261207/verification.json)
· [Continuation through window 36](../b01-gauge-w36-20261214/README.md)
· [M2 gate](../../../../docs/ROADMAP.md)

**All 192 checkpoint offsets agreed bit for bit with the integrated
constant-gauge rate.** Across both wave families the largest normalized
magnetic-mean drift was 6.20 × 10⁻¹⁵ or less. The standing and travelling
waves each cover 32 of 128 windows in three frames. Each window lasts
T/128. We count the six frames separately.

| Wave | Windows per frame | Stages, all frames | New stages after window 15 | Largest new normalized drift | Largest new absolute gauge roundoff |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 32 | 49,384 | 26,228 | 6.025 × 10⁻¹⁵ | 8.257 × 10⁻¹⁴ |
| Travelling | 32 | 49,384 | 26,228 | 5.640 × 10⁻¹⁵ | 8.258 × 10⁻¹⁴ |

## Repeat from a checkout

Use standard-library Python 3.9 or later from the repository root.

```sh
python3 -B scripts/check_b01_gauge.py
python3 -B scripts/test_b01_gauge.py -v
```

The [checker](../../../../scripts/check_b01_gauge.py) binds each gzip file to
its SHA-256, verifies the 15-window prefix against the earlier archive,
checks the two wave families and three boosts, and advances 49,384
accepted intervals. All 98,768 stage means enter the calculation.
The [tests](../../../../scripts/test_b01_gauge.py) also alter clock edges,
a restart sign bit, a saved offset, a mean field and the coverage claim.
They reject a substituted recovery job, a false claim of a native rerun,
swapped parents and a failed second boost. Slurm jobs 2047 and 2048
passed the replay and all four tests on one core each with 2 GiB.

Each file contains a single JSON object. The first 15 windows and later
windows have the same records. The interval columns are opening tick,
closing tick, predictor mean B and corrector mean B. The offsets are
taken from the native checkpoint review. Each frame retains its original
and rounded-chart source and executable hashes, reference velocity and
guide. Each window retains its trace, review and checkpoint digests.

## Quantity and scope

The initial 8³ regular, periodic unit box deforms during this 3D
ideal-MHD test. The [oblique wave](../../../../benchmarks/m2/alfven/oblique_wave.py)
has k = (1, 2, 3), guide G = k/√14, perturbation amplitude 0.1, γ = 5/3,
unit magnetic permeability and code-unit period T = 1/√14. The three
boosts are (0, 0, 0), (2, −1, 0.5) and (10, 7, −3). Add G to the
standing-wave boost to get the reference velocity. On each accepted
interval reconstruct Δt from the original integer endpoints on the
2²⁰-tick window of width T/128. Accumulate the reference velocity cross G
times Δt in binary64, keeping the multiply and add separate. Compare all
three offset words at every checkpoint. The separate roundoff estimate
uses the exact rational cross product of the binary64 inputs and the sum
of the accepted binary64 durations.

For each Heun stage the magnetic quantity is
`||volume_mean(B) − G||₂ / hypot(1, 0.1)`. The limit remains 10⁻⁹.
The compact replay uses stored means. It cannot recompute the Voronoi
geometry, spatial divergence or field norms from individual cells.
The [native replay](../../../../benchmarks/m2/alfven/replay_completed_gauge.py)
checked the three original frame receipts, both boost comparisons and
checkpoint parentage before reading the 99 new full traces. The
[extractor](../../../../benchmarks/m2/alfven/archive_b01_gauge.py) matched
the review and checkpoint hashes for every window. Those larger
inputs remain external.

## Recovery of standing window 32

The original native jobs were 1481, 1482 and 1483. Job 1483 finished
the native calculation. Its independent review was interrupted. In a
fresh directory, [review allocation 2011](../../../../benchmarks/m2/alfven/recover_b01_review.py)
verified the original stream, plan and checkpoint and used the pinned
reader on 12 cores. No solver rerun or change to the original files was
needed. The recovery receipt and native hashes are in the
[third-frame record](standing-2.quarter.json).

The initial staging checks stopped on a premature checkpoint copy, a
replaced time allocation and a stale directory reference. They supplied
no scientific results. After the path correction, [jobs 2034–2036](../../../../benchmarks/m2/alfven/review_standing_quarter.py)
rechecked the three parents, both boost pairs, and the next 257 accepted
intervals in each frame. At the two comparison times the largest normalized
L1 state difference was 2.43 × 10⁻¹² or less. Jobs 2039–2041 extracted
the standing archives. The travelling archives are unchanged. The public
checker ties each quarter-window receipt to the native SHA-256 digests,
both entering and exiting checkpoints and both comparison verdicts.

No later evolution is inferred. No result here establishes the nonconstant
cleaning scalar over a period, general boost invariance or full C02
spatial convergence. The [previous stop record](../../../../docs/galaxy/M2C_GATE_STATUS.md#stopped-newton-chains-8-december-2026)
and the [one-step nonconstant tests](../c02-deforming-nonconstant-gauge-20261206/verification.json)
retain their original scope.
