# Timing the moving mesh and distributing magnetic work

14 December 2026 UTC · [Plan](PLAN.md) · [Measured records](../../../../../../tests/reference/m3_moving_owners/7f757efdc6/checks.json) · [Earlier vector exchange](../relay/README.md)

**Four MPI ranks with four Rayon workers each finished the 16³ wave
in 25.70 s.** That median is 2.14 times as fast as the single serial
run on nnewl2. Using the rank team for geometry and other CPU work
accounted for most of the gain. It reduced median wall time from
56.94 to 26.45 s. Assigning the moving derivative and magnetic field
to cell owners reduced it by a further 2.8%. At eight ranks with two
workers the corresponding reduction from ownership was 4.9%.

All 18 timed MPI runs matched every serial tick and the final native
checkpoint. For a repeat of this wave on 16 cores, use four ranks of
four with `metric`. Peak memory per rank rose from 508 to 617 MiB
compared with the original MPI path. Sending the magnetic field added
3.73 MiB on four ranks and 6.45 MiB on eight. The measured configuration
still spends 12.36 s building geometry and operators in a 19.22 s
advance on four ranks. Distributing the remaining geometry and
synchronized state is the next scaling priority.

## Two-node measurements at 16³

Each MPI row reports medians of three trials with rotated order. Wall
time includes launch and output checks. Advance excludes checkpoint
checks. For each phase take the maximum rank sum across ticks, then
the median across trials. Different ranks can set the maxima. The
phase columns cover only part of the advance. Payload sums nonlocal
receives excluding checkpoint output, and peak memory takes the
largest per-rank Linux VmHWM across repeats. Both concurrent jobs
used disjoint CPU masks within and across jobs, checked against
Slurm allocations at launch. CPU masks do not isolate memory
bandwidth or network traffic.

| Job | Ranks × workers and method | Wall s | Advance s | Geometry s | Prediction s | Correction s | Advance MiB | Peak MiB/rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2186 | serial | 55.00 | 50.73 | — | — | — | — | 357.08 |
| 2187 | 4 × 4 measured | 56.94 | 50.43 | 41.36 | 1.22 | 4.15 | 1899.51 | 508.45 |
| 2187 | 4 × 4 team | 26.45 | 19.97 | 13.25 | 0.54 | 4.11 | 1899.51 | 629.04 |
| 2187 | 4 × 4 metric | 25.70 | 19.22 | 12.36 | 0.49 | 4.11 | 1903.24 | 617.36 |
| 2188 | 8 × 2 measured | 55.99 | 49.36 | 41.53 | 1.26 | 2.56 | 3010.82 | 511.05 |
| 2188 | 8 × 2 team | 36.02 | 29.38 | 23.10 | 0.85 | 2.59 | 3010.82 | 631.15 |
| 2188 | 8 × 2 metric | 34.27 | 27.67 | 21.58 | 0.53 | 2.54 | 3017.27 | 617.96 |

## When cells change hands

The [opt-in balance policy](../../balance/README.md) runs at the opening
of a mixed window. There are four evaluations in each uninterrupted
16-tick run. The first sets the initial owners. If the permanent cell
IDs are stable, later evaluations keep the same owners while the peak
scheduled cell updates are within 15% of the mean. Above that limit
a new Peano–Hilbert cut must reduce peak work including the cost of
owner changes. The example uses zero cost while the synchronized state
is replicated. A new session or a changed set of IDs starts afresh.
Face solves have their own assignment each sweep.

| Wave | Ranks | Repartition | Old peak → new peak | Cells reassigned |
| --- | ---: | --- | ---: | ---: |
| 8³ | 8 | Window 3 | 192 → 96 | 416 / 512 |
| 16³ | 4 | Window 3 | 3,072 → 1,536 | 2,560 / 4,096 |
| 16³ | 8 | Window 3 | 1,536 → 768 | 3,328 / 4,096 |

All three waves swap the fast and slow halves after window two. The
two gas fixtures kept their initial cuts throughout. These counts
measure reassigned cells at synchronization. Only the separate
`metric-force` controls start with equal weights and migrate live
ledgers at the first fine close of each window. Each uninterrupted
weighted run checks the forecast against actual cell commits.

## What changes in the solver

* `measured` uses the existing distributed magnetic correction with
  direct messages. Geometry runs on the calling thread. Face work
  already uses the rank's Rayon team.
* `team` also runs mesh and operator construction, opening work and
  dense prediction on that team. The MPI thread enters collectives
  outside worker callbacks.
* `metric` additionally builds the quadratic moving-curl derivative
  and predicts the physical magnetic field on the cell owners at
  intermediate ticks. Each owner accumulates incident contributions in
  the serial face order, including one-sided limits. It sends a 40-byte
  row (index, clock and three binary64 components) to the gas stencil
  and the rotating rank checking the harmonic mean. Duplicate
  destinations receive one copy. With 4,096 cells, each of the two
  operations has 49,152 intermediate rows summed over all ranks and
  12 intermediate ticks. The four- and eight-rank dense runs compute
  196,608 and 393,216 rows respectively for each operation.

