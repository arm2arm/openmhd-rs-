# First reader controls on 27 December 2026 UTC

In the [first six workflows](provenance.json), five methods passed.
The synthetic replay raised `KeyError: 'error'` while computing the
maximum source discrepancy. The example had supplied time, pressure
and cumulative cooling but omitted the source residual that the
reader collects on each accepted step. The [captured traceback](replay.txt.gz)
is the complete stdout stream including stderr.

The synthetic source is exact by construction. Revision `b77088ed82`
supplies its zero residual and checks both summary values. All six
reader methods then passed in [separate workflows](../rows/provenance.json).
The twelve exact Rust controls also passed. No evolution was released
until these checks passed. The solver, analysis, physical limits and
[registration](../PROTOCOL.md) stayed unchanged.
