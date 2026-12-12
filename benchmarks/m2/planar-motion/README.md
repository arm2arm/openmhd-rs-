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

### Replaying the compact stencil evidence

[Eight complete trajectories](../../../tests/reference/m2_planar_motion/184ffe86d0/report.json)
and four explicit stop records make up the compact cubic sample. On the
regularized wave the relative density L1 errors were 0.14932%, 0.04157%
and 0.01003% at 16, 32 and 64 axial cells. At 64 the RMS distance between
generator and centroid fell from 0.08001 h for the fluid-following control
to 0.01076 h with regularization. The density errors were nearly equal.
On the 64-cell shock pair the [centroid](../../../tests/reference/m2_planar_motion/184ffe86d0/p-sod-centroid-64-stop.json)
and [fluid](../../../tests/reference/m2_planar_motion/184ffe86d0/p-sod-fluid-64-stop.json)
runs stopped after the same **step counts** as at 32, at half the physical
time. These rejected runs have no endpoint errors.

The replay checks identities, initial conditions, native trace digests,
all recorded budgets, moving interval boundaries and the independent
density measurements. It also reports an exploratory pressure-front
location and thickness. On the right half of the box interpolate between
the cell centres where pressure drops through 90%, 50% and 10% of the
analytical pressure jump above the ambient value. Take the outermost
crossing of each level. The midpoint and 10–90% thickness complement
the original face-based position, without using the exact location to
choose a search interval. These are diagnostic estimates.

From the repository root with NumPy installed, run

```sh
python3 -B benchmarks/m2/planar-motion/replay.py tests/reference/m2_planar_motion/184ffe86d0
```

The [ten release mesh tests and two debug example tests](../../../tests/reference/m2_planar_motion/184ffe86d0/mesh-tests.json)
passed separately. The workspace suite on this source passed 828 tests
with overflow checks and debug assertions enabled at test optimization
level 1. Its ten ignored entries correspond to the separate mesh jobs.

## Results with four-width support

All [12 independent REANA jobs on d81879a434](../../../tests/reference/m2_planar_motion/d81879a434/report.json)
finished on one executable. The two problems, two motion laws and three
resolutions comprise 3,584 accepted steps. At 64 × 4 × 4 the box contains
1,024 three-dimensional cells. The solution varies along x only. Motion
compresses and expands the cells while preserving their identities.

[Watch the recorded wave and shock](../../../docs/images/planar_motion_20261212/wave-and-shock.mp4).
Each frame uses a saved state, with a pause on the last one. Both
panels span their own full physical time interval. The dashed curves
in the lower panels are the analytic trajectories. The thin lines join
the actual generator positions. The color scale is local to each panel.

![Measured moving-cell density and exact wave and shock solutions](../../../docs/images/planar_motion_20261212/profiles.png)

The relative density L1 is the sum of the actual volume times the
absolute difference of measured and exact average densities, divided
by the exact total mass. The shock error covers the **whole periodic
domain**, including both rarefactions, both contacts and both shocks.
The picture enlarges just the right fan. Each shock position in the
last column uses the face with the largest outward pressure drop past
the exact contact, in units of h = 1/N. Positive means ahead.

| Axial N | Wave, centroid | Wave, fluid | Sod, centroid | Sod, fluid | Centroid shock position error / h |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 0.14932% | 0.14928% | 4.42516% | 4.43337% | −0.339 |
| 32 | 0.04157% | 0.04158% | 2.54372% | 2.46987% | −0.219 |
| 64 | 0.01003% | 0.01003% | 2.11995% | 2.08826% | +0.125 |

The regularized wave has observed orders 1.84 and 2.05 across the two
doublings. The fitted peak at 64 is 1.10354 at x = 0.38457 against
1.10408 at 0.39000. The Sod errors decrease more slowly, with orders
0.80 and 0.26. At N = 64 the strongest pressure drop is at x = 0.86146
against 0.85951. The separate interpolated midpoint is 0.85876.
The pressure transition narrows from 0.09504 to 0.04368 to 0.01751
box lengths across the ladder. The density jump at the contact is
smeared and the post-shock pressure has small oscillations. These short
experiments establish neither a universal order nor an arbitrary-mesh
MHD shock qualification.

![Cell widths and pressure in the shock tube, plus centering histories in both runs](../../../docs/images/planar_motion_20261212/regularization.png)

The 64-plane regularized Sod run spans 0.453 to 1.948 h in final cell
width. RMS generator-to-centroid distance is 45.4% lower than in the
fluid-following shock run and 86.5% lower for the wave. The regularized
Sod density error is slightly larger at 32 and 64. Centering improves
the geometry measure without a consistent improvement in density error.

Across all 12 jobs the peak relative mass and total energy drifts
were 1.09e−14 and 7.51e−15. Maximum momentum drift divided by initial
mass was 7.85e−17 in code velocity units. Maximum geometric residual
was 1.36e−14 and field deviation was 8.33e−17. The uniform parallel
field exercises field preservation. A transverse magnetic shock,
changing neighbors, local clocks, splitting, merging and gravitational
forces each require their own experiment.

The frozen build passed formatting, strict all-target all-feature Clippy,
the uniform-state and rollback test, and three release example checks.
The locked workspace suite passed 828 with 10 ignored in the optimized
test profile with debug assertions and overflow checks. [All ten
release mesh cases and the three debug example tests](../../../tests/reference/m2_planar_motion/d81879a434/mesh-tests.json)
passed separately. Replay with NumPy. The plots also require Matplotlib
and the optional movie uses FFmpeg.

```sh
archive=tests/reference/m2_planar_motion/d81879a434
plots=docs/images/planar_motion_20261212
python3 -B benchmarks/m2/planar-motion/replay.py "$archive"
python3 -B benchmarks/m2/planar-motion/plot.py "$archive" 64 "$plots/profiles.png" --movie "$plots/wave-and-shock.mp4"
python3 -B benchmarks/m2/planar-motion/regularization.py "$archive" "$plots/regularization.png"
```
