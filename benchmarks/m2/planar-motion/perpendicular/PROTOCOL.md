# Does the 3D vector-potential solver converge on a perpendicular shock?

Freeze the experiment at c6f5c0e31 before measuring. The
[previous moving shock](../README.md) had a uniform axial guide
field with no physical effect on the jump. The [carried-field
study](../../../galaxy/stellar-winds/magnetic/shock/README.md)
applied a separate magnetic force with a gas Riemann solver.
Here the same transverse jump drives the fully coupled
[PeriodicMhd3](../../../../crates/mhd-vector-pot/src/moving3.rs)
fluxes and the vector-potential update. Keep both earlier records
and all existing limits, production defaults and failure verdicts.

## Cases

Use a periodic 1 × 4h × 4h box, h = 1/N, N × 4 × 4 actual 3D
Voronoi cells, binary64, γ = 5/3 and μ₀ = 1. Initially the gas
on either side of x = 1/2 has density 1, pressure 0.6 and axial
speed +1 on the left and −1 on the right. Use uniform Bz = 0.8
via the harmonic mean field, zero periodic potential, cleaning
scalar and reference velocity. Magnetic pressure is 0.32. No
external forces, field reversal, entropy reset or special shock
treatment. Use the existing wide periodic metric cubic curl and
ordinary coupled limited linear traces, donor and screened solve.
No analytic state enters the fluxes or closure.

Run each branch at N = 16, 32, 64. Use the existing product
construction with x generator positions (i + 1/2 ± 0.08) h,
alternating signs and initial faces at i h. In one branch the
sites stay fixed. In the other use the existing planar Euler
midpoint prediction and centroid regularization followed by the
full coupled Heun update. Use 8 N uniform steps to t = 3/32 in
both branches. Retain the solver CFL, positivity and geometric
guards. No retries or alternate integrator on failure.

## Independent solution

For shock speed s > 0 the downstream gas is at rest. In the shock
frame let a = 1 + s. Conservation of mass, normal momentum and
tangential magnetic flux give

    r = a/s
    b = 0.8 r
    p = 0.6 + a + (0.8² − b²)/2.

Solve for s ∈ [1,2] from equality of specific energy flux

    a²/2 + 5(0.6)/2 + 0.8² = s²/2 + 5p/(2r) + b²/r.

Require entropy gain, upstream super-fast and downstream sub-fast
flow. Independently validate mass, normal momentum, total energy
and tangential induction fluxes within 10⁻¹² and compare with
the [earlier jump](../../../galaxy/stellar-winds/magnetic/shock/rows/jump.txt).
Evaluate the reference independently of the evolution using
decimal arithmetic on the recorded cell intervals. Fronts are
at 1/2 ± s t. The rarefaction at the seam propagates into the
upstream gas at 1 + √(γ 0.6 + 0.8²). Require each target cell
to be entirely inside the undisturbed domain of dependence.

## Gates and measurements

Require the analytic jump control first. For each branch require
a uniform translating gas control and four shock steps with
checkpoint reload and byte-exact continuation. A control uses
N = 16 with the same clock. Uniform gas has axial speed 0.25
and otherwise the upstream state. Require deviations ≤ 10⁻¹⁰.
Require peak Bz amplification over its initial value by > 10⁻⁵
in each shock probe and validate the initial cell faces. A
failed branch control blocks its own cases. A failed common
control blocks both branches. Keep the failed receipts and
accepted prefixes. Run no further ladder on failed prerequisites.

* Audit every step for finite positive density and pressure,
  CFL acceptance, stage projection residual ≤ 10⁻⁹ and geometric
  residual ≤ 10⁻¹⁰. Require mass and total energy drift relative
  to initial totals and each momentum drift divided by initial
  mass times unit speed ≤ 10⁻¹⁰. Require maximum mean-field
  drift, transverse copy discrepancy, transverse velocity and
  Bx, By ≤ 10⁻¹⁰ in code units. Retain each native solver guard.
* On every accepted state including the initial state require
  max V^(1/3) |div B| / 0.8 ≤ 10⁻¹⁰ separately for the linear
  least-squares trace, arithmetic-face flux and slope-limited
  face flux from [independent operators](../../../../crates/mhd-vector-pot/src/operators3.rs).
  Preserve observed maxima. Record any stop, including
  nonpositive states, without treating its last state as final.
* At t = 3/32 use |x−1/2| ≤ 3/16. Integrate exact mass, axial
  momentum, total energy and Bz over every **whole** measured
  cell intersecting this window. Recover pressure after subtracting
  resolved kinetic and magnetic energy. Weight the comparison by
  actual volume inside the window. Divide L1 by the corresponding
  integral of absolute reference values, using unit speed for
  velocity and unit ratio for Bz/(0.8 ρ). Also measure total
  pressure, early snapshots, signed errors and both front positions
  by the largest outward total-pressure drop inside each half-window.
* A branch passes this new diagnostic only with complete guard-clean
  histories, strictly smaller density, gas pressure and Bz L1 on
  **each** refinement, all three finest errors ≤ 5%, both finest
  front offsets ≤ h and finest peak Bz above 1.25 times upstream.
  Report each test separately and retain every error increase.
  The 5% condition is for the full selected profile, distinct from
  previous downstream means. This is a new bounded test, with no
  change to existing validation gates or general 3D qualification.

Use one REANA workflow per case, independent controls concurrently
and each ready set of profiles concurrently. Use four CPU threads
and 4 GiB per job, four Rayon workers, one thread for the test
harness, BLAS and OpenMP. Use a single checked release test
executable. No additional runs after this matrix.
