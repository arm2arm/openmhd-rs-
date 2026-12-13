# Nonlinear 64³ gravity restart

**13 December 2026 UTC.** Both local clock runs pass the
[short-window decision](PROTOCOL.md). The [full history](../../../docs/C1_PERIODIC_DARK_MATTER.md#what-to-investigate-first)
still fails its matched power, halo and temporal comparisons. The
restart inherits the same earlier integration error in every row.

## Particle errors and cost

Restart the 262,144 collisionless particles in a periodic 100 comoving
Mpc/h cube from a = 0.5946035575013605 to 0.6060090340080124. Use
a TSC 512³ force grid with a Gaussian split, comoving spline softening
ε = 0.01 Mpc/h, direct short forces, and no gas. Use the same binary64
snapshot in all cases. PM intervals count the common steps, excluding
the starting force evaluation. Compare every position by periodic
distance and the peculiar velocity by relative vector RMS against
the 61-step run on the same build.

| Schedule | PM intervals | RMS position / ε | RMS velocity error | Original s | Tiled s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shared 0.01 | 2 | 0.51140 | 7.724% | 40.4 | 33.3 |
| Shared 0.005 | 4 | 0.27316 | 4.502% | 65.5 | 53.5 |
| Shared 0.0025 | 8 | 0.09519 | 1.689% | 114.3 | 87.3 |
| Block 0.00125 | 16 | 0.0007843 | 0.01854% | 259.7 | 178.6 |
| Block 0.000625 | 31 | 0.0006990 | 0.01636% | 467.5 | 314.9 |
| Shared 0.0003125 | 61 | Reference | Reference | 771.6 | 521.1 |

The two block schedules used η = 0.0025 and mixed bins every interval.
The finer block run reduced both errors and stayed below 0.00207873 ε
and 0.05504%. The maximum normalized momentum drift was 2.30 × 10⁻¹⁶
on the reference and below 2 × 10⁻¹⁵ across all six schedules.
The block runs recorded 774,322,703 and 866,365,325 scheduled pair kicks.

[Job 1710](../../../tests/reference/c1_nonlinear_clock/bfa848c466/clock-1710.json.gz)
used 7cb8b2f6f0 on nnew002. [Job 1711](../../../tests/reference/c1_nonlinear_clock/bfa848c466/clock-1711.json.gz)
used bfa848c466 on nnew001. Each used six disjoint eight-core teams
sharing one node. The same schedule gave identical CSV hashes for
the endpoint, snapshot index, configuration and applicable bin history.
Elapsed time dropped 17.5–32.7% in these concurrent trials. The two
nodes and changing memory contention limit timing comparisons. The
[Rayon implementation](../../../crates/cosmology/src/mesh.rs) batches
eight adjacent y and z lines, partitions z reads by column and writes
by plane, and uses up to 32 MiB for the common transpose tile. It keeps
the order of operations on each line. The FFT still fits on one process.
[REANA checks](../../../tests/reference/c1_nonlinear_clock/bfa848c466/checks.json)
include both transform directions, potential and energy, the workspace,
the separate MPI package and ten release geometry tests.

The first staging attempt (1708) passed the Rust tests, then lacked
NumPy on the compute node. The next (1709) reserved all job memory for
a single eight-core task. It was stopped before the comparison. The
retained jobs staged NumPy 1.23.5 and set 18 GiB for each concurrent
step in a 118 GiB allocation.

## Particle membership is sensitive before the power gate fails

[Job 1712](../../../tests/reference/c1_nonlinear_clock/bfa848c466/structure-1712.json.gz)
used the [direct Fourier and friends-of-friends measurements](STRUCTURE.md).
All five alternatives passed the time tolerances in all four bands,
with 8,525 independent modes in total. Yet in the 0.005 shared run
seven particles entered a group of at least 64 members and 74 left.
The table counts changes relative to the 61-step reference. A pair
is an unordered pair of IDs in the same retained group.

| Schedule | Signed 12–16 band power error | Pairs gained | Pairs lost |
| --- | ---: | ---: | ---: |
| Shared 0.01 | −0.008264% | 7,654 | 6,484 |
| Shared 0.005 | −0.002864% | 1,729 | 4,734 |
| Shared 0.0025 | −0.000648% | 0 | 2,230 |
| Block 0.00125 | −0.000017% | 0 | 0 |
| Block 0.000625 | −0.000001% | 0 | 0 |

Both block runs recovered the reference partition of 22,201 particles
and 3,330,494 pairs. The early reference has just 14 groups with
256–511 particles, below the final campaign's minimum of 20. This
window cannot replace a resolved mass-function measurement at a = 1.

Reconcile the archived receipts from the repository root with
`python3 benchmarks/cosmology/nonlinear-clock/review.py`. The checks
recalculate the bin, error and spectrum decisions from reduced data.
Regenerating particle and group statistics requires the native snapshots.

## Holding the PM clock fixed

[Job 1713](../../../tests/reference/c1_nonlinear_clock/bfa848c466/cycle-1713.json.gz)
repeated the 2, 4 and 8 interval schedules with individual kicks under
the [same PM ceilings](SUBCYCLING.md). The first number in each
pair uses η = 0.0025, the second uses 0.000625.

| PM intervals | RMS position / ε | RMS velocity error | Time in seconds | Both limits |
| --- | ---: | ---: | ---: | --- |
| 2 | 0.007566 / 0.007548 | 0.03370% / 0.02935% | 62.6 / 85.8 | Fail position in both |
| 4 | 0.002036 / 0.001990 | 0.01919% / 0.01744% | 81.8 / 107.0 | Pass both |
| 8 | 0.000874 / 0.000770 | 0.01735% / 0.01680% | 121.1 / 142.8 | Pass both |

With four PM intervals and η = 0.0025 the position result has only
2.1% margin. With two PM intervals, doubling the number of short
pair kicks barely changed the position error. Further comparisons
use eight PM intervals and η = 0.0025 to leave margin for force
errors. This choice applies to this test window only.

## Individual timesteps with reciprocal TreePM

[Newton 1714](../../../tests/reference/c1_nonlinear_clock/bfa848c466/treeclock-1714.json.gz)
passed the [trajectory comparison](TREE.md) at all three opening angles.
The open octree and direct buckets used identical time bins and kick
counts. Their final RMS difference was 1.35 × 10⁻¹³ ε in position
and 9.95 × 10⁻¹⁵ in relative velocity. All eight PM intervals used
mixed clocks.

| θ | Position RMS / ε vs open tree | Velocity RMS vs open tree | Velocity RMS vs 61 steps | Velocity RMS vs 122 steps | Elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 0.017345% | 0.011611% | 271.8 |
| 0.15 | 1.39 × 10⁻⁸ | 1.82 × 10⁻⁷% | 0.017345% | 0.011611% | 263.7 |
| 0.30 | 9.54 × 10⁻⁶ | 0.0001665% | 0.017346% | 0.011612% | 271.7 |

The two shared references differ by 0.000485 ε and 0.01332% in
relative velocity. Reference sensitivity exceeds the effect of
opening the tree at θ = 0.30 in this window. All three tree cases
also pass both limits against 122 intervals. Each used eight cores.
The 122-step comparison took 684.8 s on a separate 16-core team in
the same job. The 121.1 s direct bucket result in 1713 makes the
cost of traversing the tree worth profiling. These runs establish
no tree speed advantage or distributed FFT scaling.

![Individual particle errors and gravity cost over one nonlinear window](../../../docs/images/c1_clock_20261213/clocks.png)

Regenerate the figure from archived measurements with
`python3 benchmarks/cosmology/nonlinear-clock/plot.py`.
