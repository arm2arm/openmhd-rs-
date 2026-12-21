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

## Validation history

On the first source pin `7c9f7466`, release job 7852 passed the
17 targeted regressions. Strict workspace Clippy flagged a test
expression for eight slot widths as a manual bit count. The dependency
stop prevented the trajectory runs. MPI build and test 7853 passed.
Only that test expression changed for `f477a908`. It now reads the
site count from the fixture. The second release campaign repeats both
builds, preserving the original gates.
