# Planar moving gas and collisionless matter

Experimental extension to the [50 Mpc/h square](../planar/README.md).
The scientific target is an evolving, non-radiative gas control with
actual changing Voronoi connectivity, Lloyd motion and insertion.
It is separate from the 3D matched-box and MHD qualifications.

## Pre-run protocol

* Use the same periodic growing-mode realization, redshift 49 to 0,
  64² initial gas sites and 64² collisionless particles. Split each
  original column into 16% gas and 84% dark matter at fixed total mass.
  Initialize each gas cell with the original specific momentum and
  uniform entropy. Use γ = 5/3, initial mean-density physical sound
  speed 15 km/s, H0 = G = 1 in the preceding units. No cooling, magnetic
  field, star formation, subcycling or short-range tree force.
* Use [supercomoving variables](https://arxiv.org/abs/astro-ph/9710119)
  with dτ = dt/a², q = a v_pec, density a³ρ and pressure a⁵P. For this
  γ, adiabatic uniform expansion is stationary in these variables.
  Gas column volume equals L times polygon area. The common PM solve
  deposits gas at cell centroids and particles at their positions.
  Apply the same CIC gather and kick integral to both components. The
  gas energy kick adds the exact change in kinetic energy at fixed mass.
* First-order ALE HLL with zero magnetic field, one shared flux per
  face, maximum face Courant sum 0.85 and maximum Δ ln a = 0.02.
  Adjust the analytic normal speed on old faces by solving a periodic
  graph Laplacian for the actual area changes. The correction retains
  pair antisymmetry. Reject steps with invalid states or excessive
  residuals. Use one simultaneous [predictive Lloyd correction](https://arxiv.org/abs/1503.07868)
  at the advected endpoints, capped at half the local sound speed.
* At output indices 16–68 every fourth epoch, mark cells above four times
  the mean gas density and 0.75 times the initial gas mass per cell.
  Select nonadjacent parents in descending density times mass order,
  breaking ties by persistent ID, at most N_initial/64. Keep the parent
  site and insert at 70% of the way to its farthest vertex. Clip each
  new polygon against every possible old donor in a periodic chart.
  Transfer each overlapping fraction of the donor's full conserved
  vector once and check coverage on both sides. No deletions.
* REANA preflight checks geometry equivalence, translating uniform
  gas, Lloyd centering, periodic remap and the joint PM kick. Then run
  a 16² uniform control, a 32² long wave and an adaptive 32² pilot.
  Require no uniform density change above 10⁻⁸, linear growth within
  10% for both components, positive densities and pressures, motion
  and at least one insertion in the nonlinear pilot. Require maximum
  relative area residuals below 10⁻⁸ and mass, momentum and gas energy
  accounting below 10⁻⁹. Compare a 64² adaptive run with the same
  motion at fixed count and the adaptive run at halved step cap.
  Report density sensitivity. Only demonstrate refinement on a run
  where the split count rises and the post-insertion fluxes evolve.
* The gas energy check covers hydro, remap and measured kick work.
  Gravitational potential energy, work associated with fluxes crossing
  the potential gradient, and a converged shock reference remain open.
  A globally conserved gas-plus-gravitational energy is not inferred.
