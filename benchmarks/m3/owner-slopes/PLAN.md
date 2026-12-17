# Limit the magnetic slopes on their cell owners

17 December 2026 UTC · [M3](../../../docs/ROADMAP.md) · [Baseline](../operator-faces/README.md)

Keep the accepted periodic image keys, moving geometry, shared face
quadrature, fit order and limiter arithmetic. Each cell owner needs
its own raw gradient and those of its immediate neighbours. Exchange
the resulting limited vector-potential slope once per cell and
destination, preserving every physical incidence in the flux loop.
Retain the first-ring fits needed by the moving curl and the gas
trace endpoints. Compare against `--shared-operator-faces` in the
same binary. Both modes use the same restart reader and owner clipping.

For the owner mode, carry a static fit across a velocity refresh only
on the same immutable accepted geometry, stencil graph and owner cut.
Rebuild all motion derivatives. Within each assembly share the sample
motion terms on at most 128 consecutive incident faces. Keep the
face-specific basis, covariance rates and sums in canonical order.
Check independent counts for drifts and reopenings against the actual
local face and stencil inventories. Record the peak temporary rows.

## Verification before timing

1. Check sorted donor identities, periodic duplicates, self-images,
   idle ranks, missing, changed and stale packets, rollback and retry.
2. Run the [registered 4³ and 8³ Lloyd shear](../restart/PLAN.md)
   with identical clocks. Compare two-rank prefixes, four-rank
   continuations and reopening against serial. Compare every diagnostic,
   native checkpoint digest and final byte within the same build.
   Check the earlier reference across builds after accounting for the
   executable identity. Retain the positivity, conservation, geometric
   and projection bounds. A failure stops dependent measurements.
3. Reconcile limiter, fit and traffic counts on all ranks and steps,
   including the three reopenings. Require one limiter per cell globally,
   exact remote coverage and balanced deliveries. Keep the two MPI
   implementations separate. Run the multi-node comparison when Slurm
   accepts jobs, rotating the reader and reversing the second pair as
   in the [previous plan](../operator-faces/PLAN.md).
4. Report costs and regressions. The accepted catalogue, static parent
   and common-clock work remain separate M3 requirements.

## Matched timings on REANA

Separate workflows can have very different elapsed times. Once the
complete comparison and independent replay pass, run four new paired
workflows per 8³ layout. Each has eight CPU slots and 8 GiB. Keep
the pending input, reader, binary and worker placement within each
allocation fixed. Run the control first on pairs 1 and 4 and the
owner mode first on pairs 2 and 3. Report every pair, including
regressions. Use the maximum rank advance time from the solver's
`COST` record. Compare medians at four ranks with two workers each
and at eight ranks with one worker each. Require exact agreement with
the registered per-rank science, work counters and serial checkpoint
for both halves. This comparison cannot establish inter-node scaling.
