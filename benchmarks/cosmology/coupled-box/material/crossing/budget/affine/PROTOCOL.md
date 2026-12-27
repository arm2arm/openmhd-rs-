# Thermal work on the same recorded material paths

Registered on 27 December 2026 UTC, before reducing the three complete
[expanding sheets](../RESULTS.md). Use 64 layers with 384 steps, then
128 layers with 384 and 768 steps. Preserve their original acceptance
decisions. Use the same comoving variables, γ = 5/3, initial entropy K₀,
periodic boundaries and drift factor D as in the
[material equations](../../../PROTOCOL.md). No new trajectory is evolved.

## Pressure work along an affine drift

Write α = γ − 1, h for the layer width, m for its conserved mass, I
for its integrated thermal energy and K = α I h^α / m^γ. A recorded
drift takes h₀ to h₁. Hold the two endpoint positions fixed. The
compression speed u = max(0, (h₀ − h₁)/D) is constant along this path.
In the limit of subdividing the drift, the existing quadratic stress
gives dI/dh = −(αI + m u²)/h. Integration gives

    z = log(h₀/h₁)
    I₁* = exp(αz) I₀ + m u² expm1(αz)/α
    ΔK* = u² [(h₀/m)^α − (h₁/m)^α] .

The [accepted update](../../../../../../../crates/cosmology/examples/sheet_force/material/step.rs)
instead adds 2rH/(1+r) to rI₀, where r = exp(αz) and
H = 2m u²(h₀−h₁)/(h₀+h₁). For positive compression the ratio of
accepted to exact heat on this path is

    2α tanh(z/2)/sinh(αz) = 1 − 17 z²/108 + O(z⁴).

It is less than one for z > 0. Both sources vanish on expansion.
Check the recorded increment against the independently evaluated
formula within 10⁻¹⁰ in units of the larger of K₀ and the current K.
Retain all corrections by material label, starting with zero. At each
boundary add the cumulative difference of the two sources to the
recorded K. Recompute pressure at fixed density. Keep the recorded
momenta, positions, force paths, detector face, flank indices and
[ideal-jump tests](../../jump/PROTOCOL.md). Repeat the
[fixed physical intervals](../../refine/WIDTHS.md) with both definitions
of averaged K. Report the two verdicts side by side, including changes
in the lower-bound entropy gap where both values are defined. A
changed verdict on these imposed paths cannot qualify the shock.

## Time sampling, spatial averaging and response of the trajectories

On the 128/768 path, form each 64-layer parent from its two children.
For each common step measure ΔK* four ways. Retain the children or
sum their masses and widths before measuring the source. Retain the
two actual drifts or replace them with one chord using their summed D.
Mass-average children after evaluating each source. Compare through
the last common pre-fold boundary (0 to 196), over 196 to 197, from
197 to 384, and separately from 288 to 384. Report mass-weighted
mean ΔK in units of K₀ and retain the interaction. For an affine
motion at constant compression speed, subdivision in D must leave
the exact source unchanged. Under a proportional spatial split
with mass and width fractions f and 1−f, the source becomes
[f³+(1−f)³] times that of the parent.

Compare the exact source on the 128/384 trajectory with the
128/768 chord at matching resolution, and the 64/384 source with
the merged chord. These residuals include the change of trajectory,
including gravity. Separate the pressure quadrature contribution
to the recorded change. Require this accounting to close within
10⁻¹⁰ times the larger of unity and the absolute dimensionless
sources. A future coupled change must use the same stress for
both the nodal impulse and thermal work.

Run each independent algebra control on REANA with one CPU, one
thread and 1 GiB. Replay the existing authenticated records only
after those checks pass. No tolerance or previous decision changes.
