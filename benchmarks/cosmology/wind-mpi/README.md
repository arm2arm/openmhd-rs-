# Paired stellar winds on distributed gas cells

**30 December 2026 UTC.** One, two and four MPI ranks produced the
same 4,092 pair launches, 8,192 stellar births and final gas, dark
matter, stellar and reserve records. A two-rank checkpoint continued
on three ranks gave the same result. Settling local pairs between
boundary exchanges reduced the four-rank wind payload by **88.8%**.
The [original comparison](results.json) and [repeat](batches/results.json)
cover two short steps of a deliberately dense, nonmagnetic box.
The [larger 32³ comparison](owners/README.md) activated four gravity
levels, reached 65,536 stars and continued from four ranks on eight.

This tests distributed feedback, clocks and restart. The loading of
10⁸ makes the cost of kicking two entire gas cells small enough to
exercise the code after only one interval. At loading 2 the gas stored
the available energy and launched **no** pairs. Launch counts include
cells that launch again in a later step. No measurement here establishes
a galactic escape rate, a calibrated wind or cluster performance.

## The two steps

The [registered case](PROTOCOL.md) has 16³ moving gas cells and 16³
dark particles on offset lattices in a periodic cube of 50 comoving
Mpc/h. It uses binary64, γ = 5/3, a 32³ particle mesh, 0.125 comoving
Mpc/h softening, h = 0.678, zero UV, G3 thermal physics, and
[one K08 black hole](../../../docs/galaxy/COSMIC_BLACK_HOLE.md).
The [joint gravity clock](../particle-blocks/README.md) chooses the
short-range steps. Gas follows the Courant limit. Source updates and
the long force run at synchronized endpoints.

| Scale factor | Existing particles using two substeps | New stars | New pairs at loading 10⁸ | K08 |
|---|---|---:|---:|---|
| 0.01 → 0.0101 | None | 4,096 | 2,048 | Seeded from gas and activated |
| 0.0101 → 0.010101 | 8 dark and 6 stars | 4,096 | 2,044 | Accreted and heated gas |

In the second interval the other 4,088 dark particles, 4,090 existing
stars and the sink used one substep. The opening bins, 41,580 scheduled
short half-kicks, complete birth, wind and hole tables and physical
digests matched across layouts. Compare checkpoint rows in global ID
order. File headers, writer pages and source sums can vary with rank
count. The largest relative change in the source histories was
8.82 × 10⁻¹⁴ or less, within 10⁻¹¹.

## Energy accounting

The [existing model](../../../docs/galaxy/KINETIC_WINDS.md) reserves
a fraction f = 0.25 of the original supernova budget before computing
thermal feedback. For smooth locked mass L, the credit is f ε L
where ε = β uₛₙ / (1 − β). The cost is f ε (m₁ + m₂) divided by
the target loading, with masses in kg. Only cells with a positive L
can fund a launch this step. An inactive neighbour keeps its entire
reserve even if it receives an impulse. Newly born stars keep their
pre-kick velocity. The gas receives opposite central impulses before
the K08 transfer.

| Final budget | Loading 2 | Loading 10⁸ |
|---|---:|---:|
| Earned (J) | 3.732605 × 10⁵² | 3.732605 × 10⁵² |
| Spent (J) | 0 | 5.727035 × 10⁴⁸ |
| Pending (J) | 3.732605 × 10⁵² | 3.732032 × 10⁵² |
| Cells with reserves | 4,096 | 4,096 |

The [reader](verify.py) reconstructs the original thermal plus kinetic
split from physical constants. It sums the reserves independently
and reconstructs scaled work by weighting each **debit** by its own
a² and dividing by the box energy unit. Maximum relative errors over
the seven outputs were 5.21 × 10⁻¹⁴ for the wind ledger, 1.95 × 10⁻¹⁶
for canonical momentum, 2.69 × 10⁻¹⁴ for baryons and 9.25 × 10⁻¹⁴
for metals. The last three include the appropriate gas, stellar and
sink contributions. The momentum sum also includes dark matter.

## Keeping the serial choice with less communication

The [matcher](../../../crates/galaxy-sim/src/cosmic/stars/wind_mpi.rs)
orders affordable incident edges by the funded initiator's global ID,
squared periodic centre distance and neighbour ID. A local pair can
commit if neither endpoint is waiting on an earlier unresolved edge.
That uncertainty propagates through competing local pairs. Across
a boundary both owners must select each other. The globally earliest
remaining edge must win, so a stopped nonempty round is an error.
Each rank stores only its cells and existing halo. An exact integer
sum of nonnegative binary64 terms makes the wind budget independent
of layout without gathering the graph.

| Job | Offer rounds before → after | Sent bytes before → after |
|---|---:|---:|
| One rank, both steps | 919 → 0 | 0 → 0 |
| Two ranks, both steps | 919 → 50 | 15,220,736 → 983,040 |
| Four ranks, both steps | 919 → 94 | 30,441,472 → 3,407,872 |
| Two ranks, first step only | 225 → 1 | 3,768,320 → 98,304 |
| Three ranks, second step only | 694 → 85 | 17,178,624 → 2,211,840 |
| Four ranks, storage control | 0 → 0 | 327,680 → 327,680 |

