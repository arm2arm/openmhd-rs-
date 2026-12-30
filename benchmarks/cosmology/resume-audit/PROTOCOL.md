# MPI source histories at restart

30 December 2026 UTC, before any new runs, from `d29d19a24`.

A source step appends histories before publishing the next atomic
checkpoint. A stopped writer can leave complete but newer rows, or an
incomplete row. Check the existing files before opening any output for
append. Refuse mismatches on every rank. Keep the binary format, birth
ordering, gas bookkeeping, source models and clocks unchanged.

Stream global tables and check the last source, hole and wind rows
against the restored endpoint. Check step sequence and epochs. Box
diagnostics are sparse and rounded, so their last step may precede a
timed checkpoint. Read every birth shard including those outside the
new layout, check immutable birth fields against the restored star
catalogue and require exactly one entry per star. The evolving phase
coordinates cannot recover the original position and velocity. Bound
input row size and exchange batches. Do not repair or truncate files.

## Controls

Use a single Linux build of `cosmic-box-mpi`. Run each control in its
own REANA workflow, all in parallel once the build is ready, with one
CPU and one Rayon worker per MPI rank, 4 GiB per workflow, other
threaded libraries at one worker and a 420 second timeout. Use the
archived two-rank seed of the [wind comparison](../wind-mpi/PROTOCOL.md)
at a = 0.0101, with K08 and joint particle clocks. Its archive SHA-256
is `6be49beb5c22e604e7b4181996d21a73cd52ae0ea46bceb95f0d42f2caf63843`.
Also exercise [thermal joint clocks](../particle-blocks/README.md)
and [thermal shared steps](../source-driver-mpi/README.md).

1. Resume wind and thermal joint seeds on three ranks through 0.010101.
   Resume the shared thermal gas2 fixture on one rank to 0.0100002.
   Compare the resulting checkpoint and all source and birth tables
   with the respective original continuations. Ignore box wall times.
2. With one rank, check a wind seed at its endpoint with only the initial
   sparse box row and check the full three-writer continuation at its
   endpoint. Both must leave files unchanged.
3. Independently refuse a stale step in each global table, a changed
   same-step wind balance, a missing sink table, a damaged header,
   a truncated row, a missing birth shard, a stale retired shard, a
   duplicate replacing a different ID, a changed parent on a non-root
   reader, an unexpected table and histories left without a checkpoint.
   Each refusal must produce the preflight diagnostic, a nonzero solver
   exit and exactly the same filenames and SHA-256 checksums as on entry.

A successful check covers restart append safety on a shared filesystem
under one writer group. It does not certify every historical value,
recover interrupted files or establish physical accuracy or scaling.
