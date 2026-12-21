# Distributed export of accepted surfaces

## Registered comparison

Use the [sealed owner metric comparison](../owner-metrics/README.md)
at `a6275f81`. The solver source is identical through `9fa860c9`.
Repeat the irregular, periodic, mixed Lloyd controls unchanged.
Run serial references, two-rank pending prefixes and two-node
four- and eight-rank continuations at 4³ and 8³ respectively, one
worker per rank. Retain the last-rank reader, parent audit and
single-rank 4³ run. Repeat the four-rank fault test.

Require the original physical ticks, positivity, geometric
conservation at 1e-12, budget at 1e-10 and projection at 1e-9.
Check native serial restart bytes, cross-build scientific payloads,
all owner inventories and ordinary communication. Report advance
time, RSS, retained allocations with fixed costs and new scratch
storage separately. Request an explicit export after recording
ordinary costs, then measure its time and additional bytes.
Verify all signed rings, including self-images and idle ranks.
Check exact local reconstruction, mixed dense and routed ranks,
missing, repeated, changed and stale export records, unanimous
rejection without cache mutation and clean retry.

## Which rows leave the rank

The [previous representation](../owner-metrics/README.md) kept five
binary64 words on every face outside the incident, assigned flux and
transport rings. A borrowed dense slice could be requested at any time,
and the operator verified signed area sums even for omitted rings. These
were the two remaining uses for those words at synchronized acceptance.

The owner-slope route now checks every surface and streams its two
contributions through [the original signed addition](../../../crates/moving-mesh/src/three_d/operator_mesh/adjacency.rs)
before dropping the measurements. Global ordinal order produces the same
addition sequence per cell, including the positive side before the negative
side on self-images. It keeps the original 1e-9 relative vector-area bound.
The immutable operator still checks every supplied ring against independent
degrees, strict ordinal order, both signs and the current endpoints. Selected
rings must have every local measurement and also pass their original
arithmetic check. A missing neighbour on an unselected cell still rejects.

The [directory](../../../crates/moving-mesh/src/three_d/routed_faces.rs)
stores one 32-byte seal of the ordered keys, endpoints, wrapped images,
normals, areas, centroid offsets and plane distances. The 16-byte entries
and 64-byte transport records are unchanged. The omitted ordinal ranges
have zero metric payload. The incident and assigned rows, owner columns,
polygons and exact charts stay on their original ranks. Nearly full ranks
can keep the dense array. The earlier `route_owner_faces` API retains its
local compatibility payload.

## Explicit collection

At a common clock, call [`collect_closed_field()`](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/close.rs)
on every rank. Each canonical left owner provides a block of ordinals
and their five original words. The block binds its producer, accepted
parent generation, ordered surface seal and owner map. The receiver
checks every ordinal against the current owner, compares resident words
bit for bit and reproduces the omitted normals by dyadic separation.
The [exporter](../../../crates/moving-mesh/src/three_d/routed_faces/export.rs)
checks the final seal. No rank installs a candidate before unanimous
success. Dense and idle ranks join every vote, including on repeated
requests. The cached slice has the original local polygon and covariance
coverage. It adds a complete set of face slots and duplicates the resident
heap payloads for the lifetime of that geometry.

The borrowed `faces()` API performs no communication. Dense callers read
their existing array directly. A low-level distributed geometry requested
before collective export can instead rebuild from the generator catalogue
using the indexed periodic oracle. The ordered seal must match exactly.
Use `try_faces()` to handle unsupported geometry, resource limits or any
mismatch without a panic. Neither access path should be used in a normal
timestep.

## Measurements

