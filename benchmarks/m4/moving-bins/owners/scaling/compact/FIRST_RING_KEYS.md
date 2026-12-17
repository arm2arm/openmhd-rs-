# Recovering periodic stencils from direct neighbours

On the 8³ Lloyd shear with eight MPI ranks, first-ring storage
reduced the combined size of the sample ordinals, trajectory images
and direct indices from **3,712,576 to 714,736 bytes** at
the first synchronization. Each of the 16 updates matched serial.
The ranks received the same application bytes with either setting.

## Which neighbours are required

A quadratic fit on this mesh normally visits two rings of faces.
If that fit is ill-conditioned the operator can try a third ring.
The [full-key reference](SPARSE_SETUP.md) remembers every accepted
pair of real cell and periodic image, plus the indices of its direct
neighbours. In `--first-ring-keys` each rank remembers only the direct
pairs, the accepted depth, the sample count and whether a nonzero
periodic image brings the walk back to its starting cell.

The [operator](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local/rings.rs)
adds signed trajectory offsets along each path. The winding of an
intermediate cell cancels. It removes the centre at zero offset,
retains its other images and counts each distinct pair once. It
compares the ordered pairs, ring depth and first-ring membership
with a new fit using wrapped coordinates on the current mesh.
Overflow, changed keys and a change of depth all stop the update.
Distances, areas and coefficients are computed on the new mesh.

For an MPI subscription only the set of real owners matters.
A rank without a particular fit walks the real graph to the
accepted depth. The recorded centre flag distinguishes a return
to the origin from a distinct periodic sample of the same cell.
The [transpose](../../../../../../crates/mhd-vector-pot/src/moving3/projection/columns.rs)
uses a fit once for its centre and all incident non-self outputs.
Tests compare these subscriptions with the original face traversal
on uneven cuts and a rank with no cells.

## Storage at the fourth tick

Totals sum all ranks. On this 64-bit build each sample uses eight
bytes for its real ordinal. Every periodic image in this fixture
fits in three signed bytes. Explicit lists also store one byte per
direct index. The first-ring lists need no such indices. A large
winding can still require 24 image bytes. Receive counts cover
the complete trajectory, including rejection and retry on the 4³
three- and eight-rank runs.

| Side | Ranks × workers | Full samples | Direct samples | Full bytes | Direct bytes | Saved | Bytes received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 16,560 | 3,222 | 185,382 | 35,442 | 80.9% | 16,550,572 |
| 4³ | 4 × 2 | 22,080 | 4,296 | 247,176 | 47,256 | 80.9% | 17,864,284 |
| 4³ | 8 × 1 | 44,160 | 8,592 | 494,352 | 94,512 | 80.9% | 45,232,968 |
| 8³ | 4 × 2 | 165,800 | 32,488 | 1,856,288 | 357,368 | 80.7% | 160,024,412 |
| 8³ | 8 × 1 | 331,600 | 64,976 | 3,712,576 | 714,736 | 80.7% | 297,277,980 |

These counts exclude row headers, temporary sets and the current
fits. They measure only the stored index and image arrays.
The direct graph still exists on every rank. Site coordinates,
surface measurements, generator velocities and the common-clock
path retain global dependencies. Peak memory and scaling across
nodes need separate measurements.

## Time on four ranks

Six REANA workflows each ran the same executable twice with four
ranks and two workers per rank on eight CPUs and 8 GiB. Three
started with full keys, three with the first ring. These wall times
include MPI startup, diagnostics and output. Every pair matched the
16 intermediate checkpoint hashes. First-ring storage was faster
in 3 of six pairs. The measurements cover this short test only.

| Pair | First | Full keys (s) | First ring (s) |
| --- | --- | ---: | ---: |
| 1 | Full keys | 283.807 | 141.077 |
| 2 | First ring | 192.217 | 226.400 |
| 3 | Full keys | 155.332 | 182.202 |
| 4 | First ring | 179.208 | 163.543 |
| 5 | Full keys | 222.866 | 115.703 |
| 6 | First ring | 118.278 | 213.913 |
| Median | Both | 185.712 | 172.872 |

## Checkpoint replay and rollback

