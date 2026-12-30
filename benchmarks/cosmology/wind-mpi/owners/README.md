# Adaptive star, dark matter and black hole clocks on eight ranks

**30 December 2026 UTC.** Four and eight MPI ranks agreed on the gas,
dark matter, 65,536 stars, 32,768 wind reserves, 32,766 pair launches,
hole and adaptive step choices in a two-step 32³ expanding box.
The [four-to-eight rank restart](repeat/results.json) agreed too.
The full [protocol](PROTOCOL.md) and [repeat](repeat/PROTOCOL.md)
cover eleven independent REANA jobs. This deliberately dense box
tests coupling and ownership. Its stellar population is artificial.

## Active levels

The 32³ dark particles and gas cells start on separate, shifted lattices,
with 64³ particle mesh and 0.0625 comoving Mpc/h softening. The
[original model and parameters](../README.md#the-two-steps) apply,
including loading 10⁸, a kinetic fraction of 0.25, no magnetic field,
zero ultraviolet radiation and a single K08 seed. The source driver
uses physical elapsed times. Short gravitational pairs follow the
faster particle in equal subdivisions of the outer interval in ln(a).

The first interval goes from 0.01 to 0.0101. It creates 32,768 stars,
16,384 wind pairs and an active sink. The next interval, to 0.010101,
has the following **opening** schedule.

| Substeps | Dark particles | Existing stars | Black holes | Scheduled short half-kicks |
|---:|---:|---:|---:|---:|
| 1 | 32,488 | 32,518 | 1 | 0 |
| 2 | 248 | 224 | 0 | 1,094,476 |
| 4 | 24 | 26 | 0 | 286,600 |
| 8 | 8 | 0 | 0 | 95,424 |

The second step adds another 32,768 stars and 16,382 pairs. The
sink accretes and heats gas. The bin-zero column of the kick diagnostic
excludes the ordinary opening and closing kicks. The Courant condition
controls gas dynamics. Feedback, births and the long-range force
synchronize at outer endpoints. Star formation has no individual clock.

The [independent decoder](inspect_runs.py) checked every page, all
birth parents, the source transfers and scaled work. All 32,768 gas
cells had positive reserves. Maximum relative errors for the direct
32³ runs were 5.18 × 10⁻¹³ for baryons, 2.90 × 10⁻¹³ for metals,
1.95 × 10⁻¹⁶ for canonical momentum and 1.56 × 10⁻¹³ for the wind
budget. The maximum source table difference across layouts, including
restart, was 2.14 × 10⁻¹³ or less. The limit was 10⁻¹¹.
All old histories remained exact byte prefixes. The two grids use
different initial conditions. Agreement between ranks on each grid
cannot establish resolution convergence.

## What took time

Times below are maxima across ranks in a run. Each row includes the
[first observation](results.json) and [two more observations](repeat/results.json)
on the same executable. Each job used one node with a single Rayon
worker per process. Four or eight CPUs were requested, with 12 GiB
and a 900 second bound. The launcher reported 16 CPUs in its affinity
mask and the cgroup reported `max 100000`. The jobs could share hardware.
These are phase times for two steps, excluding setup and checkpoint I/O.

| MPI ranks | Three source step totals (s) | Median (s) | Sent (MB) | Wind median (ms) | Wind sent (MB) | Offer rounds |
|---:|---|---:|---:|---:|---:|---:|
| 4 | 18.17, 18.04, 21.80 | 18.17 | 207.47 | 19.58 | 4.59 | 25 |
| 8 | 9.58, 9.68, 16.70 | 9.68 | 295.23 | 23.05 | 22.02 | 74 |

The ratio of median source times was **1.88**. The increase in
wind communication made matching more expensive at eight ranks.
Wind pairing was under 0.3% of the median source time in both layouts.
Sent bytes count outgoing application payload. The wind column is
included in the source column. Each layout repeated its per-rank
phase counts, calls, sends, receives and reduction counts exactly.
Timings varied, especially on eight ranks. Multi-node strong and weak
scaling remain unmeasured.

The [six per-rank profiles](repeat/PROFILE.md) put 92.65% to 99.42% of
each slowest source rank's time in cell solves and the gravity refresh.
The median full driver time fell from 27.96 s to 16.71 s. The median
time for three checkpoint saves grew from 1.18 s to 1.82 s.

The [single-pass TreePM comparison](single-pass/README.md) removed
the provisional walk on a new catalogue. At the same 32³ resolution
it reduced refresh traffic from 189.90 to 174.29 MB on four ranks
and from 250.84 to 219.47 MB on eight with identical physical records.

## Empty owners and changed layouts

In the [16³ jobs](evidence/small.json) four of the eight ranks had
no gas. A direct run and a restart of the [earlier two-rank seed](../evidence/seed2.xz)
produced the same physical records and 4,092 pairs as the one-rank
reference. Removing the last line feed from the wind history stopped
the reader before append. Every input digest was unchanged.

For the larger repeat, the [four-rank first step](repeat/evidence/seed4.xz)
was read on eight ranks. The [continuation](repeat/evidence/resume8.xz)
took the same eight finest drifts and made the same bin decisions as
the uninterrupted run. All birth, wind and hole rows agree after
sorting births by ID. The [restart preflight](../../resume-audit/README.md)
checks old shards even when owners change.

## Reproduce

Use Python 3.12 from the repository root. These commands read the
archives without launching MPI.

```sh
d=benchmarks/cosmology/wind-mpi/owners
python3.12 -B "$d/inspect_runs.py" | cmp - "$d/results.json"
python3.12 -B "$d/repeat/check.py" | cmp - "$d/repeat/results.json"
```

All cases use `6d7d74ae`. The [small](evidence/small.json),
[large](evidence/large.json) and [repeat receipts](repeat/evidence/runs.json)
pin commands, solver and MPICH hashes, input archives and resources.
The direct repeats store only [changed wall-time columns](repeat/evidence/wall.json).
The reader rebuilds and checks the raw and compressed digests.

To run a fresh case, use the [two commands](../README.md#reproduce)
with `--dense 32`, four ranks for the first job, eight for the second
and one Rayon worker per rank throughout. For a direct run use the
second command from an empty directory on four or eight ranks.
[box.py](box.py) and [again.py](repeat/again.py) stage individual
jobs. Use separate directories for independent cases.
