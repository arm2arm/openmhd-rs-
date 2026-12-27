# Fixed inclined tube with six numerical choices

## First cell crossing

All six profiles passed the [64-step checks](PROTOCOL.md). The change
in face reconstruction or induction correction affects the two plotted
quantities differently. At t = 1/16, compact reconstruction and the
screened correction retain similar magnetic energy, but the compact
profile has 31.5 times the axial leakage. Neither quantity falls in
the corresponding printed range for any profile.

| Profile | Energy / initial | Mean absolute axial field / initial RMS | Mean vector error / 10⁻³ |
| --- | ---: | ---: | ---: |
| Drift | 0.999783 | 0.0005104 | 0.005171 |
| Resolved | 0.999783 | 0.0005104 | 0.005171 |
| Cold | 0.999098 | 0.0007012 | 0.006835 |
| Compact | 0.973571 | 0.0029524 | 0.019588 |
| Limited linear | 0.953524 | 0.0035533 | 0.019665 |
| Screened | 0.974588 | 0.0000937 | 0.013821 |
| [Figure 15 estimate](../FIGURE15.md) | 0.967453 | 0.0009517 | — |
| Reading range | 0.966108–0.968833 | 0.0008715–0.0010131 | — |

The first two columns use each run's own initial discrete field.
The third compares with its cyclic translation by (1,1,2) cells.
The reading ranges measure sensitivity to the width of the printed
stroke. The original paper supplies no machine-readable values here.

Drift and resolved produced identical records from frame zero through
frame 64, including all 128 stage diagnostics. The largest scaled
neighbour jump over all profiles was 0.000817, below 1/32. Every
Cartesian wide line therefore had unit weight. No profile reported
a face reconstruction fallback. All six initial frames matched the
archived fixed crossing exactly. Every saved Drift cell and original
stage diagnostic also matched. The largest scaled budget change was
1.98 × 10⁻¹⁶ or less. See the [complete short measurements](short.json)
and [run receipts](rows/provenance.json).

The driver was built at `52d8a50d8d`. Four Rust tests and eight
Python controls ran separately on REANA. Each trajectory requested
four CPU threads and 8 GiB. The recorded processor count was one,
so these timings cannot establish parallel speedup. From here,
replay the short comparison with
`python3 -B faces.py rows --through 64 | cmp - short.json`.
