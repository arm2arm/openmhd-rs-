# Owner demand on a single publication tile

## Registered comparison

Use the [compact publication](../owner-publication/README.md) at
`86dea2a6` as the eager control. Application and solver sources match
`f3741f00`. Compare with `f477a908d442a6db101230ccd45fe5a1360223f9` using the
same irregular periodic mixed Lloyd fixtures, binary64 ideal MHD,
unit permeability, γ = 5/3 and code units. Use the same one-worker
driver, flags and explicit surface export on both builds.

* Retain the serial endpoints and two-rank pending prefixes for 4³ and
  8³. Continue on two nodes at four and eight ranks, respectively.
  Use the last-rank reader and audit the parent independently. Keep the
  fully incident single-rank control and four-rank rollback and retry.
* Require bitwise science and diagnostics, native restart identity,
  positivity, geometric conservation at 1e-12, budget at 1e-10 and
  projection at 1e-9. Preserve every owner inventory, ordinary message
  count and separately measured collection. Check the original eager
  path with forced small tiles, dense promotion, idle ranks, invalid
  offsets, changed signed zeros and missing tensor or surface coverage.
* Require zero staged projections on the single-tile path and identical
  accepted storage. Report total allocated capacities for publication,
  assignment and closure including original and retained packet data,
  pointer tables, seals, readers, masks, sums and temporary imports.
  Bound potential reallocation overlap separately. Report both
  fixture sizes, even where an object grows. Record wall time and
  observed RSS separately from these estimates.

## Ownership and ordering

The existing opt-in synchronized owner-slope path first knows flux
demand after assignment over ordered endpoints and cell centroids.
The incidence owners already have all polygons. When the complete
publication fits one 512-cell tile, the
[publisher](../../../crates/moving-mesh/src/three_d/oracle/certified/publish.rs)
stores a checked byte offset for each remaining face in the existing
16-byte directory entry. It retains the original sealed blocks and
their cell-to-block slots, releasing the local producer’s block.
No second copy of the bodies and no additional messages are needed.
Fully incident ranks and multi-tile publications use the eager path.
No rank carries received bodies from one tile into the next.

Verified tensor imports consume their own packed measurements before
the final receipt vote. The incident and assigned endpoints then
determine exactly which additional transport neighbours must remain.
The [closing route](../../../crates/moving-mesh/src/three_d/routed_faces/publication.rs)
reconstructs the ordered surfaces with the original periodic images,
exact dyadic normals and explicit plane-distance escapes. Both signed
sides of each face contribute to the existing closure in order. The
ordered replay must match a seal of the original decoded surfaces,
including signed zeros, before slot replacement and packet release.
A failed route participates in the existing eligibility vote and the
candidate is discarded before operator assembly. Dense fallback,
checked explicit collection and the local compatibility getter remain
available.

Global cell measurements, ordered topology, original packet traffic,
the plane receipt and all-cell closure still scale with the global
mesh. This is a bounded change to temporary surface storage.

## What the capacity estimate counts

The [replay](verify.py) compares each synchronized generation on the
same rank. It checks the original `PUBLICATION`, `PAIRING`, `SURFACES`,
`FACECUT`, reopened geometry and tensor records. The additional
`DEFERRED` line reports byte capacities of all packet bodies, retained
bodies, outer packet headers, cell-to-block slots, the boxed tile,
the opening digest object and the optional report field.

* During decode both paths hold the patch slots, polygons, covariance
  and chart heaps, directory, full tile, headers, slots, readers and
  plane receipt. The eager path allocates a 64-byte projection for every
  nonincident ordinal. The deferred path instead holds an opening seal.
* During assignment both paths hold the enlarged patch and imported
  covariance heaps. The deferred path still holds the remote blocks,
  packet headers, cell slots and tile. It temporarily adds 64 bytes per
  imported tensor plus a vector header.
* During routing the deferred path keeps the packets while the endpoint
  mask, per-cell signed sums, replay seal and exact final transport
  allocation coexist. The eager route frees its closure sums before
  sealing. The bound for a moving reallocation adds the old plane
  buffer, old patch, old seal buffer or new shrunken transport slice
  during the appropriate phase.

The live figure takes the largest of the three stages on each rank.
It charges the change in one assembly report and one containing
profile. The control totals differ slightly from the earlier
[publication comparison](../owner-publication/README.md) because this
comparison includes the tile's outer headers, slots and readers and
uses the eager report size as its baseline. Both totals exclude
unchanged cell and support tables, transport copies, solver work
arrays, allocator metadata and MPI internals.