[Initial build](https://github.com/arm2arm/openmhd-rs-/commit/02875e2dd10d8d5d703686ab2c4640dfe3afcd2e)
stopped on the first update after a two-to-four rank restart.
The native reader had already replayed the pending ticks in serial.
It carried the full table into the distributed trial. Rank 2
reported `wrong operator setup coverage`. The archive keeps a
redacted failure record, including the input and job log hashes.

[Reviewed build](https://github.com/arm2arm/openmhd-rs-/commit/ec8e52269909a6a4b43df0a44ddbdb0c919c14b7)
checks every reconstructed sample against the replayed keys and
requires rank agreement before replacing the table. The first
resumed step used the requested storage. The restart preserved
32 pending cells, matched serial for the remaining 14 updates and
ended with the same native bytes. The four-rank fault run reproduced
all 12 rollback and retry records per rank.

## Two-node check on Slurm

One Rust 1.97.1 build linked against Open MPI 5.0.10 ran the same
8³ shear with one thread per rank. Each of the 16 updates produced
the same physical diagnostics and checkpoint digest as the local
serial run. Final native files also matched byte for byte. The
[records](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/slurm.json.gz)
include the measured core binding of each rank with anonymized
node numbers. Each placement used distinct cores.

| Storage | Nodes | Ranks per node | Wall time (s) | Application bytes received |
| --- | ---: | ---: | ---: | ---: |
| Serial | 1 | 1 | 371.951 | 0 |
| First ring | 1 | 8 | 65.333 | 297,277,980 |
| Full keys | 2 | 4 | 65.899 | 297,277,980 |
| First ring | 2 | 4 | 65.440 | 297,277,980 |
| First ring | 2 | 48 | 25.194 | 2,290,228,908 |

These are single observations, including launch time. The smaller
jobs shared nodes. The 96-rank job used both nodes alone. This
512-cell check shows that the solver works across the two nodes.
It cannot establish strong scaling. Even with first-ring keys,
total receives rose by a factor of 7.7 from eight to 96 ranks.

The [Slurm checkpoint](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/openmpi.bin.gz)
reproduced all 86,478 comparable bytes of the earlier Slurm run
after independent fingerprint and seal checks. Against REANA,
the exact same [2,113 byte differences](OWNER_CLOSE_MATRIX.md)
recurred at the same offsets and with the same values. All 512
cell IDs, positions, windings and five conserved gas components
agreed. Maximum absolute differences in generator velocity,
vector potential and cleaning scalar were respectively
4.16 × 10⁻¹⁷, 5.79 × 10⁻²⁴ and 1.08 × 10⁻³⁰ in code units.
The comparison preserves the same-build restart requirement.

To rerun on Slurm, copy the [runner](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/slurm_case.py.txt)
as `case.py` next to the release example `moving-owners-mpi`
named `driver`. Save `git rev-parse HEAD` in `revision` at build time
and run `sha256sum driver > binary.sha256`. Use a separate empty
subdirectory per allocation, one CPU per task and 16 GiB per
node. Keep Rayon and BLAS at one thread per process. For serial
use `srun --cpu-bind=cores -n 1 -c 1 python3 -B ../case.py serial`.
For MPI use `python3 -B ../case.py trial` (or `prior` for full keys)
in the batch script. The runner invokes `mpirun` for every task
in the allocation and checks process affinity.

## Reproduction

Use the [eight-rank commands](SPARSE_SETUP.md#run-the-eight-rank-comparison)
with `--sparse-setup` for full keys. Use a fresh directory and replace
that option with `--first-ring-keys` for the direct graph.
The periodic binary64 ideal-MHD [shear fixture](OWNER_INCIDENCES.md#what-changes-in-the-solver)
uses code units, Lloyd motion and mixed dyadic clocks. The new
option leaves the Peano–Hilbert cut, flux ordering, physical
operators and native format unchanged.

REANA passed formatting, strict Clippy, 1,066 workspace
tests and 3 MPI library tests. The ten large geometry tests have
[separate Slurm records](../../../../../../docs/M5_GEOMETRY_RELEASE.md).
The [single-case runner](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/ring_case.py.txt) and
[paired runner](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/time_pair.py.txt) produced the
[solver records](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/reana.json.gz) and [timings](../../../../../../tests/reference/m3_first_ring_keys/ec8e522699/timings.json.gz).
From this directory use Python 3.10 or later to replay the checks.

```sh
python3 -B test_close_first_ring.py -v
python3 -B first_ring_rows.py
```
