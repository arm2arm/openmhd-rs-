# Owner summaries for fixed-connectivity proofs

Registered 15 December 2026 UTC. The [compact Lloyd route](COMPACT.md)
still sends one signed result per cell to every rank at window opening.
Compare the same route with `--owner-proofs` on a common release build.
Only change how the outcome of that path test is exchanged.

## Required invariants

Keep the same rank team, initial Peano–Hilbert cut, exact path
predicates, work limits, 4,096-cell tile boundaries, physical updates
and synchronization. Compute every delegated predicate exactly once,
even when a prior cell fails. For each nonempty rank in each tile,
send either success or the first failing cell's global ordinal and
its event or geometry error. Select the least such ordinal over all
ranks in that tile. Bind the summaries to the generation, rank and
tile. Reject an incorrect source, cell, body, checksum or count.
All ranks must agree before the next collective, including when a
single receiver has a damaged row. Do not retain local summaries
in the physical checkpoint. Leave all older modes available.

Test interleaved ownership and empty ranks, competing errors and events,
offset tiles, corruption and replay across ranks or generations. Verify
the earliest event and resource error against the serial path. Test
mixed delivery modes and rollback on a damaged message on two nodes.
Check the locked build, formatting, Clippy, workspace, MPI library
and the opt-in geometry release tests before declaring readiness.

## Two-node comparison

Use the [previous fixtures and units](COMPACT.md#tests). Each physical
pair gets four MPI ranks with two workers per rank, two ranks per node
and one BLAS thread. Keep each independent comparison separate. Use the
64-cell irregular moving gas and the 8³ switching wave. Compare the
scientific ticks and final native image with serial. Resume the
irregular pending checkpoint from two to four ranks. Preserve counts
of predicates, intervals and owners. Require smaller path payload on
the irregular fixture, reconcile the reduction against the measured
network bytes, and verify that the plane-constrained shortcut remains
unchanged. Report timing with no speedup threshold. Stop the affected
path on failure.

This comparison covers the trajectory proof stage. Site ownership
metadata, mesh reconstruction, synchronization, rollback and restart
still need separate scale measurements.

## Transport accounting correction before repetition

The original 4155 pairing failed the check for identical transport work
despite identical serial histories and native images. The [MPI layout](../../../../../../apps/openmhd-mpi/src/transport.rs)
increments `work` by the number of local packet rows. It cannot
directly measure the number of predicates inside one packet. The old
path contributes 16 rows per rank and opening on the 64-cell fixture.
The reduced route contributes one. The earlier failed comparison and its
blocked aggregate are excluded from the new campaign.

Retain the same solver binary and repeat the complete seven-job campaign
in a separate folder. Keep the original scientific and ownership checks.
Require exactly 16 cell checks per rank in each of four irregular
openings. Deduct only the independently predicted number of path rows
from each rank's transport counter. Require identical remaining counts,
an exact 60-row difference on each rank and exactly 36,000 fewer total
remote receive bytes. Require zero changes in both counters for the
switching wave. Reject an unexplained difference of even one row or byte.
