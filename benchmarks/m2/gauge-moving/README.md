# Gauge and mean field on deforming cells: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**The check is not complete.** Part 3 needs the 32³ runs.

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

## Part 3 so far: no verdict

Difference in B between the two starting gauges after one period, over 0.1.
The last column is the remaining difference in A over the wave potential.

| Wave | Frame | 8³ | 16³ | Order 8³–16³ | A, 16³ |
|---|---|---:|---:|---:|---:|
| standing | rest | 0.1168% | 0.0489% | 1.26 | 0.62 |
| standing | boosted | 0.0807% | 0.0355% | 1.18 | 0.55 |
| travelling | rest | 0.1179% | 0.0265% | 2.15 | 0.58 |
| travelling | boosted | 0.0861% | 0.0465% | 0.89 | 0.62 |

The limit is an order of at least 1.8 from 16³ to 32³ and at most 2% at 32³.
The sizes are far below 2%. Three of the four orders on this coarser pair are
below 1.8. The registered limit stays as it is.
