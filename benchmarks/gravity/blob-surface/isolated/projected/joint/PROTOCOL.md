# Vary the opening reduction around one half and project the closing kick

Registered 31 December 2026 UTC for [issue 492](../../../../../ISSUE_492.md)
before the first joint-seam run. The [crossed replay](../stencil/cross/RESULTS.md)
found that replacing the half reduction by the centered opening raised the
minimum closing mismatch on every archived step. Its stated next control is
to vary the opening around one half, recompute the face transfers and compare
the combined opening and closing mismatch. This protocol registers that
control on the 8³ cloud and retains every earlier result and failure.

## Physical fixture and seam rule

Keep the [original isolated cloud](../../../PROTOCOL.md) in binary64 on
fixed cubic Voronoi cells in the periodic unit cube. Use G = μ₀ = 1,
ε = 1/16, γ = 5/3, initial pressure 0.1, the smooth density excess and
differential rotation with both spin signs, and guide Bz = 1/8 or zero.
Use 32 global steps of Δt = 1/256 through t = 1/8, one rank and one
summation lane, with direct isolated spline gravity of all cell centroid
masses. Gas and magnetic faces remain periodic. There is no cooling,
pressure floor, refinement or change of clock.

For each opposite pair i, j normal to an axis, let mᵢ, mⱼ be the cell
masses and gᵢ, gⱼ the direct isolated accelerations. At opening remove the
fraction t of the opposing antisymmetric normal impulse:

    u = Δt (mᵢ gᵢ − mⱼ gⱼ) / 4,

subtracting t u from the first pair impulse and adding it to the second.
This preserves the common pair impulse and every interior component.
t = 0 leaves direct gravity unchanged, t = 1/2 is the earlier half
reduction, and t = 1 removes the opposing component. Require t to be a
finite number in [0, 1].

Keep the true direct field for the next endpoint and for the signed face
work. At closing, let the target be the signed face work minus opening
kinetic work (the work that closing must supply). Use the
[stencil closing projection](../PROTOCOL.md): on the same periodic seam
pairs form the centered potential-gradient target from the endpoint
potential, then find the common positive multiplier of that target whose
projection onto the individually admissible impulse intervals supplies
exactly the target kinetic saving. Require saving and capacity margin
above 10⁻¹⁰, no missing bracket, like-signed raw and desired relative
velocities on movable intervals, and the same independent residuals.
Never clip t or x, add heat or retry a step.

Apply the same energy, entropy, mass, momentum, kick, CFL, positivity,
mean-field and work guards as the [live pilot](../opening/live/PROTOCOL.md).
Stop immediately on any failed guard or closing capacity and retain the
last accepted step. A partial trajectory is not extended or restarted.

## Registered fractions and measurements

Use the nine exact binary fractions t = k/16 for k = 4, 5, ..., 12:
0.25, 0.3125, 0.375, 0.4375, 0.5, 0.5625, 0.625, 0.6875 and 0.75.
Run all four combinations of guide/zero and positive/negative spin on
8³ for each fraction. Do not run 16³ or any other grid in this
registration. A complete history must pass every reader check below.
No ordering, threshold or physical acceptance is imposed on the table.

For each accepted step measure the squared mismatch of the actual opening
and closing seam acceleration against the centered periodic stencil
potential gradient. Using h = Δt/2, cell pair reduced mass μ and seam
pairs only,

    E_open  = Σ μ (h [(a_open,i − a_open,j) − (gᶜ,i − gᶜ,j)])²,
    E_close = Σ μ (h [(a_close,i − a_close,j) − (gᶜ,i − gᶜ,j)])²,
    E       = E_open + E_close.

The opening reference uses the incoming potential and masses; the closing
reference uses the endpoint potential and masses after the accepted face
transfers. Sum E_open, E_close and E for the trajectory. Also report the
raw direct-gravity reference sums and the normalized

    R = sqrt((Σ E_open + Σ E_close) / (Σ E_raw,open + Σ E_raw,close)),

the separate opening and closing normalized ratios, the closing factor
and contacts, impulse change, work, energy and entropy residuals, peak
density ratio, core mass, signed specific Lz, magnetic energy, polar
outward flux, seam mass transfer and all three divergence diagnostics.
Report partial trajectories with their accepted count and stopping
message; do not mix them into the complete fraction comparison.

The independent reader reconstructs the opening shift from t, the closing
projection and common factor, every face transfer, potential and kinetic
work, endpoint direct force and both mismatch sums from the native face
and work streams. Reject a wrong header fraction, opening interval,
projection residual, saving, capacity margin, energy, entropy, momentum,
mass, cell, subvolume, symmetry or initial-state check.

## Execution and controls

Freeze this registration before solver changes and measurement. Require
formatting, strict Clippy for the example, and independent REANA runs of
all existing gas example methods including the two new joint methods,
followed by the existing five reader methods and the new reader checks.
Keep all previous evidence and failures. Build one locked Linux release
with LTO off, 16 codegen units, a release example executable and a
matching release test executable. Each control and each history is its
own workflow. Run ready workflows concurrently with one CPU and one
thread for each of Rust, Rayon, OpenMP, BLAS and MKL. Use 2 GiB and 240 s
per Rust method, 1 GiB and 120 s per reader method, and 6 GiB and 900 s
per history including its independent audit. Retain workflow names,
input and output digests, receipts, compressed reader rows and failures.