On the registered periodic mixed Lloyd fixtures the binary64 ideal
MHD configuration uses code units, γ = 5/3 and unit permeability.
Repeat the [owner commands](../accepted-rings/README.md#reproduction),
adding `--audit-surface-export` immediately after `--cap-clock` on
the new MPI executable. The flag requests collection after the
final accepted checkpoint and ordinary `COST` record. There is no
collection on a pending prefix.

The allocation comparison uses the [same face and heap counters](../owner-metrics/README.md#storage-accounting)
as the control. With R omitted rows, the reduction is 40 R − 24
bytes on a packed rank. The fixed cost rises from 80 to 104 bytes
when the remote slice is replaced by the sealed representation.
A dense rank still pays eight bytes for the optional pointer.
The `FACECUT` and `OPENFACECUT` streams count omitted ordinals with
zero bytes per metric and report the measured fixed widths.
All heap payloads for retained faces are included.

The signed closure pass needs three components and one area per cell,
or 32 bytes per cell while the producer array still exists. That is
2,048 and 16,384 transient bytes at 4³ and 8³. The sums are released
before the separate ordered seal pass, whose existing `RowDigest`
flushes after 16 KiB plus at most one encoded row. The seal pass
finishes before packing. Smaller retained totals do not establish a
decrease in peak process memory.

Both elements of Slurm array 7710 measured the headers with a test-only
`std::mem::size_of` print in the private accepted-state module. The
`Accepted` state occupied 704 bytes and `ValidatedGeometry3` occupied
176 bytes on both builds. The additional route flag fits without growth.

### Explicit collection costs

One rank publishes each face, as checked against the closing
`LLOYDFLUX` producer count. The last close also supplies the field
owner count. Each receiver counts the nonlocal bytes added by both
packet exchanges using the existing MPI transport counter. A field
packet has 16 bytes plus 24 per owned cell. A surface packet has
48 bytes plus 48 per supplied face. Each has a 25-byte layout
envelope. A fully retained rank still participates.

| Measured quantity after the last tick | 4³ | 8³ |
|---|---:|---:|
| Magnetic field receipts (bytes) | 5,100 | 88,312 |
| Additional surface receipts (bytes) | 78,204 | 1,368,584 |
| Combined receipts (bytes) | 83,304 | 1,456,896 |
| Slowest collection (ms) | 1.437 | 17.058 |
| Peak rank RSS after collection (KiB) | 176,596 | 245,804 |

The counters exclude MPI internals, agreement hashes and message size
announcements. The [transport](../../../apps/openmhd-mpi/src/transport.rs)
adds four 32-byte agreements and one eight-byte size per remote peer
for the surface export. Those extra logical receives sum to 1,632 and
7,616 bytes respectively. Timings include the field and the explicit
surface collection. The per-rank cache grows by a dense slice and
copies of the local polygon and chart payloads. RSS high-water marks
include earlier allocations and need not grow by the size of that cache.

### Two-node continuations

| Measured quantity | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Control and distributed jobs | 7643 → 7706 | 7644 → 7707 |
| Omitted payloads per rank | 1–8 | 1,167–2,220 |
| Saved per rank (bytes) | 16–296 | 46,656–88,776 |
| Largest retained surface allocation total (bytes) | 164,432 → 164,376 | 799,360 → 750,784 |
| Ordinary received bytes on each build | 18,814,720 | 309,256,532 |
| Slowest rank during advance (s) | 4.612 → 4.578 | 18.659 → 18.553 |
| Peak rank RSS before explicit collection (KiB) | 176,368 → 176,572 | 246,164 → 245,784 |

All 48 accepted inventories and 36 reopenings preserved their row
assignments. No dense export was materialized at those observations.
The 4³ persistent savings are small compared with temporary storage.
A single pair per size cannot establish a speed or RSS improvement.

The single-rank 4³ job 7708 retained all 537 faces and matched its
serial file exactly. Requested surface storage was 269,912 bytes on
both builds. Advance took 12.166 s, collection took 0.644 ms with
zero remote receipts, and peak RSS was 170,012 KiB.

## Tests and replay

At `666822eb`, Slurm jobs 7681–7682 used Rust 1.85.1 and Open MPI
5.0.10. Both formatting and strict release Clippy checks passed.
The release workspace passed 1,163 tests with 10 ignored, and all
38 MPI tests and 13 targeted tests passed. The [three-rank test](../../../crates/moving-mesh/src/three_d/oracle/certified/publish/owned/distributed.rs)
uses a dense rank, one assigned flux and an idle rank. It rejects a
bad signed area sum, an incomplete fan and unsupported local rebuild.
Changing only the idle receiver's packet tests a stale generation,
repeated or missing ordinal, altered finite area and missing producer.
All ranks reject with empty caches before exact recovery. A separate
clone exercises the original borrowed getter and local reconstruction.

The four-rank fault run 7701 matched every control receipt, including
rollback and clean retry. Jobs 7702–7707 matched all 16 physical ticks
and the 32 or 128 pending cells. The last-rank readers, independent
parent checks, positivity and registered numerical bounds passed.
Native serial and resumed checkpoints matched byte for byte. Across
builds the [comparison](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified the seals and executable digests and matched 180,598 and
1,371,094 pending bytes and 11,214 and 86,478 final bytes. It omits
only the build fingerprints and dependent seals. The fixture has no
independent magnetic divergence record.

Run `python3 -B benchmarks/m3/surface-export/verify.py` from the
repository root. The [packer](pack.py) retains seven native images,
numeric rank records, anonymous placement, layout measurements and
source and binary identities in the [archive](../../../tests/reference/m3_surface_export/666822ebde/openmpi.tar.xz).
Job 7714 replayed the prior controls and the new archive in 0.723 s.
It separately deleted or altered rank-zero inventory and export
records at both sizes. All 144 damaged cases were rejected.

## What still scales globally

Publication constructs the full primary face array before routing.
Non-synchronized drifts still use those slots. Each accepted packed
rank keeps a 16-byte directory entry per global face, plus global
cells, ownership, stencil identities and degree metadata. At 8³,
the directory is 64,976 bytes and the 512 primary cell slots require
77,824 bytes excluding heap payloads. The closure pass is global
work with temporary per-cell sums. Aggregate checks, projection and
the single-writer restart witness remain synchronized. A direct next
step is to construct only required measurements during publication
once incident and producer ordinals and the transport halo can be
bound to the incoming generation before metric delivery.
