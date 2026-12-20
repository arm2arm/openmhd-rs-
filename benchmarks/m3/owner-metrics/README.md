# Owner metric storage

## Registered comparison

Use the [local chart controls](../local-surfaces/README.md) at
`bde6af0f`, identical to `0d982a73` under `crates` and `apps`. Retain
the original sealed checkpoints, measurements and numerical limits.
Check the owner-slope route on the periodic mixed Lloyd fixtures
at 4³ and 8³ with one worker per rank. Run each serial reference,
two-rank pending prefix and two-node four- or eight-rank continuation
independently. Keep the last-rank reader and parent audit. Repeat
the 4³ owner run on one rank. Exercise the four-rank fault tests
for misrouted and missing data, rollback and clean retry.

Require the original physical ticks, positivity and geometric
conservation, budget and projection limits of 1e-12, 1e-10 and
1e-9. Preserve native serial versus resumed bytes in each build,
all scientific payload bytes between builds and communication.
Test every ordered closure fan, including periodic self-images.
Check missing incidence and flux assignments. Verify exact export
of all metrics and absence of dense exports in the owner path.
Measure local and global allocations including directories, remote
payloads, pointers and capacity. Report advance time and RSS separately.

## Which faces are retained

The first large array after [local charts](../local-surfaces/README.md)
was a 200-byte `SharedFace3` for every global ordinal. At 8³ that took
812,200 bytes per rank before tensors, polygons and exact charts.
The moving owner and its operator share the accepted geometry.

On an eligible synchronized owner-slope close,
[`FluxJobs`](../../../crates/mhd-vector-pot/src/moving3/local_steps/metric.rs)
checks the assignment epoch and supplies its sorted ordinals to
[`route_owner_faces`](../../../crates/moving-mesh/src/three_d/routed_faces.rs).
The incident inventory comes separately from the geometry producer.
Every rank verifies canonical order, endpoints, periodic images, polygon
coverage and the exact union of incident and assigned tensor rows before
replacing storage. The existing eligibility vote also rejects a failed
route before operator assembly. A fully retained or nearly full rank
keeps its original array if savings would be uncertain.

* Each directory entry has both cell indices, the wrapped image,
  record kind and local slot. The generator IDs and winding reconstruct
  the lifted face key. Endpoint traversal, binary search and ordered
  closure keep global ordinals.
* Incident polygons and assigned Riemann jobs retain their complete
  shared records. Incident faces also supply the local column moments
  for the owner transpose. The existing flux delivery and owner-column
  exchange are unchanged.
* Every other face touching an endpoint of that union retains its area,
  normal, centroid offset and plane distance. This covers the rings
  consumed by transport, the limiter and remote flux traces.
* Remaining records keep the area, centroid offset and plane distance.
  Before removing a normal, compare its three binary64 words, including
  signed zeros, with the original dyadic separation and normalization.
  Plane distance remains explicit because scaling and rounding matter.

[`Adjacency::packed`](../../../crates/moving-mesh/src/three_d/operator_mesh/adjacency.rs)
checks every signed cell fan in its original order, including both
sides of a self-image. Selected rings reject a missing local metric.
Other rings replay omitted normals one row at a time. An explicit
`ValidatedGeometry3::faces()` or a nonlocal borrowed face request can
materialize and cache the original slice, without an MPI call. This
cost can exceed the old allocation because the local records and their
heap payloads remain live. Access to an individual operator projection
does not require a complete slice.

## Storage accounting

