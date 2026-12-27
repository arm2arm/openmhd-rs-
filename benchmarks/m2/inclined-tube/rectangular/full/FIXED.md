# Fixed N = 32 through one box crossing

On the fixed 32 × 32 × 64 grid, OpenMHD-RS retained **99.89%** of its
initial magnetic energy after one crossing. The corresponding curve
in [Figure 15](../../figure-15/README.md) ends at **92.08%**. The
absolute axial field divided by the initial RMS field reached 0.001123
against 0.002392 in the paper. All ten measurements fall outside
the printed stroke ranges, with more energy retained and less axial
field generated at each of the five registered times.

![Fixed N32 simulation frames and digitized Figure 15 energy and axial-field curves over one box crossing](fixed.png)

| Time | Energy ratio | Printed estimate | Difference | Axial ratio | Printed estimate | Difference |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1/16 | 0.999860 | 0.983916 | +0.015944 | 0.000518 | 0.001117 | −0.000599 |
| 1/4 | 0.999587 | 0.962427 | +0.037160 | 0.000758 | 0.001681 | −0.000924 |
| 1/2 | 0.999325 | 0.945035 | +0.054290 | 0.000907 | 0.001891 | −0.000983 |
| 3/4 | 0.999115 | 0.932000 | +0.067115 | 0.001021 | 0.002098 | −0.001077 |
| 1 | 0.998937 | 0.920756 | +0.078181 | 0.001123 | 0.002392 | −0.001269 |

Differences subtract the published reading before rounding. The axial
projection uses the inclined tube axis. The [stroke intervals](fixed.json)
quantify sensitivity to reading the drawing. The authors' native state
and time history remain unavailable. In particular, OpenMHD-RS already
starts at 93.59% of the continuum energy after discretization. Dividing
by each series' own starting energy hides this initial loss. The
discrepancies cannot establish which solver is more accurate.

## Preliminary result for one motion

The [fixed workflow](rows/provenance.json) passed its engineering checks.
All 4,096 stages across 2,048 steps had active projection right-hand
sides and no fallback. The first 128 steps and three frames reproduced
the [short run](../RESULTS.md) exactly over the common records. At the
end, the mean magnitude of the field difference from the translated
discrete seed, divided by 10⁻³, was 0.01014. The [three-motion
decision](PROTOCOL.md) requires the separate comoving and boosted runs.
The single-motion report leaves that decision unset.

From this directory, replay the [complete compressed fixed states](rows/fixed-32.txt.gz)
with the standard library. The second command uses Matplotlib.

```sh
python3 -B full.py rows --motion fixed > replay.json
cmp replay.json fixed.json
python3 -B plot_fixed.py
```

Blue lines adapted from Springel, Mayer & Pakmor (2026),
[Divergence-free magnetohydrodynamics on a moving mesh, Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
[plotter](plot_fixed.py) selects the fixed N = 32 paths, rescales
the axes and overlays the saved OpenMHD-RS frames. It preserves
the logarithmic axial axis and the visible range of the source path.
