# Compact publication of synchronized owner surfaces

## Registered comparison

Use the [sealed surface export control](../surface-export/README.md)
at `666822eb`, with solver and application sources unchanged through
`e7769ec1`. Repeat the irregular periodic mixed Lloyd fixtures at
4³ and 8³ with serial references, two-rank pending prefixes and
two-node four- and eight-rank continuations respectively. Use one
worker per rank. Retain the last-rank reader, parent audit, single-rank
4³ run and four-rank fault run with rollback and clean retry.

Require the original physical ticks, positivity, geometric conservation
at 1e-12, budget at 1e-10 and projection at 1e-9. Check native serial
restart identity, cross-build scientific payloads, all owner inventories
and ordinary communication. Exercise signed rings, missing and stale
records, dense and mixed layouts, idle ranks, explicit collection and
local reconstruction.

Require zero additional dense global face slots during eligible
publication. Count actual staging, directory and incident capacities,
full and projected slots after assignment and released capacity after
routing. Include temporary storage and overlaps. Report timing and
process RSS separately.

## What is live during publication

Each owner patch already contains the paired incident polygons,
ordered by the periodic face key. The previous
[publisher](../../../crates/moving-mesh/src/three_d/oracle/certified/publish.rs)
reserved a second vector with one 200-byte slot per global face.
It transferred the incident payloads into those slots, imported
producer tensors and only then narrowed the array.

The new [publication](../../../crates/moving-mesh/src/three_d/routed_faces/publication.rs)
keeps the original patch. Every decoded face still checks orientation,
ascending key, image and replayed planes. Incident owners compare the
complete surface and translation bit for bit and bind the local slot to
the global ordinal. Other rows go into a 64-byte transport array with
area, centroid offset, plane distance and the original checked normal.
Each face gets one 16-byte directory entry.

The [flux schedule](../../../crates/moving-mesh/src/three_d/oracle/certified/publish/flux.rs)
reads endpoints and cell centroids, then borrows the incident owner
row when sending covariance. The packet order, assignment digest and
receipts are unchanged. Only a verified nonincident import can
promote a projection to a complete flux row. A dense getter invoked
during assignment invalidates that candidate before installation.

The [closing route](../../../crates/mhd-vector-pot/src/moving3/local_steps.rs)
uses this staging only on a synchronized owner-slope drift with a
closing assignment. An ineligible volume screen drops the entire
candidate before the existing dense rebuild. Other timesteps retain
their existing builders. A nearly full rank can fill missing slots
and sort the promoted records back into canonical order. A fully
incident rank simply keeps the original faces.

On a routed rank the original signed closure still visits every
ordinal and sums both sides in order. The surface seal encodes
the same keys and binary64 words. Before dropping any off-cut
normal the route checks its exact dyadic reconstruction including
signed zero. Then it compacts the transport slots forward, skipping
promoted and omitted ordinals. Conversion to a boxed slice releases
the spare capacity. A failed vote discards the candidate before
operator assembly. The accepted layout, reopenings, collective export
and compatibility reconstruction follow the
[existing contract](../surface-export/README.md).

## Storage accounting

