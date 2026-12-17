# Building only the operator rows needed on each rank

At tick four of the periodic 8³ Lloyd shear, the eight MPI ranks
allocated **527,168 bytes** for operator adjacency and its
checks during setup. [Building all rows before trimming](TRANSPORT_ADJACENCY.md)
used 1,474,560 bytes. The reduction of **64.2%** includes
16,384 bytes for the new count table. The two paths sent
the same application data and produced identical native checkpoints.

## Where the neighbours come from

With `--sparse-setup`, the [moving step](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/metric/owned.rs)
assigns faces on the Peano–Hilbert cut before constructing the
operator. It keeps the local cells, their face neighbours and both
endpoints of each assigned gas flux. The [mesh](../../../../../../crates/moving-mesh/src/three_d/operator_mesh.rs)
counts the directed sides of every cell, checks closure and allocates
lists only for the selected cells. Both orientations of a periodic
self-face count.

A quadratic fit can extend to a third ring. To walk a missing row,
the [fit](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
resolves the previous stencil's first neighbours by cell ID and
trajectory image in the current ordered face catalogue. Each fit
reuses a temporary vector, checks the side count, orientation and
order, and recomputes all distances, areas and coefficients.
The resulting sample identities and ring choice must match the
accepted stencil. The [projection](../../../../../../crates/mhd-vector-pot/src/moving3/projection/columns.rs)
checks expected remote columns from the two endpoint stencils of
each face. Neither calculation needs a permanent list for every cell.

The two paths share a compact description of the periodic samples.
A row uses three signed bytes per image when all offsets fit and
three signed 64-bit integers otherwise. One byte identifies each
first-ring slot in the stencil of at most 256 samples. In this 8³
comparison the eight ranks carried 331,600 sample identities,
994,800 image bytes and 64,976 first-ring indices
at tick four. These identity tables are still replicated.

The [fixture and physical conventions](OWNER_INCIDENCES.md#what-changes-in-the-solver)
are unchanged. These are short, double-precision, ideal-MHD
comparisons on a periodically deformed mesh with mixed timesteps
and synchronized endpoints. The initial reference operator and
a switch to a common clock still use full data.

## Allocation during assembly

Measurements come after the quadratic fit and transpose exchange,
before the control discards its temporary lists. The first four
data columns sum all ranks at the first synchronized step. The last
two show the largest single-rank allocation across 16 steps. Bytes
include allocated slots (16 bytes each) and four bytes per
global cell per rank for the sparse count table.

| Mesh | Ranks × threads | Sides before | Sides after | Bytes before | Bytes after | Largest before | Largest after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 3,222 | 3,152 | 76,800 | 51,200 | 25,600 | 17,440 |
| 4³ | 4 × 2 | 4,296 | 4,076 | 102,400 | 66,240 | 25,600 | 16,864 |
| 4³ | 8 × 1 | 8,592 | 7,147 | 204,800 | 116,400 | 25,600 | 16,032 |
| 8³ | 4 × 2 | 32,488 | 21,133 | 737,280 | 346,320 | 184,320 | 94,224 |
| 8³ | 8 × 1 | 64,976 | 31,924 | 1,474,560 | 527,168 | 184,320 | 82,048 |

The eight-rank 8³ case stored 1,993 of 4,096 rows
during setup. Transport used the same 31,924 directed sides
in both paths. The table excludes row headers, temporary fitting
buffers, sample identities and the separate geometry lists. The
ordered surface metric table and generator velocities still have
global dependencies. Matched multi-node scaling remains open.

## Communication and timings

Each pair received the same application bytes over the full run.
The 4³ runs on three and eight ranks include a rejected window and
retry. Times include MPI startup, diagnostics and output. Peak
memory is the largest process high-water mark in MiB. These are
single runs with variable placement. They cannot establish a
speedup or a change in peak memory.

| Mesh | Ranks × threads | Received bytes each | Before (s) | After (s) | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 16,550,572 | 34.95 | 16.92 | 50.54 | 49.15 |
| 4³ | 4 × 2 | 17,864,284 | 17.14 | 33.68 | 46.21 | 46.50 |
| 4³ | 8 × 1 | 45,232,968 | 11.31 | 44.40 | 44.59 | 44.76 |
| 8³ | 4 × 2 | 160,024,412 | 109.45 | 124.09 | 118.44 | 118.02 |
| 8³ | 8 × 1 | 297,277,980 | 186.69 | 205.01 | 115.39 | 114.87 |

## Verification

[Solver edd7953e54](https://github.com/arm2arm/openmhd-rs-/commit/edd7953e54ebb7d7a7a4aca022877ad92587fa8f) ·
[Case runner](../../../../../../tests/reference/m3_sparse_setup/edd7953e54/setup_case.py.txt) ·
[REANA evidence](../../../../../../tests/reference/m3_sparse_setup/edd7953e54/reana.json.gz) ·
[Independent audit](setup_rows.py)

Both builds passed formatting and strict Clippy. The workspace passed
1,062 tests and the MPI library passed 3.
The ten release-scale geometry cases remain on the separate Slurm
schedule. Tests cover wraparound in an anisotropic box, periodic
self-images, offsets outside the signed-byte range, missing rows,
damaged orientations, mixed clocks and the common-clock fallback.

The 15 REANA workflows included two serial controls, five MPI pairs,
a two-rank prefix and four-rank restart with 32 pending cells,
and a four-rank fault run. All accepted ticks matched serial.
The [audit](test_close_setup.py) checks checkpoint seals, rank histories,
setup counts and transport records including the three reopenings.
No recorded step triggered dense recovery. Restart reached the
same checkpoint. The fault case checked collective rejection and retry.

From the repository root with Python 3.10 or later, run
`python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_setup.py -v`.
Use `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/setup_tables.py`
to reconstruct the tables.

## Run the eight-rank comparison

Use an MPI build host from the repository root. Start in a fresh
output directory for each comparison. The driver creates each file
once and embeds the executable identity in the checkpoint.

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --locked --release \
  --target-dir apps/openmhd-mpi/target --features large-geometry-budget --example moving-owners-mpi
exe=apps/openmhd-mpi/target/release/examples/moving-owners-mpi
out=$(mktemp -d)
"$exe" serial irregular mixed new end "$out/serial" forced 8
mpiexec -n 8 "$exe" 1 --peers --sync-rows --compact-lloyd --owner-proofs \
  --local-lloyd --local-sweeps --incident-supports --owner-columns \
  --owner-lloyd --split-mean --split-gas --owner-rollback --lloyd-close \
  --incident-close --replay-planes --owner-parent --stencil-open \
  --compact-columns --writer-rates --owner-gas-close --owner-close-matrix \
  --owner-close-field --owner-close-inputs --owner-close-curl \
  --owner-close-tensors --rank-drift-metrics --owner-incidences --sparse-setup \
  irregular mixed new end "$out/parallel" assembly 8
cmp "$out/serial" "$out/parallel"
```

For the control, replace `--sparse-setup` with `--transport-adjacency`
and use a fresh destination. The `FITSETUP` and `OPENSETUP`
columns after rank and step give resident rows, directed sides,
allocated slots, bytes per slot, the dense recovery flag, count
table bytes, sample count, image bytes and first-ring indices.
`ADJACENCY` and `OPENADJ` give the first five quantities during
transport and refresh.
