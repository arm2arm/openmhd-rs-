# Accepted face storage

At `b5c28e49` every shared face stores a tensor pointer and an inline
optional fallback chart. Only faces with uncertified triangle weights
need that chart. Remote faces have no polygon, and only incident and
assigned flux faces retain a tensor in the owner-slope route.

## Registered controls

* Instrument `b5c28e49` to count face slots and their actual size,
  resident tensors and fallback charts, and allocated polygon and
  exact-chart array bytes at each profiled acceptance. Compare all
  allocation components, including changed local overhead. Report
  request sizes separately from allocator overhead and process RSS.
* Test ordinary, missing and exact-chart records. Check a fully retained
  mesh, a clipped incident fan and a flux-only transfer. Keep the dense
  oracle, reciprocal geometry, closure, winding and missing-row checks.
* Repeat the [synchronized owner controls](../owner-witness/README.md)
  on both sources. Run serial 4³ and 8³ trajectories, two-rank pending
  prefixes and two-node four- and eight-rank continuations. Bind one
  worker to each rank. Use binary64 ideal MHD in code units, γ = 5/3,
  unit permeability and the same irregular periodic Lloyd fixture.
  Keep the last-rank reader, parent audit and four-rank rejection test.
* Require byte-exact serial and resumed checkpoints within each build.
  Compare scientific payloads across builds and all physical ticks,
  positivity, geometric conservation 1e-12, budget 1e-10, projection
  1e-9, halo traffic and full owner inventories. Compare process
  high-water RSS and slowest rank time without changing any threshold.

## What changed

The [surface record](../../../crates/moving-mesh/src/three_d/types.rs)
keeps its existing polygon vector and a single optional pointer. The
pointer is absent on a remote face outside this rank's flux jobs. A
present detail holds the original covariance and one pointer to the
optional fallback chart. A flux-only transfer supplies the tensor
without a chart. The [publication step](../../../crates/moving-mesh/src/three_d/oracle/certified/publish.rs)
checks each incident surface before moving its polygon and details
together. Full records still encode the same offsets, centroid and
triangle areas in the same order. No numerical operator, MPI message,
checkpoint, acceptance threshold or default changed.

Control `9cb612d9` adds the counters above to `b5c28e49`. At each
profiled owner acceptance, `SURFACES` records rank, tick, face count,
capacity, bytes per slot, tensor count, chart count, bytes per tensor
allocation, bytes per extra chart header, polygon capacity in bytes
and exact chart array bytes. Use the actual capacities and Rust sizes
in both builds. With capacity C, T tensors, H charts and unchanged
polygon and chart array allocation P, the requested bytes are

| Build | Face slots and all their heap allocations |
|---|---:|
| Control `9cb612d9` | 256 C + 72 T + P |
| Local charts `bde6af0f` | 200 C + 80 T + 56 H + P |

Both slot sizes include the pointer to the tensor allocation. The
extra local cost includes a pointer per tensor and one additional
allocation per exact chart. This accounting excludes allocator
metadata, alignment between allocations, the outer vector header
and unrelated geometry or temporary storage.

### Fully retained geometry

The 512-generator shear endpoint has 3,087 faces, 4,096 slots and
2,928 exact charts. Every tensor was present. The polygon and chart
arrays used 463,392 and 409,344 bytes on both builds. Occupied rows
and their heap allocations **grew by 15,792 bytes**. Counting all
1,009 spare slots as well, requested bytes fell from 2,143,576 to
2,102,864. On a fully retained rank with no spare capacity and every
face needing a chart, the cost would be eight extra bytes and one
more allocation per face.

Shear jobs 7541 and 7553 reproduced the same three collapsed rounded
triangles, positive fallback weights, zero maximum relative area
residual and 1.128 × 10⁻¹⁶ area-rate closure. Run
`registered_shear_retains_positive_tiny_fan_weights` in the
`moving-mesh` library with `--features large-geometry-budget` and
`--nocapture`. Job 7541 added a print of `geometry.surface_storage()`
immediately after the dense build in a test-only copy of the control.
The fully retained one-rank drift
also checks the ordinary, incident and flux modes against a complete
clip, including the two orientations of a periodic self-pair.

