# TreePM force and clock comparisons

The [50 Mpc/h pair tests](pair-response/README.md) compare CIC PM and
TreePM against a periodic point-force reference. The bare PM case
reverses the force on four selected grid-aligned pairs.

The [distributed FFT experiment](SLABS.md) compares the original
rank-zero PM path with a four-rank slab solve on the static force cases.

The static tests use the [force, potential and coverage protocol](../../../docs/C1_TREEPM.md).
Only after the release checks and the three force catalogs pass,
run six independent trajectories on the same initial conditions.
The [driver](steps.py) pins the integer generator, species masses,
epochs, clock caps and force selection. These are engineering tests
with cold, synthetic clouds. A matched power-spectrum comparison and
a uniform growing mode remain separate.

The periodic cube has L = G = H0 = 1, Ωm = 0.3, ΩΛ = 0.7,
a 32³ compensated TSC PM grid and ε = 0.0015. Start with a = 0.5,
512 equal masses in eight clouds near the periodic seams and 64
equal masses in the rest of the box. Total mass is 3 Ωm / (8 π).
Take synchronized snapshots at a = 0.5019 and 0.5038. Evolve from
rest. Use the same binary and two Rayon workers for all six workflows.

| Case | Short force | Δ ln a ceiling | Schedule |
| --- | --- | ---: | --- |
| reference | exact buckets | 0.000125 | global |
| buckets | exact buckets | 0.002 | block |
| opened | fully open octree | 0.002 | block |
| quad | mutual quadrupole, θ = 0.3 | 0.002 | block |
| half | mutual quadrupole, θ = 0.3 | 0.001 | block |
| tight | mutual quadrupole, θ = 0.15 | 0.002 | block |

Set η = 0.005 and maximum bin 8. Require all 576 IDs and masses,
finite state, net canonical momentum below 10⁻¹⁰ relative to the sum
of individual momentum magnitudes, and a byte-identical synchronized
restart for each method. Require at least two occupied levels on every
coarse step of the main quadrupole trajectory. The fully open tree
must reproduce the bucket bin inventories and match its endpoint
to 10⁻¹⁰ in minimum-image RMS position in box units and relative L2
canonical momentum. Report changes versus the fine shared clock
and between the approximations. The small test provides no production
error tolerance for a 64³ cosmological box.

The read-only command `python3 benchmarks/cosmology/treepm/review.py
WORKFLOW_ROOT ARCHIVE_DIR` reduces the force runs. Add `--steps` to
audit the trajectories, check restart hashes and retain endpoints.
It needs Python with NumPy and the downloaded REANA workflow directories.

## Follow-up after the first six comparisons

The first cap reduction increased the relative momentum difference from
0.0350% to 0.0438% against the 62-step reference. The half-cap run used
two occupied bins where the primary had three. It did not halve every
particle interval. Retain the original results.

Compare eight further runs with the same initial conditions, binary and
restart checks using `review.py --refine`. Add a shared-clock direct
reference at cap 0.0000625 and a bucket-only half-cap control with
the original η. For each of buckets, θ = 0.3 and θ = 0.15, also halve
and quarter the cap while scaling η by 1/4 and 1/16 respectively.
The acceleration limit scales as √η. Compare the momentum and position
differences with the new reference and with the matching bucket clocks.
Report the measured levels at each coarse step, including any nonmonotone
results. These diagnostics cannot establish cosmological convergence.

## Results on 12 December 2026

[REANA evidence, source 691690a5be](../../../tests/reference/c1_treepm/691690a5be/report.json) ·
[Cloud table](../../../tests/reference/c1_treepm/691690a5be/clouds.csv) ·
[Periodic seams](../../../tests/reference/c1_treepm/691690a5be/seams.csv) ·
[Uniform](../../../tests/reference/c1_treepm/691690a5be/uniform.csv)

All three full-opening comparisons matched the direct total acceleration
to relative L2 error ≤ 2.45 × 10⁻¹⁵. The eight-cloud and periodic seam
tests covered all 8,384,952 pairs inside the cutoff at every opening.
At θ = 0.3 the walk evaluated 1,509,937 pairs exactly and represented
the rest with 8,875 mutual interactions. The corresponding uniform
catalog accepted zero groups and thus conveys no information about
multipole accuracy at that angle.

<!-- replay: python3 tables.py clouds -->

