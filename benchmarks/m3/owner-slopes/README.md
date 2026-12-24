# Owner magnetic slopes on a moving mesh

17 December 2026 UTC · [Plan](PLAN.md) · [Data](../../../tests/reference/m3_owner_slopes/5346de5f92/) · [M3](../../../docs/M3_PARALLEL_RESULTS.md)

The opt-in `--owner-slopes` path produced the same checkpoint bytes
as serial through 16 irregular Lloyd ticks on 4³ and 8³ cells.
At 8³ on eight ranks it avoided 21,812 of 49,714 quadratic fits
over the 14 resumed drifts and reused 5,979 fits on the three
reopenings. Across four REANA pairs per layout, median advance time fell 25.0% on eight ranks and rose 3.4% on four ranks with two workers each. The order dependence prevents a general speedup claim.

## What changed

* The [limiter](../../../crates/mhd-vector-pot/src/moving3/stage/owner_slopes.rs)
  runs once per real cell on its owner. It needs the raw gradients
  from the first neighbour ring. Previously a rank limiting its
  neighbours needed their neighbours as well. A rank now sends the
  nine components of each limited gradient once to each destination
  that needs it. Packet checks cover the source, destination, clock,
  trajectory, ordered IDs and float bits. Periodic incidences still
  contribute separately in their original order.
* On an eligible [reopening](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening/sparse.rs)
  the owner reuses the incoming static quadratic operator only on
  the same immutable support, stencil graph, target IDs and fit set.
  The counter checks that the reopened stage holds that operator.
  Mesh drift, changed support and different cell ownership cannot
  reuse it. The velocity, face motion and time derivatives are
  refreshed.
* The [moving curl](../../../crates/mhd-vector-pot/src/operators3/shared_face_motion.rs)
  visits the local incident moments in face order. In each group
  of up to 128 consecutive faces the solver computes a cell's
  [sample motion terms](../../../crates/moving-mesh/src/three_d/fit/rate.rs)
  once. Each face retains its own evaluation basis, geometric rate
  and ordered sum. These terms expire at the end of the group.
  The bound covers the face count. Storage still depends on stencil
  size. No new values are serialized in the checkpoint.

## Work and costs

The first table sums drift work over ranks and reports reopening
fits separately. The remote slope column counts incoming real rows
on drifts. Received bytes sum the application counters. The advance
time and peak resident memory use the maximum rank. Each arrow runs
from `--shared-operator-faces` to `--owner-slopes` in the same build.
These individual workflows used separate REANA allocations.

The second table includes the 14 drifts and three reopenings.
Sample uses count the rows that would be prepared by computing
the time derivative independently at each participating face
side. Samples prepared count the rows actually built in the
bounded groups. The peak is the maximum over groups and ranks.

<!-- replay: python3 verify_slopes.py -->

