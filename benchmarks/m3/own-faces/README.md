# Faces of own cells: results

Processes no longer keep the polygons of all faces. On two nodes, the largest process of the 64³ standing wave with
deforming cells now holds 26.9 GB instead of 33.2 GB. The state stays the same to the last bit, and the run is hardly faster.
The [protocol](PROTOCOL.md) was registered before the runs.

**The eight-node runs, and with them check 3, are pending.**

| Cells | Nodes | Time, old → new | Change | Largest process, old → new |
| --- | ---: | ---: | ---: | ---: |
| Deforming | 2 | 604.4 → 587.6 s | −3% | 33.2 → 26.9 GB |
| Fixed | 2 | 322.5 → 314.5 s | −2% | 13.0 → 10.9 GB |

The old program is that of revision `6bb96c48`, the new one `b9ceae24`.

## Sending the shared numbers once

The second version (`faef297d`, amendment 1) puts the surface numbers that every process needs into one message instead of one copy per
receiver. It passes the same check and **saves almost nothing** in these runs:

| Cells | Nodes | Time, first → second version | Largest process |
| --- | ---: | ---: | ---: |
| Deforming | 2 | 593.0 → 592.4 s | 27.1 → 26.9 GB |
| Fixed | 2 | 314.6 → 315.4 s | 10.9 → 11.0 GB |

With four processes there are only three receivers. The copies would grow with the number of processes. That was not measured.

- **Check 1:** each kind of cells has one state hash in all runs of all three programs. The rows are in [results.tsv](results.tsv).
- **Check 2:** the unit tests pass.
- **One run each.** The first version took 587.6 s in one job and 593.0 s in the other, so changes of a few percent may be scatter.
- **Still complete on every process:** the state, the cells, and area, normal, centroid and covariance of every face, together with the
  tables built from them. The M3 item on the distributed geometry catalogue therefore stays open.

Each node ran two processes of 23 threads.
