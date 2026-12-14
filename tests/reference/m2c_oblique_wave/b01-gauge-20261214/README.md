# Gauge and mean field through 189 deforming Alfvén wave windows

14 December 2026 UTC · [Measurement and provenance](verification.json) ·
[Prior 15-window audit](../c02-b01-rounded-gauge-incremental-w15-20261207/verification.json)
· [M2 gate](../../../../docs/ROADMAP.md)

**All 189 checkpoint offsets agreed bit for bit with the integrated
constant-gauge rate.** Across both wave families the largest normalized
magnetic-mean drift was 6.20 × 10⁻¹⁵ or less. This is a partial-period
test. The standing wave covers 31/128 of its period in three frames and
the travelling wave covers 32/128 in three frames. The 189 windows count
each frame separately.

| Wave | Windows per frame | Stages, all frames | New stages after window 15 | Largest new normalized drift | Largest new absolute gauge roundoff |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 31 | 47,842 | 24,686 | 6.025 × 10⁻¹⁵ | 7.648 × 10⁻¹⁴ |
| Travelling | 32 | 49,384 | 26,228 | 5.640 × 10⁻¹⁵ | 8.258 × 10⁻¹⁴ |

## Repeat from a checkout

Use standard-library Python 3.9 or later from the repository root.

```sh
python3 -B scripts/check_b01_gauge.py
python3 -B scripts/test_b01_gauge.py -v
```

The [checker](../../../../scripts/check_b01_gauge.py) binds each gzip file to
its SHA-256, verifies the 15-window prefix against the earlier archive,
checks the two wave families and three boosts, and advances 48,613
accepted intervals. All 97,226 stage means enter the calculation.
The [tests](../../../../scripts/test_b01_gauge.py) also alter clock edges,
a restart sign bit, a saved offset, a mean field and the coverage claim.
The two Slurm checks ran on one core each with 2 GiB and passed.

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

No later evolution is inferred. The interrupted standing-wave comparison
at window 32 is excluded. No result here establishes the nonconstant
cleaning scalar over a period, general boost invariance or full C02
spatial convergence. The [previous stop record](../../../../docs/galaxy/M2C_GATE_STATUS.md#stopped-newton-chains-8-december-2026)
and the [one-step nonconstant tests](../c02-deforming-nonconstant-gauge-20261206/verification.json)
retain their original scope.
