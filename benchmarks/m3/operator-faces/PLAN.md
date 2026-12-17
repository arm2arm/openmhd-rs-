# Face metrics for distributed Lloyd updates

17 December 2026 UTC · [Earlier restart controls](../restart/geometry/PLAN.md)

The first-ring path still allocates a complete array of operator faces
in addition to the moving mesh. Compare it with a view that uses the
same immutable geometry as the drift or reopening. Keep validation of
every face, periodic image, volume and closure in the original order.
The canonical moving catalogue is still present on every rank.

## Correctness before timing

* Use the [irregular periodic gas fixture and limits](../restart/PLAN.md)
  at 4³ and 8³. Check the original and new operator under the same
  executable. Require all physical diagnostics and native checkpoint
  digests against serial, including the 14 updates after restart.
  Require the same payload as the preceding Open MPI experiment after
  checking its build fingerprints and seals. Preserve the rejection
  of the resealed edit.
* Run the mesh, mixed-clock, replay and MPI library tests first.
  Compare an audited two-to-four rank restart with serial. Exercise
  a 64-cell restart on 96 ranks. For 8³, write prefixes on eight and
  96 ranks, restore each on the opposite layout and compare all files.
  Keep the owner-clipped reader fixed. Use the extra serial parent
  audit in the controls. Independently run MPICH on REANA.
* In the audit, count distinct faces read for numerical metrics after
  the global validation. Exclude connectivity-only traversals. Include
  every drift, synchronization and reuse of a closing mesh to start
  the next window. Require zero additional operator face slots and
  no recovery of a full slice. Report the range over ranks and steps.
  Do not assume the metric subset equals the incident faces. The gas
  reconstruction may need the neighbours of both flux endpoints.

## Costs

Disable the read bitset when timing. Measure three consecutive pairs
per layout on two nodes, reverse the second pair, rotate the reader
and separate allocations as in the [restart comparison](../restart/geometry/PLAN.md).
Report all wall times and median elapsed time, peak per-rank memory,
application bytes received and the additional operator metric slots.
Keep allocation counts separate from process memory. Measure the
impact on the complete resumed runs and retain any regression.
Failure of any prerequisite stops the dependent runs.
