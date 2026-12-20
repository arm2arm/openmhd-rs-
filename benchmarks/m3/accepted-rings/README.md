# Accepted operator incidence rows

20 December 2026 UTC · [Earlier sparse setup](../../m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md)

The irregular Lloyd run with owner-limited slopes reuses the supported
geometry and static magnetic fits across synchronization. The previous
operator reserved a vector header, three normal sums and an area sum
for every global cell, even when only a few fans were retained.

Resolve the original first-ring trajectory keys against the current
face catalogue for one cell at a time. Independently count the sides
from current endpoints, check membership, order and orientation, and
apply the same surface, closure and total volume tests. A periodic
self-image contributes twice, positive side first. Retain the checked
sides of owners, incident neighbours and assigned flux endpoints in
one array, indexed by sorted pairs of cell ordinal and starting offset.
An independent full incidence query still reconstructs omitted rows.
The ordinary reference and other limiting options keep their old route.

## Checks fixed before the comparison

* Compare selected, empty and full cuts with the complete operator. Match
  every periodic side and quadratic coefficient, including after a wrap.
  Reject missing, repeated, reversed, stale and misordered neighbours,
  even on an idle rank. Check full recovery separately.
* Run owner-slope rollback, synchronized reopening and pending replay
  before the workspace and MPI suites. Keep formatting, strict Clippy
  and every fixture threshold.
* Compare `0e2b2c4e` with the revised solver using the
  [irregular periodic fixture](../incident-clocks/PLAN.md), binary64
  ideal MHD in code units, γ = 5/3 and unit permeability. Run 4³ and 8³
  serial controls, two-rank prefixes and two-node continuations with
  four and eight ranks respectively, one worker per rank. Read the
  pending checkpoint on the last rank and audit its reconstructed mesh.
  Check all tick histories, native files within each build and scientific
  payloads across builds. Compare rank traffic, timing and peak RSS.
* Use the measured `ADJACENCY` and `OPENADJ` rows, live sides and allocated
  slots, including the dense recovery flag, to compare resident index
  bytes and side storage. On these 64-bit targets a dense row header has
  24 bytes and a retained ordinal-offset pair has 16 bytes. Account for
  the degree table separately. The complete surface catalogue, projected
  cells, periodic stencil keys, selection masks and degree counts are
  still global. This comparison alone cannot establish M3 scaling.
