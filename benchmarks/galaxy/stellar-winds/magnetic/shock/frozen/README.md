# What changes the field per mass inside the magnetic shock?

Measured at `c2fc201c9` before damping was added. The [merged interface
checks](../integration/README.md) cover damping separately at one resolution.

**The field per mass separates from a passive tracer even when we remove
the opening magnetic impulse.** In one gas step at t = 0.45394 and
N = 192, the field per mass changed by 0.390% on average across cells.
The tracer changed by 0.010%. Removing the impulse shifted the magnetic
endpoint by 0.023%. Subtracting the estimated field-line stretching left
a substantial difference between the two transport methods.

**Sharing heat reduces the local pressure penalty.** At the same time,
paying each cell's own magnetic energy deficit would have increased
the mean absolute gas-pressure error by 0.171 percentage points.
The actual two-ring distribution increased it by 0.055 points. Both
payments worsened the gas-pressure error. Total pressure responded
differently.

![Paired transport and heat settlement in the central shock at two times](frozen.png)

## Two replays of each state

We followed the [registered protocol](PROTOCOL.md) in the carried-field
model, using the original moving periodic collision with ρ = 1,
p = 0.6, Bz = 0.8, opposing speeds of one and γ = 5/3. At each target
time we took the first complete outer step ending on or after that time.
Two independent jobs regenerated the same frozen gas and magnetic state.
Both seeded the gas tracer with F = Bz/(0.8ρ). One replay included the
opening impulse. The other restored the gas to its pre-impulse state
before recomputing the predictor, with the same dt. We compared the
first transport endpoint before the closing impulse. Neither trial
supplied the next checkpoint.

The table reports mean **absolute cell values** as percentages of the
unit F scale. The central 30% of the shocked layer is selected at the
start of the substep. Its cell indices and volume weights stay fixed.
The smooth sheet uses the entire volume. ΔF and ΔC are changes of F
and of the tracer, G = ΔF − ΔC is their gap, S estimates stretching,
and R = G − S. The kick column compares F after full and skipped
impulses, cell by cell. Each column takes absolute values after forming
the indicated difference. The columns therefore do not add.

| Fixture | Time | ΔF | ΔC | G | S | R | Kick |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Heat 96 | 0.32116 | 0.0764 | 0.0029 | 0.0768 | 0.0721 | 0.0995 | 0.0098 |
| Heat 96 | 0.46511 | 0.1131 | 0.0028 | 0.1130 | 0.0808 | 0.1411 | 0.0120 |
| Heat 192 | 0.32264 | 0.1367 | 0.0039 | 0.1361 | 0.0906 | 0.1709 | 0.0136 |
| Heat 192 | 0.45394 | 0.3904 | 0.0101 | 0.3884 | 0.1479 | 0.4179 | 0.0233 |
| Force 192 | 0.32315 | 0.1733 | 0.0040 | 0.1728 | 0.0962 | 0.2080 | 0.0163 |
| Force 192 | 0.45043 | 0.3366 | 0.0103 | 0.3348 | 0.1472 | 0.3707 | 0.0285 |
| Wide 192 | 0.32264 | 0.1367 | 0.0039 | 0.1361 | 0.0906 | 0.1709 | 0.0136 |
| Wide 192 | 0.45362 | 0.3699 | 0.0101 | 0.3681 | 0.1480 | 0.4018 | 0.0515 |
| Sheet 12³ | 0.13478 | 0.1730 | 0.0336 | 0.1489 | 0.0112 | 0.1494 | 0.0206 |
| Sheet 12³ | 0.17344 | 0.0783 | 0.0523 | 0.0413 | 0.0119 | 0.0400 | 0.0169 |

At N = 192 and t = 0.45394 the **signed** mean of R was only −0.00289%.
Opposing residuals largely cancel. Its mean absolute value was 0.41789%
and its RMS was 0.71545%. The mean |F − 1| grew by 0.08804 percentage
points, by 0.07761 points without the opening impulse, and fell by
0.00542 points for the tracer. Near t = 0.32 the sign of this growth can
be sensitive to the impulse. With force alone at N = 192 the change was
+0.00188 points with the impulse and −0.00377 without it. These are
individual steps. They cannot bound the cumulative effect of earlier
kicks. The force-only trajectory already differs from the heated one.

