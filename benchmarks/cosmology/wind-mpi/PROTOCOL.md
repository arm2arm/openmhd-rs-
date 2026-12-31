# Paired stellar winds across MPI boundaries

30 December 2026 UTC, after `9d9b67851`. This experiment extends the
[existing wind model](../../../docs/galaxy/KINETIC_WINDS.md) to
distributed, fixed-catalogue, unsheared gas. No retuning, mass
ejection model or hydrodynamic decoupling. The
[previous driver](../source-driver-mpi/README.md) refused this input.

## Method and invariants

Retain the serial choice. The first funded cell in increasing global
ID gets its nearest affordable free face neighbour, using the periodic
centres and breaking ties by neighbour ID. Each cell belongs to at most
one pair per interval. Inactive receivers keep their reserves. Apply
opposite central impulses to the gas after stellar birth and before
the K08 transfer. Use physical masses, velocities, lengths and joules
at the accepted endpoint. The book entry is a² times spent energy in
box units. Commit the entire source trial together on all ranks.

Keep one reserve per owned cell. Exchange with face neighbours, with
no root assembly or replicated global graph. A new divided restart
must retain every reserve, cumulative counters, the kinetic work and
both wind controls. Bind the clock and sink controls, reject corruption
and incompatible readers. Preserve the existing no-wind file formats.

## Controls before the MPI comparisons

Run one REANA workflow per independent control. Include the old serial
wind suite and thermal, sink, clock and source restart tests. Compare
cross-owner and periodic pairs, tied and competing neighbours, empty
owners, inactive receivers, and at least one failing trial with retry.
Compare to the undivided implementation directly. Require identical
gas rows, event counts and per-ID reserves for identical input. Check
the total wind ledger to 10⁻¹¹ relative. Check error handling and
rank-change recovery, including damaged reserves. Use 3 GiB per test
and a single CPU except for threaded controls. Set non-Rayon libraries
to one worker.

## Independent MPI driver jobs

Use the [dense 16³ fixture](../particle-blocks/README.md#restart-through-the-public-mpi-driver)
on the same periodic moving gas mesh with joint particle clocks,
seed 17, target 10⁻¹², h = 0.678, K08 at a = 0.0101 on anchor 4095
within 245 kpc/h, η = 6 × 10⁻¹⁴ and maximum bin 8. The kinetic
fraction is 0.25. Run from 0.01 to 0.010101 at loading 10⁸, a
deliberate whole-cell kick control for this short interval. Compare
one, two and four ranks. Save the two-rank seed at 0.0101 and resume
with three ranks and two Rayon workers. Repeat with loading 2 on
one and four ranks to test credit storage. Use a changed-loading
reader and require rejection without changes to the saved files.

Require matching physical digests, births, sink histories, per-cell
credits, pair counts and clock bins between layouts at the same
parameters, including restart. Require at least one launch at high
loading, accumulated energy without a launch at ordinary loading,
and no duplicate histories. Verify budget closure, scaled work and
momentum, mass and metal controls at the [driver tolerances](../source-driver-mpi/audit.py)
or 10⁻¹¹ relative for the wind ledger. Report any missed limits.
No claim of a resolved galaxy, measured outflow rate or scaling.

Use one workflow per case and submit ready cases concurrently after
their prerequisites. Use 8 GiB per MPI job, one CPU per worker, one
Rayon worker per rank unless indicated and a 900 second bound.
