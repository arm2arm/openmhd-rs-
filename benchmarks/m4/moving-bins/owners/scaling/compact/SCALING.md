# Scaling the predictive geometry on two nodes

Registered 15 December 2026 UTC. This isolates an irregular Lloyd
rebuild with the compact and local paths in one executable. The
[integrated comparison](../../geometry/opening/LOCAL.md) remains
the test of the MHD update and rollback.

Use a periodic unit cube, equal-weight Peano–Hilbert cell assignments,
stable generator IDs and one Rayon worker per rank. At each of 8³ and
16³ sites, displace the Cartesian cell centres independently by a
deterministic dyadic fraction of a cell width on each axis. Use the
first three SHA-256 bytes of the little-endian 64-bit ordinal. Subtract
128 from each byte and divide by 2048. Use binary64 throughout.

Run the 8³, one-rank pair first. Then run one allocation per size and
rank count (1, 2, 4, 8), split evenly across two nodes for MPI. Use
three fresh processes per rank and mode in alternating paired order.
Stop a pair on failure. Require equal binary64 centroid offsets,
IDs, positions, windings and total face counts in both modes, on all
ranks and in all repeats. Recheck the digest on the one-rank result
before accepting each larger layout. Require all cells counted once
in the local case and incident faces counted on one or two ranks.
Check CPU binding and payload accounting. Keep the generation checks
out of the payload totals as in the full solver.

Report median maximum-rank time per rebuild, maximum process high
water mark in KiB from Linux VmHWM and summed rank receive counts.
Time from just after the synchronization barrier through return of the
checked centroid rows, including local clipping and complete face
closure, excluding start-up, partition construction and digesting the
result. Memory includes process startup, the runtime and the
replicated site index. Compare 8³ at one rank and 16³ at eight for
512 cells per rank. Record any regressions. None of these measurements
qualify the other distributed stages or full-solver scaling.

## Results from 48 rebuilds on nnewl2

At 16³ on eight ranks, keeping the incident geometry reduced the
median rebuild time by **32.0%**, peak process memory by **15.6%**
and receive traffic by **59.0%**. All 48 runs reproduced the centroid
and generator digest and the total face count for their size.
[Anonymized measurements, bindings and binary hashes](../../../../../../tests/reference/m3_lloyd_scaling/0f11c9bae6/matrix.json).

The table compares the replicated compact path with the local path.
Time is the median of three maximum-rank times in seconds. Memory is
the largest process high water mark over the three repeats in MiB.
Bytes sum measured receives over ranks for one rebuild. Counts matched
across repeats.

| Mesh | Ranks | Compact s | Local s | Compact MiB | Local MiB | Compact bytes | Local bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 1 | 1.604 | 1.625 | 151.5 | 186.7 | 0 | 0 |
| 8³ | 2 | 1.024 | 0.917 | 160.0 | 174.1 | 420,304 | 329,408 |
| 8³ | 4 | 0.711 | 0.539 | 160.8 | 164.9 | 1,260,960 | 854,212 |
| 8³ | 8 | 0.573 | 0.363 | 161.4 | 160.5 | 2,942,464 | 1,706,028 |
| 16³ | 1 | 12.944 | 13.333 | 196.9 | 234.3 | 0 | 0 |
| 16³ | 2 | 8.057 | 7.046 | 205.2 | 200.5 | 3,377,216 | 1,793,820 |
| 16³ | 4 | 5.636 | 3.736 | 207.1 | 180.5 | 10,132,032 | 4,701,312 |
| 16³ | 8 | 5.612 | 3.816 | 208.0 | 175.6 | 23,643,200 | 9,704,864 |

At eight ranks the 16³ rebuild kept 512 cells per rank and at most
4,949 of 32,744 faces, importing at most 465 neighboring certificates
per rank. At the same 512 cells per rank, the ratio of the 8³
single-rank time to the 16³ eight-rank time improved from 28.6% to
42.6%. Four ranks gave the fastest median on the larger mesh.
More ranks still share the complete site inventory and moment summaries.

On one rank the local path used **more** memory and took longer at
both sizes. It holds a block of owner clips while preparing peer
messages. The lack of a remote neighbor on one rank leaves no
replicated receive work to remove. On the [64-cell moving gas trial](LOCAL.md),
the dense cross-rank contacts also increased traffic. Keep the path
opt-in. The next comparison should separate discovery, clipping,
peer assembly and global agreement before pursuing further scaling.

## Reproduction

The initial default-budget job 4183 and 8³ jobs 4184–4187 passed.
Jobs 4188–4191 stopped on the compact control's 512-generator limit
before the first 16³ local comparison. The table uses an entirely
new matrix with the existing `large-geometry-budget` feature enabled
at **both** sizes. It uses no measurements from those earlier jobs.
No resource limits or numerical tolerances were edited.

Build the following example at `0f11c9bae6765caad60c37930f25e2a74c43ea93` using
the same toolchain as the archive (Rust 1.97.1 and Open MPI 5.0.10).

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example lloyd-geometry
```

Launch independent MPI processes with `lloyd-geometry compact 8` or
`lloyd-geometry local 8`, substituting 16 for the second mesh. Bind
one core per rank. Each process emits the mesh size, rank, owned and
resident cell counts, incident and total faces, imported cells, body
and peer bytes, all receive bytes, nanoseconds, peak KiB and digest.
The [Slurm driver](geometry_sample.sh) and [reader](geometry_sample.py)
at `68542bffaa518dd8e34789b5ee0c56bd8b97edcb` preserve the matched order and
the site-specific launch contract. The example runs on Linux and
reads `VmHWM` before hashing its centroid result.

Job 4200 passed release geometry checks and strict example Clippy.
Jobs 4202–4209 ran the pairs. Job 4211 checked every original rank
record, launch identity and placement, and recomputed the matrix.
Replay the published data and negative controls from the repository root.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_geometry_sample.py -v
```
