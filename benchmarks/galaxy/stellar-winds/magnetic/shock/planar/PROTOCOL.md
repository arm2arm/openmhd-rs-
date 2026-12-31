# When does the central entropy error first become inconsistent with exact cell averages?

Registered at `f6f18048f` before new measurements. The [previous
bound](../entropy/AVERAGES.md) rules out any mixture of the planar
states after two spacings, with ambiguity before first crossing.
Compute the conservative solution on the **actual moving polyhedra**.
Test separately the effects of initialization and of the very first
HLLC interface pressure. No solver default or accepted limit changes.

## Cases and comparisons

Retain the six [archived gas-only cases](../entropy/PROTOCOL.md).
Use N = 96, h = 6/N, the periodic 6 × 8h × 8h box, seeds 104729,
130363 and 155921 and the original and quiet moving meshes (±0.20 h
and ±0.02 h). Same dimensionless binary64 gas with γ = 5/3, speed
and density 1, incoming pressure 0.6, gravity 10⁻¹², Courant number
0.3 and clocks. Use the same shock speed s, no magnetic operators,
no artificial timestep boundary. Stop at the first outer endpoint
at or after s t = 2 h. Run four independent variants per seed and
offset, preserving the original ID convention.

* `original` repeats the gas initialized at cell centroids. Require
  exact gas restart hashes at input and the outer endpoint and
  agreement within 10⁻¹⁰ in recorded positions, mass, volume and
  pressure at the two-spacing gas sample.
* `average` starts from the conservative planar averages on the
  same cells. Account also for the velocity jump at the periodic
  seam. Change neither sites nor initial total energy.
* `mirror` reflects the right half of the box onto the left across
  the impact plane. The mirrored pairs start with an aligned face
  at the centre and separate incoming streams. Check the initial
  conservative averages. This changes the surrounding geometry too.
* `impulse` uses those exact mirrored initial bytes and replaces
  only the first old-mesh half-step central face flux by the exact
  post-impact flux on that stationary plane. Verify the face and
  velocity geometry and summed area. Both neighbours use the same
  flux with opposite signs. Restore the ordinary flux from the new
  mesh evaluation onwards. This is a test of a known exact pressure,
  not an algorithm for arbitrary shocks.

Track the first four original column pairs by immutable ID. Record
signed errors and mean absolute errors of L = ln(K/0.6), K = p/ρ^γ,
against exact conservative averages at input, the first gas endpoint
and the first accepted endpoint with s t ≥ 2 h. Record each step's
group history. Use equal label weights per tile. Compare average
and mirror with original, impulse with mirror. Flag an actionable
reduction only for a decrease ≥20% in nearest-pair L MAE on **each**
tile at two spacings and no increase above 0.005 in L MAE of the
other three pairs together on any tile, separately per offset.
Keep failed screens. Also compare the signs and timings of pressure
and density errors and report any cross-tile variation.

## Conservative budgets

Use the analytic gas jump on the two outgoing fronts. Recover the
oriented faces of the native 3D Voronoi mesh, slice polygons at
x = ±s t relative to the centre, integrate area and first moments
and independently recover volume via the y and z divergence
identities. The cap faces at constant x contribute zero to those
identities. Require positive total volume, nonnegative fractions
to rounding, matching shared faces, and volume and area partition
errors ≤10⁻¹⁰ in units of h³ and h². Treat the aligned initial
shock face by its t = 0+ Riemann flux.

Record mass, all momentum components and total gas energy. For
each old and new face, integrate the exact instantaneous moving-face
flux by patch using the same mesh velocity and its spatially linear
normal component. Compare it with the actual half-step flux.
Record the code's swept-volume correction separately. The sum of
the two reference half-step estimates minus the exact difference
of the endpoint integrals gives a separate remainder. It includes
time quadrature and changing face geometry. It is not an exact
time-integrated flux for individual faces.

For each step and each of the measured and reference states, use

    ΔT = (v₀ + v₁) · Δmomentum / 2 − (v₀ · v₁) Δmass / 2
    ΔU = ΔE − ΔT

for resolved kinetic and thermal energy. Include inter-step changes
and the initial state offset. Close all conservative and energy
budgets to 10⁻¹⁰ in incident density, speed and h³ units. Report
volume closure and the previous 10⁻¹⁰ global conservation checks.
Keep geometry and observation checks, gas-only jump and read-only
restart tests as preflight. Run one REANA workflow per case with
4 CPUs, 4 GiB, four Rayon workers and one thread each for BLAS and
tests. Submit ready cases concurrently after preflight. No long run.
