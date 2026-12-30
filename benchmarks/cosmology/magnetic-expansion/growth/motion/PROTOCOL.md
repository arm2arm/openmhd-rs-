# Coupled growth on deforming cells with a magnetic guide

Registered 30 December 2026 UTC, before the new runs. The
[fixed-grid comparison](../PROTOCOL.md) measured gas and particle
growth from a = 1/4 to 5/16. The [moving-volume test](../../../volume-expansion/magnetic/RESULTS.md)
used 27 cells and 27 particles for a drift of 1/1024. Measure growing
compression over the full fixed-grid interval with live deformation
and the original particle force law. Keep both earlier results.

## Model and matched control

Use the binary64 initial conditions, periodic unit cube, Einstein-de
Sitter background, comoving units, arbitrary gas and particle mass
units with G = H0 = 1, total density 3/(8π), 16% gas, γ = 5/3,
zero initial potential and cleaning scalar, and mean field
Bc = (0,0,0) or (0,√ρg/4,0) from the fixed study. Keep the 0.001
warm longitudinal mode, initial pressure and q, the compensated TSC
mesh with 4N cells per side, θ = 0 and spline softening 1/16.
Particles and gas mass at current Voronoi **centroids** share the
same TreePM solve and the same two kicks. This uses the point
approximation to gas gravity. The double volume integral is separate.

Use limited linear faces in both new paths. Keep the topological
curl, mesh-scaled residual correction and total energy. In the
moving case determine one velocity per coordinate plane by volume
averaging the normal gas velocity after the first kick. Use no Lloyd
iterations, the certified affine path and new cell volumes on every
step. Set the field expansion at the midpoint in drift time as in
the fixed driver. Apply both synchronized expansion sources and
gravity kicks without resetting the moving velocities. In the
matched stationary case keep all generators fixed. The original
Cartesian Drift controls remain available unchanged.

## Measurements

Retain the [fixed limits and independent two-fluid reference](../PROTOCOL.md#measurements-and-decisions)
on each path and clock. In particular use the original mass-weighted
fundamental at actual centroids and particle positions. Require
relative growth error < 0.02 and phase shift < 0.02 radians in each
species and relative change < 0.001 on clock doubling. Also report
the exact Fourier integral of the piecewise constant gas density
and transverse field over the deformed product cells. Compare
compression and flux using both representations without replacing
the original centroid decision. Do not equate transport through
moving faces with the whole gas work.

Record the generator planes and audit volume closure and periodic
midplanes, centroid positions, relative change of volume, actual
motion and the maximum geometric conservation residual over both
stages. Check GCL within 1e-12 and stage solve residuals within 1e-9.
Require relative deformation > 1e-10 at the warm moving endpoint,
and fixed or uniform geometry within 1e-10. Preserve the three
independent h|div B*|/(√a √ρg/4) limits of 1e-10, h = 1/N, including
an independent endpoint reconstruction on the actual unequal cells.
Keep physical energy defects even if the arithmetic work ledger
closes. Compare the midpoint restart and all following checkpoints
and step records exactly within each run. Retain all failed controls.

## Execution

Run one independent REANA workflow per test and case. Run ready
peers concurrently with one CPU and thread, 2 GiB for Rust, 1 GiB
for Python. Use one locked offline Linux release with LTO off and
16 codegen units. Require formatting, strict targeted Clippy and
the example's Rust and new reader controls. Then run the 8³
homogeneous 32-step controls with zero field and guide on both paths
and require the original null checks. Run N = 8 before N = 16. At
each N use both fields and both paths with 32 and 64 equal ln a
steps. A failed physics gate stops escalation. Do not retune limits
or change default physics. This is a synchronized, planar-symmetry
control of expanding MHD with live gravity. It does not qualify
general moving cells, cosmological structure formation or shocks.

## Reader preflight correction on 30 December

The [first reader attempt](controls/first-attempt.json) passed seven
of eight checks. The synthetic transverse cosine on three uneven
axes gave a peak of 0.02120521398516139 against an assumed zero.
With a free intercept, opposite y neighbors at signed offsets r and
s with equal field value u give a y slope of
(u − intercept)(r + s)/(r² + s²). The curved x profile can change
the intercept, and r + s can be nonzero on this fixture.

Before any physical runs, retain the three-axis fixture, compare
the three diagnostics against a direct four-parameter weighted
least-squares solve and face reconstruction to 1e-13, and require
the arithmetic faces to cancel to 1e-14. Also require all three
operators to cancel to 1e-14 on a grid uneven in x alone, the
symmetry of the growing mode. Rerun all eight reader controls.
The numerical method, reader and physical limits are unchanged.

The [second attempt](controls/second-attempt.json) exposed a
0.002810025995060899 disagreement in the independent fit. Its tuple
enumeration varied z fastest on x-fastest input, swapping the x and
z face areas. Correct the test's indexing and reject any stencil
whose neighbor displacement lies off its named axis or has the wrong
sign. Repeat the same eight controls at the same limits.
