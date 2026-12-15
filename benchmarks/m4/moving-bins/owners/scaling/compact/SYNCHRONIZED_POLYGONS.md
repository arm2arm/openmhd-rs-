# Polygon motion at synchronized timesteps

## Change in the coupled solver

The topological magnetic update already evaluates the time derivative
of the moving curl on the cells assigned to a rank. The previous
[sweep implementation](RETAINED_SWEEPS.md) still differentiated every
face polygon when all cells synchronized. For the 16³ periodic product
that meant 12,288 shape derivatives per rank at each close.

The [polygon builder](../../../../../../crates/moving-mesh/src/three_d/polygon_motion.rs)
now collects the incidences of the assigned cells in the validated
parent. It sorts and deduplicates their global face indices. A face
shared by two cells on this rank contributes one derivative. A face
shared across ranks contributes one derivative on each incident rank.
A rank without cells stores none. A lookup for a missing polygon
returns an error. The velocity field, cell motion, scalar face motion
and exact vertex supports still span the domain at synchronization.

The [magnetic stage](../../../../../../crates/mhd-vector-pot/src/moving3/magnetic.rs)
uses these derivatives to assemble the same owner rows in the same
order. A serial continuation or standalone diagnostic may need a full
derivative for a different potential. That path checks the geometry
epoch and rebuilds the dense rates with the parent velocity, then
checks the trajectory digest before applying the operator. The
synchronized MPI path does not require an extra velocity copy.

## Work per synchronized step

The [MPI driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
compares the polygon count with the independent sweep route. The
[archive replay](test_synchronized_polygons.py) verifies the clock,
coverage of unique sweep producers, synchronized owner counts,
per-rank polygon counts, vertex contacts and total derivatives. The
previous mixed tick supplies each rank's owner count at closure.
Only the registered fixed-incidence windows are covered.

| Mesh | Ranks × workers | Previous per rank | Largest new rank | All ranks combined | Reduction on largest rank |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ irregular | 3 × 2 | 537 | 337 | 747 | 37.2% |
| 4³ irregular | 4 × 2 | 537 | 282 | 809 | 47.5% |
| 4³ irregular | 8 × 1 | 537 | 167 | 903 | 68.9% |
| 8³ switching wave | 4 × 2 | 1,536 | 656 | 1,808 | 57.3% |
| 8³ switching wave | 8 × 1 | 1,536 | 352 | 1,948 | 77.1% |
| 16³ switching wave | 4 × 2 | 12,288 | 4,928 | 13,376 | 59.9% |
| 16³ switching wave | 8 × 1 | 12,288 | 2,560 | 13,936 | 79.2% |

The counts repeated at all four synchronized steps of each trajectory.
At 16³ with eight ranks the combined count fell from 98,304 to 13,936.
The 1,648 derivatives above the unique face count correspond to
interfaces shared by different ranks. Additional ranks can increase
the number of such interfaces.

## Validation and limits

At `5f8ad5b501ce1b63b8a348946d4e0d175ff5e0a4`, nnewl2 job 5097 passed
the release MPI build, 216 vector-potential tests and 154 moving-mesh
tests. The [owner tests](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving_tests/routed.rs)
compare the selected face derivatives and magnetic row outputs bit
for bit with dense evaluation on a deforming irregular mesh. They
cover an idle rank, invalid owner lists, stale epochs and velocities,
serial continuation and native restart.

The [17 REANA cases](../../../../../../tests/reference/m3_synchronized_polygons/5f8ad5b501/README.md)
match the previous build in the serial history, divergence checks,
work and exchange records shared by the two drivers. All checkpoint
payloads agree after checking the build-specific identities and
corresponding seals independently. The 4³ cases include a rejected
migration and a two-to-four rank restart with 32 pending cells.

These counts describe one operator. Each rank still builds the full
accepted geometry and retains a synchronized parent. A complete
moving step must use distributed site discovery and avoid gathering
the remaining state. Measuring strong and weak scaling of that
integrated path on multiple nodes remains part of M3.

## Two-node timings

The 16³ switching wave took longer with the restricted polygon
derivatives in all six matched pairs. Job 5111 supplied the two
serial references. Slurm jobs 5113 and 5114 each ran three pairs in
alternating order on eight unshared physical cores across two nodes.
The control used `2284f482af` and the trial used `5f8ad5b501` with
the same local rollback, clock and partition settings.

The table reports separate medians for elapsed time, the slowest
rank's internal clock, the largest per-rank resident set and total
received bytes. Times include the complete 16-tick driver run for
the elapsed column. Both builds reproduced their own native serial
checkpoints and matched on all 688,594 compared payload bytes.

| MPI × workers | Build | Elapsed s | Rank s | Peak KiB | Bytes received |
|---|---|---:|---:|---:|---:|
| 4 × 2 | control | 27.705 | 20.990 | 434,860 | 2,121,866,288 |
| 4 × 2 | trial | 28.304 | 21.395 | 433,924 | 2,121,866,288 |
| 8 × 1 | control | 33.898 | 26.969 | 334,836 | 3,341,951,040 |
| 8 × 1 | trial | 34.744 | 27.716 | 335,356 | 3,341,951,040 |

| MPI × workers | Paired elapsed change | Paired rank change | Paired peak change |
|---|---|---|---|
| 4 × 2 | +2.354%, +1.620%, +2.341% | +2.468%, +1.750%, +2.942% | -0.243%, -0.215%, -0.204% |
| 8 × 1 | +2.704%, +2.239%, +2.847% | +2.978%, +2.558%, +3.040% | +0.289%, -0.043%, +0.166% |

The median elapsed times increased by 2.16% and 2.50%. Traffic was
unchanged and peak memory differed by less than 0.3% in either
direction. The savings in derivative count do not establish an
end-to-end speedup. Profile allocation and lookup costs before
extending this result to larger meshes. Both layouts used eight
cores, so this comparison cannot establish strong or weak scaling.

[Recorded runs](../../../../../../tests/reference/m3_synchronized_polygons/5f8ad5b501/README.md#two-node-timings)
include the rank bindings and polygon counts.
