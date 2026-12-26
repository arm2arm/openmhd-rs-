# Stratified magnetic disc controls

Registered on 26 December 2026 before running the new controls. These
are project tolerances. Keep failed attempts. This is a separate check
of a stratified boundary value problem. Long turbulent calculations
remain conditional on the [unstratified checks](../magnetic-disc/PROTOCOL.md).

## Geometry and equations

Use binary64 on the affine Voronoi lattice, shear-periodic in x, periodic
in y, with Ω = 1, q = 3/2, γ = 5/3 and magnetic permeability one. Measure
lengths in units of the reference layer thickness, time in Ω⁻¹ and
density in units of central density. Write z relative to the midplane.
The code stores z + Lz/2. Keep the two z faces at ±3. Reflect normal
velocity, with zero flux of mass and energy. Account for the integrated
normal stress as a separate wall impulse. Impose a vertical field there
by odd reflection of Bx and By and even reflection of Bz. This requires
even Ax, Ay and cleaning scalar, odd Az and no imposed horizontal field.
Tangential velocity is even. The wall model excludes disc winds.

Add the vertical tide −ν²z and solve for self-gravity in a vacuum
above and below the box. In each horizontal Fourier mode with physical
wave number k > 0, each layer of surface density Σ contributes
−2πG Σ exp(−k|z−z'|)/k to Φ. At k = 0 retain 2πG Σ |z−z'|. Differentiate
at fixed row masses for shear power. Include the full external tide and
half the self-potential in W. Use the same face mass flow for gravity
work as for continuity. In vertical reconstruction limit the part of
the pressure slope left after subtracting ρg_z. Subtract the predicted
hydrostatic jump when detecting sharp vertical contrasts.

## Independent prerequisites

1. On a 6 × 6 × 6 box with eight cells in each horizontal direction,
   use centred and offset (z₀ = 2) truncated unit Gaussians and a
   cos(2πx/6) cos(2πy/6) modulation of the centred layer. These profiles
   follow [Rendon Restrepo & Gressel, Eqs. 16 and 20](https://arxiv.org/pdf/2510.10070).
   Isolate the signed mode by subtracting an unmodulated positive
   background. Compare the potential and each nonzero acceleration
   component against independent quadrature over the finite column.
   Require decreasing peak-normalized errors from 32 to 64 to 128
   planes, all below 0.005 on the finest grid. Use the |z−z'| zero-mode
   potential convention in both calculations. Test a single sheared
   Fourier sheet, its vertical jump, no self-force, net internal force
   and shear derivative at fractional row shifts. Require absolute
   errors below 2e−12 in force and potential and 1e−8 in power.
2. Reject invalid wall configurations and damaged checkpoints. Require
   rollback on rejection and bitwise continuation across thread and
   process layouts. With an offset layer, demonstrate nonzero wall
   impulse, closed mass and energy, positive heat loss and a short-time
   gravity identity residual below 1e−8.
3. For each evolution require positive density and pressure, finite
   samples, all five source-corrected budgets below 1e−9, vertical flux
   error and centred max divergence times minimum spacing below 1e−10,
   and relative RMS arithmetic-face divergence below 0.1. Report the
   local arithmetic-face maximum separately. Horizontal mean field can
   evolve through the two vertical boundaries. No floor or external
   heating. Sample every 0.25, including start and finish.

## Hydrostatic support and linear MRI

Run 4 × 4 × N in a 2 × 2 × 6 box with N = 24, 48, 96 to t = 2,
without cooling. Use Δt ≤ 1/(10 N) on the same lattice as the nonlinear
test. First check a Gaussian (ν = 1, G = 0) and a self-gravitating
sech² z layer (ν = 0, 2πG = 1). Both have P = ρ, Bz = 0.1.
Also test magnetic support in the Gaussian with By = 0.3 sin(π(z+3)/6),
Bz = 0, P = ρ − By²/2. Initialise Ax by integration of the continuum
profile. Require decreasing final relative L1 density error, below
1% on the finest mesh, and mass-weighted RMS vertical speed below 0.02
there. Require the error with the toroidal field to decrease as well.

For a separate linear channel construct an exact vertical eigenfunction.
With k = π/6, a = 0.1 and s = 3/4, set

- f = sin(kz) + a sin(3kz), R = 3 − 4 sin²(kz)
- λ = k² (1 + 27a)/(1 + 3a)
- ρ = k² (1 + 9aR)/(λ (1 + aR)), so f'' = −λρf and f'(±3) = 0.

Use ν = 1, G = 0.05 and P(3) = ρ(3). Integrate hydrostatic pressure
from the surface using g_z = −z − 4πG ∫₀ᶻ ρ dz'. For Bz = √(15/(16λ))
the transverse linear equations reduce to the fastest growing MRI
channel. Both horizontal velocities are ε f exp(st). The horizontal
fields are ±ε Bz f' exp(st)/s, positive sign for x, with ε = 1e−5.
The perturbation has zero density and vertical velocity to first order.
Project velocities with the initial density weight and magnetic fields
onto f'. Require decreasing relative four-amplitude error, below 0.05
at N = 96, and growth within 2% of s. Repeat N = 48 with half steps,
requiring an absolute rate change below 0.002.

## Three-dimensional cooled disturbance

After the source and boundary controls, run the combined tide, vacuum
gravity, magnetic update and β = 10 cooling in a 2 × 2 × 6 box for one
inverse orbital frequency. Use the sech² column with G = 0.05 and ν = 1,
P = 2πGρ + ln(2 cosh z) − z tanh z before perturbations, Bz = 0.1 and
a smooth three-dimensional perturbation given in the driver. Compare
8² × 24 and 16² × 48 with matched uncooled controls. Require positive
loss, zero recorded cooling in the controls, lower mean pressure with
cooling, nonzero transverse field energy above 1e−10, and final RMS
height and mean pressure within 5% between grids for each pair.
Check the gravity work residual against 1e−7. These are short evolution
tests. They give no stratified saturation, dust, wind or dynamo result.

## Wall trace revision

The first build (dbea480a) stopped the 24-plane channel on step 48
of its second output interval. The face CFL check rejected the step.
The same input and build with half steps reached t = 2. Keep the stopped
case, the half-step diagnostic and the other 16 completed cases.

Linear extrapolation of density to a wall gives (3ρ₀ − ρ₁)/2 for
outer density ρ₀ and next interior value ρ₁. It can approach zero at
finite contrast, driving up the Alfvén speed in the wall Riemann problem.
Test a linear continuation of log density at the wall instead, giving
ρ₀ √(ρ₀/ρ₁), exact for exponential profiles. This only changes a
reconstructed face value. Preserve cell integrals, the pressure and
velocity traces, all interior flux rules and the timestep rejection.
Repeat the six controls and the complete 17-case suite at the originally
registered steps. Do not substitute the successful half-step diagnostic
for the stopped channel.

## Refinement of the short three-dimensional disturbance

Registered on 26 December after the original 17 cases, before running
any finer three-dimensional disturbance. The 24 and 48 plane results
meet the gas limits but give a factor of 2.60 in final transverse field
energy with cooling. Keep those data and their original criteria.
For the initial component sin(π(x+y)), background shear alone raises
kₓ to 2.5π by t = 1. Its radial wavelength then spans only 3.2 and
6.4 cells on those meshes. This kinematic estimate does not identify
the cause of the change in energy.

Repeat the disturbed cases cooled and adiabatic through t = 1 on
24² × 72, 32² × 96 and 48² × 144 cells. At 96 planes also run each
case with half steps. Change no other input. The six controls, process
layout test and comparison of the original 17 cases at the integrated
solver revision precede the new cases. Verify that only the driver
options change and check the two new half-step paths. Use the same
quarter-time measurements, budget, positivity, vertical flux, gravity
work, field, heat and gas limits. Do not extend these cases into
stratified turbulence.

For each thermal model compare volume mean (Bx² + By²)/2 at t = 1.
For a pair a,b define the difference as |E_a − E_b| / E_b with
the finer result second. Require the 96 to 144 difference to be
smaller than the 48 to 72 difference and below 5%. Require the 96
plane step to half-step change below 1% in that energy, mean pressure
and RMS height. Report both differences even if a limit fails.
Compare density and field support, linear growth and this weak magnetic
response separately. No nonlinear transport criterion is involved.
