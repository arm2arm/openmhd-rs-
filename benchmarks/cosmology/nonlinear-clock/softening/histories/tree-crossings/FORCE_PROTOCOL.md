# Which change moved the three midpoint clocks?

30 December 2026 UTC, after the six continuous trajectories and before
any new force evaluations. This is a supplemental diagnostic for #66.
It has no qualification criterion and adds no evolution.

The second companions revealed that direct and delayed θ = 0.30 have
the same 25 held IDs, but differ in their **ordinary** proposals for
4416, 31493 and 215643. Two shifts cancel in the population counts.
Use the complete particle sets from the verified direct and θ = 0.30
midpoints in [the initial comparison](PROTOCOL.md). Recompute forces
on both catalogues with both force models, four independent simultaneous
REANA workflows. Keep the same solver binary and all numerical settings.
Use `--initial-forces` with zero mesh shift, eight CPUs and workers,
one BLAS and OpenMP thread, 20 GiB and a 900 second solver limit.

Require identical reconstructed native hashes, IDs, masses, positions,
finite forces and both matched full bin vectors equal to the proposals
in their original second companions. Compute the dyadic limit for all
particles at the registered second interval from each force norm.
Report every bin change for both crossed catalogues, plus distances to
the decision boundary and the force vectors for the three observed
changes. If the bin follows the force model on both point sets, the
force evaluation suffices. If it follows the catalogue on both models,
the trajectory displacement suffices. Report any ambiguous combinations.
These inferences are limited to the synchronized force and these inputs.