Single-rank MPI jobs 7575 and 7576 used the same owner flags with
`irregular mixed new end` on 4³. They retained all 537 tensors
and polygons, with 163 charts, at every close. Each matched its
own 16-tick serial file byte for byte. Requested storage fell from
286,552 to 269,904 bytes. Advance times were 12.278 and 12.320 s.
Peak RSS was 169,988 and 169,992 KiB, respectively.

## Paired continuations

| Quantity, control → local charts | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Slurm jobs | 7514 → 7572 | 7515 → 7573 |
| Global face slots | 537 | 4,061 |
| Tensors per rank | 165–282 | 569–1,298 |
| Extra chart allocations per rank | 53–86 | 168–315 |
| Slot bytes removed per rank | 30,072 | 227,416 |
| Heap bytes added per rank | 4,344–7,072 | 14,464–27,928 |
| Net bytes saved per rank | 23,000–25,728 | 199,488–212,952 |
| Largest requested allocation total (bytes) | 213,488 → 190,488 | 1,340,352 → 1,140,864 |
| Total bytes received on each build | 18,814,720 | 309,256,532 |
| Slowest rank advance time (s) | 4.591 → 4.596 | 18.513 → 18.594 |
| Peak rank RSS (KiB) | 176,868 → 176,468 | 246,144 → 246,036 |

Storage counts cover ticks 2, 6, 10 and 14 of each continuation.
All observed ranks saved requested storage. Both new runs took
slightly longer. A single pair per size cannot establish a change
in process memory or speed.

## Checks and replay

Use the [owner commands](../accepted-rings/README.md#reproduction)
and [Slurm binding](../operator-cells/README.md#solver-and-build-checks)
on both builds. Control job 7507 and revised jobs 7553 and 7554 used
Rust 1.85.1 and Open MPI 5.0.10. Both workspaces passed formatting
and strict release Clippy. The release workspace passed 1,161 tests
with 10 ignored. All 38 MPI tests and nine focused geometry,
rollback and restart tests passed. The new small test checks
ordinary and exact charts, missing records, flux-only transfers
and bitwise preservation of full wire records and cubic moments.

The four-rank fault run 7567 confirmed rejection, rollback and
clean retry for missing or damaged tensors, surfaces, slopes and
field records. Jobs 7510–7515 and 7568–7573 matched all 16 physical
ticks, including the 32 or 128 pending cells. Positivity and the
registered numerical thresholds passed. Every resumed file matched
the corresponding serial image byte for byte. Across builds the
[checkpoint comparison](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified the seals and matched 180,598 and 1,371,094 pending bytes
and 11,214 and 86,478 final bytes after excluding build fingerprints
and dependent seals. This fixture has no independent divergence record.

Run `python3 -B benchmarks/m3/local-surfaces/verify.py` from the
repository root. The [archive](../../../tests/reference/m3_local_surfaces/bde6af0fc0/openmpi.tar.xz)
contains 14 native checkpoints, numeric rank records, dense shear
observations and portable job metadata. The [packer](pack.py)
uses the existing manifest label `packed` for the local chart build.
Job 7574 checked the paired trajectories and faults. Job 7583
added both fully retained runs and replayed the final archive in
0.217 s. Both jobs separately rejected 44 damaged inventories.

## Remaining global storage

Slurm job 7565 measured each type with Rust `size_of` against both
release builds. The archive records the widths of `SharedFace3`,
`CellGeometry3`, `FaceKey3`, `Generator3`, `FaceIncidence3`,
`FaceEndpoints3`, `Image3` and `Tensor3` in that order. On the 8³
owner route, the largest remaining primary geometry allocation is
the 4,061 global surface slots at 812,200 bytes per rank. The 512
global cell slots occupy 77,824 bytes.

`Inventory::append_cell` still publishes all ordered metrics.
The [packed incidence check](../../../crates/moving-mesh/src/three_d/operator_mesh/adjacency.rs)
reads every cell's signed sides for area closure, including cells
outside the transport cut. The [stencil reader](../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
also searches the current face keys. A next interface could separate
canonical ordinals, endpoints and image-aware key lookup from checked
metric access by ordinal. It would need to validate area closure in
the same order during publication or on each incident owner, then
agree on the validated generation before discarding remote metrics.
Flux, transport and transpose consumers would need explicit delivery
of all requested rows. Dense oracle and export callers would still
need a complete geometry.
