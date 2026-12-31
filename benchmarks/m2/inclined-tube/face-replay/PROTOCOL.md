# Which part of the face change separates the inclined tube from Figure 15?

Registered 30 December 2026 UTC at `7b951a2c2` for
[#9](https://github.com/arm2arm/openmhd-rs-/issues/9), before these
runs. The [weight sweep](../weights/README.md) found no common early
improvement. The [old face budgets](../faces/induction/RESULTS.md)
compared independent runs. Separate the direct change of induction
fluxes and face electromotive terms from changing the magnetic or
material inputs they see later.

## Common calculation

Follow the [same initial condition](../PROTOCOL.md) and
[paired update](../frozen/PROTOCOL.md). Use binary64 in code units,
ρ = p = 1, γ = 5/3, μ₀ = 1, zero guide field, field scale 0.001,
bulk velocity (1,1,2), periodic 1 × 1 × 2 and a stationary cubic
N × N × 2N Voronoi mesh. Use the same topological shared-face curl,
linear upwind potential donor and rectangular two-pass induction
correction with screen weight (1/(2N³))^(2/3). Use global Heun steps
of 1/(64N). No changes to production code, defaults or criteria.

Drift is CartesianDriftHlld. Compact is CompactCellAveragesHlld.
These profiles also differ in their use of bulk transport and pressure
blending. Treat the full face method as the intervention. Use three
pairs with four histories, including the common Drift reference.

1. **Shared**. Run coupled Drift. Evaluate Compact on exactly the
   reference cell averages at both stages, including B. Carry a
   separate A and cleaning scalar, using Compact's own electromotive
   terms and induction targets. Apply the Compact field increment to
   the shadow's previous curl. Never use its five fluid fluxes.
2. **Field**. Keep the same Drift material primitives and auxiliary
   velocity but give Compact the shadow's own curl, including that of
   its predictor. Adjust the magnetic contribution to conserved energy
   and check that recovered gas pressure is unchanged to 1e−12. No
   feedback to gas, clock or geometry.
3. **Coupled**. Evolve Compact with its own gas and field. Repeat its
   magnetic update inside the observer. Require the exact reference
   predictor, accepted fields, potentials and face fluxes throughout.
   Compare the two different methods along the original trajectories
   only through the corresponding snapshots.

Each stage independently reconstructs the integrated induction target
from equal-and-opposite oriented face contributions on the original
sweep. Compare to the cell rate target within 1e−11 of field scale.
Measure the prior, finite-volume target, raw-potential curl and final
curl magnetic energy and absolute axial ratio. For each observable
sum accepted target minus prior, and final minus target, keeping
predictors out of both sums. The absolute-value axial diagnostic is
nonlinear. Its scalar differences have no conservation interpretation.
Record the norms of the field changes even where signed sums cancel.

## Order and checks

Use one verified release test binary across all Rust cases on REANA.
Run every independent control and trajectory in its own workflow.
Submit ready jobs concurrently. Use one harness and ancillary library
thread. First use one CPU and 3 GiB per control. Require identity on
both profiles, exact shared opening inputs with different fluxes,
the same opening Compact flux across the three pairs, agreement on
the first predictor and detection of a changed induction exchange.

Then run all three pairs at N = 16 and 32 through t = 1/16. Use
four Rayon workers, four CPUs and 6 GiB at N = 16 or 16 GiB at N = 32.
After the N = 16 short checks, run the three N = 16 pairs through
one crossing. Save the short prefix and each quarter crossing.
Require identical prefixes, matching Drift histories, common seed,
no face reconstruction fallback, positive reference states, no clock
violations, zero geometric change, deviation from initial conserved
totals below 1e−10 using the [usual scales](../PROTOCOL.md), mean
field norm below 1e−9 of field scale and solve residual ≤ 1e−9.
Require each cumulative budget to close to 1e−10 in normalized units.

Use the [previous metrics](../weights/PROTOCOL.md), including vector
translation error and three independent divergence estimates. Compare
the change in both absolute errors versus Drift on the two short grids,
then score ten distinct printed values per history. Omit clipped
values. Check against the archived Drift reference and report differences
from the older iterative Compact run on the overlap. These are
diagnostics of OpenMHD-RS. They do not measure the authors' internal
algorithm or define a qualification limit.
