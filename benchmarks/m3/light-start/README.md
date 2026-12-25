# Dropping the starting state: results

With deforming cells, a group of eight steps no longer keeps the complete state it started from. The largest process now needs 12.7 GB
instead of 16.4 GB on eight nodes, 23% less, and 20.2 GB instead of 27.4 GB on two. The time does not change.
The [protocol](PROTOCOL.md) was registered before the runs, and **all three checks pass**: the state is the same to the last bit in all
four runs, the unit tests pass, and the largest process needs less memory.

The case is one group of eight steps of the 64³ standing wave on irregular deforming cells.

<!-- replay: python3 ../pairs.py 8cf3c102 2909bf35 --memory-change -->

| Cells | Nodes | Time, old → new | Change | Largest process, old → new | Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deforming | 2 | 558.9 → 558.4 s | 0% | 27.4 → 20.2 GB | −26% |
| Deforming | 8 | 285.6 → 282.6 s | −1% | 16.4 → 12.7 GB | −23% |

- **What is kept:** where each cell started and how fast it moves. A failed step ends the run, as before.
- **What is still complete on every process:** the state, all cells, and the measures of all faces.
- **Fixed cells** do not use this path and were not run again.

The old program is that of revision `8cf3c102`, the new one `2909bf35`. Each node ran two processes of 23 threads. There is one run per
layout, so changes of a few percent in time may be scatter. All rows are in [results.tsv](results.tsv).
