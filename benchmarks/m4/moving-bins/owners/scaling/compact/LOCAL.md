# Rank-local geometry during predictive Lloyd regularization

The irregular gas trial matched the serial scientific history and
final checkpoint. Each of four ranks retained 16 of 64 cells per
prediction. Exchange grew by 1.96% overall on this small mesh. Keep
the new route opt-in. The [registered protocol](../../geometry/opening/LOCAL.md)
covers the temporary Lloyd calculation only.

## Which data move

At the start of each window, split the sites by the same equal-weight
Peano–Hilbert cut as the [owner proof run](OWNER_PROOFS.md). The
accepted parent and ordered sites are still available on every rank.
For each block of at most 512 sites, clip on the assigned rank, prove
the cover and compute the volume and centroid. The full compact
certificate includes touching planes even when the contact has zero area.
It travels once to each remote rank incident on an actual polygon.

A rank decodes the remote clip, checks its identity and retains only
the sides needed for its local cells. Both incident ranks match the exact
polygons, use the low-ID owner's face in the same periodic chart and
apply the original shared metric tests in face-key order. No partial
geometry is exposed to magnetic operators or written to disk.

All ranks receive a 216-byte sealed summary per site. This includes
the clip digest, volume, centroid offset and ordered work and storage
counters. Each producer compares its own bytes. Every rank agrees on the
summary vector and checks the compensated box volume and original work
limits. The velocity correction still uses the generator's winding
relative to the fluid-advected site and the same sound-speed cap.
Cartesian products retain their existing construction.

## Results on two nodes

Slurm jobs 4193–4199 used Rust source `12ffa3d0e151f10da0e3fc2fc9ed4a7703d141b7`
and runner `a755d243ee8a45a5bb97e98ad4a7632b5c9a8f12`. The [rank traces](../../../../../../tests/reference/m3_local_lloyd/12ffa3d0e1/slurm.json.gz)
and [summary](../../../../../../tests/reference/m3_local_lloyd/12ffa3d0e1/slurm-summary.json)
record one matched allocation per pair, four MPI ranks with two
workers per rank and one BLAS thread. Keep the [fixture conditions](../../geometry/opening/COMPACT.md#tests)
including periodic binary64 code units, γ = 5/3 and unit permeability.

| 64-cell irregular gas, four windows | Owner proofs | Local Lloyd |
| --- | ---: | ---: |
| Lloyd tessellations | 8 | 8 |
| Owner clips summed over ranks | 512 | 512 |
| Cell entries on each rank, summed over rebuilds | 512 | 128 |
| Largest per-rank sum of resident face entries | 4,296 | 1,648 |
| Imported certificates per rank, summed over rebuilds | 0 | 352 |
| Prediction bytes received over MPI | 1,320,768 | 1,580,576 |
| All measured receive bytes | 13,271,940 | 13,531,748 |
| Maximum rank motion time (s) | 2.320 | 2.289 |
| Advance time (s) | 19.382 | 19.317 |
| Wall time (s) | 24.055 | 23.900 |

The local mode received 358,656 bytes in global summaries and their
framing, plus 1,221,920 peer bytes including headers and size exchange.
Each rank imported 44 neighboring clips per rebuild on average. This
explains why more data travelled even though fewer cells and faces
remained after assembly. The measurements exclude collective agreement
hashes, as in the baseline. Counts describe the finished temporary
mesh. Peak process memory includes imported clips, pending exact
polygons, the full parent and all solver arrays. A single timing pair
cannot establish a speedup.

Both paths performed all 256 trajectory checks. The restart transferred
a checkpoint with 32 pending cells from two ranks to four and reached
the serial native image. The 8³ switching wave took no Lloyd path and
received exactly 140,145,396 bytes in both modes. The failure control
rejected a mode disagreement, checksum and generation damage, a path
fault, bad drift, damaged, missing and misrouted peer records. Every
rejection left the parent unchanged and the retry matched serial.

## Checks and reproduction

REANA passed [formatting, strict workspace Clippy and 970 tests](../../../../../../tests/reference/m3_local_lloyd/12ffa3d0e1/checks.json)
on Rust 1.85.1. All [ten release cases](../../../../../../tests/reference/m3_local_lloyd/12ffa3d0e1/release.json)
passed separately. Slurm 4180 passed seven geometry, 201 library
and 29 MPI tests and strict MPI Clippy. The [comparison against the
previous build](../../../../../../tests/reference/m3_local_lloyd/12ffa3d0e1/verified.json)
retained the same 23 library range-loop warnings on Rust 1.97.1.
Slurm 4201 re-read the native images, logs and process bindings.

From the repository root, replay the archive with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_local_lloyd.py -v
```

For another allocation, stage the [same executables and fixtures](README.md)
at the exact Rust revision above. Use the runner revision's
`submit_compact.py` with the two allocated hostnames, `--local-lloyd`
and `--afterok` followed by the build job ID. Use `review_compact.py`
from an empty output directory with the campaign path and
`--local-lloyd`. The control uses `--potential --sync-rows
--compact-lloyd --owner-proofs`. Append `--local-lloyd` for direct
peer exchange during prediction. The full accepted geometry, generator
index, synchronized state and rollback parent still limit scaling.
