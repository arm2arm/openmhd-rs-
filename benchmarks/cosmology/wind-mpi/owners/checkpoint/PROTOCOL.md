# Bounded checkpoint transfers per MPI owner

Registered on 30 December 2026 UTC. [Placement measurements](../domains/README.md)
showed longer saves on eight than on four ranks despite a shorter
driver time. Isolate time spent writing rows and waiting for
storage, and reduce the number of transfers. The format and
synchronization rules stay fixed.

Keep the rank-owned gas ranges, contiguous dark ranges and cyclic
birth IDs, the existing 256-row pages, SHA-256 per offset, error
votes, file synchronization before publication and atomic rename.
Coalesce at most 32 adjacent pages of one writer per operation.
Do not touch extra pages at a repartitioned read. Use less than
1 MiB of payload buffer for any species and do not collect a
table on one rank. Report timings inside the existing save phase,
including row writes and file sync. No numerical changes.

Require separate REANA unit controls for the existing layout and
partial-page rules, byte identity to a page-by-page encoder for
each species including wind credits, multi-batch transfers, empty
owners, changed ownership at restart, bounded I/O, truncation,
damaged page rejection and propagation of failed writes. Run
concurrently with one CPU, one thread and 2 GiB per control.

Then use the [same driver](../single-pass/execute_case.py) and
exact earlier input files for the manufactured 16³ eight-rank
wind and sink case. Require the exact inventory and byte identity
of every file excluding only the elapsed column in history.tsv.
Require valid rank placement, one thread per rank, synchronized
save calls and no changes to MPI payload or step count. Retain
the earlier timing observations as context. Only after passing
this comparison run 32³ on four and eight ranks and resume the
archived four-rank run on eight. Use a separate concurrent REANA
workflow per case, one CPU per rank and 12 GiB per job. Preserve
failures. Compare physical files and communication by the same
rules. One measurement per layout cannot establish scaling.
