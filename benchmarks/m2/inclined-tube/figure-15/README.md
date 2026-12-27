# Figure 15 · Oblique 3D flux tube advection

Volker Springel, Alexander C. Mayer and Rüdiger Pakmor (2026),
[Divergence-free magnetohydrodynamics on a moving mesh](https://arxiv.org/abs/2609.35989v1),
[Figure 15, page 27](https://arxiv.org/pdf/2609.35989v1#page=27).
The authors released the paper under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The original panels, their assembly and the digitization here retain
that attribution and license.

## What was recovered

* [Left panel](flux_loop_3d_B2.pdf) and [right panel](flux_loop_3d_Bz.pdf)
  are byte-for-byte copies of the files in the authors'
  [v1 TeX source archive](https://arxiv.org/src/2609.35989v1).
  In main.tex, lines 1219–1220 include them at equal width with a 1 cm gap.
* [Combined figure](figure-15.pdf) places those two PDF pages side
  by side with the same relative spacing. Both drawing streams
  match the embedded panels on paper page 27 exactly. The page header,
  caption and adjacent material are omitted.
* [Digitized curves](figure-15.csv) contains the 495 vertices from
  the nine drawn paths. The source archive includes no corresponding
  simulation tables. Line segments and axis coordinates are rounded
  for printing. Retaining digits makes the mapping reproducible.

## Reading the CSV

The left panel (B2) gives volume-averaged magnetic energy divided by
its initial value. The right (Bz) gives the volume mean of the absolute
field along the inclined tube divided by the initial RMS field. Use
the tube axis, which differs from the Cartesian z direction. Both
panels have linear time t from 0 to 1. Interpolate B2 linearly and
Bz in log space between consecutive vertices of the same path.

The mesh and N columns identify the four blue fixed grids. The red
moving energy line is a single printed segment at one. Its N field
is empty because the four resolutions cannot be separated from the
drawing. The authors omit the moving axial series. No zeros have
been inserted for missing curves or times.

The panel_path index is zero-based within each original PDF. Point
indices follow drawing order. Coordinates are in PDF points measured
rightward and downward from the top left. The kind field distinguishes
ordinary vertices from the five lower-border intersections. At N = 16
the energy line exits at t ≈ 0.604632, ratio ≈ 0.830008. The four
axial lines enter from below after t = 0. These border positions
record clipping, with no information beyond the edge.

| Fixed mesh N | Energy ratio at t = 1 | Axial ratio at t = 1 |
| ---: | ---: | ---: |
| 16 | Outside plot | 0.006114 |
| 32 | 0.920756 | 0.002392 |
| 64 | 0.961222 | 0.000891 |
| 128 | 0.978902 | 0.000409 |

These are readings of the publication. They supply no acceptance
threshold for a separate implementation.

## Do the OpenMHD-RS simulations reproduce the figure?

**The fixed grids disagree at both tested resolutions.** All 18
comparisons after initialization lie beyond the visible line widths.
OpenMHD-RS retains more magnetic energy and generates a smaller
mean absolute axial field. At N = 32 after one crossing the two
energy ratios are 0.998937 and 0.920756. The corresponding axial
ratios are 0.001123 and 0.002392.

![Measured fixed-grid histories overlaid on both published observables at N = 16 and N = 32](fixed-comparison.png)

The [overlay PDF](fixed-comparison.pdf) and [18 paired measurements](fixed-comparison.csv)
use the [full N = 16 histories](../RESULTS.md#one-full-crossing)
and [fixed N = 32 history](../rectangular/full/FIXED.md). Eight
readings are available at N = 16 and ten at N = 32. The printed
line widths measure digitization sensitivity. They supply no
statistical uncertainty. Each energy ratio uses its own initial
field, so the comparison alone cannot establish relative accuracy.

The rigidly comoving N = 16 run retained 99.99986% of its starting
energy. This is consistent with the red line at the printed scale.
There is no published moving axial series to compare. The boost
run changes the frame of the fixed-grid problem and is a separate
invariance check. The N = 64 and 128 paths above are paper data only.

From this directory, `python3 -B compare_fixed.py` regenerates
the plot and table from four digest-checked files with Matplotlib.
