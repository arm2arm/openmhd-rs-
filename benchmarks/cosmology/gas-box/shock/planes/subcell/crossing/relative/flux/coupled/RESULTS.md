# The coupled pressure improves work and worsens velocity in all 24 comparisons

**Do not use the correction in a live evolution.** Solving the pressure
and nodal velocities together lowers the total absolute work error by
4.04–5.78%. Density, heat and pressure profiles also improve. But
the velocity profile error increases by 0.125–0.390% in every
comparison. The kinetic variance at half crossing stays unchanged in
20 comparisons and falls farther from the exact value in four.
Both failures block the [registered test](PROTOCOL.md).

## What was solved

The [Rust kernel](coupled.rs) runs inside a temporary test build of
the original strain-velocity collision solver. For each of 1,152
archived old states it recomputes the original implicit endpoint.
The [two-volume predictor](../RESULTS.md) takes its boundary data
from that unmodified solve. The predictor estimates work on the
swept mass and limits proposals using the two predicted profiles.
Only the requested work and pressure bounds enter the second solve.
The original solver and the trial never receive the analytic shock
position. No modified endpoint starts another step.

For each requested compression the pressure equals the proposed work
divided by the current trial contraction. The full cyclic inertia
matrix then changes the nodal velocities. All other pressures follow
the original velocity strain law on that same trial. The same load
gives the two opposite impulses and thermal work. The native endpoint
is retained throughout the box if any request loses its bracket,
fails the thermal floor or violates the final profile guard.

The recomputed endpoints and all earlier predictor summaries matched
exactly. Among the 1,152 paired steps, 881 had no proposal, 256 accepted
an update and 15 retained the original solution on loss of the pressure
bracket. On the two sides together the solver used 510 of 540 requested
changes on the true interval and two of four one layer downstream.
All six archived histories completed. The [full verdict](rows/verdict.json)
contains every quarter and both successive crossings on each side.

## What changed when the nodes moved

| Layers | Rate | Total work error reduction | Changes on true interval | Midpoint variance |
| ---: | ---: | ---: | ---: | --- |
| 64 | 16 | 5.41–5.47% | 56 | Unchanged |
| 64 | 32 | 5.48–5.78% | 112 | Unchanged |
| 128 | 16 | 4.92–5.73% | 58 | Two worse, two unchanged |
| 128 | 32 | 4.98–5.64% | 114 | Two worse, two unchanged |
| 256 | 16 | 4.04–4.31% | 56 | Unchanged |
| 256 | 32 | 4.10–4.55% | 114 | Unchanged |

The two-crossing window begins at t = 1/16 and lasts 1/N. Rate R gives
dt = 1/(8NR). Work error is the sum of absolute differences from the
exact thermal increments over the inner 5/16 mass on each side.
The reduction on the true layer is 13.79–16.30%. Work error elsewhere
increases by 0.154–0.787%. Most of the gain comes in the third quarter
of a crossing, with a 21.73–31.14% reduction. The last quarter is
unchanged. These comparisons cover the same crossing phases on grids
with different elapsed times. They do not measure convergence order.

| Integrated absolute profile error | Change relative to native |
| --- | ---: |
| Density | 0.00057–0.00619% lower |
| Velocity | 0.125–0.390% higher |
| Specific internal energy | 0.0143–0.0436% lower |
| Pressure | 0.00754–0.02995% lower |

The earlier prescribed-velocity trial held the velocity profile fixed.
This experiment measures the response of the neighbouring nodes to
each pressure change. The largest nodal velocity change is 0.01601.

## Conservation with moving nodes

The [independent audit](audit.py) reconstructs the traction at each
shared node from the two adjacent elements and their consistent mass
matrices. If T and v are its provisional traction and midpoint
velocity, the changed integrated work in the positive coordinate
direction is

    δW = dt [(v + δv) δT + T δv].

The second term reaches 2.14 × 10⁻⁶ energy units. Using both terms
and opposite signs for the incident elements reproduces the changed
layer momentum and energy to 7.65 × 10⁻¹⁶. The earlier failed
[projection](../RESULTS.md) changed the component representation on
a prescribed geometry. It still needs 2.13 × 10⁻⁵ to 1.73 × 10⁻⁴
beyond its native pressure work and still violates its mixed thermal
floor 694 times. Here those projected states never replace a physical
layer.

| Coupled audit | Maximum or minimum measured | Required |
| --- | ---: | ---: |
| Picard iterations | 11 | ≤ 32 |
| Last velocity change | 4.99045 × 10⁻¹³ | ≤ 5 × 10⁻¹³ |
| Reflection error | 1.099 × 10⁻¹¹ | ≤ 10⁻¹⁰ |
| Local work error | 1.75 × 10⁻¹⁸ | ≤ 10⁻¹⁴ |
| Shared impulse discrepancy | 7.31 × 10⁻¹⁶ | ≤ 10⁻¹² |
| Single-layer energy residual | 3.19 × 10⁻¹⁶ | ≤ 10⁻¹² |
| Box energy change | 6.66 × 10⁻¹⁶ | ≤ 10⁻¹² |
| Box momentum change | 3.36 × 10⁻¹⁷ | ≤ 10⁻¹² |
| Reversible specific energy deficit | 4.44 × 10⁻¹⁶ | ≤ 10⁻¹² |
| Log entropy decrease | 2.22 × 10⁻¹⁶ | ≤ 10⁻¹² |
| Minimum pressure | 0.05760 | > 0 |
| Minimum width | 0.001636 | > 0 |

## The missing velocity variation

At half crossing the two-volume predictor represents 97.32–98.40%
of the exact kinetic variance. The native layer carries 14.54–15.01%.
The coupled solution carries 13.32–15.01%. At N = 128 the first
crossing on both sides loses up to another 1.23 percentage points
of the exact variance.

There is a structural limit to representing the shock by one linear
velocity segment. With endpoint difference Δq its variance energy
per mass is Δq²/24. A sharp equal-mass mixture with velocity jump
Δu has variance energy Δu²/8. If the segment stays within the two
physical velocities it represents at most one third of the sharp
variance. This bound does not prohibit a smaller improvement. This
trial failed even the strict test of moving closer.

A next isolated test could insert one internal material node in the
predicted swept layer. Linear interpolation at the midpoint and equal
partition of mass, width and heat preserve the initial linear-element
energy exactly. Solve both sublayers with the same conservative
inertia and recombine their moments including relative kinetic
energy. Test the parent and both sublayers against the thermal and
work bounds before any live trajectory. This would test whether
the extra velocity freedom improves the profile without overshoot.

## Scope

All computation ran on REANA. The release build, one Python limiter
control, five targeted Rust tests, six history workflows and one
decision ran separately. The initial Rust controls included nonzero
pressure work under velocity translations and atomic rejection of
invalid requests. The full workspace test suite was not run. See
[commands and receipts](REPLAY.md). No production code, numerical
limits or defaults changed. The isolated gas test omits expansion,
gravity and magnetic fields and does not qualify the expanding run.
