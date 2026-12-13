# Work at comparable accuracy

Use the verified 16³ fixed and rigid-rest [t = 1/8 histories](README.md#measured-duration-at-fixed-spatial-resolution).
The minimum recorded CFL limits on the 8,192-step references were
0.0011489 and 0.0012187, respectively. A shared step of 1/1024 fits
both with a one-eighth reserve. On the same frozen source `0de1662a25`
run each chart at 128, 256 and 512 equal steps in both global and
single-bin modes. Use one REANA workflow per trajectory, four cores,
5 GiB and the original driver, initial state and divergence operators.

Require each pair to have matching full endpoint digests. Apply the
same clock, positivity, budget, projection and event rules as the
short tests. Require limited-face RMS ≤ 0.1 and relative errors below
0.005 in density, pressure, velocity and B against each chart's existing
8,192-step reference. Stop before any optimization if these checks fail.
Do not use the cost of the deliberately overresolved reference as a
speed comparison.

For each chart identify the least expensive tested synchronized run
whose four errors are each no larger than their respective mixed-clock
values. Use the actual face solves and projection counts of the
equivalent one-bin path as the work comparison, and record its cell
commits. A savings claim requires fewer Riemann solves and no more
projections on **both** charts. Preserve the opposite outcome. Report
the internal solver seconds separately. Times come from different
containers and are not a controlled scaling test.