In ideal divergence-free flow the material derivative of F equals
B · ∇v_z / (0.8ρ). We used a trapezoid estimate from the fitted field
and unlimited face-neighbour least-squares velocity gradient at each
transport endpoint. A moving cell exchanges mass. This estimate does
not integrate an exact material path. The residual can reflect tracer
reconstruction, potential advection and refitting, deviations from
ideal induction, or the quadrature itself. Even the smooth sheet shows
a gap. Comparing N changes the transverse width as well as dt and the
checkpoint times. This probe cannot establish a convergence order.

## Heat before and after sharing

The raw deficit is the magnetic energy in the account after both face
exchanges minus the fitted magnetic energy. The ordinary solver shares
this signed difference across two rings of neighbours by mass. We also
paid the raw amount on a copy of each selected cell using the same
thermal floor and cap. Neither payment deferred heat in these samples.

These are changes of the mean absolute error in **percentage points**
from immediately before settlement. Each pair gives **local / actual**.
K = p/ρ^γ and Pt = p + |B|²/2. In the sheet only K has a uniform
invariant reference.

| Fixture | Time | K | Gas pressure | Total pressure |
| --- | ---: | ---: | ---: | ---: |
| Heat 96 | 0.32116 | +0.0372 / +0.0177 | +0.0463 / +0.0131 | +0.0042 / +0.0027 |
| Heat 96 | 0.46511 | +0.0254 / +0.0073 | +0.0650 / +0.0089 | −0.0073 / −0.0005 |
| Heat 192 | 0.32264 | +0.0346 / +0.0101 | +0.0735 / +0.0121 | +0.0005 / −0.0012 |
| Heat 192 | 0.45394 | +0.1094 / +0.0517 | +0.1711 / +0.0547 | −0.0076 / −0.0006 |
| Wide 192 | 0.32264 | +0.0346 / +0.0101 | +0.0735 / +0.0121 | +0.0005 / −0.0012 |
| Wide 192 | 0.45362 | +0.0968 / +0.0451 | +0.1530 / +0.0442 | −0.0036 / −0.0022 |
| Sheet 12³ | 0.13478 | +0.0533 / +0.0211 | — | — |
| Sheet 12³ | 0.17344 | +0.0123 / +0.0047 | — | — |

At N = 192 and t = 0.45394 the raw deficit per mass had signed mean
−0.000675 and mean absolute value 0.006143 in units of incident speed
squared. The actual payment had signed mean −0.000619 and mean absolute
value 0.001436. Cells with 41.76% of the starting sample volume received
the opposite sign from their raw deficit. The central cohort exchanges
heat with the surrounding gas. Only the complete domain closes the
redistribution budget. The local calculation measures one payment
without evolving an alternative heating scheme.

## Checks and next decision

The [reproduction guide](REPRODUCE.md) includes the first two failed
sheet workflows, the corrected regression test and both sets of receipts.
All three controls and ten profiles then completed on one executable.
Each full replay reproduced both ordinary restart streams byte for byte.
The 10,753 paired cell samples include 8,678 heat comparisons. All 136
matching moments from the [previous study](../stages/README.md) agreed
within 5.56 × 10⁻¹⁶. The maximum absolute tracer drift per total mass
was 4.58 × 10⁻¹⁴. Global redistribution and cellwise payment discrepancies
per mass were at most 4.43 × 10⁻¹⁹ and 1.80 × 10⁻¹⁶ respectively.

The ordinary trajectories retained positive pressure and density without
failed fits or linear fallback. Maximum mass and normalized momentum
drifts were 1.27 × 10⁻¹⁴ and 2.21 × 10⁻¹⁵. Maximum heated energy drift
was 6.78 × 10⁻¹⁴. Force alone lost 0.183% and 0.173% at the two
outer endpoints. The [reducer](reduce.py) prints both divergence
diagnostics and the signed, absolute and RMS transport measurements.

The next discriminating test is to hold the gas motion fixed and split
the change in the fitted curl into potential transport and refitting on
the new geometry, with a prescribed smooth compression as a control.
Compare that with a face-flux update of the tracer including stretching.
The [failed convergence and six archive differences](../README.md#six-archive-comparisons-failed)
remain open. These data give no basis for changing the solver defaults.

The [four-curl replay](../split/README.md) now measures that split,
the tracer with a transported source and two gauge controls.
