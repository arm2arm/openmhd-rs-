# Resolve local pairs between halo exchanges

30 December 2026 UTC, after `3426e64d8`. The [first run](../results.json)
needed 919 offer rounds over two steps, even on one process.
Keep the [physics, cases, tolerances and resource limits](../PROTOCOL.md).
Make no change to the launch rule, the relative priority of competing
edges, the mesh partition or the source interval.

Process each owner's incident edges in serial priority order. Commit a
local pair when neither endpoint depends on an earlier unresolved edge.
An unresolved earlier edge defers later choices touching either of its
owned endpoints until the next pass. Exchange only with existing halo
peers. Require mutual offers across ranks, count progress collectively
and fail on a stopped nonempty graph. No gathering of the pair graph.

Check every subgraph on at least four vertices with different orderings,
including empty ranks, against a separate serial greedy scan. Retain the
periodic, competing-pair, retry and rank-change controls. Add refusal
of a rehashed header with inconsistent credit or scaled work. Send each
test to a separate REANA job before repeating the eight MPI jobs.

For each matched case require identical restart and history content
except for elapsed wall times. Check all previous physical comparisons
and record the two safety refusals separately from successful reads.
Require zero offer rounds on one rank. For both two and four ranks require
strict reductions in the launch runs from 919 offer rounds and from
15,220,736 and 30,441,472 bytes respectively in `wind pairs`. Count
outgoing binary64 payload, excluding collective and transport overhead.
Report all outcomes, including the three-rank reader and any missed
limits. Do not use wall time as a pass criterion.