The [Rust driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
opts into these paths explicitly. All ranks still have the complete
geometry, static reconstruction and projection coefficients,
potential and cleaning scalar. The synchronized stage and rollback
parent remain common. The cubic derivative and Fourier solver retain
their complete operators. The duplicate geometric work, memory use
and ordered reductions still limit scaling. This study leaves the
numerical defaults and the M3 acceptance decision unchanged.

## Independent smaller comparisons

Each entry is one run. Job 2183 uses the 8³ wave, 2184 the 8³
compressive gas with plane-constrained motion, and 2185 an irregular
4³ cloud with unconstrained 3D motion. Both gas paths use one Lloyd
correction capped at 0.1 times the sound speed. The small irregular
case spends 74.01 s opening its windows and 41.18 s rebuilding the
moving geometry on the slowest ranks. Its raw timings include a
different tessellation method and cannot be extrapolated by cell count.

| Job | Ranks × workers and method | Wall s | Advance s | Geometry s | Added field MiB | Peak MiB/rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2183 | serial | 6.58 | 5.55 | — | — | 53.53 |
| 2183 | 8 × 2 measured | 8.88 | 5.81 | 5.19 | 0.00 | 206.61 |
| 2183 | 8 × 2 team | 6.48 | 3.45 | 2.87 | 0.00 | 231.89 |
| 2183 | 8 × 2 metric | 6.42 | 3.34 | 2.76 | 1.29 | 232.48 |
| 2183 | 8 × 2 metric-force | 6.52 | 3.26 | 2.68 | 1.27 | 226.13 |
| 2184 | serial | 4.93 | 4.05 | — | — | 61.11 |
| 2184 | 8 × 2 measured | 7.33 | 4.28 | 3.12 | 0.00 | 214.33 |
| 2184 | 8 × 2 team | 5.57 | 2.67 | 1.83 | 0.00 | 248.38 |
| 2184 | 8 × 2 metric | 5.37 | 2.48 | 1.65 | 0.90 | 245.95 |
| 2184 | 8 × 2 metric-force | 5.47 | 2.47 | 1.64 | 0.86 | 232.48 |
| 2185 | serial | 222.86 | 217.36 | — | — | 30.79 |
| 2185 | 4 × 2 metric | 122.88 | 115.34 | 41.18 | 0.09 | 193.38 |

## Checks and reproduction

The [fixtures](../../README.md#two-node-measurements) use a periodic
unit cube in code units, binary64, γ = 5/3, unit magnetic permeability
and no gravity. The waves are prescribed moving oblique magnetic
waves. Each run has two cell bins and four windows ending at 1/512
except the irregular cloud, which ends at 2⁻¹⁹. No incidence changes
occur. The [midpoint method](../../../METHOD.md) and its spatial
operators are unchanged. Density and pressure stayed positive and
no trial was rejected. Across the four reference trajectories the
maximum geometric conservation error was below 3.41e-13, maximum
absolute budget component below 1.28e-14 and projection residual
below 1.00e-11. The respective limits are 1e-12, 1e-10 and 1e-9.
These short controls do not establish convergence or qualify magnetic
divergence on a changing topology.

1. Job 2179 ran `cargo test --workspace` at the solver commit
   `09bcf524a0` with Rust 1.85.1. It passed 920 tests with 10 ignored.
   Job 2180 built `moving-owners-mpi` and `moving-face-faults` at
   `7f757efdc6` using Rust 1.97.1 and Open MPI 5.0.10. It passed 26
   release MPI tests, strict Clippy for the MPI library, tests and
   both drivers, and 169 release tests for `mhd-vector-pot`.
2. Jobs 2181 and 2182 ran the four-rank fault driver with direct and
   relayed projection messages. Bad field delivery, mean verification
   and a failed matrix action preserved the parent. The following
   four advances and checkpoints matched serial. The two 8³ jobs
   also tested forced migration and a four-rank pending checkpoint
   restored on eight ranks. Every same-build comparison includes
   the complete native file and all tick digests.
3. Job 2189 [compared native states](images.py) with jobs 2162,
   2145, 2143 and 2163. Both pending images and all four endpoints
   matched after excluding only the source and executable digests and
   the two enclosing checksums. The [receipt](../../../../../../tests/reference/m3_moving_owners/7f757efdc6/images.json)
   records both builds. A different build still cannot load these
   native restarts.
4. To repeat the measurements put the stripped release executable
   `driver`, [affinity.py](../../../../../cosmology/planar-gas/slurm/affinity.py),
   `revision` (the full source commit) and `toolchain` (version lines)
   in the job directory. Keep external libraries single threaded.
   Use [run.py](run.py) with `wave` and `gas` on separate 8 × 2
   allocations, `irregular` on 4 × 2, and `serial` on one core after
   both 8³ comparisons pass. Run `measure wave-SERIAL_JOB_ID` in
   separate two-node jobs with equal ranks per node. The
   [analyzer](analyze.py) uses the saved Slurm CPU allocations and
   rank bindings, removes hostnames and checks all stages, placement
   decisions, work and message counts against the serial trace.

Job 2192 exposed a Python 3.11 versus 3.12 discrepancy in the last
digits of the summed phase times. The archive now adds the logged
integer nanoseconds before converting to seconds. Job 2193 replayed
the projection, forwarding and ownership suites with all 14 checks
passing. No measurement or physical tolerance changed.

Replay from the repository root with Python 3.11 or later.

```sh
python3 -B benchmarks/m4/moving-bins/owners/projection/metric/test_metric.py -v
python3 -B benchmarks/m4/moving-bins/owners/projection/metric/analyze.py tests/reference/m3_moving_owners/7f757efdc6
```
