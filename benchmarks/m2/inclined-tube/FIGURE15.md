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
