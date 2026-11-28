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
