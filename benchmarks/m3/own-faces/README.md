# Faces of own cells: results

Processes no longer keep the polygons of all faces. For the 64³ standing wave with deforming cells, the largest process
now holds 16.0 GB instead of 24.4 GB on eight nodes, a third less. On two nodes it holds 26.9 GB instead of 33.2 GB. The state stays the same to the
last bit. The run is up to 6% faster. The [protocol](PROTOCOL.md) was registered before the runs, and **all three checks pass**.

<!-- replay: python3 ../pairs.py 6bb96c48 b9ceae24 --memory-change -->

| Cells | Nodes | Time, old → new | Change | Largest process, old → new | Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deforming | 2 | 604.4 → 587.6 s | −3% | 33.2 → 26.9 GB | −19% |
| Deforming | 8 | 357.3 → 334.6 s | −6% | 24.4 → 16.0 GB | −34% |
| Fixed | 2 | 322.5 → 314.5 s | −2% | 13.0 → 10.9 GB | −16% |
| Fixed | 8 | 182.4 → 181.9 s | 0% | 10.1 → 7.6 GB | −25% |

**Four times more nodes make the run only 1.8 times faster** with deforming cells (587.6 → 334.6 s), and 1.7 times with fixed cells.

Seconds of the first process with deforming cells, new program:

| Part | 2 nodes | 8 nodes | Faster by |
| --- | ---: | ---: | ---: |
| Cutting the cells | 123.0 | 27.0 | 4.6 |
| Fourier part of the solver | 110.5 | 56.7 | 1.9 |
| Operators | 78.4 | 52.6 | 1.5 |
| of these, fits of the curl | 62.7 | 46.7 | 1.3 |
| Sweeps of the solver | 44.1 | 48.6 | 0.9 |

The fits and the sweeps hardly gain from more nodes. They are the next step.

The old program is that of revision `6bb96c48`, the new one `b9ceae24`.

## Sending the shared numbers once

The second version (`faef297d`, amendment 1) puts the surface numbers that every process needs into one message instead of one copy per
receiver. It passes the same check and **saves almost nothing** in these runs:

<!-- replay: python3 ../pairs.py b9ceae24 faef297d --job B --no-change -->

| Cells | Nodes | Time, first → second version | Largest process |
| --- | ---: | ---: | ---: |
| Deforming | 2 | 593.0 → 592.4 s | 27.1 → 26.9 GB |
| Fixed | 2 | 314.6 → 315.4 s | 10.9 → 11.0 GB |

With four processes there are only three receivers. The copies would grow with the number of processes. The second version was not
run on eight nodes, so that is not measured.

- **Check 1:** each kind of cells has one state hash in all runs of all three programs. The rows are in [results.tsv](results.tsv).
- **Check 2:** the unit tests pass.
- **Check 3:** with deforming cells on eight nodes, the largest process needs 8.3 GB less than with the old program.
- **One run each.** The first version took 587.6 s in one job and 593.0 s in the other, so changes of a few percent may be scatter.
- **Still complete on every process:** the state, the cells, and area, normal, centroid and covariance of every face, together with the
  tables built from them. The M3 item on the distributed geometry catalogue therefore stays open.

Each node ran two processes of 23 threads.
