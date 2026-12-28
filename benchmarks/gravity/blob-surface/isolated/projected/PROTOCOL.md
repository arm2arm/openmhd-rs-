# Can kinetic kicks use the energy released by the mass flux?

Registered 28 December 2026 UTC for [#492](https://github.com/arm2arm/openmhd-rs-/issues/492)
before running the projected histories. This is a fixed-grid source
experiment. The [face split bound](../entropy/RESULTS.md) holds the
momentum fixed. Here the closing momentum increment changes, so measure
the distortion of gravity as well as both thermodynamic budgets. Leave
the original rules and the production integrator unchanged.

## One scalar for the entire closing kick

Use the [isolated cloud and its units](../PROTOCOL.md) with the same
opening kinetic kick and conservative Heun update. Let h = Δt/2, m and
p be each cell's integrated mass and momentum just before the closing
kick and g the new direct acceleration. Compute the target C by summing
the signed face work F(ψᵢ−ψⱼ) over all faces, including the periodic
seams, then subtracting the actual opening work. Here F is the net
accepted mass from i to j and ψ is the average of the two endpoint
potentials. The symmetric fixed kernel gives W = −ΔU independently
of who receives that energy.

Give each cell the impulse λ h m g and the exact change in its kinetic
energy. The one positive root of

    A λ² + B λ = C
    A = h² Σ m |g|² / 2
    B = h Σ p · g

sets the **global** work without changing thermal energy in the kick.
Restrict this pilot to A > 0, B ≥ 0, C > 0 and 0 < λ ≤ 2. Fail
on inadmissible or nonfinite data. Never clamp the result, inject
heat or silently substitute another rule. A common multiplier retains
pairwise momentum and torque cancellation for central forces. It also
makes the force nonlocal in the gas flow and can change the infall
rate. The individual face allocations are diagnostic only. This is
neither local energy conservation with gravity nor an exact Newtonian
trajectory when λ differs from one.

Record the unscaled field at each endpoint and λ at every closing
kick. Independently reconstruct the pre-kick momenta from the starting
state, opening kick and net face exchanges. Recompute the work target
and both coefficients. Report the full λ history and the fractional
change in the sum of absolute gravitational impulses

    D = Σ h |λ−1| Σᵢ mᵢ' |gᵢ'| / Σ h Σᵢ (mᵢ |gᵢ| + mᵢ' |gᵢ'|).

Primes refer to the end of each step. This norm avoids cancellation
of opposite forces. Compare the core spin and mass with the unmodified
[kinetic histories](../torque/PROTOCOL.md) at the same clock.

## Cases, limits and order

Use binary64, γ = 5/3, G = μ₀ = 1, ε = 1/16, isolated direct gravity
of all masses, periodic gas on a fixed unit cube, no floor or cooling.
Take both spins and both Bz = 1/8 and zero on 8³ and 16³ through t = 1/8.
Use 32 steps, then 64 with the same build. Check the original kinetic
initial gas and field hashes for every case.

* Require positive pressure and density and the original 10⁻¹⁰ limits
  on the cell, region, work, mass, momentum, magnetic mean and direct
  force checks. Apply the force checks to the **raw** gravity.
* Require absolute errors below 10⁻¹⁰ for λ, ΔK−C, and both stepwise
  and cumulative gas plus potential energy. Require cumulative kick
  heat and kick entropy change below 10⁻¹⁰ in magnitude. Require
  ΔS ≥ −10⁻¹⁰ on **every** full step for S = Σ m log(p/ρ^γ)/(γ−1).
  Require the paired spin reflection checks at 10⁻¹⁰.
* Measure peak density relative to the box mean over all accepted
  frames, core mass, specific Lz, magnetic energy, polar mass exposure
  and the three divergence diagnostics. Report clock and grid changes.
  These two grids cannot establish convergence, escape or a qualified
  collapse. A small energy error cannot qualify an altered force.

Use the locked release with LTO off and 16 codegen units. Require
formatting, strict example Clippy, gas driver tests, independent reader
controls and the [torque comparison](../torque/PROTOCOL.md) before the
first histories. Repeat at 64 steps only after the 32-step checks pass.
Submit ready peers together on REANA, one workflow and one CPU per
case, with Rust, Rayon, OpenMP and BLAS threads set to one. Use 2 GiB
for Rust controls, 1 GiB for Python controls and 6 GiB per history.
Give the solver and reader 1,800 s each. Retain failures, hashes and
workflow names, and keep the three native streams on REANA.

    ./solver --projected SEED SPIN N STEPS --surface record.faces \
        --work work.txt > solver.txt
