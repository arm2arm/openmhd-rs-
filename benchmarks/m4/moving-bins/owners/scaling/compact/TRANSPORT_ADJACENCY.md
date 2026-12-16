# Operator adjacency during MPI transport

On the eight-rank 8³ Lloyd run, gas and magnetic transport used
**65.4% less allocated space** for the operator's cell-to-face
lists at the first synchronized step. Live entries fell from
64,976 to 31,924 across all ranks. Received
bytes, every accepted tick and the final native checkpoint matched
the [owner incidence control](OWNER_INCIDENCES.md).

## Which neighbours are needed

The geometry stores oriented cell polygons. The magnetic and gas
operators keep a second list of face indices and directions per cell.
The quadratic fit can walk up to three rings. Building the projection
transpose can visit remote rows. Both finish before transport starts.

With `--transport-adjacency`, the [routed step](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/metric/owned.rs)
keeps the rows of the local cells, their face neighbours and the two
endpoints of each assigned gas flux. The [magnetic operator](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
records its wider slope dependencies before releasing those temporary
rows. The [gas halo](../../../../../../crates/mhd-vector-pot/src/moving3/stage/stencil.rs)
derives first-ring subscriptions from both sides of the ordered faces.
Only the list of MPI receivers merges duplicate periodic images.

The [operator mesh](../../../../../../crates/moving-mesh/src/three_d/operator_mesh.rs)
can reconstruct discarded rows once on demand. Reconstruction uses the
original face order and keeps both signs of periodic self-faces.
Independent tests request an omitted row and compare the resulting
quadratic fit and directed lists against the complete mesh. A
separate test covers zero local cells. None of the recorded MPI
transport steps or sparse reopenings triggered dense recovery.

The [fixture and physical conventions](OWNER_INCIDENCES.md#what-changes-in-the-solver)
are unchanged. These short periodic shear runs compare mixed
timesteps, synchronization, restart and rollback. A common timestep
still uses the complete geometry and operator.

## Measured allocation

Columns for sides and bytes sum all ranks at tick four, after the first
synchronized rate evaluation. The final two columns report the largest
single-rank allocation across all 16 ticks. A slot held a face index
and direction and occupied 16 bytes in this build. The new path
releases spare capacity in the retained rows too.

| Mesh | Ranks × threads | Sides before | Sides after | Bytes before | Bytes after | Largest before | Largest after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 3,222 | 3,152 | 76,800 | 50,432 | 25,600 | 17,184 |
| 4³ | 4 × 2 | 4,296 | 4,076 | 102,400 | 65,216 | 25,600 | 16,608 |
| 4³ | 8 × 1 | 8,592 | 7,147 | 204,800 | 114,352 | 25,600 | 15,776 |
| 8³ | 4 × 2 | 32,488 | 21,133 | 737,280 | 338,128 | 184,320 | 92,176 |
| 8³ | 8 × 1 | 64,976 | 31,924 | 1,474,560 | 510,784 | 184,320 | 80,000 |

The 8³ run on eight ranks retained 1,993 of
4,096 rows. Donor and flux neighbourhoods overlap across ranks.
These counts exclude the vector headers, the slope mask and the
geometry's own incidence lists. The initial fit and projection still
use full adjacency. The shared ordered face catalogue, generator
velocities and multi-node scaling remain open M3 work.

## Communication and timings

Each pair received the same number of application bytes over the
whole invocation. The 4³ cases at three and eight ranks include a
rejected window and retry. Each timing includes MPI startup, diagnostics
and output. The memory columns give the highest process resident
high-water mark in MiB. REANA placement varied. One pair per
configuration cannot establish speedup or a change in peak memory.

| Mesh | Ranks × threads | Received bytes each | Before (s) | After (s) | Peak before | Peak after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 16,550,572 | 32.31 | 19.01 | 48.75 | 48.41 |
| 4³ | 4 × 2 | 17,864,284 | 7.98 | 8.54 | 46.48 | 47.59 |
| 4³ | 8 × 1 | 45,232,968 | 96.79 | 42.92 | 44.85 | 45.10 |
| 8³ | 4 × 2 | 160,024,412 | 117.10 | 184.62 | 119.27 | 119.48 |
| 8³ | 8 × 1 | 297,277,980 | 181.38 | 115.03 | 114.07 | 113.88 |

## Verification

[Solver 2d8394505b](https://github.com/arm2arm/openmhd-rs-/commit/2d8394505b12144d54294f5611c4b8d0250ee09f) ·
[Case runner](../../../../../../tests/reference/m3_transport_adjacency/2d8394505b/adjacency_case.py.txt) ·
[REANA evidence](../../../../../../tests/reference/m3_transport_adjacency/2d8394505b/reana.json.gz) ·
[Independent audit](adjacency_rows.py)

Both builds passed formatting and strict Clippy. The workspace passed
1,059 tests and the MPI library passed 3.
The ten release-scale geometry cases remain on the separate Slurm
schedule. The first compilation had a shadowed sample map in the
regression test. No simulation ran on that revision.

The 15 workflows included two serial controls, five MPI pairs, a
two-rank prefix and a four-rank restart with 32 pending cells, and a
four-rank fault run. The audit checks the build and checkpoint seals,
every rank history and the list inventories on both sides of each
sparse reopening. The restart compares each resumed tick against the
serial trajectory. The fault run checks collective rejection and retry.

From the repository root with Python 3.10 or later, run
`python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_adjacency.py -v`.
Run `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/adjacency_tables.py`
to reconstruct both tables.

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
  --owner-close-tensors --rank-drift-metrics --owner-incidences --transport-adjacency \
  irregular mixed new end "$out/parallel" assembly 8
cmp "$out/serial" "$out/parallel"
```

To repeat the control, omit `--transport-adjacency` and use a new
destination. Both paths print `ADJACENCY` after prediction and
`OPENADJ` after reuse of the previous cut. The columns after rank
and step give resident rows, directed sides, allocated slots, bytes
per slot and the dense recovery flag.
