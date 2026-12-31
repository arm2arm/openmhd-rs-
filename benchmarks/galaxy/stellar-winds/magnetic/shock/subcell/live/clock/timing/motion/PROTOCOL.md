# Does including actual face motion improve the crossing estimate?

Freeze the [stationary comparison](../README.md) at `d5da409f8`.
Replay the same six quiet histories at Courant 0.30 without
feedback. Require all previous records through ok, including the
stationary changes, clock and restarts, to match exactly. Retain
all old limits and failures. No changes to the evolved gas or
magnetic operators.

## One moving geometry diagnostic

Visit a shared face once if it touches a measured label, persists
between the endpoint meshes, has local support and either intersects
an inferred shock at an endpoint or switches phase during the step.
Use the opening Area or Margin fit and transport its two shocks.
Predict entry, centre and exit times by linear interpolation of
the minimum, centroid and maximum signed distances at both ends.
Keep distinct roots inside the step. At each quadrature time
rebuild the **actual** Voronoi face from the native periodic
generator motion and neighbouring bisectors. Recompute the area,
normal, first moments, clipped pieces and normal face speed at
each patch. Check the closing generator positions, both endpoint
faces, partition, ownership reversal and global transfer to 10⁻¹⁰
in the existing units. Count excluded, transient and supported
faces. Use zero change on excluded faces.

Compare two-point Gauss quadrature over the whole step with the
same rule on each predicted subinterval. Integrate the difference
of the local gas ALE flux from a uniform postshock state on the
same face. Subtract the endpoint trapezoid of that difference and
scatter opposite increments. This retains the native uniform
transport and donor sweep. For each rule report total integration
errors, and the density, pressure and log entropy of a single
cumulative endpoint projection as [before](../PROTOCOL.md).
Keep the same 20% and 0.005 entropy comparisons against the
unchanged tracked endpoint on each tile. Show the previous
stationary face results separately. Require positive projections
and report all increases and invalid states.

Measure mechanical work as the integral of p times outward
normal face speed. Add the same pressure-contrast quadrature
change to the local unmodified trapezoid. Compare accumulated
absolute face errors with the known pressure on the same moving
faces sampled by 32 equally spaced midpoint panels. Report the
16-panel comparison too and any ranking reversals. These two
work references are diagnostics, unaffiliated with the predictor.
They do not supply a true time integral.

## Execution

Require the archived stationary replays. Use six new independent
controls on REANA. Repeat shared-frame and oblique tests, check
a translating face and its pressure work, verify reconstructed
faces against a rebuilt mesh, and require read-only restart checks
for Area and Margin. Stop if a necessary control fails. Only
after verification submit the six short replays. Use concurrent
individual workflows, four CPUs, 4 GiB, four Rayon workers and
one thread each for BLAS, OpenMP and Rust tests. No long run.
