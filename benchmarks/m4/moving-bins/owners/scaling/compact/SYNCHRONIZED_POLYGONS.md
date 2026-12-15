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
