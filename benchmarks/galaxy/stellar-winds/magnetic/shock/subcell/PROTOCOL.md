# Can nearby streams locate the shock inside a moving gas cell?

Freeze the [pressure archive](../pressure/README.md) at `cdeb904be`.
Retain all prior limits and failed comparisons. Replay the six
[original gas controls](../planar/PROTOCOL.md) through one spacing
without feedback. Require identical restarts, accepted steps,
boundary, front and pressure records through ok. Compare the same
central labels and [signed and absolute mass errors](../front/PROTOCOL.md)
by upstream, cut, downstream and pooled faces over all four windows.
Also report summed absolute errors of momentum (vector norm) and
energy, separately. No magnetic field, no default change.

## Local treatment under test

Detect an initial double shock only between converging neighbours
with the same density and pressure to 10⁻⁸ relative and a velocity
difference exceeding one upstream sound speed. Use the velocity
difference as the compression axis, require positive projection onto
the oriented face normal and retain the incoming states, common
mean velocity, projected area, face centroid and both gas centroids.
This is a short planar, symmetric collision model. It is not a general
sensor for shear, a curved shock or an arbitrary initial Riemann fan.

For each queried face gather coherent detections within three initial
local spacings after advection by the mean flow. One local spacing
is the mean cube root of the two incident volumes. Use nearest
periodic images. Compute both estimates of the contact plane

* **Area** is the projected-area-weighted mean initial interface.
* **Margin** bisects the gap between the last incoming cell centroid
  on one side and the first on the other. Reject an inverted gap.

Each propagates two outgoing shocks by the ideal-gas jump conditions
using the measured incoming data and elapsed accepted gas steps only.
Fit density, velocity and pressure together. The candidates receive
no benchmark labels, nominal spacing, prescribed axis, impact point,
analytic shock speed, stage classification or reference patches.
Do not fit to any observations from this campaign.

Clip the actual face at both inferred shock planes. At each patch use
HLLC with the joint reconstructed gas and live tracer concentrations
and the native velocity of that patch centroid. Sum one conservative
row per face with opposite signs in adjacent cells. Compare Area and
Margin directly and also **Balanced** and **Mixed** on the Area
plane. For Balanced reweight densities and shift the bulk velocity
of the local profile to reproduce each incident cell's stage density
and momentum. Scale its pressures to match its energy including
unresolved kinetic energy. Mixed does this only on cells containing
more than one phase and retains the native reconstruction on pure
cells. A local profile is fitted for each face stencil. A failed
positive pressure or density adjustment retains the native flux
and disqualifies that comparison. Unsupported faces keep the native
flux. Report support and failures. Require the split polygon and
cell volumes, matched integrals and flux antisymmetry to close to
10⁻¹⁰ in incident and nominal spacing units.

As a diagnostic only, integrate the locally inferred joint states
using the true shock cuts. Keep the corresponding errors in a
separate row excluded from every candidate decision. This isolates
propagation and placement from the inferred jump. Retain the
[failed pressure-only comparison](../pressure/README.md).

## Decision and execution

A screen requires both the absolute signed sum and sum of absolute
face errors in mass to fall at least 20% on each tile. Show the
earlier, main, recovery and wider windows with the old boundaries.
Show all failures, unsupported counts and empty selections.
Only a local candidate passing the pooled main and wider screens
on all six tiles with positive states and no failed checks is
eligible for a subsequent short live trial. Retain the original
two-spacing [entropy endpoints and limits](../planar/PROTOCOL.md)
for such a trial. Never promote a fixed-trajectory result to an
evolution result. Leave long validation and adoption outside scope.

Run one REANA job for each of the pressure campaign's six preflight
checks, replacing the observer by the new observer. Add independent
checks of detection, the oblique geometry and positive moment
adjustment, and moving-frame conservation under a common boost and
reversing face ownership. Submit ready controls concurrently, check
all receipts and only then submit the six profiles concurrently.
Four CPUs, 4 GiB, four Rayon workers, a single Rust test harness
thread and one thread each for BLAS and OpenMP per workflow.
