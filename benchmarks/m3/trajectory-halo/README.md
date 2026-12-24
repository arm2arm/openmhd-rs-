# Periodic trajectory halos for moving Voronoi cells

17 December 2026 UTC · [Solver and MPI examples](https://github.com/arm2arm/openmhd-rs-/commit/7ddb26ba785531965d4789feb758f50be80bec04)

At 32³ on eight ranks the largest search index held 10,400 of 32,768 trajectories (31.74%).
The measurements below count trajectories stored by the path index.
The accepted geometry, velocities in the fluid driver, synchronized
state and static restart parent still impose global storage costs.
This experimental switch leaves all defaults unchanged.

## How a rank finds all possible contacts

The [builder](../../../crates/moving-mesh/src/three_d/oracle/indexed/discovery/trajectory.rs)
accepts a sorted directory of permanent IDs and rank assignments, one
common drift velocity and the local generators with their velocities.
It reuses the [periodic clipping directory](../../m4/moving-bins/owners/scaling/compact/SITE_COVER.md).
One four-byte tag per site describes its bin and an upper bound on the
squared distance to its farthest corner. The directory is still global.

Each rank reports a velocity witness for the largest displacement in
the common frame. The ranks compare the squared lengths using the
original dyadic inputs. For duration Δt the bound M is the maximum
frame-relative speed times Δt. For an upper bound R on the covering
radius, every possible contact starts at distance at most 2R + 4M.
The exchange includes bins up to squared distance 8R² + 32M² so
the [complete search](../swept-cover/README.md) and its broad image
counts are covered as well. Periodic wrapping and ties are included.

For every bin containing an owned generator, the exchange also
includes all other generators in the same bin. Each rank therefore
reconstructs the exact minimum corner radius per such bin. Taking
the maximum across these bins using one position witness per rank
restores the same radius as the full search. The final owner proofs
use the original sharp exclusion, plane budget and first-event order.
As in the full index, search limits are hard failures. Rounding the
routing bound up may exhaust a bin budget earlier than the full
index. A halo entry cannot itself be queried as an owner. A missing, damaged
or misrouted packet stops the collective. Ranks without cells must
participate with empty contributions.

## Per-cell comparisons

The [MPI example](../../../apps/openmhd-mpi/examples/trajectory-halo.rs)
compares both candidate counts and the fixed-support verdict of every
owned cell against the full index. Events count cells that require
event resolution. These are geometry checks, without fluid updates.
The periodic unit cube uses binary64 positions, a reproducible jitter,
nonzero windings and a velocity field (8 + y/32, −4 + z/32, x/64) for
Δt = 1/128. The uneven cut owns 1, 511, 0 and 0 sites respectively.
Bytes sum the measured receives across ranks for index setup.
The full comparison index is built separately.

<!-- replay: python3 verify_halo.py -->

| Cells | Cut | MPI × threads | Peak sites per rank | Retained | Events | Broad sites | Tight sites | Bytes received |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | Uneven | 4 × 1 | 512 | 100.00% | 67 | 41,698 | 14,276 | 35,404 |
| 8³ | Peano–Hilbert | 8 × 1 | 512 | 100.00% | 67 | 41,698 | 14,276 | 345,240 |
| 16³ | Peano–Hilbert | 4 × 2 | 3,072 | 75.00% | 445 | 333,806 | 116,002 | 713,980 |
| 16³ | Peano–Hilbert | 8 × 1 | 2,592 | 63.28% | 445 | 333,806 | 116,002 | 1,490,072 |
| 32³ | Peano–Hilbert | 8 × 1 | 10,400 | 31.74% | 3,657 | 2,677,178 | 963,650 | 4,996,248 |

## Coupled restarts

| Cells | MPI × threads | Proofs | Peak sites per rank | Received (MiB) | Proof time (s) | Advance time (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 192 | 64 | 17.987 → 18.085 | 1.918 → 1.245 | 10.528 → 4.343 |
| 8³ | 4 × 2 | 1,536 | 512 | 158.836 → 159.365 | 23.693 → 7.163 | 81.202 → 16.241 |
| 8³ | 8 × 1 | 1,536 | 512 | 296.234 → 297.551 | 14.523 → 6.714 | 100.181 → 15.862 |

Arrows go from full to distributed search, both using the tighter
distance bound. Each run resumed the two-rank irregular Lloyd
checkpoint for 14 updates with three window openings. The six
continuations matched the respective serial checkpoints byte for
byte and reproduced the tick histories, including all pending-cell
diagnostics. The counts for magnetic reconstruction and trajectory
candidates agreed for each rank and update. The 4³ fault run checks
the existing rollback and retry path. A separate three-rank Rust
test corrupts an incoming trajectory block, requires all ranks to
reject it, then changes the cut and repeats the comparison.

These are individual MPICH runs on REANA. Received data covers
the whole solver comparison. Proof time is the maximum across ranks
of accumulated opening proof times and is part of the advance.
The measurements do not establish an overall speedup. The 4³ and 8³
coupled runs retained every site on the busiest rank. At 8³ with
eight ranks the additional traffic was 1.317 MiB across the ranks.
Multi-node scaling and measurements of total solver memory remain
open.

## Reproduction

The [records](../../../tests/reference/m3_trajectory_halo/7ddb26ba78)
contain hashed workflow identities and the native restart files.
Use Python 3.11 or later at the repository root.

```sh
python3 -B benchmarks/m3/trajectory-halo/verify_halo.py
python3 -B benchmarks/m3/trajectory-halo/test_halo.py -v
```

For the coupled test follow the [owner slope commands](../owner-slopes/README.md).
Keep `--owner-slopes` in both arms. Immediately after it, use
`--path-halo` for the pending prefix, then compare `--tight-path`
and `--path-halo` on continuation. The [coupled runner](case.py)
and [spatial runner](patch.py) give the full invocations.

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
    --target-dir target --features large-geometry-budget --example trajectory-halo
driver="$PWD/target/release/examples/trajectory-halo"
mpiexec -n 4 "$driver" idle 8 1
mpiexec -n 8 "$driver" irregular 8 1
mpiexec -n 4 "$driver" irregular 16 2
mpiexec -n 8 "$driver" irregular 16 1
mpiexec -n 8 "$driver" irregular 32 1
```

## Next two-node measurement

On Slurm, first repeat the uneven 8³ test and the 4³ pending
restart with a different reader rank. Stop at the first discrepancy
in an owner verdict, rank history, candidate count or checkpoint.
Pin one process per core for the following single-worker comparisons.

* Hold the 16³ trajectory fixture fixed at 12, 24, 48 and 96 ranks.
  At 48 ranks compare one node with 24 ranks on each of two nodes.
  At 96 ranks use 48 on each node.
* For a weak scaling comparison use 8³ on 12 ranks and 16³ on
  96 ranks. Both have 42⅔ cells per rank on average. Report the
  actual per-rank work and the maximum retained trajectory count.
* For the coupled irregular Lloyd run use the supported 8³ input.
  Resume on 96 ranks from an eight-rank prefix and reverse the cut.
  Rotate the reader and reverse the order of the two search modes.
  Check serial tick histories and final bytes for each build.
  Keep solver, setup, communication and memory observations separate.

The example's 16³ and 32³ data exercise the geometry kernel alone.
The coupled irregular example accepts 4³ and 8³. A coupled weak
scaling study at larger sizes still needs its own validated inputs.
