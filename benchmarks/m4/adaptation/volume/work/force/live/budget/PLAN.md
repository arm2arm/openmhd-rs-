# Which interactions leave the energy residual?

14 December 2026 UTC · [Parent trajectories](../README.md) · M4

Use the twelve archived live orbits at `9119760381` with their existing
pressure, contact, synchronization, trajectory and restart checks.
Rebuild the 27 generators at every force epoch directly from the
prescribed chain trajectory. Preserve the periodic unit cube, binary64,
G = 1, scale factor one, unit magnetic permeability, ideal gas with
γ = 5/3, and 8³ volume-integrated CIC assignment. Only the particle
pair term varies among the four archived force laws. No new dynamics.

## Checks fixed before measuring

* Add reusable Rust diagnostics with two separate periodic Poisson
  sources. Retain the gas self energy and remove the particle diagonal.
  Test a shifted CIC grid, stale geometry, invalid masses and a gas-only
  catalogue. Require reciprocal forces for each source pair and recover
  the combined field and energy.
* On nnewl2 give each trajectory its own replay. Check the original
  seal, epoch order, gas volumes and assignment rows. Compare rows at
  0, H and 2H with the archived contact. Rebuild both fields and all
  potentials with an independent FFT, test both directions of the
  cross term and reproduce each **applied** force, the total potential
  and the recorded work. Reject any nonfinite value, missing record
  or absolute closure error above 1e-10 in code units. Negative tests
  must reject swapped sources, altered gas assignment and lost work.
* For each kick charge each source its force dotted into the average
  velocity during the combined impulse. For the potential change use
  the exact endpoint product rule. Split changes of gas nodal mass
  into changes of cell mass and changes of volume weights. Separate
  the work on particles due to gas from the particle pair kick and
  report the latter's difference from mean-force drift work.
* Identify the dominant signed residual and its change under timestep
  refinement. Compare all four force laws. Retain the original energy
  update. A small global residual alone cannot justify altering the
  gas thermodynamics or claiming physical qualification of collapse.
