# Two mesh motions in the same cosmological box: results

The rules are in [PROTOCOL.md](PROTOCOL.md) and were written before the first run.
All four boxes reached z = 0 on 29 December 2026, and all three rules hold. New boxes of gas and dark matter therefore move their mesh with
`Collapsing`. `cosmic-box gas-flow` keeps the older motion.

Since 30 December the usual motion is [`Angled`](../angle/README.md), which keeps the masses of the cells even. The runs of this page need the commands `gas-collapsing` and `gas-flow` now.

## Limits at z = 0

<!-- replay: python3 compare.py rules -->

| Required | `flow-32` | `collapsing-32` | `flow-64` | `collapsing-64` | Limit |
|---|---|---|---|---|---|
| Energy equation, open part over kinetic energy | 0.12% | 0.15% | 0.05% | 0.04% | 2.00% |
| Total momentum over the sum of its sizes | 4.8e-14 | 4.8e-14 | 4.7e-14 | 4.6e-14 | 1.0e-06 |
| Change of the gas mass | 0.0e+00 | 0.0e+00 | 1.8e-12 | 1.8e-12 | 1.0e-10 |
| Power of all matter against the run with dark matter alone | 1.00% | 0.99% | 0.97% | 0.90% | 2.00% |
| Power of gas against dark matter, k < 0.4 h/Mpc | 2.69% | 2.73% | 1.38% | 1.38% | 5.00% |
| Repeated steps | 0% | 0% | 0% | 0% | 1% |

## Difference between the motions

The third rule compares two differences: that between the motions at 64³ must be smaller than that between 32³ and 64³ with `Flow`.
The last column has no limit. It is the difference between the [older 64³ box](../rows/box64.json) and `flow-64`, which use the same
motion.

<!-- replay: python3 compare.py numbers -->

| Number | `flow-32` | `collapsing-32` | `flow-64` | `collapsing-64` | Motions, 64³ | Grids, `Flow` | Older box |
|---|---|---|---|---|---|---|---|
| Mean temperature by mass, million K | 1.749 | 1.756 | 2.425 | 2.426 | +0.001 | +0.676 | +0.006 |
| Temperature of the median cell, million K | 0.1222 | 0.1198 | 0.2515 | 0.2491 | -0.0024 | +0.1293 | +0.0008 |
| Gas mass above 100 000 K, % | 55.74 | 55.59 | 60.76 | 61.02 | +0.26 | +5.03 | -0.02 |
| Largest halo, M200 in 1e14 Msun/h | 1.184 | 1.186 | 1.345 | 1.367 | +0.022 | +0.161 | +0.023 |
| Its temperature, million K | 14.74 | 13.75 | 15.77 | 15.98 | +0.21 | +1.03 | +0.49 |
| Its gas over the cosmic share, % | 92.9 | 92.5 | 90.9 | 90.9 | -0.0 | -2.0 | -1.5 |

The motions differ by 0.2% to 20% of what the grid changes.

The older box started from the same file with the same motion, but from an older commit built with Rust 1.85.1, and its result is not the same
bit for bit. At 32³ the first difference is one part in 1e10, at step 71, and it grows as structures form. At z = 0 the halo of the
two `Flow` runs at 64³ differs by 1.7% in mass and 3% in temperature. That is no less than the two motions differ, so this comparison
cannot tell the effect of the motion on the halo from that of rounding.

## Reported without a limit

| | `flow-32` | `collapsing-32` | `flow-64` | `collapsing-64` |
|---|---|---|---|---|
| Steps | 1 031 | 1 029 | 1 908 | 1 906 |
| Seconds per step | 0.45 | 0.44 | 2.65 | 2.66 |
| Cell masses over the mean | 0.03 to 20 | 0.02 to 18 | 0.03 to 36 | 0.03 to 69 |

The new motion costs no measurable time. At 64³ its heaviest cell has 69 times the mean mass, about twice
that of `Flow`. It is one cell in one run. Cells of the box do not split or merge yet.

## What this does not show

- Only gas without cooling, stars or black holes was compared. Boxes with stars keep `Flow`, and their restart file knows only `Fixed`
  and `Flow`.
- 128³ was not run again. The published 128³ box used `Flow`.
- The comparison says that the new motion does no harm in a box. Its use is in the [collapse to a plane](../collapse/README.md),
  where `Flow` fails.

## To repeat

Program: commit `24caf2695`, Rust 1.101.0. There the new motion was called `gas-collapsing`, and `gas` was `Flow`. The 32³ boxes ran with 24 threads
each, side by side on one node with 48 cores, and the 64³ boxes with 48 threads on a node each.

```sh
cosmic-box gas-collapsing particles.csv 2 1 1.8 collapsing-64
cosmic-box gas-flow       particles.csv 2 1 1.8 flow-64
python3 ../judge.py collapsing-64 DARK_FOLDER 1.0000
```

`particles.csv` is the start file of the [older boxes](../README.md), with 128³ dark matter particles at z = 63. The histories and measured numbers are in [rows](rows). The final states
(48 MB for each 64³ box) are not in the repository.
