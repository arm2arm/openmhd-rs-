# Rank-local Lloyd prediction

Registered 15 December 2026 UTC. Compare the [owner proof](OWNER_PROOFS.md)
route and an opt-in `--local-lloyd` route in one build. The optimization
applies only to temporary irregular meshes used by fluid-driven
regularization. Preserve every accepted drift, field stencil, face
exchange, checkpoint and default.

## Geometry contract

* Use the original ordered sites and periodic windings, complete
  generator search, existing indexed cover proof, Peano–Hilbert cut,
  exact owner clip and compact active-plane certificate, including
  contacts without a facet. Keep Cartesian products on their old path.
* Keep the clipped cell only on its owner. Deliver the certificate
  to each distinct remote rank with an incident face. Check both
  oriented polygons in the same chart, use the canonical face for
  both cells and retain the same incidence order for closure.
  Keep the original work limits, compensated domain sum and shared
  closure tests. Match the complete oracle's binary64 volumes and
  centroid offsets. Do not construct a global mesh from the summaries.
* Bind summaries and peer packets to the exact generation, global
  ordinal and producer. Collectively reject malformed, omitted,
  duplicated, misrouted, stale and damaged input before continuing.
  Exercise interior, cross-owner, self-image, empty-rank, all-pairs,
  indexed and product cases. Verify mixed-mode rejection, rollback
  and a clean retry after failure on one rank.
* Global sites, ordered moment and work summaries, and the accepted
  geometry remain replicated. Count resident cells and faces in the
  temporary prediction separately from imported certificates and
  traffic. Include peer framing and size exchange in the accounting.
  Report any increases. Cell counts cannot establish a memory or
  speed advantage on their own.

## Integrated comparison

Run the locked formatting, build, Clippy, workspace, MPI, geometry
and release checks. Use the same [physical cases and units](COMPACT.md#tests).
On two nodes use four MPI ranks with two workers each, two ranks per
node and one BLAS thread. Match both modes against serial on all
scientific outputs and native files. Require identical path checks,
opening clips, accepted times and assignments. On the 64-cell
irregular case require fewer resident cells and faces per rank and
unchanged total owner counts. Include a pending two-to-four rank
restart, the 8³ switching wave with no Lloyd work, separate timings
and communication totals. Stop the affected path on failure.
Keep the final M3 item open pending distribution of the accepted
geometry, remaining state exchanges and matched scaling tests.