![Wind pairing falls from 51.5% to 10.6% of outgoing source-step bytes on four ranks.](batches/payload.svg)

The [breakdown](batches/payload.py) uses the inclusive `source step`
counter. Wind pairing is nested inside that step. On four ranks the
total fell from 59.06 MB to 32.03 MB, a 45.8% reduction. The remainder
outside the wind phase matched at 28,618,512 bytes. In single runs
the slowest rank spent 19.59 ms and 7.97 ms respectively in pairing,
a small fraction of 2.32 s and 2.21 s for the full source steps.

The table reports outgoing binary64 payload bytes in the inclusive `wind pairs`
phase across all ranks. They include refreshes, and exclude reduction
and MPI protocol overhead. The storage control still refreshes the
halo. [The repeat](batches/PROTOCOL.md) required identical checkpoint
bytes for each fixed layout. Every history also matched except for
wall time. All processes in a job ran on one node. Chain lengths,
the number of remote neighbours and how much work falls on each
rank can change with resolution and clustering.

## Safeguards and evidence

- The [first 52 controls](evidence/controls.json) include serial wind
  and thermal regressions, exact reduction, periodic boundary pairs,
  empty owners, inactive balances, failed trials, changed clocks,
  charge corruption and active restart. The 2,048-cell competing test
  gave the same gas and balances as serial for 731 launches.
- The [12 repeat controls](batches/evidence/controls.json) include
  all 1,024 subgraphs on five vertices in three edge orders. Each
  four-owner result agreed with a separate greedy scan. Another test
  distinguishes invalid costs on retired and live edges. Rehashed
  one- and two-step headers with inconsistent credits or work failed.
- The [five subsequent restart controls](batches/last/controls.json)
  at `e4e7b91f2` include a rehashed two-step checkpoint with the final
  debit set to zero. The event count exceeded the capacity of the first
  step alone and the reader rejected it. The [history checks](../resume-audit/README.md)
  guard interrupted appends separately.
- The [first eight MPI jobs](evidence/runs.json) and
  [second eight](batches/evidence/runs.json) include one deliberate
  changed-loading refusal each. Both readers left their input files
  untouched. The [checkpoint](../../../docs/galaxy/COSMIC_MPI.md#distributed-checkpoint)
  stores an extra binary64 value per gas cell, the header totals, wind
  controls and clock type in `C3part03`. Thermal layouts are unchanged.
- The first build used `66ef831ba` for pairing tests and `8a1b9418f`
  for restart tests and MPICH. The second used `a8af1d5ee` throughout.
  Each case ran in its own REANA workflow. Controls requested 3 GiB.
  MPI cases requested 8 GiB and one CPU per worker. The three-rank
  continuation used two Rayon workers per rank, other MPI jobs one.
  Workflow names, image and executable hashes, resource declarations,
  observed cgroup settings, commands and output digests are in the
  receipts. Some concurrent submissions needed a retry during creation
  or upload. These records count the verified executions.

## Reproduce

From the repository root with Python 3.12, replay the measurements
without running a solver.

```sh
d=benchmarks/cosmology/wind-mpi
python3.12 -B "$d/verify.py" | cmp - "$d/results.json"
python3.12 -B "$d/batches/replay.py" | cmp - "$d/batches/results.json"
python3.12 -B "$d/batches/payload.py" | cmp - "$d/batches/payload.svg"
python3.12 -B "$d/batches/last/check.py"
```

The repeat stores the changed [elapsed columns](batches/evidence/wall.json)
only. The replay rebuilds the exact compressed archives from the original
records using the same Python LZMA preset. It checks each new REANA
digest, including the complete archive and every file digest, against
the reconstructed bytes. A different LZMA encoder can change compressed
bytes. The original [seed](evidence/seed2.xz) and
[resumed output](evidence/resume3.xz) contain the TSV files and
binary checkpoint. [wind.py](wind.py) calls the same
[case packer](../particle-blocks/driver/case.py) in each job.

For a fresh MPI run use the [build instructions](../../../docs/galaxy/COSMIC_MPI.md#run-and-resume-on-a-different-rank-count).
Execute each command as a separate job on a shared filesystem, waiting
for the seed to succeed before the reader. Use an empty run directory
for the first command and the identical directory for the second.

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
RAYON_NUM_THREADS=1 mpiexec -n 2 ./cosmic-box-mpi --mpi-profile-counted \
  stars-zero-uv --dense 16 0.0101 1 run 0.678 1e-12 17 \
  --k08-bh 0.0101 4095 245 --particle-blocks 6e-14 8 \
  --wind-fraction 0.25 --wind-loading 1e8
RAYON_NUM_THREADS=2 mpiexec -n 3 ./cosmic-box-mpi --mpi-profile-counted \
  stars-zero-uv --dense 16 0.010101 1 run 0.678 1e-12 17 \
  --k08-bh 0.0101 4095 245 --particle-blocks 6e-14 8 \
  --wind-fraction 0.25 --wind-loading 1e8
```

Keep the controls unchanged across both steps. For the storage control
use a new directory, change the loading to 2 and run to 0.010101.
