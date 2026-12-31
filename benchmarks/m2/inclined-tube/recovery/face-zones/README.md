# Restoring Drift jumps on the rim amplifies the first reversal

Between t = 11/1024 and 12/1024, the Local rule reduced the fine
minus coarse axial separation by 2.912 millionths. The following
comparisons hold the incoming Local state and predictor fixed.
Restoring Drift on **rim faces alone** drove that change to
−14.536. **Exterior faces alone** gave +3.566, and
**core faces alone** gave +4.559. Restoring Drift everywhere gave
+0.260 because the regional responses largely cancel.

![Net axial changes for each intervention and their effects on the four receiving cell regions](effects.png)

## Change in the axial ordering

All numbers below are N = 32 minus N = 16 in millionths of
the corresponding ratio. The first three terms in this table
add to the **change** over ticks 11–12. The last column subtracts the all-Local
change. Positive values in that column increase the fine grid's
axial ratio relative to the coarse grid's.

| Faces restored | Target | Projection | Screening | Net change | Shift from Local |
| --- | ---: | ---: | ---: | ---: | ---: |
| None (Local) | −0.791359 | −2.133104 | +0.012949 | −2.911514 | 0.000000 |
| Core | −0.794912 | +5.458809 | −0.104855 | +4.559042 | +7.470556 |
| Rim | −1.243812 | −13.124894 | −0.167419 | −14.536124 | −11.624610 |
| Exterior | −0.008705 | +3.762597 | −0.187896 | +3.565996 | +6.477511 |
| Rim + exterior | −0.461562 | −6.791573 | −0.186382 | −7.439517 | −4.528002 |
| All (Drift) | −0.465114 | +0.714503 | +0.010295 | +0.259683 | +3.171197 |

Restoring Drift in the exterior shifted the whole-grid response
by +6.478 millionths. The corresponding rim shift
was −11.625. The combined shift of −4.528 differs
from their sum by +0.619. Combining that pair
with the core introduces a further +0.229
millionths. The mean absolute axial component is nonlinear, so
these interactions can occur even for additive vector increments.

The starting separation was +1.287899 millionths. With the
original Local rule, adding −2.911514 gives the measured final
separation of −1.623615. The other rows are conditional responses
from the same inputs. Each fine step starts on the saved Local
trajectory, so these rows cannot predict a full evolved history.

Changing only the core faces moves the face target by less than
0.004 millionths relative to Local, yet the projection contribution
moves by +7.592. Restoring Drift on the rim makes the projection
contribution more negative by 10.992. The sign of the combined
result depends on cancellation between these responses.

## Changed faces and receiving cells

The columns below identify where the axial ratio changed in the
**cells**. Rows use the same interventions on **faces** as above.
Each row sums to the shift from Local, up to rounding.

| Faces restored | Axis | Interior | Rim | Exterior |
| --- | ---: | ---: | ---: | ---: |
| Core | +0.176671 | +6.156797 | +1.026737 | +0.110351 |
| Rim | −0.268921 | −3.469479 | −5.901642 | −1.984568 |
| Exterior | −0.038719 | −0.328539 | +1.106726 | +5.738043 |
| Rim + exterior | −0.315262 | −3.807140 | −4.091574 | +3.685974 |
| All (Drift) | −0.151561 | +2.084110 | −2.095862 | +3.334511 |

With Drift restored on exterior faces, the contribution from
exterior cells shifts by +5.738 millionths. The
rim cells contribute another +1.107.

The core change mainly appears in the interior, contributing
+6.157 millionths. The rim change also has a sizeable interior
contribution of −3.469. This supports checking the projection
of each spatially restricted flux change across the entire box.

## Raw update, screening and other observables

The first three columns use each rule's own unscreened potential
update. The entire native two-pass correction takes that raw curl to
the native final field. The energy and translation columns use
the common Local raw curl. These are signed differences of changes
between grids. Their signs alone cannot establish better accuracy.

| Faces restored | Native raw | Two-pass correction | Native net | Energy | Translation |
| --- | ---: | ---: | ---: | ---: | ---: |
| None (Local) | −17.161296 | +14.249782 | −2.911514 | +141.510936 | −212.171028 |
| Core | −17.410365 | +21.969421 | +4.559056 | +48.232264 | −177.101225 |
| Rim | −17.141195 | +2.605054 | −14.536141 | +85.804503 | −259.377065 |
| Exterior | −17.216406 | +20.782414 | +3.566008 | +150.475052 | −186.650039 |
| Rim + exterior | −17.196805 | +9.757254 | −7.439552 | +94.694353 | −235.882228 |
| All (Drift) | −17.446684 | +17.706365 | +0.259681 | +1.352847 | −201.624743 |

