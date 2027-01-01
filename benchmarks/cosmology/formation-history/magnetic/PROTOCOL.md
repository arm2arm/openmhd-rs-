# Coupled magnetic and stellar MPI controls

Registered 2026-12-31 before measurement. This is a fixed gas count,
periodic, three-dimensional engineering test for the cosmological source
driver. It leaves the C2 and C3 physical acceptance tests open.

Enable a uniform comoving seed a²B along +z in h gauss, stored internally
as √a times the comoving field in box units. Keep the existing damped
Lorentz force, heat exchange, expansion, and vector potential update.
Advance the field and the gas together. Short gravity can subcycle for
dark matter or for all live collisionless particles. Finish the gravity
step before applying stellar, wind and optional K08 transfers at fixed
volumes. The gas retains the potential, mean field and magnetic energy
during these transfers. Collisionless objects take no flux or magnetic
energy. This split is an experimental assumption. The model has no
subgrid flux removal or dynamo. Use the existing f64 gas EOS, box units,
radiation controls and source budgets.

## Checks

* Require live births with a nonzero seed and track magnetic evolution.
  Check finite, positive gas density and pressure, finite field and heat,
  and relative total mass drift at most 1e-10 including stellar and sink
  transfers under the existing mass convention. Check at least one
  nonuniform flow for a change in the potential.
* Exercise shared, dark-block and particle-block clocks. Reject a changed
  clock and inconsistent peer controls. A rejected advance must leave
  the accepted state byte-identical. Keep the hydro-only path available.
* Require a single atomic checkpoint with checked field pages. Reject
  damaged rows, changed seed, changed clock and cross-mode reads. Check
  same-rank replay and a change of rank count for a continued run.
* Run small independent MPICH cases on REANA. Compare the same physical
  histories, gas snapshots, stellar ledgers and magnetic snapshots exactly
  across rank counts and restart for matching deterministic controls.
  Report discrepancies. Include explicit zero seed separately from omitted
  seed. At zero field the two normalized divergences are undefined.
  Report the existing linear-fit and arithmetic-face normalized divergence
  diagnostics for nonzero seeds. No new physical threshold is inferred.
* Run formatting, Clippy, targeted Rust tests and previously passing
  checkpoint and clock regressions on REANA. Do not start a long run
  from these controls.
