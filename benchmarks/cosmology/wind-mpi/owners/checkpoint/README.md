# Batched MPI checkpoints on the wind and black hole test

30 December 2026 UTC · [Protocol](PROTOCOL.md) · [Measurements](results.json) · [Previous runs](../domains/README.md)

**The three saves in the full 32³ run took 0.266 s on four ranks and
0.422 s on eight.** Saving took about 79% and 80% less time than in
the previous runs. Each run used one shared-memory group. We have
one observation per layout, so the timings cannot establish
multi-node performance or separate batching from storage variability.

## What was measured?

The manufactured source problem at 32³ includes 65,536 stars, 32,766
wind pairs and four active particle-clock levels. The restart reads
the earlier four-rank history and executes just the second step on
eight ranks. In every case the new output matches the corresponding
previous checkpoint and physical tables byte for byte, excluding
only the elapsed column in `history.tsv`. The rank layout, number of
steps and MPI traffic counters also match.

| Grid | Ranks | Saves | Previous save total (s) | New save total (s) | Row writes (s) | Sync (s) | Driver (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16³ | 8 | 3 | 1.034 | 0.515 | 0.185 | 0.177 | 2.577 |
| 32³ | 4 | 3 | 1.288 | 0.266 | 0.021 | 0.141 | 20.183 |
| 32³ | 8 | 3 | 2.138 | 0.422 | 0.232 | 0.219 | 10.826 |
| 32³ | 4 → 8 | 2 | 1.661 | 0.345 | 0.159 | 0.158 | 5.394 |

Each column reports the maximum rank's cumulative time for that
phase. Different ranks can supply the maxima. The row-write and sync
phases are inside the save phase and their displayed maxima need
not add up to its maximum. The restart took 1.174 s to load, of
which the largest measured rank time for reading rows was 0.00539 s.

## Layout and replay

At source `6c280ce04` each writer combines up to 32 adjacent 256-row
pages per species with their existing digests. The 32³ file still
uses 512 pages and a 2,048-byte header. Counting complete payload
and digest transfers from the layout gives 1,024 formerly and 16
or 24 now on four or eight ranks. This excludes the header and
retries after short writes. The largest requests were 984,064
and 918,528 bytes respectively. Each writer keeps its own range.

From the repository root, replay the [eight unit controls](evidence/controls.json)
and [four REANA profiles](evidence/runs.json) against the earlier
files and [recorded timings](evidence/wall.json) with Python 3.12.

```sh
p=benchmarks/cosmology/wind-mpi/owners/checkpoint
python3 -B "$p/verify_io.py" | cmp - "$p/results.json"
```

The [verifier](verify_io.py) checks historical receipts, input
digests, physical records and phase counters. The [earlier
driver](../single-pass/execute_case.py) and its inputs were unchanged.
Future timing comparisons require repeated jobs with recorded node
placement and storage conditions.
