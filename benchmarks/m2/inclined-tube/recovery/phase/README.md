# The axial ordering persists across translation phases

**In all 33 samples where both axial curves are visible, the
published N = 32 curve lies above N = 16 with disjoint strokes.
Local and Jump have the opposite ordering throughout.** Drift
has the published sign throughout, although its separation is
too small. Fractional cell travel matters early. At the last
23 samples, even the most favorable combination of the observed
within-cell deviations leaves Local below zero in fine minus
coarse axial ratio.

![Matched energy and axial ratios, signed fine minus coarse changes, and bounds from deviations within each cell traversal](phase.png)

## When the difference appears

At equal time t = i/1024, compare step i at N = 16 with step 2i
at N = 32. The fixed mesh has N × N × 2N cubic cells and the gas
moves at (1,1,2). Through t = 1/16 it crosses one coarse cell
or two fine cells in x and y, and twice those counts in z.
Each replay uses the same Drift material history on its grid.
[Local](../README.md#what-changed-on-each-face) changes the magnetic
jump in a direction inferred from the current field. Jump uses
the full Compact jump.

Local's axial ratio is larger on the fine mesh through i = 11.
It first becomes smaller at i = 12 and remains smaller through
i = 64. Both printed axial paths are clipped at that first sign
change, so their early order is unknown. The first matched reading
from both paths is at i = 32.

All axial values below are 1000 times the mean absolute component
along (−1,0,2)/√5 divided by the grid's own initial RMS field.
Differences are N = 32 minus N = 16.

| Time | Printed N = 16 | Printed N = 32 | Local N = 16 | Local N = 32 | Local difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1/32 | 0.204689 | 0.456634 | 0.607395 | 0.527091 | −0.080303 |
| 3/64 | 0.555843 | 0.854113 | 0.796470 | 0.624474 | −0.171996 |
| 1/16 | 0.951721 | 1.116967 | 0.921151 | 0.695252 | −0.225899 |

The [source vertices](../../figure-15/README.md) are adapted from
Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The 33 samples interpolate a few printed segments in log ordinate.
They are correlated readings of a drawing. The minimum separation
between the fine lower stroke and coarse upper stroke was 0.060515
in the table units. Differences in the last digits from the earlier
page readings reflect the conversion from source panel coordinates.

## How much could phase change the result?

For each cell traversal, join its initial and final values by a
straight line. Its residual is the measured value minus this
line. A straight line is only a comparison model. Curvature and
changes in the evolving field also contribute to the residual.
The coarse residual ranged from 0 to +0.159265. The two fine
traversals ranged from 0 to +0.099612 and from 0 to +0.016592.

| Time | Difference between lines | Difference between residuals | Upper bound on total |
| --- | ---: | ---: | ---: |
| 1/32 | +0.066516 | −0.146819 | +0.166128 |
| 3/64 | −0.079691 | −0.092304 | −0.063100 |
| 1/16 | −0.225899 | 0 | −0.209307 |

The [registered bound](PROTOCOL.md#phase-and-time) adds the largest
fine residual and subtracts the smallest coarse residual within
their respective traversals at that time. At the common endpoint
of the two fine traversals it allows either traversal. This even
permits combinations of phases that the physical trajectory never
visits. The bound crosses below zero at i = 42 and stays negative.
Earlier, i = 32 illustrates how the observed residuals alone can
invert the ordering of the comparison lines. At i = 64 both meshes
align with whole cells and both residuals vanish.

At equal fractional offsets in all three coordinates, the fine
first traversal lies below the coarse traversal at 64 of 64
positive steps. The fine second traversal lies below in 31 and
above in 33. These comparisons change elapsed time. They show why
phase alone cannot identify the cause of the reversal.

## Where the axial difference enters

The table splits the cumulative signed change at each accepted
finite-volume induction target. Recovery is the subsequent change
on obtaining the actual field as a discrete curl. The two columns
sum to the fine minus coarse difference up to rounding.

| Treatment and time | Target | Recovery | Total |
| --- | ---: | ---: | ---: |
| Local at 1/32 | −0.026458 | −0.053845 | −0.080303 |
| Local at 3/64 | −0.066726 | −0.105270 | −0.171996 |
| Local at 1/16 | −0.069902 | −0.155997 | −0.225899 |
| Jump at 1/16 | −0.970841 | −0.054975 | −1.025817 |
| Drift at 1/16 | −0.028960 | +0.036207 | +0.007248 |

For Local, the [frozen-target projection](../PROTOCOL.md#freeze-each-accepted-target)
contributed −0.156689 to the final difference. The two screened
passes together shifted this by only +0.000692 relative to the
closest representable curl. Between 3/64 and 1/16, the difference
grew more negative by 0.053903, of which 0.050727 entered on
recovery. Jump shows a different failure concentrated in the
finite-volume targets.

Magnetic energy had the published ordering at all 64 positive
times for all three methods. At 1/16 the fine mesh retained
0.976427 percentage points more energy than the coarse mesh
under Local, versus 1.646299 points in Figure 15. Of Local's
0.976427 points, 0.976271 came from the targets. The
[translation error](../local-32/README.md) remained 3.22 and
3.78 times Drift at N = 16 and N = 32 respectively.

## Which change to test next

Test the compatibility of the face induction target with the
discrete curl while keeping the two screened passes fixed. At
the same accepted Local state, replay Drift, Local and Jump face
inputs without advancing three different trajectories. Measure
which part of each target the discrete curl cannot represent and
how removing that part changes the axial ratio. Use Drift as a
control for the correct ordering and keep the energy and translation
checks. A change to the screen strength alone has little direct
support in the measured budgets. These histories cannot predict
how changing a flux would feed back into later steps.

## Verification

The [independent reader](extract.py) parsed all 64 and 128 accepted
steps of four previously archived pairs. Drift histories agreed
at every step across both pairs on each mesh. Full vectors exist
only at the endpoints. Direct measurements there included energy,
axial and mean fields, translation and RMS divergences using the
linear least-squares trace, arithmetic faces and limited faces.
The largest discrepancy across those checks and the cumulative
budgets was below 1.85 × 10⁻¹⁴ in original units. The [path reader](phase.py)
recovered all four earlier center readings and eight limits at 1/16
within 9.64 × 10⁻⁹. No evolution was rerun and no defaults changed.

The [complete measurements](report.json), [workflow records](runs.json)
and [replay guide](REPLAY.md) cover four controls, four trajectory
reductions, the printed paths and one joint comparison. All ten
workflows verified on REANA.

The [common-state comparison](../same-state/README.md) now measures
all three inputs on those two archived Local states. Drift reduced
the incompatible fraction on both meshes but left the axial rate
difference negative at the later time.
