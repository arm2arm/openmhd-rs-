# Synchronized magnetic expansion on moving volumes

Registered 27 December 2026 UTC for C2. The [in-place expansion
source](../../magnetic-expansion/extent/live/RESULTS.md) previously
required stationary generators. The [moving volume comparison](../PROTOCOL.md)
had no field. Apply the same source between complete moving intervals
and check whether its separately recorded energy changes survive
coupling to gas and collisionless gravity.

## Instantaneous source

Hold the accepted geometry, generator velocities, drift time, gas
mass and canonical momentum fixed. Apply the [same comoving
convention](../../magnetic-expansion/PROTOCOL.md) as the fixed API,
with γ = 5/3, a zero reference velocity, no translation split and
the total-energy closure. From a to b multiply the stored periodic
potential by √(b/a) and the cleaning scalar by (b/a)^(3/2). Recover
the comoving harmonic field Bc from the old value and set the new
harmonic field to √b Bc. Recompute the field on the actual mesh.
Preserve material energy and account for

    W_B = (b−a) Σ Vᵢ |B*ᵢ(a)|² / (2a).

Do not advance the gas clock in the source. Keep the existing fixed
API strict. Use the five `synchronized_expansion` controls on 4³
cells. Cover a nonuniform curl plus harmonic field and cleaning
scalar on fluid-driven deformed planes, scaling and its inverse from
a = 1/4 to b = 9/16, restart before the next deformation and a
subsequent source to 1, the zero-field limit, equivalence to the
fixed API at rest, and atomic rejection of incompatible states and
scales. Check work with a rebuilt shared-face curl and the original
harmonic field. Use the 10⁻¹² absolute comparisons and exact state
and checkpoint comparisons in the controls. Repeat the six fixed
source controls. No coupled release follows a failed prerequisite.

## Coupled comparison

Retain the [earlier volume initial data, units and force](../PROTOCOL.md#two-seeds),
including both seeds, G = 1, 27 gas cells and 27 live dark matter
particles in the comoving periodic unit cube, gas fraction 0.16,
M = 3/(8π), spline softening 0.005, base volume quadrature and PM
side 30. Use binary64. Keep the integrated gas CIC weights, particle
diagonal subtraction and all reciprocal short-range terms. Use
fluid-driven product planes without Lloyd iterations, a synchronized
step, limited linear faces and the shared-face curl. No mesh edits,
cooling or shock claim. Use either zero field or a transverse
comoving guide Bc = (0, 0.25√(0.16 M), 0), initially harmonic only,
with periodic A* and φ* zero. Include the magnetic energy exactly
once. Keep the prescribed gas pressure independent of the field.

Use the [original clock](../PROTOCOL.md#force-and-clock). At fixed
scale a = 1 or in Einstein–de Sitter expansion from a = 1/4 to
(2 − 1/2048)⁻², advance over drift 1/1024 in two or four steps.
For each [a,b] use m = √(ab). Apply K₀ g to both species, then
the source a to m, drift by D, apply the source m to b, compute
new accelerations on the actual endpoint volumes and apply K₁ g.
The gas uses the synchronized kick with the actual Kᵢ. The
half-drift conversion used by the earlier block-clock API does not
enter these kicks. Advance each particle with its half-kicked q.
The static source has zero duration.

Record every endpoint, both source terms, forces and stages.
Require finite states, positive density and pressure, the original
mass and momentum limits of 10⁻¹⁰, geometric conservation within
10⁻¹², force and half-mass-potential consistency within 2 × 10⁻¹¹.
Check the scale factors and kick and drift factors independently.
Require the gas energy change less gravitational kick work and both
magnetic source terms, and the particle kinetic change less kick
work, to be within 10⁻¹⁰ per interval. Measure the signed defect

    Δ(E*gas + Kdm + aU) − (U₀+U₁)(b−a)/2 − Σ W_B

and require its sum to match the endpoint account within 10⁻¹¹.
Keep that physical defect even when the arithmetic closes. Do not
add a second gravitational energy source for transported gas.
Track flux in comoving units, extrema of the thermodynamic changes
and the three independent divergence estimators (least-squares
trace, arithmetic and limited face flux). No divergence or physical
energy tolerance is inferred from this small control.

In the uniform control require speed, acceleration and fractional
changes in density and pressure below 10⁻¹⁰. In each offset case
require measurable deformation and nonzero gas force above 10⁻¹⁰.
For four-step cases restore the synchronized midpoint with particle
data and epoch metadata. Require identical subsequent numerical
records and final checkpoint bytes. Compare the two fields and
both clocks. This is a test of source composition on moving cells.
The earlier work discrepancy, jump failures, mixed-clock, rank and
matched volume requirements remain open.

## Execution

Use locked offline Linux releases with LTO off and 16 codegen units,
format checks and strict Clippy. Run one independent REANA workflow
per Rust or Python control and per physical case. Submit ready peers
concurrently with one CPU and thread, including Rayon, OpenMP, BLAS
and the Rust test runner. Use 2 GiB for Rust and 1 GiB for Python.
Preserve native stdout, commands, executable identities and hashes.
Use one coupled executable. Require the source, example and reader
controls before the uniform static pair. Require each release to
pass before starting the next.

| Release | Regime | Seed | Steps | Fields |
| --- | --- | --- | --- | --- |
| a | static | uniform | 2 | zero, guide |
| b | static | offset | 2, 4 | zero, guide |
| c | expanding | uniform | 2 | zero, guide |
| d | expanding | offset | 2, 4 | zero, guide |

    ./solver TEST --exact --nocapture
    python3 -B test_magnetic.py Magnetic.test_NAME -v
    timeout 900 ./solver magnetic REGIME SEED FIELD STEPS
    python3 -B magnetic.py rows --through RELEASE
