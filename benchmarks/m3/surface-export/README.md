# Distributed export of accepted surfaces

## Registered comparison

Use the [sealed owner metric comparison](../owner-metrics/README.md)
at `a6275f81`. The solver source is identical through `9fa860c9`.
Repeat the irregular, periodic, mixed Lloyd controls unchanged.
Run serial references, two-rank pending prefixes and two-node
four- and eight-rank continuations at 4³ and 8³ respectively, one
worker per rank. Retain the last-rank reader, parent audit and
single-rank 4³ run. Repeat the four-rank fault test.

Require the original physical ticks, positivity, geometric
conservation at 1e-12, budget at 1e-10 and projection at 1e-9.
Check native serial restart bytes, cross-build scientific payloads,
all owner inventories and ordinary communication. Report advance
time, RSS, retained allocations with fixed costs and new scratch
storage separately. Request an explicit export after recording
ordinary costs, then measure its time and additional bytes.
Verify all signed rings, including self-images and idle ranks.
Check exact local reconstruction, mixed dense and routed ranks,
missing, repeated, changed and stale export records, unanimous
rejection without cache mutation and clean retry.
