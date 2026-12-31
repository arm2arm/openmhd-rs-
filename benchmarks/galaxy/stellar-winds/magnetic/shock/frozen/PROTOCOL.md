# A passive tracer, one opening impulse and local heat

Registered 30 December 2026 UTC on `a5594d1b3`, following the
[stage results](../stages/README.md). Keep the failed [ladder](../README.md),
its six earlier replay differences, all limits and all production defaults.
This is a short test of the carried-field model. All changes to the
experiment inside the solver must be test-only.

## Matched trials

Use the [previous fixtures](../stages/PROTOCOL.md) without retuning. In
dimensionless binary64, γ = 5/3, μ₀ = 1, use the moving periodic Voronoi
mesh, two-ring quadratic potential fits, Courant number 0.30 and original
gas fluxes. Keep each trajectory's normal step selection to 0.6 (collision)
or 0.2 (sheet). At the first completed outer step on or after each target
freeze both gas and carried-field restart bytes. Never shorten a step to
hit a target. Stop after the replay of the second checkpoint.

| Case | N (nominal spacing 6/N for collisions) | Targets |
| --- | --- | --- |
| Heated, width 6 | 96, 192 | 0.32, 0.45 |
| Force alone, width 6 | 192 | 0.32, 0.45 |
| Heated, width 9 with 3N/2 axial cells | 192 | 0.32, 0.45 |
| Heated, periodic smooth moving sheet | 12³ | 0.10, 0.15 |

Reproduce each prefix independently in **two** REANA workflows. The full
branch includes both magnetic impulses. The skip branch suppresses only
the opening impulse of the **first** gas substep of each restored state,
after choosing dt and before rebuilding the gas predictor. Compare the
transport endpoints before the closing impulse. Discard the modified
branch after each replay. Both second checkpoints come from the original
unobserved trajectory. Require matching restart SHA-256 digests, times,
dt, selected indices, starting volumes and fields across branches. Require
the full replay to preserve both restart streams byte for byte after the
whole outer step. Require no retries in the instrumented interval.

Run independent REANA controls of the shock jump, original energy and
entropy bounds, and a short bitwise replay with tracer in a heated sheet.
After these pass on one verified binary submit all ten profiles together,
one workflow each. Give each four CPUs, four Rayon workers, 4 GiB, one
process, one test thread and serial BLAS/OpenMP.

## Separate transport from stretching

On every cell seed the gas mass tracer in the unused metal slot with the
specific quantity F = Bz/(0.8ρ), plus a uniform positive offset to accommodate
the limiter near reversals. Undo this offset after the transport and clear
the slot before leaving the observed substep. Keep cells with starting
centroid distance < 0.3st from the midplane for shock speed s and substep
start t, or all cells for the sheet. Use identical beginning-volume weights
for every comparison. Record F₀, F₁, transported tracer C₁, and

- magnetic change F₁ − F₀ and tracer change C₁ − F₀,
- gap G = F₁ − C₁,
- stretching S = dt/2 times the sum of B · ∇v_z / (0.8ρ) at the two
  transport endpoints using the unlimited checked velocity gradient,
- residual R = G − S and paired change in F₁ and R from skip to full.

Report signed means, mean absolute cell values and RMS. For shocks also
compare the change of mean |F − 1|. The ideal divergence-free material
identity motivates S. This quadrature on moving cells is approximate.
A residual includes tracer reconstruction, geometry, fitting, time
integration and deviations from ideal transport. A difference between
branches is sensitivity to this one impulse, including the consequent
changes of predictor, cell motion and gradients.

## Thermal error on the same cells

Only on the full heated replay, after booking both exchanges, take the
raw account deficit (account minus fitted magnetic energy) per cell.
Recompute the two mass-sharing passes. Record actual gas energy change
and deferred energy change separately. Also apply the same heating cap
to a copy of each selected cell with the raw deficit alone. Compare
volume means of signed and absolute specific heat, and changes of local
absolute errors before settlement, with raw local payment and with
actual distributed payment. Use the [stage references](../stages/PROTOCOL.md)
for entropy proxy K, gas pressure and total pressure. Only K has an
invariant reference for the sheet. A hypothetical local payment here
does not measure an evolved no-spread solution.

## Integrity checks

Require finite rows, positive states, successful gradients and fits,
no linear fallback, and complete receipts. Apply 10⁻¹⁰ to tracer drift
and total redistribution error divided by total mass and to maximum
per-cell disagreement between spread and paid plus deferred per unit
mass. Keep the earlier 10⁻¹⁰ mass, normalized momentum and heated energy
budgets for the ordinary trajectory at both replay endpoints. Record
force-only energy drift and both [independent divergence measures](../PROTOCOL.md).
No numerical pass criterion is added for the size of the effects.
