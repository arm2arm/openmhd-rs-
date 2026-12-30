# Does the face mean or jump change the inclined tube?

Preregistered on 30 December 2026 UTC at `7cd7f603b` before these
experiments on [#9](https://github.com/arm2arm/openmhd-rs-/issues/9).
The [previous comparison](../face-replay/README.md) changed the entire
face method. Isolate the magnetic traces at the Riemann solve. In
particular, distinguish the effect of replacing the two-sided mean
from that of replacing the jump.

Use the [paired face experiment](../face-replay/PROTOCOL.md) with
the same binary64, γ = 5/3 stationary periodic 1 × 1 × 2 cubic mesh,
N × N × 2N cells, unit density and pressure, field scale 0.001, zero
guide field, bulk flow (1,1,2), step 1/(64 N), Heun stages, shared-face
curl, linear upwind potential donor and two-pass rectangular correction.
Use the same Drift reference gas, magnetic solution, auxiliary fields,
clock and mesh in each pair and require their archived history hashes.
The second history advances its own potential, scalar and curl through
both stages. No fluid flux from the replay enters the reference.

At each face recompute Drift's material traces on the **reference**
cell averages. Keep those primitive densities, velocities and pressures.
Reconstruct B on the **replay** cell field with the same Cartesian line
and Compact fits already evaluated by Drift. For M = (L + R)/2 and
D = (R − L)/2, the two states are M − D and M + D. Compare

* Drift, with its original line traces throughout.
* Mean, with Compact M and line D.
* Jump, with line M and Compact D.
* Both, using the original Compact magnetic pair directly.

Do not change the Riemann solver, its normal-field completion, face speed,
bulk-transport rule or pressure blend. Fail if a replay face uses a drift
speed shift, guide or cold switch, trace flattening, pressure blend or
reconstruction fallback. The standard HLLD admissibility checks stay
active. Verify reconstruction and rejection on synthetic traces and
require a line-only replay to recover Drift exactly. Check that the
opening interventions change the induction exchange. Run the prior
Drift and Compact identities and corrupted-exchange control again.

Submit each independent test and simulation as a separate REANA
workflow, concurrently when ready. Use one release test binary,
one harness and ancillary library thread. First run controls at one
CPU and 3 GiB apiece. Then run all three replay pairs at N = 16 and
32 through t = 1/16 at four CPUs and Rayon threads per case with
6 and 16 GiB respectively. Keep the [face replay checks](../face-replay/PROTOCOL.md#order-and-checks)
on material, clock, steps, conservation, geometry, curl solve,
integrated target, mean field and both accepted budgets. Retain the
translation and three independent divergence diagnostics. Run any
new reader checks separately on one CPU and 3 GiB.

Compare both absolute gaps to the [printed fixed curves](../figure-15/README.md)
at the final common time, using the same unclipped readings and
intervals. Report all four histories, the difference between Both
and the earlier Field replay, and the interaction Both − Mean − Jump
+ Drift separately for each observable. Identify whether either
mixed choice reduces both absolute errors versus Drift on both grids.
Retain negative comparisons. This short synthetic diagnostic changes
no production method, acceptance threshold or physical claim.
