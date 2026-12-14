# Synchronized moving curl derivatives on cell owners

[Rank logs](../../../../../../tests/reference/m3_synchronized_rows/a3dd25d1e5/slurm.json.gz) · [Timings and ranges](../../../../../../tests/reference/m3_synchronized_rows/a3dd25d1e5/slurm-summary.json) · [Builds](../../../../../../tests/reference/m3_synchronized_rows/a3dd25d1e5/builds.json) · [Protocol](PLAN.md)

At 16 MPI ranks, assigning the work to cell owners reduced the number of
closing-tick derivative rows assembled across the job from 262,144
to 16,384. Median advance time changed from 23.971 to 23.352 s
(−2.58%). The shortest candidate median was 14.570 s with 4 ranks
and 4 Rayon workers per rank. Keep the candidate opt-in.

## Two-node measurements

| Ranks × workers | Closing geometry, full → owned (s) | Full advance, median [range] (s) | Owned advance, median [range] (s) | Advance change | Extra receive (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 × 8 | 1.958 → 1.855 | 15.076 [14.861–15.318] | 15.038 [14.751–15.294] | −0.25% | 1.625 |
| 4 × 4 | 3.105 → 2.837 | 14.798 [14.750–14.832] | 14.570 [14.445–14.869] | −1.54% | 4.875 |
| 8 × 2 | 5.354 → 4.909 | 17.147 [17.094–17.247] | 16.785 [16.767–16.878] | −2.11% | 11.375 |
| 16 × 1 | 9.620 → 8.994 | 23.971 [23.881–23.991] | 23.352 [23.284–23.410] | −2.58% | 24.375 |

For the 16³ wave, take the maximum rank time in each run, then the
median of three paired trials per mode. Negative changes are faster.
Closing geometry sums the four synchronized drifts on each rank,
including tessellation, operators and swept measures. The advance
includes all 16 ticks and excludes file output. The two maxima can
come from different ranks. One serial advance took 48.956 s. Other
jobs used separate CPU masks on these nodes and shared the memory
and network bandwidth. The timing ranges overlap at two and four ranks.
These ranges describe the measured allocations only.

The four-rank controls each ran once per mode. On the 8³ switching
wave, advance took 2.598 s with the full map and 2.557 s with the cut.
On the 64-cell irregular Lloyd cloud the respective times were
33.078 and 33.611 s. Both modes use the same placement and
potential halos. Added incoming bytes on synchronized
ticks cover only the validation fields.

## Verification

Job 2880 built the Open MPI examples and ran strict Clippy. It passed
27 MPI package tests, 197 vector and parallel library tests and two
certified geometry tests. Job 2881 passed 951 workspace tests with 10 ignored on the pinned
toolchain. The test sets overlap. Job 2882 rejected mismatched modes,
a corrupted checksum and an incorrect generation with a valid checksum.
All four ranks rolled back and reproduced serial after recovery.

Jobs 2883–2893 produced 33 native images. Job 2894 reread the files,
compared 205 rank reports and passed nine replay tests. All complete
MPI trajectories matched the serial endpoint byte for byte. The
two-rank pending image continued on four ranks and reproduced all
remaining irregular ticks. The wave comparison retained the scalar
clock, minima, conservation, geometric closure, projection residual,
native digests and three independent divergence traces. These use
the trace of a separate linear least-squares field fit and the finite-
volume divergences of the face mean and limited face extrapolation.

## Method and scope

For a fixed incidence list, each rank previously assembled and applied
every row of the time derivative of the curl operator at the end of
each mixed-clock window. With `--potential --sync-rows`, the
[drift](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
uses the Peano–Hilbert cut already assigned to the cell ledger. Each
[rate producer](../../../../../../crates/mhd-vector-pot/src/moving3/stage.rs)
applies its own derivative to the full synchronized potential. In the
projection defect

```text
(target − (dC/dt) A) − C raw
```

the first difference travels in the existing target slot. All ranks
then subtract the same curl of the raw rates. Each row accumulates
faces and applies the resulting coefficients in the same order as
serial. Cross-rank faces may be visited by both derivative assemblers.
Riemann fluxes still have one producer.

The newly sealed cell-rate packet covers the cell index, dyadic tick,
rate, bound, counts, outgoing fluxes and a digest over the trajectory,
domain, generator positions, potential, gas integrals and cleaning scalar.
A rank-local failure stops all ranks before commit. Recovery discards
the failed trial, retains the synchronized parent, and can restart from
an independently saved pending image. The checkpoint format is unchanged.

The periodic [wave and gas fixtures](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
use binary64 arithmetic and an ideal gas with γ = 5/3. The switching wave
uses the topological curl, compact cell averages and mesh-scaled
residual correction. The irregular case follows gas velocities with one
predictive Lloyd correction. Both keep the face incidence fixed within
each window. Each rank retains the full geometry, field fits, projection
at synchronization and rollback parent. A standalone full derivative
action on that parent rebuilds the dense topological map from the
validated support and motion. The existing periodic-metric, cubic and
Fourier paths stay dense at synchronization. Large-mesh memory,
arbitrary topology changes and coupled physical convergence remain open.
