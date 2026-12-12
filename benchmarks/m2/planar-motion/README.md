# Moving planar wave and shock diagnostics

These exploratory controls isolate whether **moving Voronoi finite volumes**
follow compression and expansion. They use the general periodic, limited-linear
3D vector-potential integrator with periodic cubic metric reconstruction, in code
units and binary64. They do not change a C03 criterion or default.

Run one REANA workflow per case with the release example
`m2c-planar-motion {wave|sod} N {centroid|fluid} THREADS`. Use N = 16, 32, 64
and 4 threads. Each box has N × 4 × 4 generators, x period 1 and transverse
periods 4/N. Each initial x generator is offset alternately by ±0.08/N from
its cell centre, so that faces are at i/N. Displaced generators permit a
measurable comparison with the fluid-following control even at t = 0.
The gas has γ = 1.4 and a constant parallel field (0.125, 0, 0). This field
exerts no force in the exact planar flow. These are gas dynamics tests.

The centroid law adds a velocity towards the centroid as defined in
`moving3/midpoint.rs`, with coefficient 1/4. The control sets it to zero.
Both use the private Euler half-step, recompute velocities from the predicted
state, then take one full Heun step on the frozen linear trajectory.
The x-plane constraint removes only differences in **mesh velocity** within
4096 machine epsilons times max(1, |first axial speed|) per plane. A larger
transverse speed or discrepancy rejects the step. The half-step and full
path require ordered periodic planes. There is no gas averaging across
copies, split, merge, change in adjacency, gravity or local time integration.

* **Wave**. A right-going isentropic simple wave starts with
  u(ξ) = 0.1 sin(2πξ), c = 1 + (γ−1) u/2, ρ = c^(2/(γ−1)), p = ρ^γ/γ.
  Along right-going characteristics u+c = 1 + (γ+1) u/2.
  At t = 1/8 the map x = ξ + (u+c)t is strictly increasing.
  Invert this map independently to predict the exact density and peak.
* **Sod**. The gas is at rest with (ρ,p) = (1,1) in the central half of the box
  and (0.125,0.1) outside. Compare against mirrored ideal-gas Riemann solutions
  with a rarefaction, a contact and a shock. Stop at t = 1/16, before the fans
  interact. Locate the right shock from the largest outward pressure drop
  beyond the exact contact. Report error relative to both box and initial cell width.

Integrate initial conserved averages using four-point Gauss–Legendre quadrature
on the actual cells. Take 8N uniform steps. For every step record the minimum
density and pressure, maximum geometric conservation residual and solve residual
across the private half-step, predictor and corrector, the accepted mass and
energy drift relative to their initial totals, largest absolute momentum drift
divided by initial mass, and largest accepted field deviation. Reject nonpositive
states, solver/CFL failures, broken planar symmetry, budget error, field error
or geometric residual above 1e-10. Save 33 frames, with one copy per plane
after checking transverse consistency. Compare exact **cell averages** over
the measured moving intervals using volume-weighted density L1 and report
the change with resolution. Keep failed attempts. Neither convergence order
nor a particular discontinuity thickness is assumed.

## Reconstruction choice

On 12 December the [first REANA preflight](../../../tests/reference/m2_planar_motion/db947a29bd/quadratic.json)
passed formatting, strict Clippy and the uniform-state rollback test.
At N = 8 the very first moving Sod update changed the quadratic fit
support. The smooth-path check correctly rejected the trial. No physical
runs used that build. The example now retains the rejection and requires
a byte-identical checkpoint after it.

For the next run select the existing `PeriodicMetricCubic` reconstruction
with radius 2.5 widths. It admits rows entering and leaving at zero weight
through its smooth cutoff. Each stage still rebuilds and checks the fit.
Keep the same mesh, states, time intervals, limits and default gas traces.

### Transverse support under compression

The 2.5-width build at `184ffe86d0` reached both N = 16 endpoints.
At N = 32, the [centroid](../../../tests/reference/m2_planar_motion/184ffe86d0/p-sod-centroid-32-stop.json)
and [fluid](../../../tests/reference/m2_planar_motion/184ffe86d0/p-sod-fluid-32-stop.json)
Sod cases stopped after 206 and 188 accepted steps, respectively.
The QR interval check returned `PeriodicFitDecisionUnresolved`.
The last saved profiles put the minimum width near 0.522 h for
initial spacing h = 1/N. The support radius was then about 2.012 h.

The failure has a geometric explanation. At axial width w, a cubic
stencil of radius 2.5 (w h²)^(1/3) loses its second transverse layer
when w/h ≤ (2/2.5)³ = 0.512. With only 0 and ±h in the y direction,
y³ = h² y on every row. The same degeneracy affects z. Even before
that limit the weights on the second layer tend to zero. A smaller
timestep cannot supply the missing spatial information.

The follow-up uses `PeriodicMetricCubicWide` with radius 4 V^(1/3)
throughout each trajectory, including both one-sided tangents.
It uses the same weighted fit, rank and conditioning criteria.
The corresponding transverse cutoff is w/h = 0.125. This does not
guarantee rank on arbitrary meshes. The preflight requires the narrow
fit to reject a cell with w/h = 0.5, the wide fit to take a positive
step there, and a byte-exact restart with a distinct reconstruction
identifier. Repeat both problems, all resolutions and both motion
laws without combining measurements across executables.
