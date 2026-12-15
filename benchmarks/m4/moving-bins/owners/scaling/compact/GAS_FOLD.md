# Gas budgets and auxiliary velocity in catalogue order

Over the twelve mixed ticks of the 16³ periodic wave, the busiest rank
received or retained **512 gas reduction rows** on eight ranks. The
rotating collector needed 4,096. The solver still builds its independent
gas stencil and keeps the accepted geometry, synchronized state and
rollback parent on every rank. The row count measures one reduction.

## Calculation

Start from the [ordered magnetic mean](FIELD_MEAN.md). The control
sends the entire gas reduction to one rotating rank. The trial divides
the cell catalogue into consecutive intervals of at most ⌈N/P⌉
cells. In order, each interval goes to the unused rank that owns the
most of its rows, breaking ties in rotating rank order. This assignment
leaves the Peano–Hilbert ownership cuts unchanged.

A [row](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict.rs)
contains twelve binary64 words. Two identify the ordinal and tick.
The five conservative quantities include the pending flux register.
Three velocities, density and pressure come from the predicted gas.
The first [ordered pass](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/gas.rs)
accumulates the five posted totals, volume-weighted velocity, volume
and two minima. Every rank then has the same bulk velocity and can
shift the auxiliary origin. For the second pass, ranks prepare spline
weights concurrently. The running denominator and three weighted
velocities for each corner pass between intervals in cell order.
Normalize only at the end. An empty corner triggers the same coarser
grid retry as in serial. The paired cases used the 4³ grid.

The [MPI transport](../../../../../../apps/openmhd-mpi/src/transport/ordered.rs)
checks the path and seed collectively. A failed participant forwards
an error flag to the last rank, which broadcasts the result to all
participants including idle ranks. Slurm job 4860 tested the transport
at `d17d28f8ee0f1ad46dbca965901ed274691a19ec` on four ranks across two
nodes. The tests covered inconsistent paths and widths, idle ranks,
errors at the first, middle and last participant, and a successful retry.

## REANA measurements

