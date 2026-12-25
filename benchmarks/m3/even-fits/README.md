# Even shares of the curl fits: results

With deforming cells, one interval of the 64³ standing wave now takes 287 s instead of 322 s on eight nodes, 11% less. On two nodes it takes 5% less.
Fixed cells hardly use these parts, and their times change by 1% or less. The state stays the same to the last bit.
The [protocol](PROTOCOL.md) was registered before the runs, and **all three checks pass**.

<!-- replay: python3 ../pairs.py faef297d 8cf3c102 -->

| Cells | Nodes | Time, old → new | Change | Largest process, old → new |
| --- | ---: | ---: | ---: | ---: |
| Deforming | 2 | 596.2 → 569.3 s | −5% | 27.4 → 27.5 GB |
| Deforming | 8 | 322.3 → 286.6 s | −11% | 16.0 → 16.5 GB |
| Fixed | 2 | 317.4 → 318.2 s | 0% | 11.0 → 11.0 GB |
| Fixed | 8 | 172.6 → 170.9 s | −1% | 7.3 → 7.4 GB |

Seconds of the first process with deforming cells:

| Part | 2 nodes, old → new | 8 nodes, old → new |
| --- | ---: | ---: |
| Fits of the curl | 63.6 → 45.4 | 46.7 → 20.9 |
| Sweeps, with the graph | 48.6 → 34.3 | 45.2 → 32.6 |
| Cutting the cells | 149.6 → 148.4 | 51.4 → 50.9 |
| Solve of the projection | 324.7 → 330.7 | 159.1 → 160.8 |

- **Fits:** they now gain from more nodes, 2.2 times from two to eight. Before it was 1.4 times.
- **Sweeps:** half of the first solves are gone, but every process still solves the whole graph. More nodes do not make this faster.
- **Solve of the projection:** it takes more than half of the interval on eight nodes. Its Fourier part gains 2.1 times from four times more nodes.
- **Two to eight nodes:** the whole interval gets 2.0 times faster with deforming cells and 1.9 times with fixed ones. With the
  [own faces](../own-faces/README.md) it was 1.8 and 1.7 times, measured in different jobs.

The old program is that of revision `faef297d`, the new one `8cf3c102`. Each node ran two processes of 23 threads. There is one run per
layout, so changes of a few percent may be scatter. All rows are in [results.tsv](results.tsv).
