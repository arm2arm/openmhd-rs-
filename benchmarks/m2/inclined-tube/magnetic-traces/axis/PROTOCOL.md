# Which part of the tangential jump matters for the tube?

Separate N = 16 diagnostic registered after the
[first trace results](../short-16.json), while N = 32 runs independently.
Replacing only the magnetic jump gave almost the same two early
observables as replacing both traces. The [Riemann solver](../../../../../crates/mhd-core/src/lib.rs)
sets the two normal components equal to their mean, leaving only
the tangential jump. Use the exact tube direction to distinguish
two parts of that jump. This diagnostic uses privileged initial
condition information and cannot establish a general solver rule.

Keep the line mean, Drift primitive material traces and all other
settings, target checks, ledger checks, source pins and limits from
the [main protocol](../PROTOCOL.md). Let Δ be the Compact magnetic
half-jump minus the line half-jump at each face and let n be the
oriented unit normal. Use the known axis a = (−1,0,2). The tangent
plane has two orthogonal directions t = n × a and p = a − (a·n)n.
They are both nonzero for the Cartesian faces in this experiment.

* Transverse uses the component (Δ·t)t/|t|² with zero axial projection.
* Projected uses (Δ·p)p/|p|², the part carrying the axial projection.

Subtract the selected component from the left line B and add it to
the right. Keep the line normal component on both sides. Use the
unmodified Drift reference and full Jump results already measured
as controls. Compare all four endpoints to both printed values at
t = 1/16. Report the two absolute errors and the interaction
Jump − Transverse − Projected + Drift for each observable. Retain
all results regardless of whether one intervention helps both.

Run controls on the new test-only binary, one REANA workflow each,
including all six oriented normal directions, reconstruction,
unchanged line material identity, actual changes to the first
induction target, rejected weight changes and corrupted exchange.
Use one CPU and 3 GiB apiece. Then run the two independent N = 16
replays concurrently on four CPUs and Rayon threads with 6 GiB each.
Use one CPU and 3 GiB for each reader control and for the reduction,
after the controls and both replays verify. Retain one harness and
ancillary library thread. No full crossing or N = 32 scan of the
axis-conditioned variation and no tuning of its components.
