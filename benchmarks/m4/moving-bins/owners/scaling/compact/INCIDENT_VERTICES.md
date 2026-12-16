# Moving face polygons on incident ranks

For the irregular 16³ endpoint, the busiest of eight ranks retained
4,955 complete polygons out of 32,746 faces. All ranks still received
the measured face and cell catalogue. Relative to [paired endpoints](PAIRED_ENDPOINTS.md),
aggregate received bytes fell by 53.1% for this geometry test and
19.0% for a separate 4³ gas evolution. The gas timings were similar.
M3 remains open.

## What moved off the global exchange

The experimental topological owner Lloyd route now uses
`build_incident_polygon_drift_periodic` on irregular mixed ticks.
It retains each face polygon and its thin-face triangle fan on ranks
owning either incident cell. An idle rank keeps no polygons. The
full paired builder, synchronized path and product-mesh route remain
available.

Both incident ranks have independently paired the two clipped sides.
They compare one digest per peer over the ordered complete face
records, including the generation, left ordinal, image, translation
and fan. The receive counter includes the length exchange and
32 bytes per active peer. Global metric records preserve signed
zero and keep all nine tensor entries when symmetry fails bitwise.
Every incident record must match the measured publication. Each
complete cell fan reproduces its owner's bounding radius. Receivers
with a partial fan check the bound against the vertices they hold.

An empty remote polygon represents unavailable coordinates.
`checked_polygon`, oriented surface construction and polygon motion
reject missing coordinates. All ranks retain area, normal, centroid,
plane distance, covariance and incidence. That allows the existing
stencils and closure checks to use the same measured geometry.

## Two-node endpoint checks

The [geometry example](../../../../../../apps/openmhd-mpi/examples/drift-sites.rs)
checks the sheared, wrapped endpoint against a complete-coordinate
build on the same Peano–Hilbert cut. It compares all cell and face
metrics, incidence, local polygons and exact support records. Each
job used eight bound CPU cores on two nnewl2 nodes. The first row
includes an empty fourth rank. The 16³ row is a geometry sample.

| Jobs, previous / current | Cells | MPI × Rayon | Peak retained / total polygons | Previous bytes | Current bytes | Full-coordinate bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5235 / 5237 | 4³ | 4 × 2 | 256 / 510 | 960,242 | 532,010 | 286,416 |
| 5234 / 5238 | 8³ | 4 × 2 | 1,308 / 4,069 | 7,013,679 | 3,667,695 | 2,284,584 |
| 5233 / 5239 | 16³ | 8 × 1 | 4,955 / 32,746 | 119,848,458 | 56,247,010 | 42,897,232 |

These are measured receive counters summed over ranks. They exclude
agreement collectives and transport overhead. For each rank the
decrease equals the reduction in imported metric bytes less the
new peer checks. At 16³ these totals are 106,502,046 − 42,898,422 −
2,176 = 63,601,448 bytes. The busiest rank still indexed 1,728 sites
and reconstructed 977 cells including imports. Even after this change
the measured traffic exceeds the full-coordinate comparison.

## Coupled gas and restart checks

[Job 5250](incident_gas.sh) ran the previous solver and the candidate
on the same cores, with four MPI ranks and two Rayon workers per
rank across both nodes. The 64-cell irregular moving gas case matched
all 16 ticks, rank work and 11,214 comparable checkpoint bytes.
Received bytes fell from 24,280,756 to 19,677,364. The slowest rank
took 12.117 and 12.093 seconds, respectively, in one ordered pair.
There is no established timing gain. The earlier solver before endpoint
pairing recorded 15,848,896 bytes on one node in job 5230.

All 17 independent REANA cases matched the previous build. These
include a two-tick prefix on two ranks and a 14-tick restart on four,
plus rollback after migration on three and eight ranks. The 8³ and
16³ product waves are unchanged controls for the physical histories
and magnetic divergence. Each build reproduces its own serial
checkpoints. The comparison verifies the binary identities and both
checksum layers separately, then compares every other byte across
builds for all four distinct payloads.

## Reproduction and limits

The [archive](../../../../../../tests/reference/m3_incident_vertices/da36c65ab6)
compares `da36c65ab663c61d1cd0a141288e0006853522de` against
`8c7cb16a4ecc443d9204c2c61a10f97933b6f48c`. It includes the
[geometry runner](incident_vertices.sh) results, anonymized affinity
data, raw counters and native checkpoint images. [Traffic checks](incident_rows.py)
account for rejected attempts as well as accepted ticks. Replay
the archive and damaged-record tests from the repository root with
Python 3.12.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_incident_vertices.py -v
```

Job 5236 passed 216 vector-potential and 163 mesh tests. REANA
passed formatting, Clippy, 1,024 workspace tests and three MPI tests.
Ten release-scale cases run separately. Job 5251 passed 287 offline
checks across 32 suites. The remaining M3 work includes moving the
global metric consumers and synchronized parent to their owners,
followed by repeated strong and weak scaling across nodes.
