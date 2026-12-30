# How the N = 16 reference was read

This is a post hoc comparison with [Springel, Mayer & Pakmor,
Figure 15 on page 27](https://arxiv.org/pdf/2609.35989v1#page=27).
The authors' native measurements are unavailable here. The v1 PDF
contains vector paths that can be read more precisely than the
screen image. The [crossing registration](CROSSING.md) assigned no
pass threshold to these measurements. Reading the drawing adds none.

The [reader](figure15.py) pins the PDF bytes. It takes the blue dotted
fixed-mesh line for N = 16 in each panel. The horizontal axis runs from
0 to 1. On the left, the vertical mapping is linear, calibrated with
the 1 and 0.85 ticks. On the right, the 0.01 and 0.001 ticks calibrate
the base-10 logarithm. Interpolate the printed straight segments in
page coordinates. For the reading range, displace the abscissa up
to half a stroke width either way, limited by the visible path. Take
the extreme ordinates there and allow a further vertical half width
each way. The full stroke is about 0.862 PDF points. This estimates
sensitivity to reading the line. It cannot bound the authors' sampling
error, equation choices or differences between codes.

| Time | Fixed energy / initial | Mean absolute axial field / initial RMS |
| ---: | ---: | ---: |
| 1/16 | 0.9675 [0.9661, 0.9688] | 0.000952 [0.000871, 0.001013] |
| 1/4 | 0.9108 [0.9097, 0.9119] | 0.003471 [0.003422, 0.003519] |
| 1/2 | 0.8518 [0.8508, 0.8528] | 0.004493 [0.004433, 0.004549] |
| 3/4 | Outside plot | 0.005277 [0.005217, 0.005339] |
| 1 | Outside plot | 0.006114 [0.006028, 0.006182] |

The N = 16 energy path exits the visible panel at t ≈ 0.6046 and
a ratio of 0.8300. Extrapolating to a final value would be unjustified.
The moving-mesh energy traces overlap unity at the plotted scale.
The paper omits the moving-mesh axial curves. No numerical value
for that case can be recovered from the plot.

Run `python3 -B figure15.py PATH_TO_V1_PDF` to recreate the
[extraction](figure15.json). It used Python 3.12 and PyMuPDF 2.3.
Path numbering is specific to this PDF and reader version.
Only the measurements are retained here.

## The fixed-mesh crossing differs from the published curve

In the [fixed N = 16 run](crossing/summary.json), the ratio of
magnetic energy to its own initial value exceeds the value read
from the printed curve by about 0.032 at t = 1/16, 0.088 at t = 1/4
and **0.147 at t = 1/2**. The discrepancies are much larger than
the sensitivity to stroke width. At t = 1 the measured axial
leakage is about one fifth of the value read from the paper.
The final fixed-mesh energy comparison is unavailable because
the reference curve leaves the plot.

| Time | Measured energy ratio | Published estimate | Measured axial ratio | Published estimate |
| ---: | ---: | ---: | ---: | ---: |
| 1/16 | 0.999783 | 0.9675 | 0.000510 | 0.000952 |
| 1/4 | 0.999279 | 0.9108 | 0.000984 | 0.003471 |
| 1/2 | 0.998753 | 0.8518 | 0.001052 | 0.004493 |
| 3/4 | 0.998328 | — | 0.001107 | 0.005277 |
| 1 | 0.997977 | — | 0.001193 | 0.006114 |

Both energy curves are normalized separately. The discrete curl in
this implementation already removes 15.05% of the continuum energy
at initialization. A ratio close to one therefore coexists with a
substantial absolute deficit. The reference's native initial field,
time steps and detailed numerical dissipation are unavailable for
a matched comparison. The differences cannot rank the solvers.

In the subsequent [six-profile comparison](faces/RESULTS.md#half-a-box-crossing)
the half-crossing energy ratios range from 0.766136 to 0.998753.
The compact case reaches 0.855016, with axial ratio 0.006216.
All six profiles miss both reading intervals at all three sampled
times. The comparison keeps the original fixed grid and seed.

## The original vector panels and all visible curves

The [recovered figure](figure-15/README.md) includes the authors'
two source PDFs, their [side-by-side layout](figure-15/figure-15.pdf)
and [all printed vertices](figure-15/figure-15.csv). The v1 source
archive contains the individual drawings. The embedded streams
Im55 and Im56 on page 27 match those drawings byte for byte.
Each source panel has its own horizontal calibration. The three
complete fixed-mesh energy curves end at t = 1. The N = 16 path
ends on the bottom border. Only one red energy segment is present.
The logarithmic axial curves all start at the lower border.

At N = 32 use the blue dash-dot paths 84 and 179 on page 27,
with legend samples 85 and 180. Their full stroke is about 0.690
PDF points. At t = 1/16 the [page measurements](rectangular/figure15-32.json)
give 0.983916 [0.983231, 0.984622] for the energy ratio and 0.001117
[0.001074, 0.001148] for the axial ratio. At t = 1 the estimates
are 0.920756 and 0.002392. The early axial estimate exceeds the
N = 16 value. The late ordering alone cannot establish monotonic
improvement at every time. All 18 readings for the two resolutions
inside the frame agree with interpolation of the source panels
within the quoted stroke ranges. The maximum absolute difference
from the page estimates was 1.37 × 10⁻⁸.

The [complete reading table](figure-15/readings.csv) adds paths
86 and 181 for N = 64 and 88 and 183 for N = 128. Across all four
resolutions, 38 of the 40 requested positions are visible. All 38
agree within the stroke ranges, with a maximum absolute difference
of 1.56 × 10⁻⁸ between the page and the individual source drawings.

To reproduce, use the [v1 paper](https://arxiv.org/pdf/2609.35989v1)
and the [v1 TeX source archive](https://arxiv.org/src/2609.35989v1)
with PyMuPDF 2.3 from this directory. The reader checks the paper
and both original panel hashes before extracting the curves.

    for n in 16 32 64 128; do
        python3 -B figure15.py PATH_TO_V1_PDF --side "$n" > "measurements-$n.json"
    done
    python3 -B recover_figure15.py PATH_TO_V1_PDF PATH_TO_SOURCE_TAR_GZ OUT

## Fixed grid at N = 32

The [independent 32 × 32 × 64 run](rectangular/RESULTS.md)
reached t = 1/16 with energy ratio 0.999860 and axial ratio
0.000518. The values from Figure 15 are 0.983916 and 0.001117.
Doubling the grid reduced the energy discrepancy but increased
the absolute axial discrepancy. Neither lies within the sensitivity
to the printed line width.

## Isolating magnetic reconstruction

The [paired magnetic trace comparison](magnetic-traces/README.md)
holds Drift gas and face solver settings fixed. At N = 32 and
t = 1/16, replacing only the magnetic jump gave 98.3622% retained
energy within the printed stroke. Its axial ratio of 0.001927
exceeded the published 0.001117. The [separate N = 16 diagnostic](magnetic-traces/axis/README.md)
used the known tube direction to isolate which part of that jump
contributes most to the axial excess. Neither experiment establishes
general agreement with Figure 15.

The [frozen induction targets](recovery/README.md) isolate the
N = 16 axial change during curl recovery. Two jump rules inferred
directions from the field alone. Each reduced the energy and axial
discrepancies against Drift and reached the printed axial stroke.
Energy retention of 97.4223% exceeded the printed 96.7453%. The
mean vector error against the translated seed rose by a factor of 3.2.

The [N = 32 Local check](recovery/local-32/README.md) reduced both
absolute gaps relative to Drift and Jump. Retained magnetic energy
of 98.3988% entered the printed stroke. The axial ratio of 0.000695
fell below the printed 0.001117. On refinement Local's axial ratio
fell and the published estimate rose. Translation error was 3.78
times Drift's. Neither grid matched both printed strokes.

Across the [matched early histories](recovery/phase/README.md)
the printed N = 32 axial ratio exceeds N = 16 at all 33 shared
visible times. Drift reproduces this ordering. Local and Jump
reverse it throughout. For Local the reversal persists at the
last 23 times even when combining the most favorable measured
deviations from each cell's trend. Most of the final Local
difference enters when recovering the field as a discrete curl.

At 1/16 the [paired forward probes](recovery/reciprocal/README.md)
isolate sensitivity to the incoming magnetic state and the face
rule. Only Drift faces on a Drift state gave a positive fine minus
coarse axial rate, with either magnetic predictor. With Drift faces,
switching the incoming state from Local to Drift changed that rate
by +0.006939 per crossing, averaged over both predictors. Switching
the predictor changed it by −0.000014. The measurements cover
one forward interval and leave Figure 15 agreement open.

The [paired intermediate states](recovery/reversal/README.md)
locate Local's first reversal at t = 12/1024. The fine minus coarse
axial separation was still +0.497 millionths after the face
contribution and fell to −1.637 millionths after curl projection.
Changing only the incoming magnetic history affected the rim most.
Changing only the current face rule affected the exterior most.
The printed curves are clipped at this time.
