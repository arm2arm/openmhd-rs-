# Recover nonnegative tracer transport in the redshift-four box

30 December 2026 UTC. The [shared run](evidence/z4shared-rejected.json)
and the [adaptive run](evidence/z4adaptive-rejected.json) stopped after
six complete rows. [Replaying the shared clock](evidence/trace-rejected.json)
with owner diagnostics showed a metal fraction of −4.1523 × 10⁻¹²
in cell 23983 at step seven before the stellar update. Preserve
each original failure, even if a subsequent version finishes.

## Rule before any replacement evolution

For the cosmological G3 path, test metal and cold cloud masses
after the usual two face sums and the swept volume correction. If
either is negative, repeat that gas step with a constant mass
fraction for just the failed tracer on the offending cell and
its neighbours on both meshes. Ranks exchange owner decisions.
If the retry moves the problem to another cell, repeat once with
constant fractions for both tracers throughout the box. If necessary
reject the step and use the existing time refinement policy. Keep
the original metal limits, heating, cooling, kicks, stochastic
streams and cosmological parameters. No clipping, no mass injection
and no change to the signed energy correction.

## Acceptance

Use independent REANA workflows. First force a negative metal flux
on a fixed grid and a negative cloud flux across an owner boundary on
a moving grid. Require nonnegative updated masses, inventory closure
within 10⁻¹² relative, unchanged values in all other fields and an
exact match across layouts. Check that donor exhaustion still rejects
and leaves the opening state untouched. Repeat the failed-owner,
threaded draw, divided stellar restart, K08 and ordinary thermal
controls. Use one thread per process and declare CPUs for the local
peers. Any failure stops advancement to the full runs.

Only after controls pass, repeat the [original transfer and three
clock cases](CONTINUATION.md) with the new executable, preserving
the original files and limits. Compare the shared and adaptive
source tables through the last originally accepted step. Record new
differences rather than assuming equal pre-failure histories. These
short continuations use zero ultraviolet background. The radiation
and cooling tables in issues #546 and #547 are separate work.
