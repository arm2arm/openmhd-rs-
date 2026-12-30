# Match the boundary impulse to the isolated potential on the gas stencil

Registered 30 December 2026 UTC at `60194b58f` for issue #492.
The [fixed half reduction](../opening/live/RESULTS.md) balanced
work at 8³ but changed about 23% of the impulse magnitude. The
limited face divergence also rose against global projection.
Retain these and all earlier outcomes. The periodic gas sees a
neighbour across each seam. The direct gravity solver uses the
actual cell centres, including the ambient material, with no periodic
gravity images. Keep both boundary conditions.

## Paired gradient and closest admissible closing kick

For opposite cells i, j normal to an axis let h = Δt/2 and
μ = mᵢ mⱼ / (mᵢ + mⱼ). At each endpoint use the isolated potential φ
to form gᶜ = (φ_left − φ_right) / (2 Δx) **on the periodic gas stencil**.
This gradient is the adjoint of the [centered transport](../TRANSPORT.md).
For the normal component, define δ = (gᵢ − gⱼ) − (gᶜᵢ − gᶜⱼ).
Subtract h μ δ from the first impulse and add it to the second.
This preserves the common impulse and imposes the centered relative
acceleration. Use it at opening, rejecting changes outside the original
interval from zero to complete cancellation of the opposing impulse.
Never change an interior direction, the direct potential or the true
force used at the next endpoint.

The actual Heun mass transfers differ from centered transport. At closing,
let v be the raw post-kick relative velocity, u the signed half difference
of the raw pair impulses, and vᶜ = v − h δ. Reduce the opposing impulses
by t u under the [original sharp bound](../SEAM.md), with t between
zero and the individually maximizing fraction. Set y = v − t u / μ.
Require a positive saving D = K₀ + K₁,raw − W and a positive capacity
margin, each above 10⁻¹⁰. Among choices saving D minimize

    Σ μ (y − vᶜ)² / 2

over seam directions. Each component occurs at most once. At the required
saving, Σ μ y² is fixed. For any positive ξ, minimizing the distance to
ξ vᶜ under that same constraint has the same optimizers. Project ξ vᶜ
onto each allowed y interval and solve the scalar saving equation by
bisection. A solution is therefore globally optimal within this class.
Require v and vᶜ nonzero and of like sign on every movable interval.
The projected saving then decreases continuously from capacity to zero
as ξ increases. Reject a missing bracket or invalid root. Use kinetic
work for both kicks. No pressure floor, force fallback or heat source.

## Controls and measurements

Keep the [original isolated cloud](../../PROTOCOL.md) in binary64,
G = μ₀ = 1, ε = 1/16, γ = 5/3, initial pressure 0.1, and 32 steps of
1/256 to t = 1/8 on fixed cubic Voronoi cells in the periodic unit cube.
Both spins and Bz = 1/8 or zero. Use the same one-lane direct kernel.
Check the archived half-step and prior projected and torque packets
first. Require formatting, strict example Clippy, all gas example
methods and independent reader controls. Run the new 8³ cases and
repeat all four 8³ half-reduction controls using the same build. Require
the latter to reproduce the historical solver, faces and work SHA-256
values and the original step traces. Release the matched 16³ stencil
cases only after all eight coarse cases and their matched checks pass.
No 32³ run at this clock.

Apply the [same hard stops, budgets, reference hashes and spin checks](../opening/live/PROTOCOL.md).
Independently reconstruct the relative gradient from the periodic
faces and the endpoint potentials, the contact intervals, projected
solution, final momentum and both works. Require the registered
10⁻¹⁰ saving, capacity, work, cell, force and thermodynamic limits,
10⁻¹⁴ initial pressure and integral limits and original specific spin
budgets. Use 10⁻¹⁰ for the admissible impulse and projection residuals.
Keep all failures. For each history report the relative mismatch

    R = sqrt(Σ μ (y − vᶜ)² / Σ μ (h δ)²)

over both half kicks (opening y uses the actual opening correction).
R = 1 for the raw impulses on the same states. Report the impulse
change from direct gravity, energy, entropy, transport, core mass,
spin, magnetic energy, polar outflow, peak density and all three
divergence diagnostics. Report the change in R and in the limited
face diagnostic without imposing an ordering. This tests a stencil
choice on a short trajectory. It cannot certify force fidelity.

Use the same locked release and REANA settings as the live pilot.
Each control and case has its own workflow. Submit ready peers
concurrently with one CPU and one thread each for Rust, Rayon,
OpenMP and BLAS, 2 GiB and 240 s per Rust method, 1 GiB and 120 s
per reader method or comparison, 6 GiB and 1,800 s per history
including its independent audit. Retain the native files, hashes,
workflow IDs and reductions.
