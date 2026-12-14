# Change the particle sampling at fixed gas resolution

14 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15) · [Two gas windows](../CLOCKS.md) · [Initial force prediction](../FORCES.md)

Does a finer force grid improve the energy budget when the particles
also sample its extra nodes? A lattice of 8³ particles on a 16³ mesh
adds a kₓ = 7 mode. Separate that effect from the spatial error of the
gas update. This follows the earlier grid comparison. Some results of
that comparison were already available when this plan was written.

## Registered comparison

Use 8³ gas cells. Compare 8³ and 16³ particles on each of the 8³ and
16³ force grids. Each species still has unit mass. Start the particles
at nodes (i,j,k)/d with zero velocity and masses
(1 + 0.25 cos(2πx))/d³, where d is the particle side. Use the
[same gas, longitudinal field and units](../README.md), binary64,
a periodic unit cube, γ = 5/3 and G = a = μ₀ = 1. Hold the gas state
and cell positions fixed across the four initial samples. Neither the
particle count nor gas resolution changes during a trajectory.

Use the stationary and translating meshes, all three cross forces,
the spectral self fields and the registered `-sub2` schedule. Label
the new grids `g8p8d16` and `g8p16d16`. Keep the old grid names and
checkpoint format for d = 8. Require the driver to reject a change
of d at restart, including an independently substituted particle
count inside the checkpoint.

- First verify locked compilation, strict linting, live coupled kicks
  at both force resolutions and native restart. Compare the independent
  CIC and Fourier calculation to the expressions below. Verify that
  changing particle mass, sample size or a gas clock fails the checks.
- Use one release for all four pairs of grids. Compare the d = 8
  traces to the earlier archive where available, including both
  timesteps. Investigate any change before using them as controls.
  Schedule 24 independent H runs, then only each successful case's
  H/2 run through 2H with H = 1/256. Use four Rayon workers, one
  BLAS thread and 8 GiB per case. Prefer two cluster nodes and fall
  back to one REANA workflow per case.
- Preserve all [force, entropy, energy and restart checks](../PLAN.md)
  with [eight ticks per gravity interval](../CLOCKS.md). Use the
  original 1e−10 absolute budget tolerances and 1e−12 swept-volume
  tolerance. Close the particle-pair budget independently from the
  change in the deposited energy, assignment diagonal and kick work.
  Keep each signed term. A cancellation between terms does not
  demonstrate convergence.
- Report signed gas work, particle-pair energy change, total change
  and mesh motion at both timesteps. Compare the particle counts
  **at fixed force resolution** before comparing different force
  grids. Do not select a solver or qualify collapse from this test.

## Independent predictions for d = 16

Let x = π/m for force side m, y = π/8 and s = sin(y)/y. Write
T(q) = x cot(qx). For a smooth cosine at unit relative amplitude
define the fundamental gas response F as T(1) for the spectral
force and D T(1) for the two reciprocal rules. Here D = sin(2y)/(2y)
for constant reconstruction and D = sin(2y) (1 + sin²(y))/(2y)
for linear reconstruction.

At m = 8 the odd particles deposit half of their mass on each
adjacent node along x. The initial density contrast, gas response
and moving-face rate acquire the factor A = cos²(π/16). At m = 16
each node carries one particle, so A = 1. The relative RMS nodal
potential error is 1 − A. The initial linear motion rate at m = 16
should recover the **negative** smooth value. This prediction is
limited to the initial instant.

Gas feels −0.5 s A F sin(θ) at the gas-cell centers. At particle
nodes the reaction is 0.24 [B₁ cos(θ) + B₇ cos(7θ)], with θ = 2πx
in physical coordinates. In both cases B₁ = s² A F. At m = 8 the
particle gather interpolates between force nodes, giving
B₇ = s² (1 − A) F. At m = 16 use reciprocity against a density
cosine at q = 7. The two sines coincide and the two cosines have
opposite signs at the eight gas centers. This gives
B₇ = s² T(7)/7 for the spectral force or −s² D T(7)/49 for the
reciprocal rules. Verify the signed acceleration, potential error
and rates to 1e−12 absolute. A fit to a measured trajectory is
unnecessary.
