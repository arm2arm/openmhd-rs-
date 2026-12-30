# Does a locally tracked shock reduce the evolved entropy error?

Freeze the [joint controls](../PROTOCOL.md) and screened results at
`f35ded333`. Only Area and Margin passed both pooled screens on
all six tiles. Do not evolve Balanced, Mixed or the true-cut
diagnostic. No threshold or production option changes.

Use the [original planar protocol](../../planar/PROTOCOL.md) for all
twelve short evolutions. Start from exactly the six archived
centroid-initialized restarts, preserving the seeds, offsets, gas
properties, global settings, adaptive clock and nominal spacing.
At each old and new evaluation visit **all** gas faces. Use the
same detector, local support, front estimator, piecewise gas
states, tracer treatment, HLLC and patch centroid frame as in the
[fixed-trajectory comparison](../METHOD.md). Unsupported faces
keep their native fluxes. Deposit each shared face row once with
opposite signs. Leave face sweep, slope preparation, prediction,
mesh motion and all other state updates unchanged. Use only the
solver inputs in that treatment. The analytic surface, central
labels and known shock speed are reserved for measurement and
the existing termination condition.

Compare each candidate directly with its original baseline at
the first accepted gas endpoint past two shock spacings. Require
a reduction of at least 20% in mean absolute log entropy error
on the nearest 128 labels **on each tile**, with an increase of
at most 0.005 on the other three pairs combined on each tile.
Retain all failures and report signed density and pressure
errors. Keep the 10⁻¹⁰ conservation, geometry and restart checks,
positive states and zero retries. Check all ownership reversals
and polygon partitions. Repeat the direct upstream, cut and
downstream mass-flux measurements in the same four windows on
each trajectory. Each run now has its own clocks and faces.
Keep the earlier screen values as descriptive comparisons only.
Report missing results separately from failures.

Preserve the ten preflight controls and add a separate one-step
conservative smoke test for each live mode. Submit each control
in an independent REANA workflow concurrently. Verify before
submitting all twelve profiles together. Declare four CPUs,
4 GiB, four Rayon workers and one thread each for BLAS, OpenMP
and Rust tests. No long validation, magnetic claim or adoption.
