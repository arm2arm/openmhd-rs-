# A shared magnetic jump selected by local pressure contrast

Frozen 30 December 2026 UTC at `db0066f3e`, before evaluating
this one rule. Issue #9. Keep the [coupled comparison](../rim-coupled/PROTOCOL.md)
and all earlier failed limits and production defaults. No tuning
or second criterion after seeing results. This is a test-only
candidate on the existing stationary periodic pair.

## Why this rule

Replacing Local at the [rim](../face-zones/README.md) harmed
the axial ordering, while replacing it inside or outside helped.
The [coupled rim comparison](../rim-coupled/README.md) kept
the ordering and reduced translation error and energy loss
against all Local, but increased divergence. The [regional
sums](../rim-divergence/README.md) assign most of the fine-grid
limited-face increase to the rim and the coarse-grid increase
to the interior.

A jump between magnetized and weakly magnetized material changes
magnetic pressure. Rotation at fixed field magnitude leaves that
pressure unchanged. Use this distinction to prefer the existing
Local correction on the strong side of steep pressure transitions.
A half-peak contrast is an explicit experimental choice. No
reading from the tube or the published curves sets the value.

## Selection

At every opening and predicted stage compute P = B·B from that
stage's cell curls. This is proportional to magnetic pressure.
For each cell take m and M, the minimum and maximum P over
itself and all cells sharing a face with it. Mark the cell if

    m < M/2  and  P >= M/2.

A flat or zero stencil is unmarked. Use Local on both traces of
a face if either adjacent cell is marked. Use Drift elsewhere.
A selected face still uses the original Local moment projection,
including its degeneracy rule. Use one oriented HLLD flux for
all five gas components and all three induction components.
The selector gets only the field and adjacency. No position,
time, initial condition, imposed axis, analytic solution, radius,
global maximum, mesh spacing, global averages or history.

Use ordinary binary64 for the squared norm. Reject nonfinite or
unrepresentable input powers. Unit controls cover a null field,
a rotating constant strength field, contrast, the half-peak
boundary, a weak tail, a coordinate permutation, sign reversal,
scaling, incident owner reversal, face order, invalid endpoints
and nonfinite inputs. Verify the integrated mixed path on N = 8.

## Matched trajectories

Recover the complete paired state and recorded auxiliary origin
at tick 11 from the [coupled archive](../rim-coupled/REPLAY.md).
Use the original five conserved gas integrals and the Local
magnetic state, cleaning scalar and potential. Hold total energy
fixed when recovering thermal pressure. From then on evolve the
gas and field together, with actual predictor feedback. N = 16
takes two native steps, N = 32 four, with dt = 1/(64 N). End
at tick 13. Retain the original positivity, pressure recovery,
CFL, zero geometric defect, no reconstruction fallback, budget,
mean field, projection and opposite exchange checks at every
applied stage, with their original limits. Reject a mixed
flux differing by even one bit from the corresponding full
reference flux on the same state.

Record the per-stage cell and face counts, hash of the marking
decisions and number of fluid flux changes. Independently
recover opening decisions from accepted vector archives.
For diagnosis only, after evolution count how many of the
selected opening faces lie in the previous fixed rim band.
No such labels enter the rule.

## Comparisons

At ticks 11, 12 and 13 compare N = 32 minus N = 16 in mean
absolute axial field divided by initial RMS field on each grid.
Report signs of changes across both intervals and of both final
separations. Use the same magnetic energy, translation against
the discrete shifted seed and three independent raw RMS
divergences as the prior comparison. Report signed differences
from all Local, the geometric rim rule and original Drift on
each grid at each endpoint. Expose every increase of loss,
translation or divergence. Keep Drift's different entering
field explicit. No printed value is available this early.
Retain wall times without a scaling or speed claim.

## Gates

Format, strict targeted Clippy and the prior MUSL test build
precede the new REANA cases. Use separate concurrent workflows
for independent cases at every stage. First require the Rust
selector controls, original small identity and mixed control,
and a short N = 8 coupled pressure control. Require independent
reader controls before releasing the pressure trajectories.
Use one CPU and 3 GiB apiece.

Rerun the original coupled Drift, Local and rim controls at
both resolutions on the same candidate executable. Require all
six to reproduce all original accepted frames, every applied
flux digest and all stage checks before both pressure jobs.
Use four CPUs, four Rayon workers and 16 GiB per trajectory.
After both pressure archives pass, run an independent comparison
at one CPU and 3 GiB. Keep harness and support libraries at one
thread. Bound commands at 900 seconds. Recover interrupted
transfers under their existing IDs. Preserve failures and stop
escalation on failed prerequisites.
