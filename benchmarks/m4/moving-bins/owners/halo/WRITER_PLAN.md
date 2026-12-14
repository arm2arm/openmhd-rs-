# One writer for a distributed moving checkpoint

14 December 2026 UTC · [Face routing campaign](PLAN.md)

The routed stage keeps flux and integrated metric samples only on
incident ranks. Calling `checkpoint_bytes` on all ranks must reconstruct
all of those rows on each rank, even if a single rank writes the file.
Keep that collective for replicated validation. Also support one chosen
writer. Leave the external native format, metadata and pending replay
checks unchanged. Use the existing sparse layout to route a cell once
from its owner and a face once from its left owner. No other rank should
receive the records or build a complete image.

Require collective agreement on the selected rank and metadata, rejection
of out-of-range or inconsistent choices and unchanged state after a failed
write. Exercise writer zero and the last rank. Match the bytes of a serial
checkpoint on every tick of four mixed windows, including a change in
ownership and a restart with pending flux at a different rank count.
Test both the original and the routed distributed ledgers. Test a malformed
payload on the writer and retry.

Measure actual received bytes for the output and for the advance on both
nnewl2 nodes at two or more rank counts. Account separately for any hash
sent to check the file. Count the owner rows already on the writer locally.
Record wall time without imposing a speed threshold. This leaves an
O(global catalogue) memory requirement on the writer. It is not parallel
filesystem output or a distributed geometry implementation.