| Cells | MPI × threads | Drift fits before | Drift fits after | Reduction | Fits reused on opening | Remote slopes | Advance (s) | Received (MiB) | Peak (MiB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 3,584 | 3,374 | 5.9% | 723 | 2,394 | 2.758 → 2.763 | 17.725 → 17.987 | 48.605 → 48.363 |
| 8³ | 4 × 2 | 27,832 | 18,494 | 33.6% | 3,963 | 9,142 | 31.578 → 39.344 | 157.876 → 158.836 | 147.965 → 149.578 |
| 8³ | 8 × 1 | 49,714 | 27,902 | 43.9% | 5,979 | 15,932 | 34.166 → 33.411 | 294.524 → 296.234 | 113.832 → 111.477 |

| Cells | MPI × threads | Face sides | Prepared fits | Sample uses | Samples prepared | Reduction | Peak live samples per rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 27,506 | 5,491 | 2,397,578 | 477,581 | 80.1% | 4,805 |
| 8³ | 4 × 2 | 178,160 | 43,486 | 14,514,311 | 3,533,042 | 75.7% | 6,510 |
| 8³ | 8 × 1 | 194,888 | 48,025 | 15,879,802 | 3,901,925 | 75.4% | 6,727 |

## Paired timing

The [pair driver](pair.py) ran the two modes sequentially in the
same allocation using the same two-rank checkpoint. Four allocations
ran per layout with the order reversed on the middle two. The last
column compares each pair and then the two medians. Negative values
mean a shorter owner run. Every repetition checked the serial digest
and per-rank science and work records against the independent runs.

| MPI × threads | First mode | Control (s) | Owner (s) | Owner time change |
| --- | --- | ---: | ---: | ---: |
| 4 × 2 | control | 115.693 | 104.405 | -9.8% |
| 4 × 2 | owner | 66.437 | 106.229 | +59.9% |
| 4 × 2 | owner | 88.522 | 93.131 | +5.2% |
| 4 × 2 | control | 107.768 | 98.461 | -8.6% |
| 4 × 2 | median | 98.145 | 101.433 | +3.4% |
| 8 × 1 | control | 124.919 | 31.738 | -74.6% |
| 8 × 1 | owner | 50.393 | 117.252 | +132.7% |
| 8 × 1 | owner | 95.116 | 89.271 | -6.1% |
| 8 × 1 | control | 134.131 | 75.729 | -43.5% |
| 8 × 1 | median | 110.018 | 82.500 | -25.0% |

The second run was faster in seven of the eight pairs. On eight
ranks the owner mode elapsed times ranged from 74.6% shorter to 132.7% longer.
A stable speedup requires repeated comparisons with controlled
placement and system load. Received traffic increased by 1.71 MiB
across the eight ranks. Keep this mode optional. This small, single-host MPICH test leaves the
full accepted mesh, static restart operators, common-clock work and
multi-node performance open. Defaults are unchanged.

## Reproduction and failures

The [case runner](case.py) records the exact driver flags for the
[registered shear](../restart/PLAN.md). Solver `5346de5f921d3c2eca535894ae8d3ccb924c44e6` ran on REANA
with MPICH 4.3.2 and one or two Rayon workers per rank. Each comparison
resumed at tick 2 with 32 or 128 pending cells on a different partition.
The two serial runs, two prefixes, six continuations and one four-rank
fault workflow used separate allocations. The four-rank fault run
injected changed and missing limiter rows on closing and reopening,
required collective rejection, compared the restored parent, and
retried against serial. It also checked migration and a common step.

The first development revision `b5cc38284f` failed the mixed-restart
unit test because its owner-incidence selection omitted the new mode.
`600975eb06` corrected that selection and passed the same test. Its
eight-rank comparison reduced drift fits by 43.9% but increased advance
time from 26.685 to 45.158 seconds on separate workers. With static
reuse at `d2f9f44cd4`, the same comparison was 79.033 to 84.999 seconds.
Both revisions passed all 11 cases and an independent replay.
The large variation led to the paired measurements above.

The archive contains sanitized inputs and receipts, hashed workflow
identities and native files. The [verifier](verify_slopes.py) compares
all registered ticks, clock and state diagnostics and checkpoint
hashes, including positivity and the existing conservation, geometry
and projection bounds. It also compares the serial and pending files
with the [previous reference](../operator-faces/README.md), accounting
for the different executable identity and corresponding seal.
Run the following from the repository root with Python 3.11 or later.

```sh
python3 -B benchmarks/m3/owner-slopes/verify_slopes.py
python3 -B benchmarks/m3/owner-slopes/test_slopes.py -v
```

### Repeat the 8³ comparison from source

On a Linux host with Rust, MPI and eight available cores, run from
the repository root. All four commands must use the same binary.
Use one process per MPI slot and disable implicit nested threading.
Site-specific binding flags may be required. The fixture includes
the native checkpoint writer and the pending restart reader.

```sh
set -eu
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
    --target-dir target --example moving-owners-mpi
driver="$PWD/target/release/examples/moving-owners-mpi"
out=$(mktemp -d)
set -- --peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd \
    --local-sweeps --incident-supports --owner-columns --owner-lloyd \
    --split-mean --split-gas --owner-rollback --lloyd-close --incident-close \
    --replay-planes --owner-parent --stencil-open --compact-columns \
    --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field \
    --owner-close-inputs --owner-close-curl --owner-close-tensors \
    --rank-drift-metrics --owner-incidences
"$driver" serial irregular mixed new end "$out/serial" forced 8
mpiexec -n 2 "$driver" 1 "$@" --owner-slopes \
    irregular mixed new pending "$out/prefix" assembly 8
for option in --shared-operator-faces --owner-slopes; do
    mpiexec -n 8 "$driver" 1 "$@" "$option" --restart-reader=7 --audit-restart \
        irregular mixed "$out/prefix" end "$out/$option" assembly 8
    cmp "$out/serial" "$out/$option"
done
printf '%s\n' "$out"
```
