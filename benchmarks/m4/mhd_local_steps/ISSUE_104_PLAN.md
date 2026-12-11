# Issue #104 diagnostic registration

Registered 2026-12-11 UTC before new evolutions. Draft PR #100 baseline
`9eeb47e5fd3fc0a876f261f7fa43a1cc0a07bec8` was clean and green. Its wave
driver and solver match `9770fd0026f13a4cb0cd923393d84e96bdf275f3`.

1. Verify and reduce the archived original traces from both pinned solvers
   for all eight families and the four variants in `cases.wave_cases()`.
   Compare the exact synchronized time sequences and interval distributions,
   count mixed intervals and mixed face posts and identify orphaned partial
   histories. Report any clock information the archives do not encode.
2. Reproduce the original 32 wave cases on the Mac at four Rayon workers
   with those same catalogs, endpoint, caps, local method and global Heun.
   Record proposals, start-state CFL limits, full bin counts, accepted
   event times, and retry reasons, including retries of partially executed
   intervals. Check original archived verdicts and clock populations against
   the reproduction and distinguish any platform differences.
3. Use global Heun with caps `1/4096` and `1/8192` at the original endpoint
   on all eight families. Measure the original reference's error against
   both, compare all three local endpoints against both, and report signed
   volume-weighted error alignments. Use the difference between the two
   fine references with the triangle inequality to gauge sensitivity of
   the diagnostic ordering. The original pass/fail comparisons still use
   `1/512` and the original frozen L1 scales and tolerances.
4. On all eight families, replay the accepted original coarse and quarter
   local clocks with uniform Heun steps on each macro's finest cell grid.
   Measure the local-minus-matched and matched-minus-fine contributions,
   including their directions. If a prescribed uniform step exceeds CFL,
   keep the failure and rerun that pair with every interval subdivided
   by an additional factor of two. Differences from these controls include
   the midpoint/Heun method difference as well as asynchronous coupling.
5. To isolate variation due to mixed bins, use a diagnostic uniform
   midpoint control through the same local update implementation wherever
   the entire macro fits global CFL. Compare it to a half-box two-bin
   midpoint run at the same macro boundaries. Use a constant dyadic
   width at the original endpoint and the standing-8-fixed and
   travelling-8-rigid failing families and the travelling-8-fixed passing
   family as controls. Use the registered supplemental halving data
   from all eight families to check the behavior under actual refinement.

The original endpoint is `1/8` and the supplemental endpoint is `1/32`.
Use projected-initial regular fixed and rigid mesh-rest catalogs. Preserve
the original `0.005` field limit, magnetic quarter-vs-initial rule and
`1e-7` exception, and unchanged stage, budget and divergence checks.
Only a general solver correction supported by these controls warrants
rerunning all unchanged gates on a new solver. No cluster submission or
64³ evolution is part of this diagnostic registration.

## REANA follow-up

The coordinator authorized short REANA controls after the read-only archived
clock reduction. The original source and evidence remain pinned. Use a
separate diagnostic source fixture from `9770fd00` and the normal build
preflight. Run one four-thread workflow per case. Complete the fine-Heun
and clock controls on the five failing families. Use the other three archived
families as negative controls. Retain the completed Mac cases separately
as exploratory evidence.

Use the archived coarse synchronization times as an additional common
macro clock for both the original and quarter localized caps in each failing
family. Keep the two localized ceilings, recompute bin assignments and
apply every original stage CFL check. Record a prescribed-clock failure
if a stage rejects or an interval splits. Compare the quarter result on
this common clock directly with its independently chosen original clock.
Compare the two localized caps on the common clock against each fine
Heun reference. This tests the effect of bin allocation at fixed
synchronization times and separates it from feedback into the macro clock.

The coordinator also authorized a trace-only replay of the twelve original
passing-family cases after the first REANA diagnostic batch. Use the same
verified diagnostic binary and four-thread, one-case workflows, with every
comparison setting unchanged. Require exact agreement with the archived
accepted event times, scientific endpoint digest and accepted mixed-face
totals. Use the new instrumentation to recover initially rejected trials
and bin populations omitted from the original traces. This replay adds
no new comparator or endpoint to the three passing families.
