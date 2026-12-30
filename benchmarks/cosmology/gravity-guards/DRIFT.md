# Returning dark particles to their owners

Registered on 30 December 2026 after `333ecb52a`. Preserve the arithmetic,
sort and ownership of the block drift. Before the closing vote, check every
eight-word dark particle message for complete rows, catalogue index and
valid reconstructed state. On one of two in-process peers inject malformed
IDs, wrong owners, missing or duplicate particles, partial records, invalid
masses, positions and momenta. Require both peers to reject each case,
including unexpected data for an empty owner. A valid retry must return
the same masses, positions and momenta in catalogue order.

At `9503c795d` with only the changed `cosmic/block_clock.rs`, replay the
[active sink experiment](../active-k08-clocks/PROTOCOL.md) without changing
the driver. Run `mixed1`, `mixed4` and `retry4`. Check one completion per
rank and distinct process IDs. Remove exactly these completion lines, which
MPICH may insert inside a record. Require every BOX, BINS and HOLE record
to repeat the previous result at `9503c795d` byte for byte.

Submit each case concurrently in a separate REANA workflow. Request one CPU
and 3 GiB per receiver test, one CPU per MPI rank and 8 GiB for each live
run. Use one Rayon, numerical library and harness worker per process.
Receive-side fault injection does not exercise transport or process loss.
