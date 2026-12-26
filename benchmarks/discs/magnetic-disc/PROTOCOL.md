# Coupled magnetic disc and MRI controls

Registered on 26 December 2026 before running the coupled solver. The
limits are project choices. Keep all failed runs. Revisions of the
algorithm must repeat the prerequisite tests before longer simulations.

## System

Use the [moving shear lattice](../magnetic-shear/README.md), binary64,
ideal gas with γ = 5/3, magnetic permeability 1, Ω = 1 and q = 3/2.
Use the box height, the inverse rotation frequency and the initial
mean density as units. The sides slide in x and repeat in y and z.
There is no vertical tide, vacuum exterior, dust or prescribed forcing.

Use two distinct gravity kernels. For a sheet of unit numerical depth,
use Φ_k = −2πG Σ_k / |k| as in [Riols & Latter, Eq. 11](https://arxiv.org/pdf/1605.01873).
For an unstratified 3D periodic volume use Φ_k = −4πG ρ_k / |k|².
Omit the uniform mode. The moving lattice labels are already the
unsheared FFT coordinates. Use physical k_x = k_x0 + qΩt k_y, with
aliases folded into the radial band. β cooling gives thermal energy
a decay time β/Ω. Do not cool kinetic or magnetic energy. No floors.

## Prerequisites

1. Recover both potential and acceleration of a single oblique Fourier
   density wave on the sheared lattice in 2D and 3D to 2e−12 absolute
   error, including fractional offsets and a realignment. Check zero
   force for uniform density, self-force and total internal force to
   the same tolerance. Check shear power against the time derivative
   of gravitational energy at fixed row masses within 1e−8.
2. With a uniform oblique mean field, check the exact pressure decay,
   heat removed and winding work to 1e−11. With an inhomogeneous field
   and density, require attractive motion, nonzero heat loss, and less
   than 1e−8 absolute error in the integrated gravity identity
   ΔW + work − background work − explicit shear contribution on a
   short smooth interval. Here W = Σ m Φ/2. Test both kernels.
   Check invalid inputs, atomic failure, a vertical boost and checkpoint
   identity with different worker and process counts.
3. For the growing MRI channel take a unit cube, density and pressure
   one, G = 0.05, β = 10, uniform Bz = sqrt(15/16)/(2π).
   Use (N/2)² × N cells for N = 8, 16, 32. The horizontal solution is
   uniform here, but use the full 3D mesh, sources, Poisson solve and
   shear contacts. For k = 2π take horizontal peculiar velocities
   (1,1) times 1e−5 sin(kz) and magnetic perturbations (1,−1) times
   1e−5 sqrt(15/16)/0.75 cos(kz). Initialise A by integrating the
   continuum field. Evolve to t = 2 and measure the growth from the
   norm of the two velocity projections. The [dispersion relation](../../m4/orbital-wave/PROTOCOL.md)
   gives 0.75. Cooling the uniform gas does not change this transverse
   eigenvalue. Require a rate within 1% at N = 32, decreasing relative
   four-component amplitude error and order ≥ 1.7 from the coarsest to
   finest grid. The finest amplitude error must be below 0.03. Use the
   Euclidean norm relative to the analytic amplitude vector. Repeat
   N = 16 with half the maximum step and with a vertical boost of 0.25.
   The rates must change by less than 0.002 and 1e−9 respectively.
   A stable control at N = 32 starts with only radial velocity at k = 4π.
   Compare against the four linear amplitude equations integrated
   independently. Require endpoint relative amplitude error below 0.10.
4. Require positive accepted states, integrated mass, momentum and
   energy residuals after all sources below 1e−9 in box units, mean B
   error below 1e−10, finite diagnostics and maximum centred divergence
   times the narrowest spacing below 1e−10. Report independent
   arithmetic-face divergence, potential cleaning, net force, the
   gravity balance above, energy and thermodynamic extrema. Check
   the coupled channel across a real MPI layout change.

## Nonlinear test

After those controls pass, use an unstratified 2 × 2 × 1 domain so that
horizontal perturbations twice the primary wavelength fit
([Pessah & Goodman](https://arxiv.org/pdf/0902.0794)). Keep the same initial
pressure, density, G, β and vertical field. Use (2N)² × N cells for
N = 12 and 16. Impose a channel with radial amplitude 0.01 and
reproducible, three-dimensional velocity perturbations with independently
varied phases (seeds 11 and 29). A control at N = 12, seed 11, has
the same initial velocity and zero magnetic field. Use no driving
after initialisation. Test short nonlinear evolutions through t = 10
before extending the same states to t = 60. Store progress at intervals
of 0.25 or less. A stopped calculation has no saturation verdict.

Evaluate t in (20,60] in four equal blocks. Compute Maxwell stress
M = −⟨Bx By⟩, Reynolds stress R = ⟨ρ ux uy⟩ in the local shear frame,
and the magnetic energy in fluctuations E = ⟨|B − mean B|²⟩/2.
Angle brackets denote a volume mean. The stress ratio is the mean
of M + R divided by mean pressure over the same window. Require:

- Each magnetic run grows to E above 20 times its initial value
  before the averaging window. Each block has positive M and M + R,
  mean E above 10 times the initial value and at least 10% of
  fluctuation magnetic energy in modes varying in y. A channel alone
  cannot establish saturation.
- For each run, the second half mean E and M must be between 0.5 and
  2 times their first half values. Require positive pressure and density,
  the budget and mean-field checks in item 4, and an RMS arithmetic-face
  divergence times the narrowest spacing divided by RMS B below 0.1
  throughout the averaging window.
- At each resolution, average the two seeds' mean E and stress ratios.
  Require each high/low ratio to be between 0.5 and 2. Require the
  absolute mean hydrodynamic stress without B to be less than 20% of
  the smaller magnetic-run mean total stress at the same resolution.
  Report block scatter, the individual seeds and the change with grid.

This tests a finite interval of sustained 3D magnetic transport in one
box. The two resolutions cannot establish a converged astrophysical
stress, a stratified dynamo or wind. Keep growth, breakdown, sustained
transport and agreement across resolutions as separate conclusions.
