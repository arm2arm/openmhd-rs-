# Which operation changes the central errors?

Registered 30 December 2026 UTC at parent `6c78e7344`, before the new runs.
This follows the [earlier collision](../README.md). Its failed convergence
and six historical replay discrepancies stand. Test-only observers will
read the actual substeps of the carried-field model. Keep the evolution,
default settings, gas Riemann solver and all existing limits.

## Cases and controls

Use the [previous fixture](../PROTOCOL.md) with its moving, centroid-steered
Voronoi cells, repeated jittered 8³ tile, dimensionless binary64 gas with
γ = 5/3 and μ₀ = 1, two-ring quadratic potential fits and Courant factor
0.30. For N = 96 and 192 use both lengths 6 and 9 at spacing 6/N, with
force alone and with heat, to t = 0.6. Stop at 192. This tests where the
central errors first grow within the previous ladder. It cannot certify
the finer cases. For the smooth control use the original periodic unit
sheet at 12³ and 24³ to t = 0.2 with each model. It starts at rest with
ρ = p = 1 and Bz = 0.8 cos(2πx), using the sine potential. The magnetic
pressure gradient drives motion. The sheet is not a static equilibrium.

First run separate REANA controls of the shock-frame jump, the original
energy and entropy bounds on the sheet, and bitwise equality of a short
heated evolution with and without observation. Only after these pass
submit all twelve independent cases concurrently, each in its own
workflow, on the same verified executable. Four CPUs, four Rayon workers,
4 GiB, one process, one harness thread and serial BLAS/OpenMP per case.

## Paired observations

For each accepted gas substep beginning at or after one quarter of the
end time T, select the cells with centroid distance < 0.3st from the
midplane at its beginning, where s is the original exact shock speed.
Use all cells in the sheet. Hold the indices and normalized beginning
volumes fixed through that substep. There are no splits, merges or
reorderings within a gas substep. Discard rejected attempts. Sample again
on the new mesh at the next beginning. Group by start time in
[T/4,T/2), [T/2,3T/4) and [3T/4,T]. Do not clip the trajectory. The
last bin diagnoses the late rise. Retain all three to show the onset.

Record the input, opening magnetic kick, joint gas and potential
transport (including the existing gravity correction), closing magnetic
kick and heat settlement. The two kicks do work on the gas. Settlement
is a no-op in the force control. Transport follows the first kick, so
a pressure error appearing there need not originate in gas transport
alone. We do not infer a cause solely from the stage at which it shows up.

Use the shock compression r, pressure P and b = 0.8. For each stage
measure signed mean, mean absolute value and RMS of the following
dimensionless quantities, plus mean absolute cell change from the
preceding stage. With K = p/ρ^γ and Pt = p + |B|²/2 the variables are

| Variable | Collision | Smooth sheet |
| --- | --- | --- |
| Flux per mass | Bz/(bρ) − 1 | Bz/(bρ) |
| Total pressure | Pt/(P + (br)²/2) − 1 | Pt/(1 + b²/4) − 1 |
| Entropy proxy | K/(P/r^γ) − 1 | K − 1 |
| Gas pressure | p/P − 1 | p − 1 |
| Field | Bz/(br) − 1 | Bz/b |

Only K has a uniform invariant reference in the moving sheet. The
other sheet quantities measure variations about the stated scales.
Record signed and absolute magnetic work per mass on both kicks, from
the per-cell work array, and the changes in energy per mass at settlement,
including and separating deferred energy. Also retain global cumulative
work before and after each kick. Work on the gas is positive.

For every operation sum the paired change in the volume mean of
absolute error over substeps in each bin. Positive means growth.
Separately sum mean absolute per-cell changes to expose cancellation.
Close the interval by reporting the difference between adjacent
cohorts, including changes in membership, weights and outer gravity
kicks. Only the full difference including this residual equals the
change between the first and last samples. Compare transport with
settlement, the two force cases and the smooth sheet. No new numerical
pass limit is placed on those descriptive comparisons.

## Checks fixed before measurement

- Require identical pre-heating serialized gas and magnetic seed digests
  for each pair, finite measurements, positive mass, density and pressure,
  complete ordered samples in all three bins, no failed fits and no
  fallback to a linear fit.
- Require the kick energy change to agree with the reported per-cell
  work and the sum of both work arrays to agree with the change in global
  work within 10⁻¹⁰ in these units. Require no settlement change without
  heat and no change of the field per mass at settlement. Do not equate
  absence of an immediate thermal response at a kick with absence of
  later effects of its velocity change.
- Use the previous 10⁻¹⁰ relative mass, normalized momentum and heated
  total-energy budgets at the endpoint. Record the energy defect without
  heat, the two [independent divergence measures](../PROTOCOL.md),
  the sheet entropy error and the original inner 60% shock biases.
  Compare all available matching shock endpoints to the previous
  [measured rows](../rows/) within 0.00005 per component. Report any
  discrepancy separately from workflow completion. There are no previous
  force-only rows in the longer box.
