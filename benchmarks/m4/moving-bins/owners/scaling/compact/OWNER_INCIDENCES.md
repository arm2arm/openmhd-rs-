# Cell-to-face lists on MPI owners

On the eight-rank 8³ Lloyd run, each accepted geometry now stores
one copy of each directed face incidence across all ranks. At the
first synchronized tick, the eight ranks held **8,122**
entries in total, down from 64,976. The allocation for
those entries fell **87.5%**. The gas, magnetic field and native
checkpoints matched serial through all 16 ticks. Application receives
rose by **0.31%**.

## What changes in the solver

The [moving driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
accepts `--owner-incidences` after
[`--rank-drift-metrics`](RANK_DRIFT_METRICS.md). Both use
the same binary, Peano–Hilbert cut, timestep bins, flux producers
and periodic geometry. This option covers mixed steps and synchronized
ends of irregular Lloyd windows. A switch to a common clock still
rebuilds complete geometry.

The [local clip assembly](../../../../../../crates/moving-mesh/src/three_d/oracle/assembly.rs)
checks each cell's incident polygons in face-key order, including
normal, affine, centroid and divergence-volume closure. Previously
each rank repeated that integration on every cell. Each owner now
publishes the surface area and minimum generator-to-face distance
from its own check. The rank blocks carry the maximum closure
residuals. Every receiver still verifies the sealed records, replayed
planes and ordered domain volume. Both incident owners check the
surface and signed chart translation against their local clipping.

The [publisher](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/publish/owned.rs)
compares all received local cell measures bitwise with their original
values. It maps the verified local indices into global face order
and moves the vectors into the accepted geometry. Both signs of a
periodic self-pair survive. Missing off-rank lists are empty.
Use `CellGeometry3::checked_incidences()` when a complete cell is
required. Oriented integration, full motion and overlap calculations
reject missing lists.

A flux producer can own neither endpoint. When the right list is
absent the [motion kernel](../../../../../../crates/moving-mesh/src/three_d/motion/owned.rs)
reconstructs the chart translation from the wrapped image and the
exact dyadic separation used by the clipper. This preserves the
rounding of the reference scalar face rate.

The [irregular gas fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, binary64 ideal MHD with γ = 5/3,
initial density and pressure of one and mean magnetic field
(1/8, −1/16, 1/4) in code units. A sinusoidal shear drives the
gas. The jittered generators follow the flow with one predictive
Lloyd correction capped at 0.1 times the sound speed. The two
half-box timestep caps differ by a factor of two. Four synchronized
windows cover 2⁻¹⁹ at 4³ and 2⁻²³ at 8³.
The runs test communication and exact continuation at short times.
Wave convergence and nonlinear topology changes require separate tests.

## Storage and communication

The first two columns of bytes sum the allocated capacity of the
incidence vectors across all ranks at tick four, including spare
slots. One slot occupied 80 bytes in this build. The last two
columns sum application traffic for the entire invocation, including
the rejected two-tick trials at 4³ on three and eight ranks.
Each remote cell adds two binary64 words per drift. No extra
collective is required.

| Mesh | Ranks × threads | List bytes before | List bytes after | Received before | Received after | Change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 384,000 | 128,000 | 16,513,708 | 16,550,572 | +0.22% |
| 4³ | 4 × 2 | 512,000 | 128,000 | 17,815,132 | 17,864,284 | +0.28% |
| 4³ | 8 × 1 | 1,024,000 | 128,000 | 45,103,944 | 45,232,968 | +0.29% |
| 8³ | 4 × 2 | 3,686,400 | 921,600 | 159,631,196 | 160,024,412 | +0.25% |
| 8³ | 8 × 1 | 7,372,800 | 921,600 | 296,360,476 | 297,277,980 | +0.31% |

The aggregate allocation ratio holds at every logged tick.
Over the full 8³ trajectory the largest list allocation on any rank
fell from 921,600 to 174,080 bytes with
eight ranks. Peano–Hilbert workload balance can assign unequal
numbers of cells and sides. The list allocation excludes
the vector headers, the separate operator adjacency and all other
objects. Every rank still stores the ordered generators, cell measures,
surface metrics and velocity directory. M3 needs further distribution
and matched multi-node scaling.

## Independent geometry and motion checks

The [geometry driver](../../../../../../apps/openmhd-mpi/examples/drift-sites.rs)
applies a one-box wrap and shear to a jittered periodic mesh. It
compares the cell integrals, closure residuals, ordered owner sides,
incident polygons and vertex supports against a build from the full
endpoint list. Flux jobs cycle independently of the cell cut.
The control also compares the owner cell derivatives and every
required scalar face rate against the dense motion kernel. The last
column counts face rates evaluated by a rank owning neither cell.

| Mesh | Ranks × threads | Active ranks | Faces | Stored sides | Most on one rank | Third-party rates |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16³ | 4 × 2 | 3 | 32,746 | 65,492 | 21,875 | 20,339 |
| 2³ | 4 × 1 | 3 | 59 | 118 | 48 | 24 |
| 16³ | 8 × 1 | 8 | 32,746 | 65,492 | 8,231 | 27,847 |
| 4³ | 4 × 1 | 4 | 503 | 1,006 | 257 | 303 |

The independent 4³ geometry control uses box widths 1.25, 1.5 and 1. The 16³ cases cover eight
tiles in one geometry update. The largest coupled trajectory here
uses 8³ gas cells.

## Single-run timings on REANA

| Mesh | Ranks × threads | Before (s) | After (s) | Peak before (MiB) | Peak after (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 12.78 | 13.96 | 48.34 | 50.06 |
| 4³ | 4 × 2 | 49.12 | 12.16 | 46.50 | 46.38 |
| 4³ | 8 × 1 | 179.10 | 189.44 | 44.15 | 45.70 |
| 8³ | 4 × 2 | 214.89 | 167.47 | 119.69 | 118.03 |
| 8³ | 8 × 1 | 232.76 | 163.37 | 115.73 | 114.63 |

Each run includes MPI startup, diagnostics and native output.
Peak memory is the largest process high-water mark. Placement
varied, so these timings cannot establish speedup or a change in
whole-process memory.

## Reproduce the checks

[Solver a60865c21d](https://github.com/arm2arm/openmhd-rs-/commit/a60865c21dc0a6a459f81fb9e47f54e5c405339e) ·
[Trajectory runner](../../../../../../tests/reference/m3_owner_incidences/a60865c21d/incidence_case.py.txt) ·
[Geometry runner](../../../../../../tests/reference/m3_owner_incidences/a60865c21d/drift_case.py.txt) ·
[REANA evidence](../../../../../../tests/reference/m3_owner_incidences/a60865c21d/reana.json.gz) ·
[Independent audit](incidence_rows.py)

Run `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_incidences.py -v`
from the repository root with Python 3.10 or later. Run
`python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/incidence_tables.py`
to reconstruct all three tables. The test compares every data row
with the published report. It also checks the
19 case records, both builds, the earlier rank-block control,
native checkpoint seals, all rank histories and the storage and
communication identities. The pending restart moves 32 unfinished
cells from two ranks to four. The four-rank fault run changes one bit
of a surface area under a renewed checksum. All ranks reject that
step, restore the previous parent and reproduce serial on retry.

The initial build at `1b875bcb5d` stopped before the cases.
Clippy required an inclusive range check for the shared residuals.
The corrected build preserves the interval [0, 10⁻¹⁰]. Both the
workspace and MPI build passed formatting and strict Clippy.
The workspace passed 1,057 tests, with the ten release-size
geometry tests reserved for the separate Slurm campaign. All three
MPI library tests passed.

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
  --owner-close-tensors --rank-drift-metrics --owner-incidences \
  irregular mixed new end "$out/parallel" assembly 8
cmp "$out/serial" "$out/parallel"
```

To repeat the baseline, omit `--owner-incidences` and use a new
destination. The same binary emits `INCIDENCES` records for both
configurations. After rank and tick, the four columns give the number
of nonempty lists, live entries, allocated slots and bytes per slot.
