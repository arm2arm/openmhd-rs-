# Publishing moving mesh measurements by MPI rank

On the 8³ Lloyd gas mesh with eight ranks, grouping the results of
clipping and measuring the mesh cut the received metric payload by
**40.71%** over 16 ticks. Total application receives
fell by **5.64%**. The gas states and native checkpoints
matched the serial trajectory on all five MPI layouts.

The [driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
accepts `--rank-drift-metrics` after
`--owner-close-tensors`. The comparison uses the
[previous tensor route](OWNER_CLOSE_TENSORS.md) in the same binary.
Both runs use identical timestep choices, Peano–Hilbert ownership,
flux producers and Lloyd regularization. The new option applies to
irregular mixed windows and their synchronized ends. A switch to a
common clock still rebuilds complete geometry.

## Why the payload changes

The [publisher](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/publish/blocks.rs)
divides the permanent cell order into tiles of at most 512 cells.
Each contributing rank sends one sealed record per tile. The reader
iterates over the original cell order using the ownership directory.
It rejects missing and excess records, stale generations, wrong
origins, reordered cell indices and trailing bytes. Each producer
checks the digest of its original bytes. All ranks agree on the
ordered digests, including ranks that own no cells in the tile.

The clipping work counters add exactly and the three closure residuals
use maxima. Only the owner computes these statistics from its local
cells. Cell volumes, centroid offsets, second moments and radii retain
their binary64 values. The previous record used 273 bytes per cell
and 56 per published face for these symmetric tensors. The new record
uses 192 bytes per owner block, 97 per cell and 41 per face. Both
formats can carry the three lower tensor entries if symmetry fails
a bitwise comparison.

The face producer compares the measured plane distance with the dot
product of the centroid offset and the normal. It sends eight extra
bytes whenever the bits differ. Receivers rebuild the normal from
the lifted periodic separation with the transmitted image. Incident
owners compare the complete surface and translation against their
independent measurements. All ranks compare ordered digests of the
replayed quantities, including the distance, before accepting a tile.

## Received bytes

The metric columns sum the remote sealed bodies during the 16
accepted ticks. The total columns include other communication, MPI
row framing and the deliberately rejected two-tick trials on three
and eight ranks at 4³. They exclude low-level transport overhead and
agreement collectives. These counts measure the application protocol.

| Mesh | Ranks × threads | Metrics before | Metrics after | Saved | Total before | Total after | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 1,521,408 | 921,632 | 39.42% | 17,225,788 | 16,513,708 | 4.13% |
| 4³ | 4 × 2 | 2,282,112 | 1,391,664 | 39.02% | 18,754,540 | 17,815,132 | 5.01% |
| 4³ | 8 × 1 | 5,324,928 | 3,333,232 | 37.40% | 47,464,554 | 45,103,944 | 4.97% |
| 8³ | 4 × 2 | 17,625,216 | 10,412,784 | 40.92% | 167,258,156 | 159,631,196 | 4.56% |
| 8³ | 8 × 1 | 41,125,504 | 24,382,512 | 40.71% | 314,063,084 | 296,360,476 | 5.64% |

On 8³ with eight ranks, the number of published records fell from
8,192 to 128. The metric bodies saved 16,742,992
received bytes. Each removed record eliminates 17 bytes of framing
at each of seven peers, accounting for another 959,616 bytes. The
combined saving was 17,702,608 bytes. Every rank still
reconstructs the ordered cell and face catalogue.

## Independent geometry controls

The [geometry driver](../../../../../../apps/openmhd-mpi/examples/drift-sites.rs)
applies a periodic wrap and shear to a jittered mesh. It compares all
cells, ordered incidences, surfaces, required tensors, incident
polygons and vertex supports with a separate rebuild from the full
endpoint list. Flux producers cycle independently of cell ownership.
The scaled box has widths 1.25, 1.5 and 1 in code units. The last
column counts faces requiring the additional distance word.

| Mode | Mesh | Ranks × threads | Active ranks | Tiles | Blocks | Faces | Explicit distances |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| blocks-idle | 16³ | 4 × 2 | 3 | 8 | 24 | 32,746 | 0 |
| blocks-idle | 2³ | 4 × 1 | 3 | 1 | 3 | 59 | 0 |
| blocks | 16³ | 8 × 1 | 8 | 8 | 32 | 32,746 | 0 |
| blocks-scaled | 4³ | 4 × 1 | 4 | 1 | 4 | 503 | 252 |

The 16³ cases cover one geometry update. The largest coupled trajectory
in this comparison uses 8³ cells.

## Timing and memory on REANA

| Mesh | Ranks × threads | Before (s) | After (s) | Peak before (MiB) | Peak after (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 49.47 | 45.90 | 49.7 | 49.2 |
| 4³ | 4 × 2 | 56.99 | 24.07 | 45.1 | 46.0 |
| 4³ | 8 × 1 | 93.77 | 12.69 | 44.5 | 45.9 |
| 8³ | 4 × 2 | 165.85 | 143.02 | 120.4 | 120.3 |
| 8³ | 8 × 1 | 181.16 | 154.83 | 115.0 | 114.5 |

Each time covers one invocation, including MPI startup and validation
output. Peak memory is the maximum reported by any rank. Worker
placement was uncontrolled. The paired measurements establish the
byte counts. Speed and memory scaling still need repeated Slurm runs
on matched nodes.

## How to verify

[Source 1e9ebbd6a5](https://github.com/arm2arm/openmhd-rs-/commit/1e9ebbd6a5f948d9b1a2e8be7fc3a20be87af487) ·
[Trajectory runner](../../../../../../tests/reference/m3_rank_drift_metrics/1e9ebbd6a5/block_case.py.txt) ·
[Geometry runner](../../../../../../tests/reference/m3_rank_drift_metrics/1e9ebbd6a5/drift_case.py.txt) ·
[REANA evidence](../../../../../../tests/reference/m3_rank_drift_metrics/1e9ebbd6a5/reana.json.gz) ·
[Independent audit](rank_blocks.py)

Run `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_blocks.py -v`
from the repository root. The test verifies both build records, the
19 distinct case receipts, per-rank communication and every recorded
tick. It also checks the previous build after separately verifying
the build-dependent fields and native seals. The pending checkpoint
at tick two moved from two to four ranks with 32 pending cells.
The four-rank fault run removed a remote block and separately changed
one low bit of a volume under a fresh checksum. Both trials failed
collectively, restored the accepted parent and matched serial on retry.
