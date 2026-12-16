# Moving face moments for the ranks that use them

At the irregular 16³ endpoint, the busiest rank retained 8,440 of
32,746 face covariance tensors. Aggregate received bytes fell by
17.1% against [incident polygons](INCIDENT_VERTICES.md). In the
separate 4³ gas trajectory the reduction was 4.5%. The two gas
timings were similar. M3 remains open.

## Ownership and interface

The opt-in irregular owner Lloyd path uses
`build_flux_moment_drift_periodic` on mixed ticks with the topological
stencil and distributed columns. Both incident owners retain the
measured tensor and check the complete polygon with one another.
If the flux job belongs to a third rank, the canonical left owner
sends the tensor directly to that rank. The synchronized, product
and full-coordinate builders still provide all face moments.

The [exchange](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/publish/flux.rs)
binds the entire flux assignment to the geometry generation. Each
rank derives the ordered send and receive lists from the face order.
Each receiver checks the source, destination, generation, count and
ordinals, then returns a digest for every nonempty packet. All ranks
must agree before installing the imported values.

**Rust API change.** Replace direct reads of `face.covariance` with
`face.covariance()?` or handle the geometry error explicitly. Remote
faces outside both the incident set and the requested flux jobs have
no local covariance. They still have areas, centroids, normals,
distances and incidence. `same_surface` compares these shared surface
measurements. `same_metrics` also requires the measured tensors on
both faces. A missing tensor cannot silently contribute zero.

## Two-node geometry

The [geometry example](../../../../../../apps/openmhd-mpi/examples/drift-sites.rs)
checks one sheared, wrapped drift against complete-coordinate clipping.
Cell ownership follows the same Peano–Hilbert cut. For this test only,
flux assignments cycle over active ranks to exercise third-rank delivery.
The 4³ case has one idle rank. Each job used eight bound CPU cores on
two nnewl2 nodes. The [runner](flux_moments.sh) records the placement
and the [audit](flux_moments.py) checks the global counts.

| Earlier / new jobs | Cells | MPI × Rayon | Peak tensors / faces | Remote deliveries | Earlier bytes | New bytes | Full-coordinate bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5237 / 5253 | 4³ | 4 × 2 | 337 / 510 | 249 | 532,010 | 472,385 | 286,416 |
| 5238 / 5254 | 8³ | 4 × 2 | 2,006 / 4,069 | 2,807 | 3,667,695 | 3,231,663 | 2,284,584 |
| 5239 / 5255 | 16³ | 8 × 1 | 8,440 / 32,746 | 27,847 | 56,247,010 | 46,612,267 | 42,897,232 |

These receive counters sum over ranks and exclude agreement collectives
and transport overhead. At 16³ the imported metric records fell from
42,898,422 to 31,666,544 bytes. Tensor deliveries, size words and
receipts cost 1,597,135 bytes. The net saving of 9,634,743 bytes agrees
with the change in total traffic. The peak polygon count remained
4,955. Total traffic still exceeded complete-coordinate clipping by
8.7% in this case.

## Coupled gas and checkpoints

[Job 5256](flux_gas.sh) ran the previous and new solvers on the same
two nodes using four MPI ranks with two Rayon workers each. The 64-cell
irregular moving gas case used the solver's own flux assignments.
All 16 ticks, rank work and 11,214 comparable checkpoint bytes matched.
In 12 mixed ticks the new path delivered 1,044 tensors for 67,572 bytes
including the replies.

| Solver | Received bytes | Slowest rank, s | Peak rank RSS, KiB |
| --- | ---: | ---: | ---: |
| Incident polygons | 19,677,364 | 12.1059 | 191,744 |
| Routed tensors | 18,797,668 | 12.0836 | 192,144 |

This single ordered comparison establishes neither a speedup nor a
memory reduction. Individually allocated tensors can increase storage
overhead on dense paths. The 16³ geometry measurement above covers
one drift. It does not measure a 16³ irregular gas evolution.

REANA compared 17 independent MPICH cases against the earlier build.
These include the two-rank prefix and four-rank restart, rollback on
three and eight ranks, and unchanged 8³ and 16³ product-wave controls.
The physical histories and magnetic divergence records matched. Each
build reproduced its own serial checkpoints. Across builds all four
distinct native payloads matched after checking the binary identities
and both checksum layers separately.

## Reproduction and limits

The [archive](../../../../../../tests/reference/m3_flux_moments/218b245c37)
compares `218b245c37ce46d954b1187863e8e98fa1bbb4ec` against
`da36c65ab663c61d1cd0a141288e0006853522de`. The [traffic checks](flux_rows.py)
include rejected trials. Replay the archive and damaged-record tests
from the repository root with Python 3.12.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_flux_moments.py -v
```

Job 5252 passed 216 vector-potential and 164 mesh tests. REANA passed
formatting, Clippy, 1,025 workspace tests and three MPI tests. Ten
release-scale tests were skipped. Job 5257 passed 306 offline
tests across 33 suites.

Remaining work includes distributing the shared surface and cell
catalogues, removing the synchronized parent gather, and measuring
repeated strong and weak scaling across nodes.
