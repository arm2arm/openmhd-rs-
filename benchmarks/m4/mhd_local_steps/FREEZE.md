# M4 local MHD timesteps, version 1

This design and acceptance matrix precede implementation and candidate
measurements. The switch-off reference is main at
`11f00d9df42b7f07b5f8a5e2b1a0f41cc9614069`. The physical comparator uses the
synchronized Heun integrator from the candidate executable with the local
switch omitted. Every dual-energy pair enables the switch in both runs.

## Integrator

The opt-in `--mhd-local-steps-v1` starts with shared-memory periodic fixed
metrics and prescribed rigid translations in their mesh-rest chart. In this
chart the generators and face metrics are stationary, so each volume change
and swept-volume correction is zero. A rigid laboratory-frame export adds
the prescribed displacement and periodic winding at the common output time.
Variable relative generator motion, remeshing, refinement and distributed
bin exchange require separate algorithms and qualification.

At synchronization choose a macro duration no larger than the user's step cap
or the remaining time. Select each cell's largest interval of length
`H / 2^b` that fits its existing cell-wise wave, cleaning and transport bound.
Limit neighboring bin differences to one by refining coarse neighbors and
limit the hierarchy to three refinements. Shrink the macro interval by two
if needed to fit the depth limit. Freeze bins through that macro interval.
The gravity block integrator's finer-pair rule applies to face clocks.
Reuse the MHD dyadic clock for integer half-interval midpoints as well as
cell and face endpoints. If all cells choose the same bin, take the existing
Heun step of that bin width and choose bins again from that endpoint.

Each canonical face, including its periodic image, uses the finer of its
two cell clocks. Sample the shared Riemann flux at the face interval midpoint
and multiply once by the interval width. At its closing tick, post that
vector to the two owner registers with opposite signs in canonical order.
The face cursor advances only when both posts succeed. A self-periodic
face contributes zero net integral to its owner. A cell consumes its gas
and entropy registers only at its aligned closing tick. Each register then
starts empty. Due face posts precede due cell commits at a shared tick.

Build one predicted state on the entire stencil at a midpoint time. For
gas and entropy use the latest committed owner state plus all its closed
face contributions still in its registers and the elapsed contribution
on each open face interval. Use that open interval's midpoint flux if
available, or extrapolate with the last sampled flux (the synchronized
stage rate at the first event). For A and the scalar cleaning variable
use the last committed values and their cell-interval midpoint rates
once available. Before the midpoint, extrapolate using the last sampled
cell rates (the synchronized stage rates for the first interval). Process
closing events before evaluating any midpoint coincident with that tick.

Evaluate the existing gas closure, auxiliary velocity, curl and gauge
sources on these same-time predictions. Reconstruct the magnetic field
as the configured curl of predicted A plus the guide field. Keep the
existing raw A rate and tangent screened correction. At a cell's midpoint
sample the sum of those rates and the scalar cleaning rate on the common
mesh. The same-time induction flux samples used for this screened
right-hand side include all incident faces. An additional rate sample
used by the magnetic stencil does not post an exchange. There is one
quadrature for accepted gas and entropy exchanges, and one midpoint
quadrature per cell for A and cleaning. They share the Riemann and curl
operators. An independent stored B or a second asynchronous induction
flux register would give a different closure. The independent
limited-face divergence and local/global magnetic comparisons measure
the error of this coupling.

Advance the gauge offset on the shared clock using its constant source.
Advance the auxiliary origin over each consecutive interval between
events with the common-time bulk velocity at its endpoints, retaining
the wrapped position and winding. Use a linear origin prediction to
evaluate the provisional endpoint. Check the stage CFL against each
cell's bin. A failed stage leaves the published state intact and
retries the macro interval from its synchronized start at half width.

For dual energy, the face posts carry the same upwind entropy flux as
global evolution. Shock inputs for a cell's accepted thermal closure
include its incident face samples since the previous cell commit. Predicted
thermal closure may adjust the shadow energy and entropy for primitive
recovery. Only a committing cell may record injection or synchronize its
accepted entropy. Periodic budget measurements include pending registers,
with accepted dual-energy injection subtracted from the energy residual.

An in-progress checkpoint encodes the synchronized parent, requested
endpoint and cap, bin assignments, macro duration and event cursor,
all committed owner values, pending registers, face interval cursors,
retained midpoint and prediction rates, auxiliary origin and gauge,
dual-energy entropy, shock flags and cumulative injection. Rebuild fixed
operators with the existing checkpoint machinery. Protect the new format
with its own version and digest. Publish atomically after a complete event.
The switch-off path keeps the existing checkpoint format.

## Frozen measurements and verdicts

