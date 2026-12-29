# Opening the tree on matched particle distributions

All 36 rows passed the [registered engineering checks](PROTOCOL.md).
On the three evolved catalogues, **every decrease in θ reduced the
force and short-energy errors** for both multipole orders. The eight
finite-angle rows at z = 63 accepted no groups. Their errors against
the open tree tied at zero because all 2,351,246 in-range pairs were
evaluated directly. They supply no evidence of multipole accuracy.

The table gives relative L2 error in the total acceleration against
the open tree, as a fraction. Each row uses the same 262,144 particles,
512³ TSC mesh, Gaussian width of 1.5 cells and comoving spline
softening of 0.01 Mpc/h.

| Scale factor a | Order | θ = 0.70 | 0.50 | 0.30 | 0.15 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.353553 | Monopole | 1.6462e-3 | 3.1731e-4 | 2.2486e-5 | 1.9596e-8 |
| 0.353553 | Quadrupole | 8.6055e-4 | 1.2297e-4 | 8.1292e-6 | 9.5456e-9 |
| 0.594604 | Monopole | 1.4770e-2 | 2.9741e-3 | 1.6672e-4 | 3.9480e-7 |
| 0.594604 | Quadrupole | 4.5606e-3 | 8.5944e-4 | 4.4827e-5 | 1.1796e-7 |
| 1 | Monopole | 2.5400e-2 | 5.6505e-3 | 3.6496e-4 | 5.3502e-6 |
| 1 | Quadrupole | 7.2534e-3 | 1.4337e-3 | 7.4631e-5 | 7.8034e-7 |

The short-force errors against full opening and total-force errors
against direct buckets also fell without ties or reversals. In all 12
equal-angle comparisons with accepted groups, quadrupole total-force
error was 14.6–52.3% of the monopole error. Its absolute relative
short-energy error was 2.29–30.4% of the monopole error.

Tightening θ also reduced the amount of approximation. At a = 1 the
walk represented 3,750,292 of 22,186,667 particle pairs through 32,852
accepted node pairs at θ = 0.70. At θ = 0.15 this fell to 21,146
particle pairs (0.0953%) through 833 node pairs. At a = 0.353553 only
five node pairs represented 104 of 4,302,122 particle pairs at θ = 0.15.
These fractions limit what the small whole-catalogue errors establish.

## Controls and replay

Every walk matched its geometric pair census. The largest open-tree
error against direct buckets was 7.19e-16. The largest normalized net
force and short-energy closure residual were 3.585e-16 and 8.13e-14.
All three maxima were below 1e-11. The earlier [three synthetic
catalogues](../../treepm/README.md#results-on-12-december-2026) and
[16 periodic and two input controls](../FOUNDATION.md#analytic-control-replay-on-27-december-2026-utc)
preceded this study. The [four Rust preflights and four native jobs](rows/provenance.json)
used revision `78a1be6f03`. The [four reader controls](controls/provenance.json)
also passed on REANA. From this directory, replay [the recorded
measurements](results.json) with the Python standard library.

```sh
python3 -B review_opening.py rows
```

This comparison isolates opening error at fixed positions. The common
PM field cancels from differences between tree totals. Each evolved
catalogue retains the [earlier shared-clock errors](../HISTORY.md).
The experiment sets no finite-angle tolerance, selects no production
opening and provides no speed or full-history convergence estimate.
