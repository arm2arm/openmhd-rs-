# Route moving MHD face results to the two cell owners

14 December 2026 UTC · [Earlier ownership tests](../balance/README.md)

## Scope

Keep the periodic 3D total-energy problem, binary64, γ = 5/3, the
[existing quadrature](../../METHOD.md) and its individual timesteps.
For a mixed window with frozen incidence, each canonical face has
one Riemann producer. Assign producers with the existing balanced
curve order. Send the solved row only to the owners of its incident
cells. Deduplicate repeated ranks without losing incidences or periodic
images. Preserve the order of every sum, the original projection,
the synchronized native parent and the pending restart format.

Compute the cell rate on its owner. Retain the common geometry, magnetic
solve and common-time predictor until those dependencies are removed
separately. Track exactly what still has to be replicated. Keep the
non-routed solver as the control.

## Required checks

- Exercise a magnetized oblique wave with changing bins, four-level
  magnetic clocks, plane-constrained Lloyd gas and an irregular moving
  cloud. Use the same physical fixtures as the owner tests. Run serial,
  the previous distributed solver and the new solver on identical inputs.
- On both nnewl2 nodes, check pending restart onto different rank counts,
  an explicit redistribution while fluxes are pending, and retention
  at synchronization. Compare every tick, including pressure, density,
  Riemann counts, conservation, GCL, projection residual and the native
  checkpoint hash. Require the final native bytes to match serial.
  Keep the existing positivity, budget (1e-10), projection (1e-9)
  and geometric (1e-12) limits and require zero rejected trials.
- Exercise local and remote face producers, both cells on one owner,
  ranks without cells and periodic wrapping. Check per-rank storage
  against incident faces and independent communication accounting.
  Reject corrupt face and cell records collectively. Preserve the
  synchronized parent on a failed advance and the previous pending
  ledger on a failed migration.
- Report actual nonlocal payload, including separately the advance
  and validation checkpoints. Compare sparse and original traffic at
  the same rank count. Record wall time and memory, even if they regress.
  Lower communication alone does not establish a speedup or close M3.
