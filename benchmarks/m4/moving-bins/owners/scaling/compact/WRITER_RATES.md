# Synchronized magnetic rates on one writer

The opt-in `--writer-rates` path extends [compact projection columns](COMPACT_COLUMNS.md)
for mixed timesteps on irregular periodic Lloyd meshes. At a shared
endpoint, the next window will recompute velocities and rates. Only
the restart writer needs the ordered vectors from this close.

## Delivery and restart

Each cell owner evaluates its combined potential rate, cleaning rate
and induction target, including the moving curl derivative, in its
existing Rayon pool. Each owner checks the elapsed time against the
bound for that cell. Ranks agree on the result. The extrema from
all producers supply the same macro-step bound on reopening.

Each producer sends a sealed [rate block](../../../../../../crates/mhd-vector-pot/src/moving3/stage/routing/writer.rs)
to rank zero. A sealed summary per producer carries the block digest,
clock, cut, count, solve diagnostics and timestep extrema. Empty ranks
still participate. All ranks verify their own echoed summaries and
agree on the same ordered set. The writer checks each global ordinal
against its producer and computes the curl in reference order.
After collecting the incident flux blocks, the writer computes the
ordinary full restart witness. Every peer checks the receipt before
replacing the accepted parent. No transient rate block enters the
checkpoint format.

The route still uses replicated cell data and geometry at synchronization.
The writer assembles the full magnetic vectors and fluxes. The native
restart format, common-clock fallback and solver defaults are unchanged.
These small tests cannot establish distributed full-solver scaling.

## nnewl2 measurements

Use the [periodic gas setup and units](STENCIL_OPEN.md#gas-comparisons-on-nnewl2).
Each trajectory has 16 ticks, four closes and three mixed reopenings.
Four ranks used two Rayon workers each on distinct physical cores.
The comparison uses the same executable with and without the option.
For 4³ the prior route ran first in pairs 1 and 4 and the writer route
ran first in pairs 2 and 3. At 8³ both orders ran once. Times are the
medians of the slowest rank per run. Memory is the highest rank peak.

| Job | Cells | Nodes | Pairs | Prior s | Writer s | Prior KiB | Writer KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5606 | 4³ | 1 | 4 | 12.567 | 12.554 | 185,864 | 185,312 |
| 5607 | 4³ | 2 | 4 | 12.367 | 12.376 | 190,056 | 190,876 |
| 5613 | 8³ | 1 | 2 | 143.150 | 142.977 | 263,772 | 263,640 |
| 5614 | 8³ | 2 | 2 | 143.291 | 142.888 | 267,000 | 266,352 |

| Cells | Prior bytes | Writer bytes | Saved bytes | Saved fraction |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 18,737,580 | 18,596,572 | 141,008 | 0.753% |
| 8³ | 163,058,572 | 161,844,156 | 1,214,416 | 0.745% |

The two placements agreed on received bytes summed over the four
ranks for each trajectory. These counters exclude agreement collectives
and network overhead. A prior remote row cost 200 bytes plus 17 bytes
of framing. A summary costs the same per peer. The direct exchange adds
one eight-byte size per peer. The writer receives a 128-byte header
and 64 bytes per remote row from each other producer. At 8³ the
writer owns 96 rows and receives 27,008 bytes of sealed rate blocks
per close. The other three ranks receive no rate blocks. The traffic
reduction is small relative to total traffic.

## Checks and limitations

All pairs produced byte-identical native checkpoints. Across builds,
the [checker](test_writer_rates.py) verifies the two seals and binary
identities separately, then compares the remaining 11,214 bytes at
4³ and 86,478 at 8³ with the [compact reference](COMPACT_COLUMNS.md).
The [traffic audit](writer_rates.py) checks each tick and total packet
counts before comparing all other diagnostic fields.

In job 5602, 20 cells changed owners. The four ranks rejected a wrong
ordinal, wrong tick, changed value, missing row and a changed clock
summary. The fixture also repeated earlier opening, column, flux and
receipt faults. Each failed close restored the prior parent. Resuming
from pending transfers and retrying reproduced the serial checkpoint.
The [archived records](../../../../../../tests/reference/m3_writer_rates/2b6256aac7/slurm)
cover four-rank Open MPI runs. The separate MPICH matrix requires its
own evidence. General changes of topology and convergence remain open.

## Reproduction

Use the [build commands and run_gas function](STENCIL_OPEN.md#reproduction).
Reserve two physical cores per MPI rank for timings and a separate
directory for each pair.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_writer_rates.py -v
result=$(mktemp -d)
run_gas "$result/prior4.bin" "" --stencil-open --compact-columns
run_gas "$result/writer4.bin" "" --stencil-open --compact-columns --writer-rates
cmp "$result/prior4.bin" "$result/writer4.bin"
run_gas "$result/prior8.bin" 8 --stencil-open --compact-columns
run_gas "$result/writer8.bin" 8 --stencil-open --compact-columns --writer-rates
cmp "$result/prior8.bin" "$result/writer8.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct writer-rates
```
