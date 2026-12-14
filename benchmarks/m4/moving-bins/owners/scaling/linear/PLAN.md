# Linear fits on intermediate moving-mesh ticks

14 December 2026 UTC · [Parent quadratic fit comparison](../fits/PLAN.md) · [Scaling design](../PLAN.md)

The [previous experiment](../fits/README.md) still built two linear
least-squares operators for every cell on every rank. Test an opt-in
`--linear` path against `--fits` on the same release. Retain the
existing gas and magnetic reconstruction, face ownership, cell bins,
swept volumes, projection and cut policy.

## Scope and invariants

* On the intermediate ticks already eligible for local quadratic fits,
  build linear fits exactly once per real cell in the union of owned
  cells and endpoints of locally assigned Riemann solves. Owners use
  the transport fit and the face list for induction and timestep limits.
  Producers need the cell gradient for compact gas reconstruction or
  fallback. A producer may own neither endpoint.
* Linear stencils contain only the first ring. Construct the gas request
  list from mesh incidences even where this rank has no fit. Retain the
  full halo for wider gas polynomials and the current order of repeated
  periodic images when computing the fits.
* Check missing support, empty cuts, mode disagreement, a rejected
  prediction and restart with pending gas. Keep full fits on every
  synchronized endpoint and on paths where the quadratic operator must
  remain complete. Geometry, accepted state, and rollback stay replicated.

## Execution

First run locked formatting, Clippy, workspace, MPI and release fit
checks. Use nnewl2 where available and REANA as fallback. Follow the
[paired study](../fits/README.md) for node placement, resource requests,
time limits, serial references and stop rules. Use the same binary for
both modes. Run both direct and relayed four-rank fault controls. Then
compare a switching 8³ wave and a 64-cell irregular Lloyd control with
the serial trajectories. Include a second Lloyd run resumed on four
ranks from a two-rank pending checkpoint at tick two.

After the controls pass, run three pairs per layout on the 16³
switching wave, alternating first mode on each allocation. Keep 16
cores per comparison across two nodes with 2, 4, 8 and 16 ranks.
Retain wall time, maximum per-rank advance and geometry times, peak
RSS, payload and fit counts. Require all clock, physical, divergence
and native checkpoint comparisons against serial and unchanged
delivery counts across modes. Keep slowdowns and unchanged counts.
Full distributed geometry and the M2 physical gates remain open.
