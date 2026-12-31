# The split rule improves the mass transferred during a shock crossing

In the original 0.30–0.65 spacing window, split quadrature
reduced the integrated boundary mass error by **96.3% for Area
and 96.8% for Margin** relative to the respective unchanged trackers.
The first and sixth gas steps still account for 95.2–96.9% of the
remaining absolute cell mass error in the split runs. Several
comparisons in the short recovery window worsened.

![Instantaneous boundary errors rise for split tracking, integrated errors fall, and most cell mass errors accrue at the first two crossings](transfer.png)

These results cover a symmetric gas collision at N = 96 on three
quiet meshes. No magnetic field was present. The [registered
comparison](PROTOCOL.md) used the original adaptive gas clocks
and unchanged solver. All 15 observed histories matched their
archives through the last restart. See [reproduction and data
definitions](REPRODUCE.md) for all 22 REANA jobs.

## From endpoint fluxes to the accepted transfer

At each step the solver adds half a step of each endpoint flux
plus a correction carrying the contents of the gas that gives
up volume. The split rule puts its time correction in **both**
endpoint rows. The [earlier comparison](../README.md#the-earlier-face-discrepancy-grows)
measured each row against an instantaneous reference. A row can
disagree with that reference while compensating for an error in
the endpoint trapezoid.

The new reference rebuilds the moving cells at 128 times per step.
It clips each face against the exact shock and integrates the
mass, momentum and energy crossing the moving patches. It uses
neither the fitted shock location nor the candidate's moving
polygon routine. A second check compares the actual gas change
in each cell with the exact change in its conservative contents
from the two endpoint volume cuts. This check needs no time
quadrature.

The table gives three-tile means of summed absolute mass errors
over faces bounding the central 128 labels. The first column
recovers the earlier instantaneous comparison. The other columns
compare the full accepted transfer, including donor transport,
with the moving reference. Units are 128 h³ at unit density.

| Gas flux | Instantaneous | Integrated, 16 panels | Integrated, 64 panels |
|---|---:|---:|---:|
| Native | 0.223968 | 0.230213 | 0.230209 |
| Area unchanged | 0.000207 | 0.035599 | 0.035600 |
| Area split | 0.013654 | 0.001318 | 0.001310 |
| Margin unchanged | 0.000191 | 0.035600 | 0.035601 |
| Margin split | 0.013718 | 0.001147 | 0.001140 |

Signed errors show where the correction enters. Positive means
excess gain by the central group. For Area split the endpoint
rows contributed +0.01211042 relative to the analytic trapezoid,
the trapezoid contributed −0.01210981 relative to the fine
integral, and the donor contributed +0.00000081. The total was
+0.00000142. For unchanged Area the corresponding total was
−0.03452014, including −0.03458817 from the trapezoid. The
absolute errors above also fell, so agreement extends beyond
cancellation across faces.

## Two steps dominate the remaining mass error

The following sums use the exact changes in each cell through the
first accepted endpoint reaching two spacings. Take absolute values
before adding across cells and steps. Momentum uses the Euclidean
norm. The incoming speed and density are both one.

| Gas flux | Mass | Momentum | Total energy | Mass on step 1 | Mass on step 6 |
|---|---:|---:|---:|---:|---:|
| Native | 0.367918 | 0.549547 | 0.742288 | 0.007890 | 0.037769 |
| Area unchanged | 0.082679 | 0.102316 | 0.165357 | 0.046569 | 0.035150 |
| Area split | 0.002570 | 0.003004 | 0.005140 | 0.001207 | 0.001268 |
| Margin unchanged | 0.082442 | 0.102171 | 0.164884 | 0.046336 | 0.035186 |
| Margin split | 0.002286 | 0.002549 | 0.004572 | 0.001097 | 0.001096 |

Ranking the gas steps after measurement gives the same two largest
cell mass errors on every tracked tile. The CSV uses indices 0 and
5. The native peaks are on steps 5 and 9.

* **Step 1** ends near 0.159 spacing. The shock starts inside
  the group. In Area split the internal-face contribution to
  the absolute cell mass error was 0.001208 and the boundary
  contribution was 0.000001. Internal transfers cancel in the
  group total, so a net boundary diagnostic misses this event.
* **Step 6** spans about 0.487 to 0.561 spacing in the split
  histories. The shock reaches the central group's boundary.
  The corresponding Area contributions were 0.0000025 internal
  and 0.001268 boundary. Almost all the boundary error came from
  faces exposed to both upstream and downstream gas during the
  step. Margin showed the same change of location.

The separate absolute contributions need not add. Both methods
reduce the first and sixth increments substantially, but the
remaining discrepancy is still concentrated on the crossings.

## Increases and limits

Each window has 12 comparisons per quantity, pairing two split
methods and three seeds with native and their own unchanged
tracker. In the full interval and separately in the wide window,
**all 108 absolute scores improved** across boundary faces,
internal faces and exact cell updates for mass, momentum and
energy. Both reference resolutions gave the same ordering for all
72 corresponding face comparisons. Omitting donor transport also
preserved those orderings.

* In the **0.55–0.65 recovery window**, four of twelve cell
  comparisons worsened on each quantity, both methods against
  their unchanged controls on seeds 130363 and 155921. Mass
  increases were 3.39 × 10⁻⁷ to 7.61 × 10⁻⁷. The opening-time
  convention includes two split steps and only one unchanged
  step there. Boundary mass and energy worsened in four pairs
  and momentum in six. Internal mass and energy worsened in six.
* The **wide window** includes downstream-only boundary faces
  with higher absolute mass error on all six split tiles versus
  unchanged tracking. Means rose from 0.0000071 to 0.0000116
  for Area and from 0.0000075 to 0.0000114 for Margin. The
  integrated mixed-face improvement dominates the pooled result.
* The magnitude of the signed internal face mass sum increased
  in three full-interval pairs. This sum uses the lower index
  as positive side. Each internal transfer still cancels when
  scattered to both cells. The [exports](REPRODUCE.md#exports)
  include every signed and absolute increase and all exposure bins.

Across the 15 full histories, the summed absolute error of the
**reference** mass changes against exact endpoint contents was
at most 0.00012146 on 16 panels and 0.00000345 on 64. The fine-rule
mean rose from 2.72 to 2.88 × 10⁻⁶ for Area and from 2.64 to
3.07 × 10⁻⁶ for Margin with split tracking. This sensitivity limits
interpretation of very small face differences. Step lengths,
sampling times and geometry differ between methods.

## Conservation and next decision

The observer checked 474 gas steps through sampling and 495
through the enclosing outer endpoints. All states remained
positive with no retries. Opposite scatter including donor
transport canceled exactly. The largest reversed reference
flux discrepancy was 1.78 × 10⁻¹⁵, the largest cell ledger
residual 2.39 × 10⁻¹⁵ and the largest group residual
3.54 × 10⁻¹⁶. The separate cumulative volume discrepancy
reached 4.61 × 10⁻⁹ h³. Final relative energy drift stayed
below 3.25 × 10⁻¹⁴.

The gas result identifies two crossings to test at other
resolutions and on less regular meshes. It provides no evidence
of magnetic convergence. A magnetic comparison would also need
a consistent field and energy transfer, the existing
[strong-field guard](../../../../../../../../../DAMPING.md), field and pressure
diagnostics and independent divergence measurements. The
[six archived discrepancies](../../../../../../../../README.md#six-archive-comparisons-failed)
and [failed reconstruction controls](../../../../../../../../subcell/README.md)
remain. No production default or acceptance limit changed.
