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

## What the energy ratio misses

The [fixed-grid state analysis](energy.json) compares the magnetic
field with a translated copy of its **own discrete seed**. Every
saved time corresponds to an integer shift of (s, s, 2s) cells
with s = step / 64. Write R for that periodic copy and D = B − R.
All volumes are equal. The energy change relative to the starting
energy is (2 Σ R·D + Σ |D|²) / Σ |R|². The positive second term is
the square of the relative vector RMS difference.

| Grid | Cross term at t = 1 | Squared difference | Net change | Relative vector RMS |
| --- | ---: | ---: | ---: | ---: |
| 16 × 16 × 32 | −0.00320638 | +0.00118308 | −0.00202329 | 3.440% |
| 32 × 32 × 64 | −0.00165209 | +0.00058901 | −0.00106308 | 2.427% |

At N = 32, the positive term cancels 35.65% of the negative cross
term. Only 0.492% of the squared vector difference lies along the
tube axis. The nearly unchanged magnetic energy therefore coexists
with a measurable transverse field change. The axial fraction here
uses squared differences, whereas Figure 15 uses the mean absolute
axial field. The energy identity does not attribute the change to
any particular update in the solver.

Run `python3 -B energy.py` to repeat this post hoc reduction of all 17
coarse and seven fine frames. The largest absolute closure residual
across the total, axial and transverse terms was 2.05 × 10⁻¹⁶.

## Preliminary result for one motion

The [fixed workflow](rows/provenance.json) passed its engineering checks.
All 4,096 stages across 2,048 steps had active projection right-hand
sides and no fallback. The first 128 steps and three frames reproduced
the [short run](../RESULTS.md) exactly over the common records. At the
end, the mean magnitude of the field difference from the translated
discrete seed, divided by 10⁻³, was 0.01014. The [three-motion
decision](PROTOCOL.md) requires the separate comoving and boosted runs.
The single-motion report leaves that decision unset.

From this directory, replay the [complete compressed fixed states](../../../../RAW_OUTPUTS.md)
with the standard library. The byte comparison uses the original
CPython 3.9 interpreter. The plot uses Matplotlib.

```sh
python3 -B full.py rows --motion fixed > replay.json
cmp replay.json fixed.json
python3 -B plot_fixed.py
```

For cross-version replay use `python3 -B portable.py rows --motion fixed`.
CPython 3.12 recomputed seven N = 16 mean-field norms one or two
units in the last place away from the original 3.9 values. The largest
affected norm was below 1.45 × 10⁻¹⁸. The [portable reader](portable.py)
allows two such units on that field alone, verifies every other coarse
value exactly and requires the same decisions. Both versions recompute
the 10⁻⁹ physical limit from the raw states. Neither the native hashes
nor any physical limit changed.

Blue lines adapted from Springel, Mayer & Pakmor (2026),
[Divergence-free magnetohydrodynamics on a moving mesh, Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
[plotter](plot_fixed.py) selects the fixed N = 32 paths, rescales
the axes and overlays the saved OpenMHD-RS frames. It preserves
the logarithmic axial axis and the visible range of the source path.
