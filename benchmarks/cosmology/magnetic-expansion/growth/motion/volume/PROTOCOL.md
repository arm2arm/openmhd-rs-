# Live periodic slab gravity in an expanding magnetic mode

Registered on 30 December 2026 UTC, before implementing the live
force. The [initial integral](../half/force/README.md) recovered
the sign of the gas response to reduced gravitational softening.
Does it persist during the full evolution, with the interaction
between gas volumes also integrated?

## Matched trajectories

Keep all physical units, initial conditions, magnetic reconstruction,
source splitting, expansion and clocks from the [moving grid
study](../PROTOCOL.md). Use the same binary64 HLLD product
reconstruction as the [centroid comparison](../product/RESULTS.md).
The gas and dark mass fractions are 0.16 and 0.84. There are N³
cells and N³ particles in a periodic unit cube, G = H₀ = 1,
γ = 5/3. Evolve from a = 1/4 to 5/16. Use zero and transverse
comoving field, fixed and live moving planes, N = 8 and 16 and
32 and 64 equal steps in ln a. Repeat at ε = 1/16 and 1/32.

Change gravity only where a gas volume participates. At every
kick require planar symmetry. Integrate the cubic spline with
radius R = 2.8 ε over each gas cell and both volumes for gas
self-gravity. Use the actual swept Voronoi midplanes and current
gas masses. Apply equal and opposite forces, including on each
live particle. Dark pairs keep the original three-dimensional
compensated TSC TreePM with 4N cells per side and θ = 0. Remove
gas from the point catalogue used for this solve. Keep the
particle self exclusion. Include the gas volume self energy.

The periodic potential has zero spatial mean for gas interactions.
In unit coordinates a unit shell of radius b contributes
2π times

    |s| − s² − 1/6 + max(b−|s|,0)²/(2b) − b²/3

at signed separation s in [−1/2,1/2]. Integrate over the cubic
spline shell distribution and integrate once and twice over the
interval endpoints. Evaluate both the force and potential from
that same kernel. The symmetry argument requires a periodic
transverse lattice and an entire slab of equal gas densities.
This is a constrained planar reference for the 3D calculation.
It cannot cover a general density field.

## Decisions before observing results

- Retain all [original limits](../PROTOCOL.md) including the
  unsoftened continuum growth errors below 2%, phase below 0.02
  radians, relative clock sensitivity below 0.001, positivity,
  mass, momentum, expansion sources, all three magnetic divergence
  measurements, GCL, energy and exact restart records. Keep
  uncorrected physical energy defects. The gas energy impulse
  uses the actual force and midpoint momentum. Measure the
  additional effect of mass exchanges on potential energy and
  the change attributable to moving boundaries and particles.
  Do not heat the gas to erase either residual.
- Reject transverse departures above 10⁻¹⁰ in box coordinates,
  fractional volume or relative slab mass. Independently
  integrate each stored boundary using polynomial quadrature.
  Require absolute force and potential errors below 10⁻¹⁰,
  energy, net force and face work errors below 10⁻¹², and
  agreement with the previous independent opening cross term
  to 10⁻⁹ in the normalized sine projection. Require the previous
  centroid trajectory to reproduce physical rows exactly with
  the new executable. Writer fingerprints remain build-specific.
- Count a recovered sign only if decreasing ε increases gas
  growth for every measured field, geometry and clock at that
  resolution. Compare with the [independent continuum
  increment](../half/contrast.json). Quantify both species,
  improvement and regressions, without selecting a new default.

## Order

Use one REANA job per independent case, concurrent peers, one
CPU and thread, 2 GiB for Rust, 1 GiB for Python. Run targeted
formatting and strict Clippy, kernel, example and reader controls,
then one repeat of the original 8³ 32-step moving guide, then
eight homogeneous N = 8 cases. Run the 16 perturbed N = 8 cases
only after the controls pass. Require the physical limits at
both softenings before the 16 perturbed N = 16 cases. The
direction of a change is the scientific question. It does not
replace a growth limit. Stop escalation on a failed prerequisite
and keep the failure. No long runs or production defaults change.

## Reader correction before the first perturbed run

The eight homogeneous jobs completed. The reducer rejected the first
`SLICE 0 0` because its common one-index reader treated the step as
part of the tag. The native stream has two indices, step then plane.
Keep that rejection on record. Read both indices explicitly and
require two further REANA controls, one on the archived 264 rows
of the moving homogeneous zero-field case and one on invalid rows.
Reduce the same eight archives before proceeding. No changes to
the executable, force, checkpoints or decision limits.
