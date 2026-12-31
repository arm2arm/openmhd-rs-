# Live opposing-impulse control for the rotating cloud

Registered 30 December 2026 UTC at `4a287192f` for issue #492,
before the first live run. The [opening replay](../RESULTS.md)
found a constructive closing adjustment for all 256 unmodified
parents **only at half reduction among the three choices tested**.
The [closing-only exclusions](../../BOUNDARY.md), earlier
thermodynamic failures, and fine-grid CFL rejection stand. Use
the [projected controls](../../PROTOCOL.md) and their previous
direct, entropy, torque and reflection limits. Retain all failures.

## Scope and stopping conditions

Use the original 8³ material and pressure, spins ± and guide Bz = 1/8
or zero. Evolve each for at most 32 steps of 1/256 through t = 1/8.
Retain binary64, γ = 5/3, G = μ₀ = 1, fixed periodic unit gas cube
and direct isolated reciprocal gravity of all masses at the gas
centroids, ε = 1/16, one rank and one summation lane. Keep the same
two-stage Heun MHD scheme. Match the archived kinetic and projected
runs by initial gas and field hashes. Do not retry at a different
clock or opening fraction. This small pilot cannot qualify a force
law or establish convergence.

Before each Heun step preserve the common normal impulse of each
opposite seam pair and remove half the opposing part as in the
[frozen protocol](../PROTOCOL.md). Recompute all transfers, direct
gravity and signed work. Evaluate D = K₀ + K₁,raw − W using the new
opening and the uncorrected closing momentum predicted from the
pre-kick state. For the [same pair polynomial](../../SEAM.md) require
D > 10⁻¹⁰ and capacity − D > 10⁻¹⁰. Solve x(a − b x) = D on
0 < x ≤ 1 and multiply each maximizing pair reduction by x.
Use kinetic work at both kicks. Never clip x or add heat. Carry
each accepted state forward with the true direct field saved for
the next step.

Stop immediately on invalid data, missing capacity, CFL failure,
nonpositive pressure or density, or failure of a 10⁻¹⁰ step guard
on the root, signed work, joint energy, mass, momentum, kick work
or full-step entropy loss. Use S = Σ m log(p/ρ^γ)/(γ−1). Preserve
the last complete step, diagnostic and failure reason. No extension
is allowed after an independent check fails. The reader reconstructs
both impulses from raw accelerations and masses and the pre-closing
momentum from face transfers. Require the previous cell, region,
force, energy, cumulative kick heat and entropy checks at 10⁻¹⁰,
initial pressure and integrals at 10⁻¹⁴, and spin-reflection checks
at 10⁻¹⁰. Retain the specific-spin budget checks and measure peak
density, core mass, specific Lz, magnetic energy, polar outflow
and all three divergence diagnostics. Measure both kicks' changed
impulse magnitudes divided by the summed raw impulse magnitudes
on the *same* trajectory and the absolute accepted mass transfer
across the gas seam.

## Execution

Require the frozen opening replay and prior 32-step projected
comparison including torque receipts, formatting, strict Clippy for
the gas example, all gas example methods and independent reader
controls. Build locked release with LTO off and 16 codegen units.
Submit ready peers together on REANA, one CPU per case, Rust,
Rayon, OpenMP and BLAS threads one. Use 2 GiB and 240 s per Rust
method, 1 GiB and 120 s per reader method, 6 GiB and 900 s per
coupled history and audit. Keep the workflow names, input/output
digests, step records and native files on REANA. Limit the new
opt-in example to this exact fixture.
