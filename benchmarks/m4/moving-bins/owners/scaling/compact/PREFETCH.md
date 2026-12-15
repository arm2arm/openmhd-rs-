# Preparing clips before ordered Lloyd exchange

Registered 15 December 2026 UTC. On the [16³ geometry test](SCALING.md),
the eight-rank local median was higher than the four-rank median.
The complete cut assigns 512 cells to each of eight ranks. Contiguous
512-ID tiles might still leave ranks idle within a collective.

Compare in-order and prefetched local geometry in a single executable.
Preserve generator order, peer messages, checks on the two views of
each facet, budget resets, domain sum and collective error order.
Only prepare compact clips ahead of use. Keep at most 512 prepared
certificates per rank in each group of at most 16 tiles. Compute
excess rows at their original call. A failed future clip must be
returned at its own row. Never issue MPI calls on a worker. Preserve
the current integration path and all defaults pending assessment.

Use the same periodic irregular sites, units, compiler, feature and
placement as the scaling matrix. For the 16³ case, tabulate owner
counts for each tile at one, two, four and eight ranks. Include the
single-tile 8³ control. Run three alternating pairs in fresh processes.
Match all cell and face counts, exact generator and centroid digest,
messages, received bytes, cross-node placement and allocation against
the in-order control and the previous archive where applicable.
Require unchanged ownership and equal lookup counts. Report the
median of maximum-rank time and the maximum process high water mark.
Stop on disagreement. Treat an improvement limited to a given
decomposition as such. Leave physical evolution and M3 acceptance
separate.

## Result on two nodes

All 48 rebuilds matched the [earlier measurements](SCALING.md) for
the same size and partition. Each produced the same digest of generator
IDs, positions, windings and binary64 centroid offsets. Face counts,
lookup counts, peer bytes and total received bytes were unchanged.
Each MPI rank ran one worker on a distinct bound core. The one-rank
control ran on a single node.

For each of three fresh process pairs, take the slowest rank. The
table gives the median of those times in seconds and the largest Linux
process high water mark in KiB across all ranks and repetitions.
Active ranks count owners with work in each 512-ID tile for the
original schedule. That number is constant across tiles here.

| Sites | Ranks | Active per tile | In order (s) | Prefetch (s) | Change | In order (KiB) | Prefetch (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 1 | 1 | 1.600 | 1.603 | 0.25% | 191092 | 190828 |
| 8³ | 2 | 2 | 0.902 | 0.903 | 0.11% | 178356 | 178304 |
| 8³ | 4 | 4 | 0.534 | 0.539 | 0.91% | 168696 | 168972 |
| 8³ | 8 | 8 | 0.357 | 0.359 | 0.48% | 164280 | 164344 |
| 16³ | 1 | 1 | 13.107 | 13.161 | 0.41% | 239912 | 239844 |
| 16³ | 2 | 2 | 7.265 | 7.352 | 1.20% | 205276 | 205576 |
| 16³ | 4 | 4 | 4.854 | 4.909 | 1.14% | 185028 | 185100 |
| 16³ | 8 | 4 | 6.582 | 3.330 | -49.41% | 179564 | 179908 |

Only the final row improved. On the 16³ mesh each of eight ranks owns
512 sites. Ranks 0, 3, 4 and 7 each own 128 in every one of the first
four tiles and zero in the last four. The complementary ranks have the
opposite assignment. Preparing all eight ranks' clips before exchanging
the first tile reduced the median time by **49.41%** with a 344 KiB
increase in peak process memory. The three pairs took 7.431/3.330,
6.582/2.779 and 5.421/3.789 seconds in control/prefetch order.
At four ranks, all four already had 128 sites per tile. At 8³ there
is only one tile. For one rank or one tile the preparation code is
bypassed, giving a control on timing variation.

These comparisons use the same binary within each pair. The earlier
eight-rank in-order median of 3.816 s illustrates why the percentage
cannot be transferred to another run or to a full time step. Leave
the integrated solver on its existing schedule. The site index,
centroid summary and accepted geometry are still replicated.

## Replay

Build the [geometry example](../../../../../../apps/openmhd-mpi/examples/lloyd-geometry.rs)
at `8096dcedc4d89c453c9ecc995d8be5b1205893b6` using the [scaling build](SCALING.md#reproduction).
Choose `local` or `prefetch` followed by 8 or 16. The [driver](prefetch.sh)
and [reader](prefetch.py) at `2d12b5843368f156dcb3c670fac2b3d33e13552a`
use the previous matrix as `reference.json`. Job 4281 passed eight
certified geometry tests and strict Clippy for the MPI example. Library
Clippy reported five range-loop warnings. Jobs 4282–4289 ran the pairs,
4290 rechecked the original rank records and 4291 passed 32 replay
and mutation tests including the five below.

Recompute the table from the [anonymized measurements](../../../../../../tests/reference/m3_lloyd_prefetch/8096dcedc4/matrix.json)
and check incomplete tiles, missing work, changed order, a shared
digest change and an incomplete matrix from the repository root.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_prefetch.py -v
```
