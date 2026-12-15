# Scaling the predictive geometry on two nodes

Registered 15 December 2026 UTC. This isolates an irregular Lloyd
rebuild with the compact and local paths in one executable. The
[integrated comparison](../../geometry/opening/LOCAL.md) remains
the test of the MHD update and rollback.

Use a periodic unit cube, equal-weight Peano–Hilbert cell assignments,
stable generator IDs and one Rayon worker per rank. At each of 8³ and
16³ sites, displace the Cartesian cell centres independently by a
deterministic dyadic fraction of a cell width on each axis. Use the
first three SHA-256 bytes of the little-endian 64-bit ordinal. Subtract
128 from each byte and divide by 2048. Use binary64 throughout.

Run the 8³, one-rank pair first. Then run one allocation per size and
rank count (1, 2, 4, 8), split evenly across two nodes for MPI. Use
three fresh processes per rank and mode in alternating paired order.
Stop a pair on failure. Require equal binary64 centroid offsets,
IDs, positions, windings and total face counts in both modes, on all
ranks and in all repeats. Recheck the digest on the one-rank result
before accepting each larger layout. Require all cells counted once
in the local case and incident faces counted on one or two ranks.
Check CPU binding and payload accounting. Keep the generation checks
out of the payload totals as in the full solver.

Report median maximum-rank time per rebuild, maximum process high
water mark in KiB from Linux VmHWM and summed rank receive counts.
Time from just after the synchronization barrier through return of the
checked centroid rows, including local clipping and complete face
closure, excluding start-up, partition construction and digesting the
result. Memory includes process startup, the runtime and the
replicated site index. Compare 8³ at one rank and 16³ at eight for
512 cells per rank. Record any regressions. None of these measurements
qualify the other distributed stages or full-solver scaling.
