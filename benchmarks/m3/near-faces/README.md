# Faces near the own cells: results

Processes no longer store the faces of the whole mesh. On eight nodes, one group of eight steps of the 64³ standing wave with deforming cells
now takes 235 s instead of 285 s, and the largest process needs 5.9 GB instead of 12.7 GB. Fixed cells gain as well.

The [protocol](PROTOCOL.md) was registered before the runs, and **all three checks pass**. The states are the same to the last bit, and so
are the printed errors, divergences and gas budgets. The unit tests pass.

<!-- replay: python3 ../pairs.py 2909bf35 a8f3aed2 --memory-change -->

| Cells | Nodes | Time, old → new | Change | Largest process, old → new | Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deforming | 2 | 566.5 → 518.4 s | −8% | 20.2 → 14.2 GB | −30% |
| Deforming | 8 | 284.7 → 234.8 s | −18% | 12.7 → 5.9 GB | −53% |
| Fixed | 2 | 319.7 → 302.0 s | −6% | 11.0 → 7.3 GB | −33% |
| Fixed | 8 | 171.8 → 148.5 s | −14% | 7.4 → 3.0 GB | −60% |

Seconds of the first process on eight nodes with deforming cells:

| Part | Old | New |
| --- | ---: | ---: |
| Solve of the projection | 160.3 | 158.2 |
| Cutting the cells | 50.5 | 48.8 |
| Sweeps, with the graph | 33.5 | 21.7 |
| Operators, with the fits of the curl | 26.3 | 19.0 |
| Rates | 16.7 | 5.9 |
| Ledger of the faces | 10.8 | 1.2 |

- **Why it is faster:** the old program handled the results of all faces in every process. This work hardly shrank with more nodes.
- **More nodes:** from two to eight nodes the group gets 2.2 times faster with deforming cells and 2.0 times with fixed ones.
- **What takes the time now:** the solve of the projection, two thirds of the group on eight nodes.
- **Still complete on every process:** the state, and position, volume and centroid of all cells. The solver of the sweeps gets all edges of the
  mesh. Memory per process therefore still grows with the size of the whole problem, only much more slowly.

The old program is that of revision `2909bf35`, the new one `a8f3aed2`. Each node ran two processes of 23 threads. There is one run per
layout, so changes of a few percent may be scatter. All rows are in [results.tsv](results.tsv).