| θ | Cloud force error, monopole | Quadrupole | Quadrupole local energy error | PM + octree, seconds |
| ---: | ---: | ---: | ---: | ---: |
| 0.7 | 4.8264% | 1.0501% | 0.04335% | 0.036 |
| 0.5 | 1.3720% | 0.3088% | 0.02847% | 0.052 |
| 0.3 | 0.4137% | 0.08159% | 0.002744% | 0.095 |
| 0.15 | 0.03356% | 0.005126% | 0.0001014% | 0.440 |

The direct bucket solve took 0.677 seconds on this cloud catalog.
All timings are single observations. The forces use the same PM
grid in each comparison. This isolates short-force approximation
error and leaves absolute PM error unmeasured.

All 14 trajectories passed the momentum, inventory and synchronized
restart checks. Full opening reproduced the direct bin records and
agreed to 2.21 × 10⁻¹⁵ in relative momentum. In the first four
quadrupole steps the occupied bins were 0, 1 and 2. In the first
step 196, 362 and 18 particles occupied those bins respectively.

The table reports final relative L2 canonical momentum differences
from the **122-step** direct shared-clock calculation. The 62-step
reference itself differs from that run by 0.001384%.

<!-- replay: python3 tables.py clocks -->

| Δ ln a | η | Coarse steps | Occupied levels | Direct buckets | Quadrupole 0.3 | Quadrupole 0.15 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.002 | 0.005 | 4 | 3 | 0.03592% | 0.03615% | 0.03592% |
| 0.001 | 0.005 | 8 | 2 | 0.04405% | 0.04505% | — |
| 0.001 | 0.00125 | 8 | 3 | 0.01071% | 0.01156% | 0.01071% |
| 0.0005 | 0.0003125 | 16 | 2–3 | 0.001997% | 0.005311% | 0.001997% |

At fixed η the half-cap degradation occurs with both direct and
approximate short forces. Scaling η with the square of the cap
improves both. At the smallest tested steps the θ = 0.3 force error
is visible against the matching bucket run, with relative momentum
difference 0.00494%. Tightening θ to 0.15 reduces that difference to
1.62 × 10⁻⁹. Verify all three parameters in larger runs. The tests
last only Δa = 0.0038 with collisionless matter, no gas or magnetic field.

## Two-node force protocol

Compare the one-process mutual traversal with a 96-rank sum using
the same Rust example `treepm-mpi`. Use one physical core per process.
Start with a 16³ lattice and 32³ PM. Only after passing this check,
repeat at 64³ particles and 128³ PM. In each dimension move each
cell-center coordinate u in the unit cube to
50 [u − 0.72 sin(2πu)/(2π)] comoving Mpc/h. This synthetic snapshot
concentrates matter at the periodic seams. Use G = H0 = 1,
Ωm = 0.3, ε = 0.02 and θ = 0.3. No time evolution or gas is involved.

Traverse the same tree down to a set of disjoint node-pair jobs,
stopping at accepted groups, exact leaves or pairs of nodes with
at most max(16, floor(N / (4 × ranks))) members each. Weigh jobs
by the number of candidate pairs, or one for an already accepted
multipole. Partition the periodic midpoints in Peano–Hilbert order.
An owner completes both sides of each mutual interaction. Sum
short accelerations and potentials over ranks and add the long field
on rank zero. Particle positions, tree and force arrays are replicated.
The FFT runs once on rank zero. MPI summation changes rounding.

Require equal input digests and exact, represented and accepted-group
counts. Every rank must cover at least one pair. Require relative
L2 differences below 10⁻¹⁰ in short force, total force and potential,
relative difference below 10⁻¹⁰ in short energy and residuals below
10⁻¹⁰ in both total momentum rate and short potential closure. Compare
every particle. Record job times, per-rank work and the time spent
in reductions. The comparator tests parallel implementation error.
Absolute force accuracy is a separate issue.

### Newton results

<!-- replay: python3 tables.py nodes -->

| Particles | PM | Pairs in range | Accepted groups | Total force L2 difference | Serial s | 96 ranks s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [16³](../../../tests/reference/c1_treepm/65e260a4fe/16.json) | 32³ | 2,575,992 | 660 | 5.88 × 10⁻¹⁶ | 2.54 | 5.94 |
| [64³](../../../tests/reference/c1_treepm/65e260a4fe/64.json) | 128³ | 297,015,468 | 253,352 | 2.18 × 10⁻¹⁶ | 51.10 | 41.21 |

