# The first Local reversal enters through curl projection

At t = 12/1024, the fine grid's axial ratio first falls below the
coarse grid's in the Local experiment. **Both ratios are growing.**
Between ticks 11 and 12 the coarse ratio rises from 277.2995 to
298.3893 millionths, while the fine ratio rises from 278.5874 to
296.7657. Local's face target leaves the fine grid ahead. Projecting
that target into the range of the discrete curl reverses the order.

The [printed curves](../../FIGURE15.md) are clipped this early.
These measurements locate an internal discrepancy before the
[visible comparison](../phase/README.md). Figure 15 agreement
remains open.

![Separation across three windows, effects of incoming state and predictor, and regional contributions](budget.png)

## When the order changes

All values below are **N = 32 minus N = 16** in millionths of the
specified ratio. One tick is 1/1024 of a crossing. The first table
gives the accumulated axial separation as each term is added.
Each window covers two fine steps and one coarse step.

| Ticks | Start | After face target | After projection | End |
| --- | ---: | ---: | ---: | ---: |
| 10–11 | +4.279970 | +3.216805 | +1.281078 | +1.287899 |
| 11–12 | +1.287899 | +0.496540 | −1.636564 | −1.623615 |
| 12–13 | −1.623615 | −2.843440 | −5.074748 | −5.064165 |

The middle window changes the separation by −2.911514. The
face target contributes −0.791359, orthogonal projection −2.133104
and residual screening +0.012949. A second decomposition starts
from the unscreened potential update. Its raw curl gives −17.161296
and the entire two-pass correction adds +14.249782. The two
decompositions describe the same change.

## Incoming field or current faces?

The next table gives **changes** over ticks 11–12. The first letter
selects the incoming magnetic state, Drift (D) or Local (L). The
second selects the magnetic predictor rule. For each column we
change only the face rule on the same pair of stage inputs. The
last two columns average the two orders of switching from LL to DD.

| Face rule | DD | DL | LD | LL | Incoming effect | Predictor effect |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | +0.747728 | +0.718078 | +0.225617 | +0.259683 | +0.490253 | −0.002208 |
| Local | +0.428078 | +0.404421 | −2.987858 | −2.911514 | +3.365936 | −0.026343 |
| Jump | −13.699318 | −13.704187 | −13.830762 | −13.759745 | +0.093501 | −0.033074 |

Start with Local faces on LL. Switching only the predictor to
Drift leaves the change negative at −2.987858. Switching only the
incoming state reverses the sign to +0.404421. Of the averaged
incoming effect of +3.365936, projection accounts for +3.025310,
the target for +0.323949 and residual screening for +0.016677.

With Local faces the incoming state determines the sign in **all
three windows**. Drift gives a positive change and Local a negative
one with either predictor. Switching only the current faces on
LL to Drift gives +0.259683 in the middle window but −0.049146
and −0.093802 on either side. Jump stays negative everywhere.
By [t = 1/16](../reciprocal/README.md), even Local faces on
the Drift state give a negative rate.

## Which cells contribute?

![Accepted changes in the absolute axial field, averaged along the tube at both resolutions](cells.png)

Each map uses the same cell IDs at ticks 11 and 12. Red marks an
increase and blue a decrease. Cells are grouped by their distance
from the advected axis at tick 11, with cuts at 0.0625, 0.2375
and 0.3625 on both grids. Each row contributes to the whole-grid
mean, so the rows sum to Local's change to rounding.

| Local on LL | Face target | Projection | Residual screening | Net |
| --- | ---: | ---: | ---: | ---: |
| Axis | +0.057264 | +0.143755 | −0.001112 | +0.199907 |
| Interior | −0.307922 | −1.834379 | +0.025871 | −2.116430 |
| Rim | +0.450830 | +1.955876 | −0.009288 | +2.397418 |
| Exterior | −0.991531 | −2.398356 | −0.002523 | −3.392410 |

The **exterior** gives the largest negative contribution. Changing
only the incoming state to Drift barely moves that term, to −3.3327.
Most of that switch's effect appears at the **rim**, where the
positive contribution grows from +2.3974 to +5.0390. Changing only
the current face rule to Drift instead cuts the exterior term to
−0.0579, the interior to −0.0323 and the rim to +0.3016.

The curl projection couples cells across the box. A large response
in the exterior need not originate on exterior faces. The [shared-face
interventions](../face-zones/README.md) test the immediate response
by restoring Drift's jump separately in the core, on the rim and
in the exterior with HLLD and projection held fixed. The radial
cuts use knowledge of this tube and serve only to locate the source.
Checking the resulting history through 1/16 remains separate.

