# Fits of own cells: results

Processes no longer store the fits and curl rows of all cells. On eight nodes,
one interval of the 64³ standing wave with deforming cells now takes 397 s
instead of 512 s, and the largest process holds 25 GB instead of 71 GB. The
state stays the same to the last bit. The [protocol](PROTOCOL.md) was registered
before the runs.

<!-- replay: python3 ../pairs.py old new -->

| Cells | Nodes | Time, old → new | Change | Largest process, old → new |
| --- | ---: | ---: | ---: | ---: |
| Deforming | 2 | 764.9 → 670.9 s | −12% | 70.0 → 34.7 GB |
| Deforming | 8 | 512.1 → 396.8 s | −23% | 70.7 → 25.4 GB |
| Fixed | 2 | 354.6 → 345.8 s | −2% | 23.7 → 13.3 GB |
| Fixed | 8 | 212.0 → 203.7 s | −4% | 23.7 → 10.4 GB |

Both checks pass. For each kind of cells, all four runs give the same state hash,
and the unit tests of the registered check pass. The rows are in
[results.tsv](results.tsv).

- **One run each.** The changes with fixed cells may be scatter.
- **Two nodes to eight.** The new program is 1.69 times faster with deforming
  cells and 1.70 times with fixed ones, on four times the nodes. The old one
  gained 1.49 and 1.67.
- **What takes the time now.** On eight nodes with deforming cells, the linear
  solves take 192 of the 397 s on rank 0. Building the cells takes 70 s.
- **Still complete on every process:** the state, the mesh and the cell geometry.
  The M3 item on the distributed geometry catalogue therefore stays open.

The program is that of revision `c2507f6c`, amendment 2 of the protocol. The two
later savings of amendment 3 were not timed. Each node ran two processes of 23
threads.
