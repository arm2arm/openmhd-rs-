# Moving MHD rollback across MPI ranks

Source `16ea46018948f102df66d5bda4253db3af472d41`. The [driver](backup_case.py.txt)
records each rank separately. The [archive](reana.json.gz) holds all
17 MPICH receipts, with hashes for the original workflow IDs and files.
No checkpoint fingerprint is changed. Each native restart is read by
the executable that wrote it.

Both variants use the ordered magnetic mean and gas reductions. The
trial adds `--owner-rollback`. The two rejection probes also pass
`--reject-window`. They start unweighted to force the subsequent
close-weighted Peano–Hilbert cut to change. Rejection follows two
ticks, with 32 pending cells. Three ranks transferred 16 cells
including 11 with pending updates. Eight ranks transferred 40 cells
including 20 with pending updates. Every retry reproduced the
transfer counts in each of four windows and the serial history
at all 16 ticks. A separate two-rank checkpoint resumed on four
ranks with 64 cells and 32 pending registers, matching the remaining
14 ticks and native final file.

| Fixture | Ranks × workers | Maximum backup rows per rank | Largest sealed block | Extra received bytes |
| --- | ---: | ---: | ---: | ---: |
| 4³ irregular gas | 4 × 2 | 24 of 64 | 4,344 | 98,400 |
| 8³ switching wave | 4 × 2 | 192 of 512 | 33,912 | 782,688 |
| 8³ switching wave | 8 × 1 | 96 of 512 | 17,016 | 944,736 |
| 16³ switching wave | 4 × 2 | 1,536 of 4,096 | 270,456 | 6,223,200 |
| 16³ switching wave | 8 × 1 | 768 of 4,096 | 135,288 | 7,449,696 |

The storage maximum covers the sealed opening block only. The table
reports the application receive counter over a run with single-writer
output on every tick. On the twelve mixed ticks each non-writer sends
its block to the writer. Each producer also exchanges an eight-byte
count with each peer. Extra agreement digests are outside that counter.
This experiment measures no change in global memory complexity. The
synchronized parent and accepted periodic geometry remain replicated.
All 12 [two-node runs](slurm.json.gz) matched the serial file and
history. The [paired measurements](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md)
show a modest reduction in peak process memory and slightly longer
slowest-rank times.

From the repository root, replay the measurements with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_owner_rollback.py -v
```