Repeat the [owner commands](../accepted-rings/README.md#reproduction)
with `--audit-surface-export` immediately after `--cap-clock`. Compile
[sizes.rs](sizes.rs) against each source pin using the release
[probe procedure](../owner-publication/README.md#storage-accounting).
Prefix each output line with the full source hash and a space.
The [packer](pack.py) takes the candidate case directory, a new archive
path and the two-line widths file. It retains the original sanitized
checkpoint and log format.

## Validation history

On the first source pin `7c9f7466`, release job 7852 passed the
17 targeted regressions. Strict workspace Clippy flagged a test
expression for eight slot widths as a manual bit count. The dependency
stop prevented the trajectory runs. MPI build and test 7853 passed.
Only that test expression changed for `f477a908`. It now reads the
site count from the fixture. The second release campaign repeats both
builds, preserving the original gates.

On the corrected pin, jobs 7881 and 7882 passed release checks,
workspace and MPI formatting, strict all-target and all-feature
Clippy, the 17 targeted controls, 1,166 workspace tests with 10
ignored, and 38 MPI tests. The toolchain was Rust 1.85.1 with Open
MPI 5.0.10. Job 7889 passed the four-rank fault and retry gate.
The login node temporarily lost sight of the shared filesystem.
The running jobs finished without requeue. A read-only compute
check (7911) verified the restored mount and source and binary
checksums. All trajectory jobs depended on the workspace and fault
receipts, and the archive depended on every trajectory.

| Fixture | Serial | Two-rank prefix | Two-node restart | Single-rank owner |
|---|---:|---:|---:|---:|
| 4³ | 7890 | 7892 | 7894 | 7895 |
| 8³ | 7891 | 7893 | 7896 | — |

Both rank-changing continuations ended with byte-identical native
serial checkpoints. The earlier and current builds matched all
registered scientific payloads, including 180,598 and 1,371,094 bytes
for the two pending prefixes. All original tick, positivity, closure,
budget, projection, rollback, retry and ownership checks passed.
This fixture does not measure a separate magnetic-divergence operator.

## Measured storage and costs

The probe measured a 360 → 424 byte assembly and a 2,672 → 2,736
byte profile. The inline builder grew from 112 to 128 bytes and each
reader from 24 to 32 bytes. The one-tile handle costs 80 bytes.
Each ordered seal uses a 136-byte digest and up to 32,768 bytes of
buffer capacity. These are selected object capacities and estimates
of overlaps. Process RSS is reported independently below.

| Quantity per rank, eager → deferred | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Synchronized observations over ranks | 16 | 32 |
| Global face ordinals | 537 | 4,061 |
| Nonincident projections at publication | 255–372 → 0 | 3,019–3,529 → 0 |
| Projection bytes removed | 16,320–23,808 | 193,216–225,856 |
| Sealed bodies during decode (bytes) | 26,881 | 200,805 |
| Sealed bodies retained with tables and handle (bytes) | 0 → 18,567–23,804 | 0 → 163,543–189,780 |
| Promoted imports | 0–44 | 0–461 |
| Final transport count | 253–364 | 1,272–1,596 |
| Largest decode and live peak (bytes) | 224,889 → 241,649 | 1,241,597 → 1,080,981 |
| Largest assignment before import scratch (bytes) | 164,504 → 166,879 | 844,672 → 826,341 |
| Largest routing estimate (bytes) | 197,672 → 218,287 | 878,288 → 976,181 |
| Largest bound with moving reallocation (bytes) | 241,273 → 258,033 | 1,372,669 → 1,212,053 |
| Largest accepted surface total on both builds (bytes) | 164,376 | 750,784 |

At 8³ the live estimate fell by 160,104–192,744 bytes in every
observation. Charging reallocation overlap to the deferred build alone
still left at least 29,032 bytes of savings. At 4³ the estimated live
peak **grew by 9,272–16,760 bytes**. The opening seal overlaps the
plane receipt, and its capacity alone exceeds the small fixture's
removed projection array. At both sizes the retained remote bodies
raise the routing peak. The fully incident control retained no blocks
or projections. Its live estimate rose from 338,241 to 338,393 bytes
due to the wider reports, builder and reader. Accepted surfaces there
remained at 269,912 bytes.

| Two-node observation, eager → deferred | 4³ | 8³ |
|---|---:|---:|
| Ordinary bytes received over all ranks on each build | 18,814,720 | 309,256,532 |
| Slowest advance (s) | 4.587 → 4.642 | 18.560 → 18.715 |
| Peak rank RSS before collection (KiB) | 176,864 → 177,072 | 245,772 → 246,064 |
| Explicit collection receipts on each build (bytes) | 83,304 | 1,456,896 |
| Slowest deferred collection (ms) | 1.367 | 9.737 |
| Peak deferred rank RSS after collection (KiB) | 177,092 | 246,080 |

Both measured advance times and RSS increased. The single pairs use
different allocations and straddle filesystem interruptions. They
cannot establish a repeatable performance difference. The unchanged
262,144-byte plane buffer on 8³ remains the largest measured decode
temporary. A multi-tile selective protocol would need a way to revisit
canonical measurements after demand without holding all original
blocks at once.

Run `python3 -B benchmarks/m3/owner-demand/verify.py` from the repository
root. Job 7897 replayed the [archive](../../../tests/reference/m3_owner_demand/f477a908d4/openmpi.tar.xz)
and complete prior chain in 1.241 s. It then rejected all 232
independently damaged or missing inventory and export records.
