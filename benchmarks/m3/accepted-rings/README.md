# Accepted operator incidence rows

20 December 2026 UTC · [Earlier sparse setup](../../m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md)

The irregular Lloyd run with owner-limited slopes reuses the supported
geometry and static magnetic fits across synchronization. The previous
operator reserved a vector header, three normal sums and an area sum
for every global cell, even when only a few fans were retained.

Resolve the original first-ring trajectory keys against the current
face catalogue for one cell at a time. Independently count the sides
from current endpoints, check membership, order and orientation, and
apply the same surface, closure and total volume tests. A periodic
self-image contributes twice, positive side first. Retain the checked
sides of owners, incident neighbours and assigned flux endpoints in
one array, indexed by sorted pairs of cell ordinal and starting offset.
An independent full incidence query still reconstructs omitted rows.
The ordinary reference and other limiting options keep their old route.

## Checks fixed before the comparison

* Compare selected, empty and full cuts with the complete operator. Match
  every periodic side and quadratic coefficient, including after a wrap.
  Reject missing, repeated, reversed, stale and misordered neighbours,
  even on an idle rank. Check full recovery separately.
* Run owner-slope rollback, synchronized reopening and pending replay
  before the workspace and MPI suites. Keep formatting, strict Clippy
  and every fixture threshold.
* Compare `0e2b2c4e` with the revised solver using the
  [irregular periodic fixture](../incident-clocks/PLAN.md), binary64
  ideal MHD in code units, γ = 5/3 and unit permeability. Run 4³ and 8³
  serial controls, two-rank prefixes and two-node continuations with
  four and eight ranks respectively, one worker per rank. Read the
  pending checkpoint on the last rank and audit its reconstructed mesh.
  Check all tick histories, native files within each build and scientific
  payloads across builds. Compare rank traffic, timing and peak RSS.
* Use the measured `ADJACENCY` and `OPENADJ` rows, live sides and allocated
  slots, including the dense recovery flag, to compare resident index
  bytes and side storage. On these 64-bit targets a dense row header has
  24 bytes and a retained ordinal-offset pair has 16 bytes. Account for
  the degree table separately. The complete surface catalogue, projected
  cells, periodic stencil keys, selection masks and degree counts are
  still global. This comparison alone cannot establish M3 scaling.

## What changed in memory

The previous setup held a `Vec` header for every global cell. A selected
cell also had storage for its signed sides. The
[compact directory](../../../crates/moving-mesh/src/three_d/operator_mesh/adjacency.rs)
uses exactly two machine words per selected cell, verified against the
boxed slice in the Rust test. The side array still stores one 16-byte
entry per signed side. The independent degree table costs four bytes
per global cell in both versions.

The validation pass replaces the two global arrays of partial sums with
four scalar sums and one reusable ring sized to the maximum cell degree.
Every rank still checks every fan. Locating the current face for each
directed neighbour requires a binary search in the ordered catalogue.
The owner-limited slopes option selects this implementation in an opening
after a rank-changing restart. No wire messages or checkpoint formats
change.

| Quantity, control → packed | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Selected rows per rank in both runs | 58–62 | 179–315 |
| Maximum retained signed sides in both runs | 1,038 | 5,000 |
| Peak index bytes per operator | 1,536 → 992 | 12,288 → 5,040 |
| Degree table bytes per operator | 256 | 2,048 |
| Global closure arrays removed (bytes) | 2,048 | 16,384 |
| Total application bytes received in each continuation | 18,803,104 | 309,086,292 |
| Slowest rank advance time (s) | 4.684 → 4.580 | 18.507 → 18.699 |
| Peak rank RSS (KiB) | 176,824 → 176,096 | 246,664 → 246,328 |

The measurements cover all 14 resumed drifts and three reopenings on each rank.
No rank requested dense recovery. The calculated index sizes fell
35.4% and 59.0%. The calculation excludes the sides, temporary ring,
allocator overhead and fixed struct fields. RSS is the measured
process high-water mark. A single pair per layout and timings that
move in opposite directions cannot establish a speed or RSS benefit.

## Validation

The control was built in Slurm job 7210 from a clean archive. An earlier
transfer stopped before submitting a job. Formatting on the draft in
7225 found three line wraps, corrected before the solver commit.
Jobs 7243 and 7244 checked the revised solver at `19bfe1d0`. Both
workspaces passed formatting and strict release Clippy. The three
targeted tests passed, including the mixed rollback, reopening and
pending restart. The full release workspace reported 1,149 passes and
10 ignored tests. The MPI suite reported 37 passes.

Jobs 7213–7218 and 7251–7256 covered the control and revised trajectories.
Each two-rank prefix stored 32 or 128 pending cells. The rank histories
matched serial through all 16 ticks, including positivity, geometric
conservation (≤ 10⁻¹²), budget (≤ 10⁻¹⁰) and projection (≤ 10⁻⁹).
The solver reported no rejected trials. This fixture emits no
independent divergence record. Each final checkpoint matched its
own serial file byte for byte. Across builds the
[comparison](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified seals and executable identity, then matched 180,598 and
1,371,094 pending bytes and 11,214 and 86,478 final bytes. It omits
only the build fingerprints and dependent seals.

The four-rank fault run in 7258 moved 20 cells. Missing slopes and
finite changes at close and reopening triggered rejection on all
ranks. The driver checked the restored parent and the clean serial
retry, including a common-clock transition. The unit test separately
damaged a periodic first ring on an omitted cell.

Run `python3 -B benchmarks/m3/accepted-rings/verify.py` from the repository
root. The [archive](../../../tests/reference/m3_accepted_rings/19bfe1d083/openmpi.tar.xz) contains
twelve original checkpoints, rank logs, executable hashes and thirteen
job IDs. The [packer](pack.py) replaces node names with ordinals.
The Python 3.9 compatible replay in 7270 superseded pending jobs 7257
and 7262 before they started. It passed in 0.195 s.

## Reproduction

Build at each source with Rust 1.85.1 and Open MPI 5.0.10. The jobs used
the release `moving-owners-mpi` executable, built together with
`moving-face-faults`, and stripped both before recording their digests.
Use one CPU per MPI rank, bind ranks to cores and disable nested
threading. Start from an empty directory with `driver` set to the
absolute path to the executable. Run each line on its own allocation.
The prefixes used one node and the continuations used two, placing the
same number of ranks on each node.

```sh
set -eu
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
set -- --peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd \
  --local-sweeps --incident-supports --owner-columns --owner-lloyd \
  --split-mean --split-gas --owner-rollback --lloyd-close --incident-close \
  --replay-planes --owner-parent --stencil-open --compact-columns \
  --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field \
  --owner-close-inputs --owner-close-curl --owner-close-tensors \
  --rank-drift-metrics --owner-incidences --owner-slopes --path-halo --cap-clock
"$driver" serial irregular mixed new end serial forced 8
mpiexec -n 2 "$driver" 1 "$@" irregular mixed new pending prefix assembly 8
mpiexec -n 8 "$driver" 1 "$@" --restart-reader=7 --audit-restart \
  irregular mixed prefix end resumed assembly 8
cmp serial resumed
mpiexec -n 4 "$(dirname "$driver")/moving-face-faults" direct owner-slopes
```

For 4³ omit the final `8` arguments, resume with four ranks and use
`--restart-reader=3`. Preserve the same binary for all three jobs.
The four mixed windows end at 2⁻¹⁹ and 2⁻²³ for 4³ and 8³ respectively.