An improvement must also preserve energy and translation accuracy.
Over ticks 11–12 the fine minus coarse change in the energy ratio
was +141.510936 for Local and +1.128656 for Drift. The corresponding
translation error changes were −212.171028 and −164.170776.
These short differences alone give no basis for changing the solver.

## How the replay works

The [earlier accepted histories](../phase/README.md) preserved
the full paired vectors only at 0 and 1/16. The [new native
observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/reversal.rs)
evolves from that exact seed through tick 13. It records both
fields, both potentials, both cleaning scalars, the Drift gas and
six divergence estimates at every step from tick 10 onwards.
This includes the fine steps at ticks 10½, 11½ and 12½.

The periodic box has N × N × 2N stationary cubic Voronoi cells
with N = 16 or 32. The [original setup](../../PROTOCOL.md) gives
the 1 × 1 × 2 domain, velocity (1,1,2), initial density and pressure
one, γ = 5/3, μ₀ = 1 and magnetic field scale 0.001. Keep binary64,
HLLD Drift material traces, the topological curl and the two
screened correction passes. The axial ratio is the cell mean of
the absolute component along (−1,0,2)/√5 divided by the initial
RMS field of each grid. Energy uses the ratio of mean squared
fields. Translation uses the mean vector distance from the curl
of the shifted, sampled seed potential divided by 0.001.

The coupled Drift step supplies both gas stages. Local evolves a
second magnetic history on those same material states. For each
grid four runs read identical incoming states at each native
interval and change the magnetic state and predictor passed to the
diagnostic. Each run evaluates three magnetic face rules on its
shared inputs. Each uses the indicated predictor rule's raw curl
for the common two-pass comparison. The [separate native calculation](../reciprocal/README.md#the-face-target-and-the-two-corrections)
repeats with each rule's own raw potential rate. These changes
never enter the next accepted step.

Use one coarse step and two fine steps per matched window. Add
the two actual fine changes before subtracting the coarse change.
For the interventions the second fine step begins on the original
incoming trajectory again. These sums measure conditional changes.
Only Drift on DD and Local on LL follow their own native magnetic
updates across the whole window. The intermediate balances in
the first figure group terms across both fine steps. They describe
a signed budget and do not form additional saved states.

## Evidence

The [registration](PROTOCOL.md) precedes the [solver](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common.rs)
and [comparison](bracket.py). Every run must recover the exact
initial frame and every original gas stage, flux record and Local
recovery row through its stopping time. This includes Local's target,
raw curl and final field hashes. Corresponding DD intervals must
also match the live coupled predictor, fluxes, targets, accepted
potential and field. A [separate frame reader](frames.py) computes
the conserved gas totals, absolute axial contributions, energy,
mean field and divergence from the paired bytes.

The [probe data](measurements.json), [summary and all signed
budgets](report.json), [control records](runs.json) and
[replay guide](REPLAY.md) identify all inputs, workflows and
frame downloads. Both earlier and new tests retain the [failed
raw identity assumption](../same-state/PROTOCOL.md#first-control-stop-and-independent-common-curl).
No solver defaults or acceptance thresholds changed.

All 34 REANA workflows passed, comprising ten Rust and fifteen
Python controls, eight histories and one independent comparison.
The four runs at each resolution produced identical paired bytes.
All historical prefixes matched through coarse step 13 and fine
step 26. The 13 paired frames include two seeds and 11 intermediate
states. The 36 observations provide 108 face-rule measurements.
Replaying the downloaded frames and original histories reproduced
all parsed values. The histories requested four CPUs, four Rayon
workers and 16 GiB each. Receipts reported one processor. These
measurements provide no scaling evidence.

The maximum discrepancy against the historical measurements was
below 3.45 × 10⁻¹⁴. The independent Fourier prediction of the native
fields agreed within 7.22 × 10⁻¹⁵ of field scale. The exchange
error was below 2.24 × 10⁻¹⁶, the largest reported solve residual
below 2.04 × 10⁻¹⁴ and the maximum CFL ratio below 0.821. Gas
density and pressure stayed positive and the conservation checks
passed. Across the common-raw comparison fields, the maxima of
the RMS divergence in code units were 1.3798 × 10⁻⁴ for both the
linear least-squares trace and arithmetic shared-face sum, and
2.1872 × 10⁻⁴ for the limited shared-face sum.
