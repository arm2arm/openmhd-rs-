# Gauge and mean field on deforming cells: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**The check failed**, and so did the [second one with equal starting
fields](#equal-starting-fields-all-four-cases-failed-the-order). Parts 1 and 2
pass. In part 3 the travelling wave at rest has an observed order of 1.62, and
the limit is 1.8. The other three cases pass.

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

## Equal starting fields: all four cases failed the order

[EQUAL_FIELD.md](EQUAL_FIELD.md) registers this second check. Both runs of a
pair now start with the same field to better than a tenth of the later
difference. The columns give the largest difference in B at the end of any
macro interval over 0.1, its orders, the starting difference over the largest
one at worst, the verdict and the remaining difference in A.

<!-- replay: python3 table.py --equal rows/equal.txt -->

| Wave | Frame | 8³ | 16³ | 32³ | Order 8³–16³ | Order 16³–32³ | Start | Verdict | A, 32³ |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| standing | rest | 0.0981% | 0.0705% | 0.0447% | 0.48 | 0.66 | 4.05% | **fail** | 0.61 |
| standing | boosted | 0.1060% | 0.0741% | 0.0476% | 0.52 | 0.64 | 3.75% | **fail** | 0.66 |
| travelling | rest | 0.1071% | 0.0581% | 0.0435% | 0.88 | 0.42 | 3.71% | **fail** | 0.54 |
| travelling | boosted | 0.1020% | 0.0741% | 0.0477% | 0.46 | 0.63 | 3.90% | **fail** | 0.67 |

The limit on the order from 16³ to 32³ is 1.8. **It is missed in every case.**
The other limits hold: the difference at 32³ is at most 2%, the start is at most
10%, the potentials still differ by more than 0.1, and volume, solve and mean
field stay inside their limits in every step.

So a change of gauge of the size of the wave potential changes B by less than
0.05% of the wave at 32³, but this error falls more slowly than first order.
In six of the eight runs at 16³ and 32³ it is largest within the first quarter
of the period and then decays. In the travelling wave at rest it grows through
the period.

A likely cause is the added potential. It is the part of ∇χ that the discrete
curl does not see, and on irregular cells this part is not smooth. About 75%,
41% and 22% of its RMS at 8³, 16³ and 32³ sit at wavelengths of four cells or
less ([estimate](spectrum.py)). That share falls with order 0.9 only, and the
scheme need not be second-order accurate for such short waves. This was not
tested separately. The original part 3 used the full ∇χ, which is smooth, and
its orders were 1.62 to 1.93.

All cases ran with one build of `43570f3a`.