The [owner driver](../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
reports the existing `SURFACES` counters at acceptance, now counting
capacity in full records. `FACECUT` and `OPENFACECUT` record rank, tick,
directory length and width, full count, transport count and width,
remote count and width, fixed bytes and explicit export count. Closing
and reopening inventories must match, with zero cached export rows.

Let N be the global face count, F the retained full capacity,
T the transport count and R the remaining count. The comparison checks
F + T + R = N on these cases. H includes every tensor and chart
descriptor plus allocated polygon and chart array bytes measured by
`SURFACES`. The two builds preserve H exactly.

| Accepted representation | Requested bytes including H |
|---|---:|
| Control | 200 N + H |
| Routed | 200 F + 16 N + 64 T + 40 R + 80 + H |
| Fully retained | 200 N + 8 + H |

The 80 fixed bytes include the optional pointer and the directory
allocation with its three boxed slice headers and empty export cache.
The fully retained case pays only for the pointer. Counts exclude
allocator metadata, the unchanged outer vector header and unrelated
fields. These are retained allocation requests. During compaction the
producer array still exists alongside a per-cell endpoint mask and
growing directory and projection buffers. High-water RSS measures the
whole process.

## Numerical and rejection checks

Slurm jobs 7618 and 7619 used Rust 1.85.1 and Open MPI 5.0.10 at
`a6275f81`. Both formatting and strict release Clippy checks passed.
The release workspace passed 1,162 tests with 10 ignored, and all 38
MPI tests passed. Twelve targeted geometry, restart, owner and rollback
tests also passed. Both draft builds (7612 and 7613) stopped at a Rust
type error in the borrowed metric projection before tests ran.
The revised source explicitly dereferences the checked row.

The [new three-rank test](../../../crates/moving-mesh/src/three_d/oracle/certified/publish/owned/distributed.rs)
uses a non-unit periodic box. One rank holds every face, one receives
a single flux job and one has no local rows. It checks every key and
endpoint, ordered closure on all three ranks, incomplete rings,
missing and duplicate assignments, stale handles and a one-bit change
in a remote normal. A rejected route leaves the original rows intact.
The dense export reproduces every original record and a repeated
request reuses the same slice.

The additional `large-geometry-budget` dense shear test
`registered_shear_retains_positive_tiny_fan_weights` passed in 7648.
The wrapper then failed because the single-threaded test harness
printed `ok` separately from the name under `--nocapture`. Job 7649
checked the passing test summary in the original log and matched
both numerical lines against 7553. All 3,087 faces, 2,928 exact charts,
three collapsed rounded triangles, zero area residual and
1.128 × 10⁻¹⁶ area-rate closure were preserved.

## Paired continuations

Use the [owner commands and fixtures](../accepted-rings/README.md#reproduction)
at each source. These use binary64 ideal MHD in code units, γ = 5/3,
unit permeability, irregular periodic Voronoi generators and mixed-bin
Lloyd motion. All MPI runs used one worker per core-bound rank, with
equal numbers on each of the two continuation nodes.

| Quantity | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Control and routed jobs | 7572 → 7643 | 7573 → 7644 |
| Global faces | 537 | 4,061 |
| Full records per rank | 165–282 | 569–1,298 |
| Transport records per rank | 253–364 | 1,272–1,596 |
| Remaining records per rank | 1–8 | 1,167–2,220 |
| Added bytes per rank, including directory and fixed overhead | 24,944–32,288 | 213,496–236,328 |
| Net bytes saved per rank | 26,056–42,112 | 338,720–463,136 |
| Maximum requested bytes on one rank | 190,488 → 164,432 | 1,140,864 → 799,360 |
| Received bytes across ranks on both builds | 18,814,720 | 309,256,532 |
| Slowest rank advance time (s) | 4.596 → 4.612 | 18.594 → 18.659 |
| Peak rank RSS (KiB) | 176,468 → 176,368 | 246,036 → 246,164 |

The 48 accepted inventories cover continuation ticks 2, 6, 10 and 14.
All 36 reopenings at ticks 3, 7 and 11 used the same storage. No
recorded accept or reopening materialized a dense export. Replaying
off-cut normals and recomputing keys add work. Both continuations
were slightly slower in these single observations. Peak RSS changed
in opposite directions at the two sizes.

The one-rank 4³ owner run used `irregular mixed new end` with the same
owner flags. Jobs 7576 and 7645 retained 537 full records, including
163 charts. Requested storage grew from 269,904 to 269,912 bytes.
The new run took 12.275 s with a 169,224 KiB peak, versus 12.320 s
and 169,992 KiB in the control. Both matched their own serial files.

## Reproduction and limits

Jobs 7639–7644 matched all 16 physical ticks and the two-rank pending
states of 32 and 128 cells. The last-rank readers and independent parent
audits passed. Every resumed file matched its serial checkpoint byte
for byte. The [cross-build check](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified the seals and executable digests and compared every byte
except build fingerprints and dependent seals. It matched 180,598
and 1,371,094 pending bytes and 11,214 and 86,478 final bytes.
Positivity, geometric conservation, budget and projection passed
the registered limits. This fixture has no independent magnetic
divergence record.

Run `python3 -B benchmarks/m3/owner-metrics/verify.py` from the repository
root. The [packer](pack.py) retains seven original checkpoints, portable
job metadata, numeric rank histories and the four-rank rejection receipts
from 7638 in the [archive](../../../tests/reference/m3_owner_metrics/a6275f8180/openmpi.tar.xz).
The replay verifies the sealed [control](../local-surfaces/README.md)
first. Rejection, rollback and retry receipts for missing or damaged
surfaces, tensors, slopes and field records matched on all four ranks.
Job 7646 replayed both archives in 0.471 s. It separately removed the
last record from each inventory or changed each first-row field in the
rank-zero continuation of each size. All 128 damaged cases were rejected.

The publication path still constructs all primary rows before routing.
Non-synchronized drifts, the periodic cell catalogue, the ordinal
directory and at least five scalar words per off-cut face remain
replicated. A next step would stream ordered closure validation and
bind the gathered decisions to the generation. To drop the final
remote payloads, callers would need an explicit collective export or
a separate reconstructible source for the borrowed dense interface.