Across all six treatments, changing the raw input from Local to
each rule’s own raw curl moved the signed axial response by less
than 0.000036 millionths. The signs in the first table persisted.

## What this suggests

The largest single adverse change comes from **removing Local's
correction on the rim**. Replacing the exterior or the core moves
the response in the opposite direction. The [two-window
replay](../rim-history/README.md) retains Local only on the rim
and carries the resulting magnetic state through tick 13. It
preserves positive axial separation at both endpoints, with
smaller energy loss and translation error than Local but larger
divergence under all three estimators.

A radial cut depends on knowing this tube's geometry. Before
considering a solver change, test whether an indicator derived
solely from reconstructed fields identifies the same sensitive
faces and preserves energy and translation over the earlier 1/16
history. The printed curves are clipped at this time. The
[Figure 15 comparison](../../FIGURE15.md) remains open, including
the earlier failed limits. No defaults or thresholds changed.

## What the interventions hold fixed

The [earlier paired experiment](../reversal/README.md) measured
the first sign reversal between ticks 11 and 12, each 1/1024 of
a crossing. Keep the N × N × 2N fixed periodic cubic Voronoi mesh
and [original setup](../../PROTOCOL.md), including the 1 × 1 × 2
box, binary64 arithmetic, γ = 5/3, μ₀ = 1, unit starting density
and pressure, velocity (1,1,2), and field scale 0.001.

The three intervals start at N = 16 step 11, and N = 32 steps 22
and 23. Restore the actual Local magnetic field and potential
from each archived frame. The paired files omit the auxiliary grid
position, so the [native replay](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones.rs)
advances the coupled Drift reference from its initial conditions
only up to the input clock. Require the complete paired frame to
match before proceeding. Use the same Drift material traces, HLLD
flux solver, Local magnetic predictor and two screened passes.

To choose the faces to change, compute the periodic transverse
distance R of each shared face centroid from the tube axis at
11/1024. The core is R < 0.2375, the rim spans 0.2375 ≤ R < 0.3625
and the exterior is R ≥ 0.3625. Keep the same choice at both Heun
stages and on both fine steps. The core includes the axis, split
at R = 0.0625 when grouping the receiving cells. At a selected face
restore the original Drift magnetic traces on **both** sides.
Elsewhere retain Local's jump correction. Check the full flux row
at every face against its chosen reference.

Each observer also measures an all-Local and an all-Drift face
control, both on the same incoming Local field and Local predictor.
The [reader](regions.py) requires all control observations to match
the earlier measurements exactly, checks the next accepted frame
hash and independently counts faces on the periodic cubic mesh.

Use the common Local raw curl for comparisons. Independently
check each rule's own raw electromotive update and final field.
Use [the same definitions](../reversal/README.md#how-the-replay-works)
for mean absolute axial component, normalized magnetic energy,
shifted seed translation error and regional contributions. Sum
the two fine responses before subtracting the coarse response.
The second fine interval starts again from the saved trajectory.
These are conditional changes over one window. The altered
inputs never enter the next accepted step.

The face counts below refer to one Heun stage. On the fine grid
both native intervals use the same geometric partition.

| N | Core including axis | Rim | Exterior | Total |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 4,880 | 6,464 | 13,232 | 24,576 |
| 32 | 39,040 | 51,680 | 105,888 | 196,608 |

Using the exact auxiliary position matters for a bitwise check.
At the three incoming clocks its componentwise difference from
the nominal displacement reached 3.82 × 10⁻¹⁷ in box units.
The snapshot data alone cannot determine this position because
the integration also uses the predictor gas.

## Evidence and limits

The [protocol](PROTOCOL.md), [workflow receipts](runs.json),
[measurements](measurements.json), [signed budgets](report.json)
and [replay guide](REPLAY.md) cover the inputs, controls and full
reduction. All 45 REANA workflows passed. They comprised 14 Rust
and 18 Python controls, 12 masked intervals and one independent
comparison. All cases recovered the entire accepted paired
endpoint and all 17 prior control records. Each masked case requested four
CPUs, four Rayon threads and 16 GiB. The receipts reported one
processor. There is no scaling claim. Replaying the saved archives
reproduced every parsed entry in the independent comparison.

The largest exchange error was 2.23514 × 10⁻¹⁶ and the
largest reported solve residual 1.16057 × 10⁻¹³. The maximum
CFL fraction was 0.820103. The independent Fourier prediction
agreed with the native result to 6.64823 × 10⁻¹⁵ of
field scale. The maximum RMS divergences of the common-raw fields
in code units were 1.26875 × 10⁻⁴ for the linear
least-squares trace, 1.26875 × 10⁻⁴ for the shared
arithmetic face sum and 1.90166 × 10⁻⁴ for the
limited shared-face sum.