| Phase | Independent cases and comparators | Required verdict |
| --- | --- | --- |
| Switch-off | Run the existing 29-case dual-energy switch-off matrix, including C03 fixed, rigid-rest and boosts, projected controls, C02 waves and M1 traces, from the pinned base and candidate. | Existing byte equality checks for scientific output. Also compare both C03 vortex prefixes at 8³ with dual energy enabled and the local switch omitted. |
| Exact ledger | Two and three bin fixtures with unequal intervals, periodic images, a self-periodic face, closing and midpoint events sharing a tick, and a rejected trial. Exercise gas and entropy. | Each face interval is posted exactly once to each incidence. On synchronization all cursors terminate and registers are empty. Integer-valued exchange fixtures match exactly. Actual normalized gas/entropy face budgets, after closure source corrections, are at most `1e-10`. Rejected trials preserve checkpoint bytes. |
| Single bin | C03 vortex 8³, fixed and rigid-rest, to `1/64` with cap `(1/64)/128`, with dual energy. | Confirm no mixed-bin macrosteps. Scientific states and injection match global Heun bit for bit at corresponding accepted times. |
| Mixed smooth | C02 standing and travelling oblique waves 8³ and 16³, fixed and rigid, to `1/8`. Use a spatially localized tighter step ceiling for the local candidate so the wave exercises mixed bins. Repeat at half and quarter ceilings. Compare against a same-resolution global reference at the quarter ceiling. | Both variants stay positive. Normalized endpoint L1 discrepancies for density, pressure, velocity and B are each at most `0.005`. At constant mesh resolution the finest local discrepancy must be no larger than the coarsest in magnetic vector, unless both are at most `1e-7`. Show inter-bin face work. |
| Mixed shocks and vortices | C03 projected periodic blast 16³, fixed, to `1/256`. C03 projected Orszag–Tang 16³ to `1/16` and 32³ to `1/64`, each fixed and rigid-rest, with dual energy. Local macro cap is endpoint divided by 16 for 16³ and by 8 for 32³. Compare global steps with 1/2 of the existing CFL bound and a cap of endpoint divided by 256. | Both variants stay positive. Normalized endpoint L1 discrepancies are at most `0.02` for density, pressure, velocity and B. At least one short physical case must have mixed bins chosen by CFL. |
| Partial restart | Mixed blast and rigid-rest vortex. Cut after a fine face interval closes while a coarse neighbor still has a nonzero register. Compare uninterrupted and restarted runs with one and four Rayon workers. | Byte identity for canonical event records after the cut and terminal checkpoint and scientific state. Check same-thread and cross-thread replay. |
| Vortex scale | After short gates and separate resource authorization, run fixed and rigid-rest 64³ C03 Orszag–Tang with both switches to `t=1`. Candidate macro cap is `1/384`. Use the archived dual-energy global endpoints at cap `1/6144` and the existing CT reducer. | Both runs stay positive throughout. Per-field and spectrum local-to-global L1 differences on the common 16³ grid are at most the original C03 field and spectrum limits. Report the two CT verdicts independently under the original limits. |

Use the C03 every-stage norms and limits for positivity, budget, normalized
guide-field mean, geometric residual, projection residual and terminal unit
volume. Apply the C03 limited-face dimensionless divergence RMS bound
`0.1` to physical runs, and record its local/global values. Report raw energy
and injection-corrected energy separately. The source of these limits and of
the 64³ field and spectrum tolerances is
[C03 freeze v1](../../m2/c03/freeze_v1.json). The archived global comparator is
[PR #98](https://github.com/arm2arm/openmhd-rs-/pull/98).

For the short endpoint norms, match persistent IDs in the common calculation
chart and volume-weight the absolute differences. Use the initial volume
means of density and pressure as the scalar scales, the initial mean sound
speed as the velocity scale and the fixture's registered field scale for B.
Use Euclidean magnitudes for vector differences. The mixed wave ceiling
factors are `1/128` on the half box with generator x below its midpoint and
`1/64` elsewhere, in code time units, then divide both by two and by four
for the two refinements. The global quarter-ceiling reference uses the lower
of these finest limits everywhere.

Run new numerical tests and independent comparisons on REANA with separate
workflows, with the prior build gate and controlled Rayon sizes. Time short
scaling profiles on the Mac or approved Newton nodes. For scaling, use the
32³ fixed vortex and the 16³ heterogeneous blast with the same physical
endpoints at 1, 4 and 8 threads, plus 16 threads where available. Record
the median of three repeats on the same host, steady evolution and
end-to-end wall time, face sample counts, projection calls and measured bin
occupancy for both paths. Also report speedup against a global run with
the normal CFL and the same cap as the local run. These performance
measurements are observational, with no numerical threshold adjustment.
