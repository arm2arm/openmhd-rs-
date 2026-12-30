# Could a one-step time shift change these connections?

30 December 2026 UTC, after `7238d39a9`. The [registered graph jobs](PROTOCOL.md)
are running. Before inspecting their link results, add a separate diagnostic
on the four Rust archives for issue #66. The two coarse separations and
their reversals under joint refinement are known. Compare with simple
endpoint motion to distinguish this scale from the accumulated differences
between full histories. No clock adjustment or integration is proposed.

Use the archived peculiar velocities in km/s at a = 1. In the
[background convention](../../../../../../crates/cosmology/src/background.rs),
dx/d ln a = q/(a² H) = v/H₀ at this epoch with H₀ = 100 in box units.
Use a common offset u in ln a over both signs up to the **full PM cap**
of each run (0.0025 for coarse and local, 0.00125 for fine and joint).
Hold the slope fixed, ignore acceleration and any change to the background.
This is a kinematic scale check with the same IDs and FoF definition.
All four snapshots already end at a = 1.

For each pair with minimum-image vector r and relative slope w, bound
|r + u w|² on this interval. The maximum is at an endpoint. The minimum
is at the clipped projection, with constant separation for w = 0.
Search through at least the link length plus twice the largest individual
displacement across the entire catalogue. Check the nearest image stays
valid for candidate pairs. Measure majority connectivity in two graphs.

* The smaller graph keeps edges inside the link length throughout the
  interval. A join here persists under every such shift.
* The larger graph includes any edge inside the link length at any
  allowed offset. Separation here persists under every such shift.
  Edges may occur at different times. A join only in the larger graph
  leaves the question undecided.

Compare the zero-offset graph against the first REANA jobs. Include the
extreme lengths for every critical and indispensable ID pair from the
four Rust cases, even when those IDs lie far apart on another clock.
Check every ordered input against the original snapshot and the previous
position digests. Run synthetic controls for constant velocity differences,
a transverse closest approach, an endpoint clipping case and a chain of
links active at different times. Submit each concurrently on REANA with
one CPU, one thread and 1 GiB. Require these controls and verified first
results before the four independent REANA reductions, each one CPU, one
thread and 2 GiB. This bound cannot test acceleration, force splitting or
a time integration error accumulated over many steps.