Both tests passed. The larger one evaluated 268,225,932 exact pairs.
The short acceleration, short potential and short energy changed by
3.76 × 10⁻¹⁵, 2.00 × 10⁻¹⁵ and 4.51 × 10⁻¹² respectively.
In the 64³ case the longest tree calculation fell from 48.36 s to
1.25 s. Maximum exact-plus-group interactions divided by mean was
2.09. The overall speedup was only 1.24× with launch and I/O included.
Both counts and full numerical fields were independently rechecked
after download. The receipts retain the SHA-256 digests.

For the original two-node comparison use a fresh shared directory
with the [Newton environment and affinity helper](../planar-gas/slurm/README.md),
the three `slurm/tree-*` scripts, source `65e260a4fe` under `tree-source/`,
the full commit in `tree-revision` and the locked offline Cargo registry.
Submit `sbatch tree-build.sh` then `sbatch tree-force.sh 16`.
Save the passed `tree-JOBID/result.json` as `tree-pilot.json`
before submitting `sbatch tree-force.sh 64`. To replay the independent
audit, copy the two outputs `1/field.bin` and `96/field.bin` as
`1.bin` and `96.bin` alongside `result.json`. Run
`python3 slurm/audit.py DIRECTORY` from this benchmark directory.

### Timing follow-up

A repeated launch of the 64³ force calculation on all 96 ranks took
14.194 s in total, including four identical evaluations lasting 2.025,
1.918, 1.868 and 1.868 s with field output. Rank zero spent 3.275 s
initializing MPI, 1.760 s finalizing, 0.235 s preparing the inputs and
checking agreement, 0.540–0.562 s per FFT and 0.036–0.038 s per write.
This did not reproduce the original 41 s elapsed time. The unmeasured
delay in that first run cannot be assigned to any specific stage.

Compare two schedules on the same initial conditions with
`treepm-mpi 64 paired --repeat 8`. A computes PM after the MPI sum.
B lets rank zero compute PM just after its own tree traversal and
before entering the reduction, overlapping work on slower ranks.
Run A B B A B A A B. Require all output hashes to match the first
distributed calculation, compare the four median per-iteration times
and report all eight times. The schedule comparison includes the final
barrier and output. It reuses the process group and FFT plan while
rebuilding the tree each time. It does not advance physical time.

The [four repeats](../../../tests/reference/c1_treepm/175e816f04/profile-1687.json.gz)
and both paired jobs reproduced the distributed field digest for
every evaluation. These are elapsed seconds per force calculation
measured through the final barrier, using the slowest rank. They
exclude launching processes and finalizing MPI.

<!-- replay: python3 tables.py paired -->

| Job | A in order | B in order | Median A | Median B | Elapsed reduction |
| --- | --- | --- | ---: | ---: | ---: |
| [1689](../../../tests/reference/c1_treepm/042b43b51e/paired-1689.json.gz) | 2.033, 1.868, 1.860, 1.859 | 1.533, 1.401, 1.406, 1.420 | 1.864 | 1.413 | 24.2% |
| [1691](../../../tests/reference/c1_treepm/3884ed1340/confirm-1691.json.gz) | 2.019, 1.878, 1.872, 1.880 | 1.544, 1.434, 1.428, 1.436 | 1.879 | 1.435 | 23.6% |

Job 1691 repeats the calculation on `3884ed1340` after the standalone
MPI package's strict Clippy check flagged `format_collect` on the
input checksum. The fix only changes hexadecimal formatting. The
original [workspace results](../../../tests/reference/c1_treepm/65e260a4fe/checks.json)
include 838 passed tests, ten separately run mesh regressions, a debug
restart and 29 release tests. The [standalone MPI checks](../../../tests/reference/c1_treepm/3884ed1340/mpi-checks.json)
record four passing tests on each of the four revisions and preserve
the three earlier strict lint failures. Formatting, strict Clippy and
the release build passed on `3884ed1340`. Keep the default ordering for comparison and select
`distributed-overlap` for repeated timing on this benchmark.

![Force and clock errors with timing measurements](../../../docs/images/c1_gas_20261212/gravity.png)

Regenerate the figure from the retained receipts with
`python3 plot.py gravity.png`. To reproduce the second paired job,
use the original Newton staging layout, source `3884ed1340` under
`confirm-source/`, its full commit in `confirm-revision`, and the
original 64³ receipt as `tree-large.json`. Submit the archived
`confirm-build.sh` before `confirm.sh`. The latter verifies every
field digest and the per-rank work against the original distributed
output. Repeated evaluation at one epoch does not test time evolution
or eliminate the need for domain-local state and a distributed FFT.

## Particle evolution at 128³

See the [50 Mpc/h TreePM pilot](box128/README.md) for early-time accuracy,
worker counts, synchronized restart and the limits of the measurements.
