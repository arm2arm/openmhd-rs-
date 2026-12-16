# Closing gas on a moving mesh with individual timesteps

At each synchronization of mixed gas steps, the opt-in
`--owner-gas-close` path keeps the fluid rows on their producers
and sends values to the ranks that need them. It extends
[writer-only magnetic rates](WRITER_RATES.md) on the irregular
periodic Lloyd mesh. The default method is unchanged.

## Distribution and checks

Each [producer](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/synchronized.rs)
checks its five conserved quantities against the previous values and
pending transfers. A receiver needs the gas for its incident Riemann
stencil and one contiguous interval of the ordered conservation sum
and velocity deposit. Each interval goes to the available rank that
already has most of those rows. The sender transmits the union once,
including the cell ordinal and tick. A digest returned along the
reverse route binds the exact floating-point values, source,
destination, tick and time. The ranks check agreement before
accumulating the ordered sum and deposit.

For rollback the [owner blocks](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/rollback.rs)
hold disjoint, ordered native records. Their digests in producer order
and the shared header identify the parent. On reassembly, check the
producer, generation, coverage, ordering and content before writing
the native image. This internal key stays out of the checkpoint.
The next mixed opening checks the saved gas and magnetic rows against
each receiver's digest. Explicit output, recovery and the transition
to a common Heun step can still reconstruct the full gas state.

All ranks still have the geometry catalogue, potential, cleaning
scalar and magnetic field. The writer still assembles complete
magnetic rate and face flux vectors. Distributed geometry, elimination
of the remaining global stages and sustained inter-node scaling
remain open in M3.

## Gas inventory

The [archived records](../../../../../../tests/reference/m3_owner_gas_close/a6d0bba949/slurm)
cover four ranks. At each of the four closes the native row counts
sum to the number of cells. Stencil and union counts include local
rows. One common cell may be used on several ranks.

| Cells | Native rows by rank | Stencil by rank | Union by rank | Union total / dense total |
| --- | --- | --- | --- | ---: |
| 4³ | 12, 12, 16, 24 | 64, 64, 64, 64 | 64, 64, 64, 64 | 256 / 256 |
| 8³ | 96, 96, 128, 192 | 491, 474, 478, 497 | 494, 478, 484, 501 | 1,957 / 2,048 |

At 8³, 91 of 2,048 temporary row copies disappear (4.44%). The gas
stencil alone needs 1,940 copies. Even perfect assignment of the
review intervals could save at most another 17 copies for this cut.
At 4³ the stencil covers the entire box. These counts describe the closing gas rows.
The memory measurements below include the entire process.

## nnewl2 comparison

Use the [periodic gas setup and units](STENCIL_OPEN.md#gas-comparisons-on-nnewl2).
Each of the 12 pairs compares the same Open MPI executable with and
without the option. Both runs use four ranks, two Rayon workers per
rank, 16 ticks, four closes and three mixed reopenings. The prior
route ran first in pairs 1 and 4 at 4³ and in pair 1 at 8³. The other
pairs reversed the order. Times in seconds are medians of the slowest
rank per run. Memory is the highest peak among ranks and repetitions.

| Job | Cells | Nodes | Pairs | Prior s | Owner s | Prior KiB | Owner KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5650 | 4³ | 1 | 4 | 12.206 | 12.224 | 185,388 | 186,412 |
| 5651 | 4³ | 2 | 4 | 12.326 | 12.290 | 190,224 | 190,320 |
| 5652 | 8³ | 1 | 2 | 142.670 | 143.054 | 262,828 | 262,760 |
| 5653 | 8³ | 2 | 2 | 142.383 | 142.434 | 267,112 | 268,112 |

| Cells | Prior bytes | Owner bytes | Extra bytes | Increase |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 18,596,572 | 18,681,388 | 84,816 | 0.456% |
| 8³ | 161,844,156 | 161,994,604 | 150,448 | 0.093% |

The [transport audit](owner_gas_close.py) checks received bytes summed
over all ranks, excluding agreement collectives and network overhead.
The two placements agree on each total. Each remote gas row previously
occupied 40 bytes. A subscription uses 56 bytes with its ordinal and
tick. Over four closes the ordered reduction, acknowledgements and hash
exchanges add 72,528 bytes at both sizes. Together these changes
increase total traffic. Keep this option experimental. The jobs used
distinct CPU bindings within each run and shared the nodes with other
workloads. These short runs establish no reproducible speedup.

## Integrity and restart

All 12 pairs matched the native checkpoint byte for byte and agreed
on the entire tick history. Across builds the [test](test_owner_gas_close.py)
verifies both binary identities and seals independently, then compares
11,214 bytes at 4³ and 86,478 at 8³ with the writer-only reference.
It checks each closing cut against the next opening where applicable,
the ordered reduction traffic and the per-rank work changes.

Job 5647 migrated 20 cells. Each rank reported rejection of changed gas,
receipt and owner digest values and a successful retry. The run repeated
the opening, column, magnetic rate, flux and restart witness faults.
The separate MPICH matrix and general nonlinear topology changes
require their own tests.

## Reproduction

Use the [build and run_gas function](STENCIL_OPEN.md#reproduction).
Reserve two physical cores per rank for timings.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_owner_gas_close.py -v
result=$(mktemp -d)
run_gas "$result/prior4.bin" "" --stencil-open --compact-columns --writer-rates
run_gas "$result/owner4.bin" "" --stencil-open --compact-columns --writer-rates --owner-gas-close
cmp "$result/prior4.bin" "$result/owner4.bin"
run_gas "$result/prior8.bin" 8 --stencil-open --compact-columns --writer-rates
run_gas "$result/owner8.bin" 8 --stencil-open --compact-columns --writer-rates --owner-gas-close
cmp "$result/prior8.bin" "$result/owner8.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct owner-gas-close
```