Solver `8b83a0faa81929677ead06519217ce58a7f8b749` passed formatting,
strict Clippy, 1,006 workspace tests and three MPI tests. The ten
release-scale geometry cases were excluded from this workspace run.
Use the [registered periodic fixtures](OWNER_LLOYD.md#matched-trajectories)
with binary64 states, γ = 5/3, four windows and 16 ticks. The 16³
wave uses the same clocks as the 8³ wave.

All [17 cases](../../../../../../tests/reference/m3_gas_fold/8b83a0faa8/reana.json.gz)
matched their serial trajectories within this build, including the
three-rank 22/22/20 partition, the two-to-four rank restart with 32
pending cells and all four divergence reports on each wave run.
Transient API timeouts cleared on the original workflows. Each result
has its own workflow and output digest.

Imports count all remote reduction rows across all mixed ticks. The
two rightmost columns show the change in received bytes over all
ranks. Negative values mean fewer bytes in the trial.

| Case | Ranks × workers | Peak rows | Imported rows | Receive counter Δ | Estimated total Δ |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ gas | 4 × 2 | 64 → 16 | 608 → 504 | +99,420 | +125,916 |
| 8³ wave | 4 × 2 | 512 → 128 | 4,672 → 3,936 | +38,748 | +65,244 |
| 8³ wave | 8 × 1 | 512 → 64 | 5,312 → 4,688 | +192,684 | +316,332 |
| 16³ wave | 4 × 2 | 4,096 → 1,024 | 37,376 → 31,488 | −455,844 | −429,348 |
| 16³ wave | 8 × 1 | 4,096 → 512 | 42,496 → 37,504 | −226,644 | −102,996 |

For P ranks, each remote row costs 96 bytes. Per mixed tick the
control distributes an encoded result costing (8P + 17 + 1696)(P−1)
bytes. The two paths each use P−1 sends and a final broadcast. Their
messages are 216 and 2,176 bytes including the status word and
identity. The counter excludes the [agreement and size exchanges](../../../../../../apps/openmhd-mpi/src/transport.rs).
The trial adds six 32-byte digest exchanges and removes one 8-byte
size exchange per mixed tick. Add 12 × (6 × 32 − 8) × P(P−1) bytes
to the counter difference to estimate the change in logical payload.
These figures exclude MPI protocol overhead.

## Two nodes on nnewl2

Slurm job 4861 passed all 209 vector-potential tests in release mode
and built the MPI example. Job 4862 supplied the serial reference.
Jobs 4882 and 4883 each ran three alternating pairs with fixed
rank placement and eight cores in total. Job 4885 verified the
original logs and checkpoint files. All twelve MPI runs reproduced
the serial checkpoint byte for byte and matched all 16 tick
records and four independent divergence summaries.

Each entry gives the median control and trial values over three runs.
Advance time takes the slowest rank. Memory takes the largest process
high-water mark (`VmHWM`) in each run.

| Ranks × workers | Wall (s) | Advance (s) | Peak (KiB) |
| --- | ---: | ---: | ---: |
| 4 × 2 | 29.610 → 29.961 | 22.492 → 22.818 | 528,084 → 528,068 |
| 8 × 1 | 35.015 → 35.043 | 27.757 → 27.774 | 427,616 → 427,684 |

The trial took less time on one pair and more on two for each layout.
On four ranks the paired wall differences ranged from −5.60% to
+4.78%. On eight ranks each difference was below 0.23% in magnitude.
Both median peak memory changes were below 0.02%. These runs show no
repeatable speed or process memory benefit. The changes in received
bytes matched the REANA differences even though absolute counts
differed between builds.

### Comparing the previous serial build

Jobs 4863 and 4864 also checked the earlier field-mean checkpoint
from job 4852. Each 688,722-byte file passed both nested checksums.
The two build fingerprints and the checksums differed. Every
other byte matched. The 16 numerical tick records excluding their image
digests and the four divergence reports agreed. Keep each original
file with its own executable for restart.

## Reproduce the comparison

Follow the [MPI build instructions](OWNER_LLOYD.md#reproduction) at
the solver revision above. The [case runner](../../../../../../tests/reference/m3_gas_fold/8b83a0faa8/gas_case.py.txt)
records each flag. Use the same binary for the reference, both MPI
paths and the restart. For example, in a fresh directory with eight
cores and `exe` set to the absolute path of the driver, run

```bash
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
opts=(--scaling --peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd
      --local-sweeps --incident-supports --owner-columns --owner-lloyd --split-mean)
mpiexec -n 4 "$exe" 1 --check-ordered-fold
"$exe" serial --scaling wave switch new end reference forced 16
mpiexec -n 4 "$exe" 2 "${opts[@]}" wave switch new end control assembly 16
mpiexec -n 4 "$exe" 2 "${opts[@]}" --split-gas wave switch new end trial assembly 16
cmp reference control
cmp reference trial
```

The [two-node runner](mean_scaling.py) at
`c208b8cc1afa3421015676bc5b9b5992c9f3e73b` takes `16 --split-gas`
followed by the serial output directory for each paired layout.
The [Slurm archive](../../../../../../tests/reference/m3_gas_fold/8b83a0faa8/slurm.json.gz)
stores the histories, timings and anonymized rank placements.
Check both archives from the current repository root with

```bash
d=benchmarks/m4/moving-bins/owners/scaling/compact
python3 -B "$d/test_mean_scaling.py" -v
python3 -B "$d/test_gas_fold.py" -v
```

## Remaining limits

The four common closes still use the existing global calculation.
The mixed window still requires fixed incidence. Keep this option
experimental. The next comparison needs distributed accepted geometry,
a distributed synchronized state and recovery across layout changes,
then strong and weak scaling on larger coupled meshes.
