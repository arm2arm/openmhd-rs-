# Projection exchange from owned matrix entries

## Hypothesis

For an intermediate restricted projection, the owners of the columns
in a local matrix row supply the inputs to that row. The local transpose
entries identify precisely which remote rows need a locally owned input.
Reverse the roles for the transpose action. Include structural zeros,
deduplicate by global cell ordinal and preserve the original arithmetic
order. A nonsymmetric matrix need not have symmetric subscriptions.
Check the ordered keys of each directed exchange before sending values.
The expected saving is constructing fewer subscriptions per rank.
No speedup or total memory reduction is assumed.

## Gates

Use the [potential fixtures and numerical limits](../potential/PLAN.md)
unchanged. Compare the direct `--potential` reference and the opt-in
`--peers` mode with the same executable, Peano–Hilbert ownership,
thread count, dyadic schedule, native checkpoint format and serial
control. Require identical histories, all synchronized divergence
diagnostics and byte-identical final native images. Include the
64-cell irregular run and restore its two-rank prefix on four ranks.

Run `moving-face-faults direct peers` on four ranks. Require collective
rejection of a wrong ordinal with an unchanged count and an invalid
ordinal, a successful retry with idle ranks, rejection of a lost
subscription and failed row, column, potential and physical field
exchanges. Check rollback and serial parity on retry.

Run the 8³ switching wave before the 16³ pairs. Use two nodes with
16 physical cores total. Run three pairs of 16³ waves at each of
2, 4, 8 and 16 ranks with 8, 4, 2 and 1 Rayon workers respectively.
Alternate launch order. Check that the number of repeated exchanges
and payload bytes per rank are unchanged, and account separately for
the ordered key checks. Stop dependent comparisons on any failed gate.

## Measurement

For each run report the maximum over ranks of accumulated advance time
outside checkpoint writes. Separate prediction subscription setup,
projection setup, repeated payload traffic and directed subscriptions
processed. Count a local subscription once on its owner. The reference
constructs every directed subscription on every rank. The candidate
handles the union of incoming and outgoing subscriptions at each rank.
Include per-pair results, medians and ranges. Timings are descriptive.
Keep the existing default. These checks cover restricted projection
exchange only. Global geometry, ownership and checkpoint state, ordered
reductions, rollback and synchronized operators remain in scope for M3.