The registered fixtures use binary64 ideal MHD in code units with
unit permeability and γ = 5/3. Reuse the
[owner commands](../accepted-rings/README.md#reproduction) with
`--audit-surface-export` immediately after `--cap-clock` on both builds.
The audit takes place after the ordinary cost and checkpoint records.

Let N be the global face count, I the incident count, F the number of
full rows after assignment, and T the retained transport count. The
`PUBLICATION` record contains the original patch capacity, additional
dense capacity, entry capacity, projection capacity, inline builder
width and the full capacity after assignment. Join those counts to each
generation's `POLYGONS`, `PAIRING`, `TENSORS`, `SURFACES` and `FACECUT`
records. Require the original reopenings and separate collection.

* The control reserves 200(N + I) bytes of face slots while decoding.
  Its [local closure](../../../crates/moving-mesh/src/three_d/oracle/assembly.rs)
  and global publisher reserve their exact counts up front.
* The compact route reserves 200 I + 16 N + 64(N − I) bytes, plus its
  inline builder. Both builds carry the same polygon, tensor and exact
  chart heap payloads.
* The assignment can expand the patch to F slots before adding the
  imported tensors. Shrinking the projected array later releases
  N − I − T slots, including the promoted ones. Retained capacity
  must match the original accepted inventory exactly.
* The two sizes each fit one 512-cell tile. The decoded packet bodies
  coexist with the seven-word plane replay buffer. The
  [Rust probe](scratch.rs) records the buffer capacities using the
  build's own encoder and verifies the previous transport growth rule.
  It also measures the report and profile changes and the temporary
  row widths. The signed sums and ordered seal occupy successive
  phases. The seal flushes at 16 KiB logical length, with a larger
  allocated capacity.

On the two release builds the [probe](scratch.rs) measured the following
widths in bytes under Slurm job 7782. The closure sums and signed plane
replay are separate temporaries.

| Quantity | Control | Compact |
|---|---:|---:|
| Validated geometry | 176 | 176 |
| Complete face | 200 | 200 |
| Drift assembly report | 304 | 360 |
| Profile containing a report | 2,616 | 2,672 |
| Signed closure per cell | 32 | 32 |
| Endpoint mask per cell | 1 | 1 |
| Ordered seal buffer capacity | 32,768 | 32,768 |
| 4³ plane replay buffer capacity | 32,768 | 32,768 |
| 8³ plane replay buffer capacity | 262,144 | 262,144 |

The extra builder fields occupy 112 bytes. An additional assembly
and one profile together add 112 bytes. Compare the live storage
at publication, assignment and routing separately. Bound possible
reallocation overlap during growth of the patch and plane buffer,
and during release of projected slots. Report process RSS and wall
time independently of these byte counts.

To repeat the probe use the same release profile at each source pin,
with the standalone probe from this branch in the working directory.
Use a fresh target directory per build and run inside the allocation.

```sh
cargo build --release --locked -p mhd-io -p moving-mesh -p mhd-vector-pot
rustc --edition 2024 -O -L dependency=target/release/deps \
  --extern mhd_io=target/release/libmhd_io.rlib \
  --extern moving_mesh=target/release/libmoving_mesh.rlib \
  --extern mhd_vector_pot=target/release/libmhd_vector_pot.rlib \
  scratch.rs -o scratch
./scratch
```

## Checks and replay

At `4cd63a9f`, the first release check 7754 rejected a shadowed function
name in a test adapter (Rust E0618). The independent MPI build 7755
completed. Only the local test variable changed for the new source
pin `86dea2a6`. Both release jobs were repeated from the corrected
source. Jobs 7756 and 7757 passed workspace and MPI formatting, strict
all-target and all-feature Clippy, 15 targeted regressions, 1,165
workspace tests with 10 ignored, and 38 MPI tests. The toolchain was
Rust 1.85.1 with Open MPI 5.0.10.

The [three-rank control](../../../crates/moving-mesh/src/three_d/oracle/certified/publish/owned/distributed.rs)
compares all incident, assigned and idle layouts with the dense
implementation. It also checks reassignment, signed rings, malformed
and missing ordinal lists, stale or damaged export packets and clean
retry without partial cache publication. A separate [self-image control](../../../crates/moving-mesh/src/three_d/routed_faces/publication.rs)
flips the sign of a zero normal component. It must fail before any
off-cut payload disappears and succeed after restoration.

Four-rank fault run 7769 passed. The 13 stdout lines on every rank
matched the control and each rank also recorded the late-field
rollback and retry in its diagnostic log. Jobs 7770 and 7772 finished
the 4³ serial and pending prefix controls.

## Verification after the Slurm upgrade

Jobs 7771, 7773 and 7775 requested the available host when the original
single-node placement started draining. A Slurm image upgrade then
drained both hosts. Each of those three jobs was automatically requeued
once. Their interrupted directories and scheduler logs were preserved
separately. Only the complete attempts contributed to the results.
The source, executable identities, rank and worker counts, thresholds
and dependencies were unchanged.

The 8³ serial reference and two-rank prefix ran as 7771 and 7773.
The last rank read each pending image in the two-node continuations
7774 and 7776. Both independent parent audits passed. At 4³ and 8³
the prefixes held 32 and 128 pending cells respectively. The
continuations matched the serial diagnostics at each tick of the
16-tick trajectory and reproduced the final checkpoint byte for byte. Job 7775 also matched the 4³ serial image
on one rank. The [cross-build check](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified both executable fingerprints and seals. It matched 180,598
and 1,371,094 pending bytes and 11,214 and 86,478 final bytes after
excluding only those build identities and dependent seals.

## Publication measurements

The [replay](verify.py) takes the maximum of the live capacities during
decoding, assignment, closure, sealing and packing. It includes the
incident polygon, tensor and exact chart heaps, the decoded tile
bodies, plane replay, closure sums, endpoint mask, seal buffer,
directory and added report space. A separate estimate permits the old
and new storage to coexist when a vector grows or shrinks. It excludes
allocator metadata, the rest of the solver, common cell and support
tables, transport copies and MPI internals.

| Quantity per rank unless indicated | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Synchronized observations across ranks | 16 | 32 |
| Incident patch capacity | 165–282 | 532–1,042 |
| Imported tensor rows | 0–44 | 0–461 |
| Initial transport capacity | 255–372 | 3,019–3,529 |
| Transport slots released | 2–45 | 1,467–2,231 |
| Decoded tile bodies (bytes) | 26,881 | 200,805 |
| Largest face allocation at publication (bytes) | 246,888 → 164,512 | 1,327,504 → 774,120 |
| Largest face allocation after assignment (bytes) | 190,496 → 164,504 | 1,140,872 → 844,672 |
| Largest live total with scratch (bytes) | 306,537 → 224,273 | 1,790,453 → 1,237,181 |
| Largest estimate with reallocation overlap (bytes) | 322,921 → 240,657 | 1,921,525 → 1,368,253 |
| Largest accepted surface total on both builds (bytes) | 164,376 | 750,784 |

The arrows run from control to compact publication. Every observation
showed zero additional dense capacity. The original and compact runs
matched all accepted and reopened surface counts, chart payloads,
assignments and owner packet lengths. The live total decreased by
74,776–82,264 bytes per rank at 4³ and 521,144–553,784 at 8³. Charging
only the new build for possible reallocation overlap still left at
least 58,392 and 390,072 bytes of savings respectively within this
accounting.

On the fully incident 4³ run all 537 faces came from the patch, with
zero transport slots. The directory temporarily increased the
post-assignment footprint from 269,912 to 278,600 bytes. The live
total with scratch fell from 436,377 to 337,793 bytes, and acceptance
released the directory to return to 269,912 bytes. The advance took
12.256 s and peak RSS was 170,384 KiB.

| Two-node measurement | 4³ | 8³ |
|---|---:|---:|
| Ordinary bytes received across ranks on each build | 18,814,720 | 309,256,532 |
| Slowest advance (s) | 4.578 → 4.587 | 18.553 → 18.560 |
| Peak rank RSS before collection (KiB) | 176,572 → 176,864 | 245,784 → 245,772 |
| Explicit collection receipts across ranks on each build (bytes) | 83,304 | 1,456,896 |
| Slowest compact collection (ms) | 1.438 | 10.075 |
| Peak compact rank RSS after collection (KiB) | 176,880 | 245,784 |

The cost counters retain the [existing transport scope](../surface-export/README.md#explicit-collection-costs).
Allocation estimates describe the selected objects only. Whole-process
RSS moved in opposite directions between sizes. These single comparisons
straddle a cluster upgrade and a host change for the single-node controls.
They cannot establish a speed or RSS improvement. The fixtures do not
report a separate magnetic-divergence measurement.

Run `python3 -B benchmarks/m3/owner-publication/verify.py` from the
repository root. Slurm job 7777 replayed the archives in 0.970 s,
then separately tested 214 missing or changed records. It rejected
every damaged inventory.

The [archive](../../../tests/reference/m3_owner_publication/86dea2a61b/openmpi.tar.xz)
contains the seven native checkpoints, sanitized numeric rank logs,
anonymous placement, source and binary identities, and paired scratch
measurements. The [packer](pack.py) also recovers the additional
`PAIRING` records from the original jobs after checking every archived
rank log, executable and checkpoint against those jobs.

## Remaining global work

The incident and assigned rows and final transport cut are unchanged.
The compact path still decodes all faces and stages every nonincident
projection until assignment and closure. Every rank keeps the global
cell table and face directory, and the publication tiles and global
operator and witness checks still synchronize. Other timesteps retain
the full face vector. Explicit dense collection can still allocate
another complete set of rows.

A separate reduction could stream the seven plane words per face into
the existing incremental row digest, starting with the agreed tile
stamp and testing the receipt bytes at every flush boundary. That would
bound the replay buffer independently of the face count in the tile.
Removing the global projection stage itself requires knowing producer
and transport demand before delivering metrics. The current assignment
needs the cell centroids, endpoint order and face counts produced by
this very publication.
