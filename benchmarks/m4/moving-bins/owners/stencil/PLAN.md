# Distributed moving gas prediction

14 December 2026 UTC · [Baseline and measurements](../halo/README.md)

## Objective

Remove the all-rank gas prediction at intermediate ticks of a mixed
3D moving MHD window. Keep the existing total-energy, fixed-incidence
method, face order, periodic images, individual clocks, closure,
Peano–Hilbert policy and native restart. Use a separate opt-in mode.

For each rank, derive the gas rows needed by its cell commits, incident
metric samples and assigned Riemann problems. Include the pressure jump,
linear fallback, wide and compact reconstruction, and Cartesian line
dependencies. Deduplicate transfer of a cell to a rank without removing
any numerical stencil entries. Evaluate the thermodynamic state on the
subscribed rows. Rebuild subscriptions on the current metric. Preserve
ordered reductions of the five posted totals, auxiliary deposition,
bulk velocity and minima. Separate and measure any remaining common
data, including magnetic inputs, the projection and full synchronized
state. No timing threshold selects the scientific result.

## Gates

- Compare serial, routed, and stencil paths from the same binary on two
  nnewl2 nodes. Use four windows of the original periodic oblique wave
  with switched caps on 16 and 48 ranks, four-level wave on 14 ranks,
  plane Lloyd gas on 12 and free irregular Lloyd motion on eight.
  Use one CPU per task. Restart at tick two with positive pending flux
  from a smaller communicator. Include explicit mid-window migration.
- Require the same clock, commits, Riemann counts, density and pressure
  minima, budget, GCL, projection residual and native digest at every
  tick. Compare all final files byte for byte to serial. Preserve
  positivity, no rejected trials and the limits of 1e-10 on budget,
  1e-12 on relative volume closure and 1e-9 on projection residual.
- Exercise both local and remote dependencies, empty work, periodic
  images and failure on one rank. Missing or corrupt data must abort
  collectively before the next stage. Verify rollback and retry.
- Publish peak gas subscription, received bytes, time and memory for
  both paths. Account for sparse and collective traffic separately.
  Preserve adverse results. This does not close the global geometry,
  magnetic projection, physical convergence or scaling requirements.
