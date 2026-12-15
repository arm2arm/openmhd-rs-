# Preparing clips before ordered Lloyd exchange

Registered 15 December 2026 UTC. On the [16³ geometry test](SCALING.md),
the eight-rank local median was higher than the four-rank median.
The complete cut assigns 512 cells to each of eight ranks. Contiguous
512-ID tiles might still leave ranks idle within a collective.

Compare in-order and prefetched local geometry in a single executable.
Preserve generator order, peer messages, checks on the two views of
each facet, budget resets, domain sum and collective error order.
Only prepare compact clips ahead of use. Keep at most 512 prepared
certificates per rank in each group of at most 16 tiles. Compute
excess rows at their original call. A failed future clip must be
returned at its own row. Never issue MPI calls on a worker. Preserve
the current integration path and all defaults pending assessment.

Use the same periodic irregular sites, units, compiler, feature and
placement as the scaling matrix. For the 16³ case, tabulate owner
counts for each tile at one, two, four and eight ranks. Include the
single-tile 8³ control. Run three alternating pairs in fresh processes.
Match all cell and face counts, exact generator and centroid digest,
messages, received bytes, cross-node placement and allocation against
the in-order control and the previous archive where applicable.
Require unchanged ownership and equal lookup counts. Report the
median of maximum-rank time and the maximum process high water mark.
Stop on disagreement. Treat an improvement limited to a given
decomposition as such. Leave physical evolution and M3 acceptance
separate.
