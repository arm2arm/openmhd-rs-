# Does removing smooth strain preserve the Mach-two shocks?

Registered 27 December 2026 UTC for the C2 gas shock. The
[original collision](../RESULTS.md) recovers both front speeds.
Its pressure also heats a region under spatially uniform compression.
Test a pressure that removes the compression common to three adjacent
layers. This can also reduce damping inside a broad shock. Compare the
fronts, the residual oscillations and the heat with the exact solution
and with the archived local law. Leave that law and its defaults intact.

## Pressure and heating

Keep the [periodic initial conditions, units, analytic solution, pressure
secant and integrator](../PROTOCOL.md). Use binary64, γ = 5/3 and no
gravity, expansion, particles, magnetic field or remapping. For each
trial midpoint drift D, write h₀ and h₁ for the starting and ending
widths of one layer, m for its mass and I₀ for its initial thermal energy.
Use periodic neighbours in material label order. Define

    h̄ᵢ = (h₀ᵢ + h₁ᵢ)/2
    cᵢ = max(0, (h₀ᵢ − h₁ᵢ)/D) / h̄ᵢ
    bᵢ = min(cᵢ₋₁, cᵢ, cᵢ₊₁)
    wᵢ = h̄ᵢ (cᵢ − bᵢ)
    Qᵢ = mᵢ wᵢ²/h̄ᵢ .

For a common fractional change in width all three c values agree.
The central layer then produces no dissipative heat, even with
unequal masses and widths. If either neighbour expands or rests,
the central layer retains its original Q. In exact arithmetic
0 ≤ Q ≤ Qlocal on the *same* widths. This does not order the heat
of two evolving trajectories.

With r = (h₁/h₀)^(1−γ), use the original pressure secant plus
2rQ/(1+r) on both bounding nodes and for thermal work. Retain the
reported heat H = Q(h₀−h₁) and the excess over the closing adiabat
2rH/(1+r). Recompute the full stencil at every Picard evaluation and
on the accepted drift. No switch of law, floor, time-step change
or extra iterations on failure.

## Controls and measurements

Require the [original engineering checks](../PROTOCOL.md#engineering-decision-and-physical-measurements)
without changes. Independently recover the pressure, impulse, work,
entropy and heat on all 33 stored pairs. Check zero affine heating,
isolated compression, cyclic shifts, reversal of labels, boosts,
invalid widths, nonnegative heating and the bound on Q. Require
the native header `STRAIN_COLLISION_V1`, both output digests and
the complete grid and clock inventory. Replay the original six cases
and compare to the saved decision before launching the new ones.

At time 1/8 report both front speeds and displacements, all three L1
errors, mass-weighted log K change relative to the exact
½ log[(19/4)/(16/7)^(5/3)], and the original two-sided jump records.
Measure pressure extrema and total variation of the cell pressures
on consecutive layers with midpoints in [5/16,11/16]. The exact
piecewise constant pressure has total variation 2(57/20−3/5) there.
Report the maximum absolute mean layer velocity and pressure range
in the inner [7/16,9/16] plateau. Use the same masks for both laws.
Check the direction of change under grid and clock doubling. These
are measurements without new numerical acceptance thresholds.

Use one locked offline Linux release with 16 codegen units, LTO off,
formatting and strict Clippy. Run all material Rust tests and each
Balance, Front, Collision and new strain reader method as separate
REANA workflows. Use one CPU and thread, including BLAS, OpenMP and
Rayon, with 1 GiB for Python and 2 GiB for Rust. After all controls
pass submit all six independent workflows together, using the original
N = 64, 128, 256 and RATE = 16, 32.

    timeout 1800 ./solver strain-collision N RATE

Keep any partial histories and failures. Require the complete
engineering replay and review the physical differences before any
live expanding-sheet trial. The collision alone cannot qualify the
cosmological shock or establish less pre-fold heating.
