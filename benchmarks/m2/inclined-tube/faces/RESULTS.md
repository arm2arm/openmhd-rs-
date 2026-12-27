# Fixed inclined tube with six numerical choices

## First cell crossing

All six profiles passed the [64-step checks](PROTOCOL.md). The change
in face reconstruction or induction correction affects the two plotted
quantities differently. At t = 1/16, compact reconstruction and the
screened correction retain similar magnetic energy, but the compact
profile has 31.5 times the axial leakage. Neither quantity falls in
the corresponding printed range for any profile.
The [stage energy budgets](induction/RESULTS.md) separate the face
update from field recovery for the same six trajectories.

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

## Half a box crossing

**No profile agreed with both printed curves.** All six 512-step
histories passed the engineering checks and exactly reproduced
their first 64 steps. At t = 1/2 compact reconstruction is closest
in magnetic energy, 0.00320 above the printed estimate, yet its
axial field is about 38% higher than the printed value. Changing
only the induction correction from the Drift profile to screened
moves the energy ratio below the printed interval and reduces the
axial leakage to about 5% of the printed value.

| Profile | Energy at 1/4 | Axial at 1/4 | Energy at 1/2 | Axial at 1/2 | Mean vector error / 10⁻³ at 1/2 |
|---|---:|---:|---:|---:|---:|
| Drift | 0.999279 | 0.0009836 | 0.998753 | 0.0010522 | 0.009786 |
| Resolved | 0.999279 | 0.0009836 | 0.998753 | 0.0010522 | 0.009786 |
| Cold | 0.997174 | 0.0015537 | 0.995505 | 0.0022499 | 0.021161 |
| Compact | 0.915341 | 0.0049881 | 0.855016 | 0.0062161 | 0.064893 |
| Limited linear | 0.855621 | 0.0055983 | 0.766136 | 0.0069954 | 0.087646 |
| Screened | 0.913589 | 0.0001776 | 0.845676 | 0.0002355 | 0.051844 |
| Figure 15 | 0.910795 | 0.0034715 | 0.851820 | 0.0044927 | — |

Energy and axial field have the same normalizations as above.
At half a crossing the printed stroke spans 0.850837–0.852829
in energy and 0.004433–0.004549 in axial ratio. At each of the
three registered times, all six results lie outside both reading
intervals. The intervals describe the digitization of the plot.
They are not physical tolerances.

The [complete record](results.json) covers nine frames per longer
trajectory and 6,144 longer-run stage evaluations. The largest
scaled neighbour jump was 0.000837 or less. All wide lines retained
unit weight, with zero fallbacks. Drift and resolved had identical
stream bodies through step 512. The largest projection residual was
below 1.001 × 10⁻¹¹ and scaled budget change below 1.98 × 10⁻¹⁶.
The [24 receipts](rows/provenance.json) include all controls and
both trajectory lengths. Run `python3 -B faces.py rows --through 512`
here to check all streams and recompute the comparison. The initial
discrete energy is only 84.95% of the continuum value on this one
fixed grid. None of these profiles establishes a moving-mesh
reproduction or a reason to change the default.
