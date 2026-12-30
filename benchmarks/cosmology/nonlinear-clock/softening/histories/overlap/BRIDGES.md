# Follow-up on the two merger signatures

29 December 2026 UTC, after the first coarse → local ledger and before
inspecting particle links. At ε = 0.02 the reciprocal 234 → 306 and
182 → 280 entries have additional majority contributors of 82 and 99
particles. This explains their classification but does not tell us how
the groups connect. Keep the [original diagnostic](PROTOCOL.md) unchanged.

For each of those two mergers at a = 1 take two fixed disjoint sets of
particle IDs. Each set is the intersection of one coarse contributor
with the local target. At each of the four clocks report the closest
pair between sets, its periodic distance and IDs, the number of direct
FoF links between the sets, and a shortest chain between them allowing
any intervening particle. Use the same binary64 positions, box and
linking length. Traverse in ascending ID order within each adjacency
list, starting with the first (larger) set in ascending order. Give a
null chain if disconnected. A chain somewhere need not connect both
bulk populations. Compare with the dominant overlaps in the ledger.
A single direct link need not be a unique bridge. No new limit or
physical merger verdict follows. Run the synthetic chain controls
separately on REANA first, one CPU, one thread and 1 GiB per control.
