# Coupled S20 trial on a frozen periodic trajectory

`PeriodicMhd3::event_branch` builds a private trajectory from the full accepted MHD state. It retains the initial conservation scales, auxiliary origin, gauge offset, owner IDs and velocities. The branch follows a dyadic clock and includes each compulsory interior stage. A failed step leaves the branch at the previous knot. The smooth solver continues to require its existing proof of unchanged topology.

Every generator coordinate at a stage comes from the original macro lift, using a rounded velocity–elapsed-time product followed by a rounded addition. Periodic wrapping must reproduce that lift exactly when the returned binary64 primary coordinate and its integer winding are interpreted as dyadic numbers. An unrepresentable recenter, winding overflow, or change to the initial cloud rejects the trial.

The Euler stage, screened potential increments, Heun update and primitive recovery use the same numerical operators as the smooth solver. At a face birth or death, both stages use the union of canonical face keys, including the relative image. A missing endpoint contributes zero sampled area and zero sampled physical rate. The two real owners still contribute their material states to the swept-volume correction. The corrector integrates the line through the two physical rates over the complete clock interval. How much of that interval falls inside the certified lifetime is a separate measured error.

## Reproducing a branch

Pass `--branch LEVEL STEPS witness` before the usual arguments to `m2c-event-initial`. `STEPS` is a positive prefix length or `full`. The `uniform` control uses the same uniform level without inserting the witness. Each invocation starts from the [same integrated initial state](INITIAL.md). The clock selector checks the actual materialized cloud against both owners of the D–E face. The numerical Riemann stages then report whether that face is actually present.

After the initial cell table, the executable writes:

- `BRANCH` and `REJECTED_CLOCK` for the candidate's chosen tick, root brackets, branch length and rejected clock samples.
- `INTERVAL` for the exact tick endpoints, old and new geometry epochs, rounded elapsed and absolute times, numerical duration and trapezoid weight.
- `STAGE` for the actual predictor and corrector solve residual, GCL residual, positivity extrema, mean field, auxiliary origin and gauge offset.
- `CELL` for each persistent owner, its endpoint generator, winding, centroid offset and volume. Both stage states include conserved gas components, potential, cleaning scalar and recovered field. Each includes its finite-volume induction target and three magnetic-energy transfers.
- `FACE` for each canonical owner/image key. It retains both areas, both raw swept volumes and corrections, old and predictor physical rates, both GCL exchanges and the actual predictor and final corrected exchanges.
- `COVERAGE` for the last advanced tick, count of physical D–E stage samples, samples at the selected witness, and whether the full branch finished.

The first physical run advances one interval of the shortest-lifetime case. It requires the exact 69-cell initial state and its checked output, then a passing new build and each independently executed regression. A second calibration extends through the first compulsory witness when feasible. A prefix has no full-macro convergence verdict. Adoption requires all prescribed resolutions, the independent birth/death and flux references, fixed-scale interbranch comparisons, and the other [M2c gates](../../../docs/ROADMAP.md).

The [independent replay](review_coupled_branch.py) checks the original initial-state bytes and reconstructs both updates from the signed face contributions. It compares the reported cloud to the rounded macro trajectory, checks the two contact roots against the exact circumsphere, and measures the D–E triangle against all 69 generators. The replay checks volumes, finite-volume induction targets, gas conservation, mean field, pressure and magnetic-energy changes at both stages. [Sensitivity controls](check_coupled_branch_sensitivity.py) edit one word or count in the first actual interval and require the corresponding check to reject it.

The optional `contact-refined` branch uses the [contact-local time grid](EXCHANGE.md#contact-local-time-refinement). Every inserted knot advances the gas, vector potential and face exchanges with the same predictor and corrector as an ordinary knot. Its branch header carries clock mode 2. Uniform and single-witness runs retain modes 0 and 1.

## Comparing consecutive refinement levels

The [branch comparison](compare_coupled_branches.py) reads the original native streams and their separate positive reviews. The branches must start from identical initial-state bytes, use adjacent refinement levels on the same prescribed path and finish at the same clock tick. Each fine time bin must lie inside its coarse time bin. The reducer compares every canonical face, keeping separate images of an owner pair. A face missing from one bin has zero sampled rate there.

For each gas and induction component, the reducer integrates the line through the old and predictor rates. It integrates its absolute value through any zero crossing. Both integrals are weighted by the actual Heun step. Their exact-tag counterparts and a bound on the clock-rounding contribution are reported separately. Differences enter the sum in magnitude for each face and bin. The geometric conservation correction has its own comparison, apportioned by interval duration. All normalizations use the original unit-box scales.

At the common endpoint the reducer compares the five extensive gas components and the three components and magnitude of the cell-average magnetic field. It retains the volume-weighted field norm and the largest cell error. Rational zero-crossing integrals are accumulated using outward bounds on a fixed 160-bit fractional grid. The registered pair threshold is `1e-4`, including the clock bound for physical exchange. The D–E coverage record gives the fraction of the certified lifetime spanned by distinct interior knots and the largest unsampled gap. A matched prefix is a calibration. The full three-level decision also requires both comparisons, actual event exposure against the independent references, and the other coupled gates. [Refinement and acceptance criteria](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#7-acceptance-independent-exchange-references-and-transactions) · [Analytic comparison controls](test_coupled_refinement.py)

## Inspecting a rejected clock stage

The S20 driver accepts `--inspect-tick TICK` followed by the original material words, macrostep duration and motion catalog. It reconstructs the endpoint from the original accepted generators. The output records each generator position and winding, then every canonical face with its periodic image, area, normal, centroid offset, covariance and ordered vertices. Floating-point values use their exact binary64 words. Each `CHECK` row records a completed operator construction. A rejection identifies the operator and tick in stderr. The inspection keeps the initial gas state fixed.
