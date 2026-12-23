# Gauge and mean field on deforming cells: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**The check failed.** Parts 1 and 2 pass. In part 3 the travelling wave at
rest has an observed order of 1.62, and the limit is 1.8. The other three
cases pass.

## Parts 1 and 2 at 8³ and 16³: passed

Sixteen runs, one full period each, with every step replayed.

| Quantity | Largest error | Limit |
|---|---:|---:|
| Velocity | 6.0e-15 | 2e-13 |
| Guide term | 4.6e-15 | 2e-13 |
| Distortion | 4.1e-16 | 2e-13 |
| Total raw rate | 4.6e-15 | 2e-13 |
| A | 1.4e-17 | 2e-13 |
| φ | 8.7e-19 | 2e-13 |
| Jacobian | 4.9e-14 | 2e-12 |
| Auxiliary origin | 1.1e-16 | 1e-12 |
| Constant offset | 4.0e-15 | 1e-12 |
| Mean field | 4.8e-15 | 1e-9 |

Every broken variant was detected in every run where its term exists.

The eight 32³ runs also pass part 2. Their largest drift of the mean field is
2.6e-14. Gas budgets stay below 2.6e-14, volume errors below 8.9e-14 and solve
residuals below 1.01e-11.

## Part 3: one of four cases failed

Difference in B between the two starting gauges after one period, over 0.1.
The last column is the remaining difference in A over the wave potential.

<!-- replay: python3 table.py rows/gap.txt -->

| Wave | Frame | 8³ | 16³ | 32³ | Order 8³–16³ | Order 16³–32³ | Verdict | A, 32³ |
|---|---|---:|---:|---:|---:|---:|---|---:|
| standing | rest | 0.1168% | 0.0489% | 0.0135% | 1.26 | 1.86 | pass | 0.66 |
| standing | boosted | 0.0807% | 0.0355% | 0.0093% | 1.18 | 1.93 | pass | 0.62 |
| travelling | rest | 0.1179% | 0.0265% | 0.0086% | 2.15 | 1.62 | **fail** | 0.59 |
| travelling | boosted | 0.0861% | 0.0465% | 0.0128% | 0.89 | 1.86 | pass | 0.71 |

The limits are an order of at least 1.8 from 16³ to 32³ and at most 2% at 32³.
All sizes are more than a hundred times below 2%.

## Where the difference comes from

The two starts do not have equal fields. The initial projection leaves part of
the discrete curl of ∇χ, so B already differs at time zero. This was measured
afterwards with the travelling wave at rest:

| Cells | Displaced | Regular |
|---|---:|---:|
| 8³ | 0.1942% | 1.1e-12 |
| 16³ | 0.0475% | 1.2e-14 |
| 32³ | 0.0093% | 1.5e-15 |

The values are relative to 0.1, as above. The initial difference converges at
orders 2.03 and 2.36. At 8³ it decreased in every macro interval of the period.
Over the period it lost 39% at 8³, 44% at 16³ and 7% at 32³. The coarser mesh
damps it more, which lowers the order seen at the end.

Part 3 therefore mixes the error of the starting projection with the effect of
the evolving gauge. The failure stays in the record. A separate check with
equal starting fields is needed to measure the evolution alone.
