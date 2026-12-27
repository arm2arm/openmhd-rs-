# Can the same gravitational potential move and do work on material layers?

Registered 27 December 2026 UTC for C2. In the [earlier diagnostic](../common-viscosity/covariance/RESULTS.md)
a closing impulse matched gravitational work but worsened gas force
accuracy on all grids. This independent smooth reference carries
velocity variation across each gas layer. It changes both the initial
velocity representation and the update. It cannot establish shock
heating, choose viscosity, or qualify the moving 3D calculation.

## Initial data and clocks

Use binary64 with comoving length, H₀ and G all unity, an Einstein–de
Sitter background, mean mass density 3/(8π), baryon fraction 0.16 and
an ideal gas with γ = 5/3. Use the [crossing profile](../../../../crates/cosmology/examples/coupled/crossing.rs)
with the [same short interval](../common-viscosity/REFINEMENT.md).
There is no magnetic field, viscosity, remap or mass transfer. All
transverse directions are uniform with unit area. Boundaries are
periodic. Use N = 16, 32, 64 and clocks c = 192, 384, 768, 1536.
For each pair run from a₀ = 0.25 to a₀ 2.5^(1/192) in c/192
intervals with aⱼ = a₀ 2.5^(j/c). Retain every boundary and step.

The initial label map is x(u) = u + s(u), with
s(u) = −0.625 sin(2π(u−0.5))/(2π). Dark matter points have equal
mass and labels i/N. Gas faces start at i/N, with labels obtained
by inverting the map. Each gas mass m is the mean gas density ρ₀
times its label width. For physical interval width h in comoving
coordinates set ρ = m/h and P = K₀ρ^γ with
K₀ = 0.018²/(γρ₀^(γ−1)). The canonical velocity at each gas face
and dark matter label is q = √a₀ s(u). Interpolate gas q linearly in
space. Record each difference between the new mean and the former
mass-integrated analytic velocity, along with both kinetic energies.

## Momentum, gravity and work

Assemble the periodic linear-element inertia from m/6 times the matrix
with diagonal 2 and off-diagonal 1. This represents kinetic energy
m(qₗ²+qₗqᵣ+qᵣ²)/6 per layer, including m(qᵣ−qₗ)²/24 above the
mean-velocity term. Use the periodic projected cubic spline at fixed
ε = 1/16, support radius 2.8ε and zero mean potential. Include all
self terms and integrate over the actual unequal-width top hats in
both source and target. Set U = ½Σ m Φ̄, using the point potential
for dark matter. The negative derivatives with respect to the two
gas edges give the force loads

    Fₗ = (m/h)(Φₗ−Φ̄)     Fᵣ = (m/h)(Φ̄−Φᵣ).

Their sum is the integrated force. Weighting them by the two edge
velocities retains the work of the velocity gradient. Add both
contributions at each shared edge. Use −m ∂Φ/∂x on each particle.

In an interval [a,b] use the exact background drift D and summed kick
K with K/D = √(ab). Drift all coordinates by D(q₀+q₁)/2. Average the
force loads on the joint straight path by eight-point Gauss–Legendre
quadrature, with a separate four-point comparison. For initial internal
energy I = Ph/(γ−1), set P* = −I[(h₁/h₀)^(1−γ)−1]/(h₁−h₀) with
the continuous limit P. Apply −P*Δh to internal energy. Apply K times
the average force plus D times the left minus right pressure to each
gas node's momentum. Apply only gravity to each particle. Require the
maximum Picard velocity change ≤ 5 × 10⁻¹³ within 32 iterations.
Evaluate final loads again on the accepted drift.

## Independent review and decision

The [reader](material.py) uses a piecewise polynomial point kernel
and sums gas density jumps to obtain the fields. It independently
integrates both path rules and reconstructs the periodic inertia,
impulses and internal work. Use absolute code-unit limits unless a
ratio is given. Require finite values, both species ordered, fixed
positive masses, positive pressure and widths, and the complete
inventory. Compare masses, kinetic and internal integrals and local
internal work to 10⁻¹⁴. Check velocities, fields, reflection symmetry,
momentum and net force to 10⁻¹⁰. Require each entropy ratio P/(K₀ρ^γ)
and the total thermal energy divided by its adiabatic value ≥ 1−10⁻¹⁰.

Use 10⁻¹¹ for force-load quadrature differences, drift, impulse, summed
pressure work and each of the following signed balances with T the
combined kinetic energy and I the total gas internal energy.

    ΔU + Σ F̄ Δx
    Δ(T+I) + (K/D) ΔU
    Δ(T+I) + (a+b) ΔU/2 − [(a+b)/2 − K/D] ΔU

Also retain the original expansion residual Δ(T+I) + (a+b)ΔU/2 with
its sign and cumulative sum. The predicted offset does not remove a
discrepancy from that record. Require every control and every interval
to pass. Report adjacent time and space changes at the common endpoint
and whether each absolute change decreases. Match gas and dark matter
labels and sum fine masses, widths, momenta and energies before forming
coarse means. No convergence threshold or longer run is registered.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen units
for the sheet-force driver and example test harness. Check formatting
and strict Clippy. Run each exact Rust example test and each Python
Material method in its own REANA workflow before the twelve histories.
Stage material.py and test_material.py flat. Submit ready peers together,
one CPU and thread per job including BLAS, OpenMP and Rayon. Use 1 GiB
for Python and 2 GiB for Rust. Keep digests, receipts and failures.

```sh
./solver TEST --exact --nocapture
python3 -B test_material.py Material.test_NAME -v
./solver material N CLOCK
python3 -B material.py rows
```
