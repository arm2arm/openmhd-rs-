# Gravity in a uniformly translating frame

13 December 2026 UTC · M4 and C2 · #13, #14, #15, #66

The [laboratory comparison](../transport/README.md) measured a particle
acceleration response of 9.08e−5 to a small bulk boost. Sampling both
species together in a common frame removed the response on saved
states. Test the same operation during evolution. This is a project
experiment. Keep the existing laboratory assignment and all defaults.

## Discretization

Use the previous periodic binary64 unit cube with G = 1, ideal MHD
with γ = 5/3 and scale factor 1. Begin with 64 Lloyd-regularized gas
cells and 64 live particles. Use the same two gas clocks, four shared
gravity steps of 2⁻²⁰ and two synchronized split and removal pairs.

Prescribe a constant velocity u for the grid, equal to the boost
applied to the gas, dark matter and MHD reference velocity. Its
unwrapped node zero is s(t) = u t. At the two kick times and each
instantaneous edit, use x − s(t) for the polyhedral gas integrals,
point CIC weights, both gathers and the particle self potential. Keep
the laboratory state and kick work. A uniform translation introduces
no acceleration. In the [factor backtrace](../transport/PLAN.md)
subtract s(t) − s(t_fit) from the unwrapped centroid displacement.
Use the instantaneous node masses as the edit target. Preserve the
unwrapped grid origin of that fit until the next successful edit.
Seal the velocity, time and grid origin of the fit, current epoch,
gravity assignment and joint state together for restart.

## Preflight

Verify fractional motion across periodic wraps in a nonunit cube and
check both species against an independently shifted geometry. Require
node masses, accelerations, potentials, particle diagonal and deposited
energy within 1e−10 in code units. Test a nonzero fit origin, an
additional displacement after a shear, a grid crossing with the
matter at rest and the effect of using the wrong frame. Check
reciprocal force, rejection of nonfinite or unrepresentable offsets,
storage limits and restart mismatches. Keep zero origin compatible
with the preceding stationary and transported runs.

## Coupled checks

Run 18 independent cases on each of nnewl2 and REANA after preflight.
Use one process, four Rayon workers, one BLAS thread, 6 GiB and the
previous million-entry budget per case.

* For 4³, 8³ and 16³ gravity grids run mixed clocks at rest and with
  both signs of u = (1, −1/2, 1/4) using the translating grid.
* At 8³ add rest with equal clocks, rest without edits, a 16u stress
  case and midpoint restarts of all three moving 8³ trajectories.
* At 8³ rerun the previous laboratory controls at rest and both signs
  of u with the transported factors.

Require byte-identical complete restart traces within each build.
Require matching owner IDs, row partitions, finite states, positive
pressure, the earlier motion, magnetic, kick, momentum and work checks
and cross-platform physical agreement to 1e−10. Repeat the independent
tetrahedral refinement at 4, 32 and 256 samples per tetrahedron. Compare
laboratory records with the earlier archive. In all nine frames compare
each moving-grid trajectory with its rest control after undoing the
boost. Include positions modulo the box, both velocities, gas masses,
densities, pressures, energies, magnetic fields, applied acceleration,
factors and PM energy. Require component errors at most 1e−10 for the
two unit boosts and report the 16u stress separately. Compare the
mixed and equal integrated values at 8³ to 1e−9. Report signed total
energy drift. This is a short test with a prescribed frame. It cannot
qualify an arbitrary bulk flow, expansion, a moving TreePM split or
independent gravity clocks.

## Where the work goes

For each interval between edits calculate the mean of the two nodal
potentials on corresponding grid indices. Contract it with each
species' change of deposited mass. Their sum must give the change
of deposited potential energy, since the mesh kernel is symmetric
and translation independent. Subtract the particle diagonal change
only from the particle contribution. For gas with masses m and
assignment W, split the change of Wᵀm into the average assignment
times the mass change and the assignment change times the average
mass. Split the latter into the uncorrected volume change and the
change of W minus the raw volume weights. Compare gas and particle
potential changes separately with the actual kick works. Require
reconstruction of the signed energy residual, including edits, to
1e−10. This is a diagnostic identity. Do not adjust thermal energy,
adopt a new force law or infer long-time conservation from it.
