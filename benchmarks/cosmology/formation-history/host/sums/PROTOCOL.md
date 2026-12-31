# Repeat the failed 64³ restart with layout-independent source sums

30 December 2026 UTC. The [first comparison](../README.md) on the
redshift-one parent produced identical gas and dark row bytes, but
rank-local cooling sums changed the global cooling and scaled thermal
totals and the checkpoint checksums. The [small independent tests](../../../source-restart/budgets/PROTOCOL.md)
of exact summation passed on source `6ac404a03`. Carry that same
executable to the original 64³ problem. This addresses one failure
in the existing large-box experiment. Keep the original result.

Use the [original choices](../PROTOCOL.md) without changing the box,
epoch, clock, particle ordering, star formation model, seed or wind
settings. Require the initial 16-rank state to match the first
transfer including its native checksum. Start the direct 16-rank
and eight-rank prefix cases concurrently after preflight. Resume the
prefix on 16 ranks once its checkpoint is verified. Request 24 GiB,
one CPU per rank and one thread per process on separate REANA
workflows. All use η = 0.001 and the same measured single-pass
partition policy as the original case.

Require exact agreement in all physical source files, clock choices,
native final checkpoint and common history samples excluding elapsed
time. Permit the existing extra seeding sample in the split run.
Compare native gas and dark rows, matched halo membership, source
ledgers, seed presence and conservation with the first study. Record
all differences, including any between the old and new builds.
No change to the original 90% retention and 10⁻⁹ mass limits.
