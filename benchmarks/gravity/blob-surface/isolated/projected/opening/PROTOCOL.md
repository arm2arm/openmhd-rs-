# Opening impulse and actual transport across the periodic gas boundary

30 December 2026 UTC, registered at `6b96791ce` for issue #492 before
intervening on any state. The [closing-only bound](../BOUNDARY.md)
excludes the restricted correction on 204 of 256 steps. Preserve those
failures. The archive has both face rates but lacks A and the cleaning
scalar needed to repeat reconstruction after changing momentum.

## One-step interventions

Use the [original face histories](../../PROTOCOL.md) at 8³ and 16³,
both spin signs, guide 1/8 and zero. Keep the 32 fixed steps of 1/256,
γ = 5/3, G = 1, unit periodic gas cube, isolated gravity with the same
direct spline kernel (ε = 1/16), binary64 and one summation lane.
Regenerate the unchanged face trajectory with native checkpoints just
before the opening kicks. Require **all three archived SHA-256 values**
(solver log, face stream, work stream) for that case before using its
checkpoints. Run the prior capacity reader first. Require formatting,
strict Clippy for the example and independent REANA controls of the
new pair and transport arithmetic, original face work and gravity.

On every saved state measure the unchanged kick and reduce the opening
antisymmetric normal impulse of each opposite pair by 1/2 or 1. For
cells i, j across a seam set u = Δt (mᵢ gᵢ − mⱼ gⱼ)/4 in that component.
Subtract t u from the first and add it to the second. Preserve the
common impulse, linear and angular momentum, and every core kick.
Keep kinetic work at opening. Recompute the actual two-stage Heun
fluxes, endpoint gravity and raw kinetic closing kick independently
from each restored state. Never feed an altered state into a later step.
Both perturbations and the unchanged run form one coupled measurement
per trajectory. This probes a different class from closing-only work.

## Work and transport measurements

Compute D = K₀ + K₁ − W from both kinetic increments and the accepted
signed face work. Reapply the [original exact closing capacity](../SEAM.md)
to the new post-kick state with the same 10⁻¹⁰ guard. Keep negative D
separate as an overshoot. Treat |D| ≤ 10⁻¹⁰ as unresolved. Record
margins and constructive errors. Require the original D, capacity and
verdict on every unperturbed step. Check positive density and pressure,
mass transport cell by cell, potential and face work, reciprocal
correction and closing capacity witnesses to 10⁻¹⁰ in code units.

For changed mass transfer δF = F_trial − F_raw on an oriented i → j,
measure Σ|δF| and its signed contribution
δF (χᵢ − χⱼ), χ = (φ_end,trial + φ_end,raw)/2. This equals the change
in potential release when summed, since the kernel is symmetric and
the two branches start with identical masses. Separate faces crossing
the box seam, the next inward faces normal to the same axis on either
side, and all other faces. Do not equate transport through the periodic
seam with escape. Report all rows, including any sensitivity to the
sign of rotation. The frozen states do not constitute a corrected
trajectory, an entropy guarantee, or a recommendation to change gravity.

Run each synthetic method separately on REANA with one CPU, one Rayon
and Rust test thread, single-threaded BLAS and OpenMP and 2 GiB. After
these pass start all eight independent coupled cases concurrently,
each with one CPU, one worker and 6 GiB, and at most 900 s per case.
Keep the recorded energy, heat, entropy, collapse and CFL failures.
No production change or long run is authorized by this diagnostic.
