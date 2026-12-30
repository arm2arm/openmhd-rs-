# Keeping Local only on the rim preserves the axial ordering for two intervals

**The fine-grid axial ratio stayed above the coarse-grid ratio
through the first reversal and the following interval.** Starting
from the same Local state, both grids also lost less magnetic
energy and had smaller translation errors than Local at both
endpoints. All three independent divergence estimates increased.

The [previous comparison](../face-zones/README.md) restored Drift
on the rim and saw a large adverse change. Here we reverse that
choice, using Local **only** on the rim and Drift everywhere else.
We also let the altered magnetic state advance into the next step.

![Axial separation across two windows, reset versus carried changes and the effect on energy and translation](response.png)

## Does the sign persist?

One tick represents 1/1024 of a crossing. Entries below are
N = 32 minus N = 16 in millionths of the axial ratio. Each ratio
is the mean absolute component along (−1,0,2)/√5 divided by the
initial RMS field on that grid. The coupled Drift history already
has a different entering field at tick 11.

| History | Tick 11 | Tick 12 | Tick 13 | Change 11–12 | Change 12–13 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | +1.287899 | −1.623615 | −5.064165 | −2.911514 | −3.440549 |
| Local on rim | +1.287899 | +13.306104 | +23.442746 | +12.018205 | +10.136642 |
| Drift | +27.038517 | +27.786245 | +28.525908 | +0.747728 | +0.739663 |

The two changes remain positive even when resetting the incoming
field and predictor to the original Local path every step.
Carrying the magnetic state and using its own predictor adds
0.932 and 1.458 millionths to the respective reset changes.

The next table shows two ways of accounting for each change.
Target, projection into the discrete curl range and residual
screening add to the first sum. Reset uses Local's raw curl
for that comparison. Raw and correction describe the alternative
calculation using each treatment's own raw electromotive update
and full two-pass correction. The two splits keep the [earlier
failed raw-identity assumption](../same-state/PROTOCOL.md#first-control-stop-and-independent-common-curl)
visible.

| Ticks | Rule | Target | Projection | Screen | Sum | Raw | Correction | Native net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 11–12 | Local | −0.791359 | −2.133104 | +0.012949 | −2.911514 | −17.161296 | +14.249782 | −2.911514 |
| 11–12 | Reset | −0.012257 | +11.304882 | −0.206835 | +11.085789 | −17.465474 | +28.551305 | +11.085831 |
| 11–12 | Local on rim | −0.308867 | +12.587141 | −0.260069 | +12.018205 | −18.186929 | +30.205134 | +12.018205 |
| 12–13 | Local | −1.219825 | −2.231308 | +0.010583 | −3.440549 | −18.803539 | +15.362989 | −3.440549 |
| 12–13 | Reset | −0.459929 | +9.304692 | −0.166357 | +8.678406 | −19.129612 | +27.808043 | +8.678431 |
| 12–13 | Local on rim | −1.237828 | +11.729178 | −0.354707 | +10.136642 | −20.643460 | +30.780102 | +10.136642 |

**Projection accounts for the change in sign.** In the second
interval the Local and carried target changes differ by only
0.018 millionths, while the projection contributions differ by
13.960 millionths. The carried field is already different at
tick 12, so this comparison includes magnetic history as well
as the current face rule.

## Energy, translation and divergence

At tick 13, the carried rule reduced magnetic energy loss relative
to Local by 5.17% at N = 16 and 3.29% at N = 32. Translation error
fell by 2.61% and 1.18%. The limited-face divergence rose by
0.43% and 0.47%. Across all four endpoints the original Drift
history retained more energy and had smaller translation error
than either shadow, together with the largest divergence estimates.

Energy is mean squared field relative to the initial value.
Translation is the mean vector error against the discrete curl
of the shifted seed potential, divided by 0.001. The final three
columns give RMS divergence multiplied by 10⁶ in code units. They
use the linear least-squares trace, arithmetic shared-face sum and
limited shared-face sum. The first two agree at the precision shown.

| N / tick | History | Retained energy | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | Local | 99.457933% | 0.00701897 | 95.65913 | 95.65913 | 173.39784 |
| 16 / 12 | Local on rim | 99.473125% | 0.00692083 | 95.84334 | 95.84334 | 173.77123 |
| 16 / 12 | Drift | 99.995563% | 0.00580566 | 100.27914 | 100.27914 | 181.78807 |
| 16 / 13 | Local | 99.414369% | 0.00745544 | 95.29278 | 95.29278 | 171.87527 |
| 16 / 13 | Local on rim | 99.444640% | 0.00726073 | 95.65910 | 95.65910 | 172.61071 |
| 16 / 13 | Drift | 99.995203% | 0.00613150 | 100.26175 | 100.26175 | 180.21252 |
| 32 / 12 | Local | 99.618674% | 0.00562164 | 126.03074 | 126.03074 | 186.04541 |
| 32 / 12 | Local on rim | 99.625449% | 0.00558611 | 126.14401 | 126.14401 | 186.48043 |
| 32 / 12 | Drift | 99.996850% | 0.00479327 | 137.91373 | 137.91373 | 215.43624 |
| 32 / 13 | Local | 99.589369% | 0.00589291 | 125.14204 | 125.14204 | 181.63266 |
| 32 / 13 | Local on rim | 99.602879% | 0.00582336 | 125.38971 | 125.38971 | 182.48382 |
| 32 / 13 | Drift | 99.996604% | 0.00497039 | 137.87043 | 137.87043 | 211.27157 |

## How the field advances

The [registered comparison](PROTOCOL.md) uses the
[same stationary periodic tube](../../PROTOCOL.md) as in
the [earlier paired histories](../reversal/README.md). The domain
is 1 × 1 × 2 in code units, with N × N × 2N cubic Voronoi cells,
binary64 arithmetic, γ = 5/3, μ₀ = 1, unit starting density and
pressure, velocity (1,1,2), and field scale 0.001. At 11/1024 the
two magnetic paths start with identical archived Local potentials,
cleaning scalar and magnetic field. The short unaltered Drift
prefix recovers the actual auxiliary grid position. The entire
input frame must match before the comparison begins.

At the beginning of each common interval, the [observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim.rs)
selects shared faces by the periodic transverse distance R of
their centroids from the advected axis. Both sides use Local on
0.2375 ≤ R < 0.3625 and Drift elsewhere. Membership stays fixed
through the two Heun stages and both fine steps in an interval.
At tick 12 the observer recomputes membership for the next
interval. The counts below are per stage. Two stages use the
same shared faces in each native step.

| N / ticks | Steps | Local faces | All faces |
| --- | ---: | ---: | ---: |
| 16 / 11–12 | 1 | 6464 | 24576 |
| 16 / 12–13 | 1 | 6496 | 24576 |
| 32 / 11–12 | 2 | 51680 | 196608 |
| 32 / 12–13 | 2 | 51840 | 196608 |

**Reset** uses the original Local state and predictor for every
native step. It changes the face inputs and measures the response
without carrying that response into the next step. The two fine
responses are summed over the same time as one coarse step.
**Local on rim** uses the selected faces for its own predictor
and corrector and carries the resulting magnetic potential and
cleaning scalar into every subsequent step. The topological curl
of that potential gives the next incoming field. The other
trajectories are the original Local shadow and coupled Drift.

All shadow calculations use the same underlying Drift gas and
HLLD material traces at each stage. The [reader](history.py)
requires the entire original Drift and Local endpoint and all 17
earlier control observations to match at each step. The observer
independently checks every selected eight-component face flux
against the corresponding full rule evaluated on that step's
actual magnetic inputs, including the carried predictor.

## Cost of the paired replay

The first two time columns measure each two-stage magnetic replay
inside the same observer, summed over all native steps. Selection
is the additional wall time spent classifying the shared faces.
The ratio divides the carried time plus selection by the Local time.
The job time covers the short Drift prefix, both magnetic replays,
the extra control calculations, output, frame reader and archive
compression. The job clock records whole seconds and excludes
queueing and transfer.

| N | Steps | Local (s) | Local on rim (s) | Selection (s) | Ratio | Job (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 2 | 1.288686 | 1.229379 | 0.000954 | 0.955 | 26 |
| 32 | 4 | 19.055531 | 19.475919 | 0.016064 | 1.023 | 331 |

Each job requested four CPUs, four Rayon workers and 16 GiB.
The receipts reported one processor. Local ran first on each
native step. There is only one short timing per grid and the
ratios straddle one. They do not establish a speed advantage
or a scaling trend.

## Checks and limitations

[All six workflows](runs.json) passed, including three control
jobs, one paired run per grid and one independent reduction.
Both saved histories reproduced the six original Drift and Local
endpoints, all 17 prior control records on every step, and both
original signed budgets. Replaying the [archived measurements](measurements.json)
reproduced the [full comparison](report.json). The downloaded
vectors from both jobs matched their recorded hashes and reproduced
every frame summary. The [replay guide](REPLAY.md) identifies
the solver, inputs and downloadable paired vectors.

The largest normalized difference in the original conserved gas
totals was 0 across the saved frames. The smallest
stage density and pressure were 0.999999949 and 0.999999915 in code
units. The carried field's maximum mean magnitude divided by
the field scale was 3.47344 × 10⁻¹⁸. Across the paired observations the
largest shared-face induction exchange discrepancy was
2.18528 × 10⁻¹⁶, the largest reported solve residual
1.28330 × 10⁻¹³ and the maximum CFL fraction 0.820103.
The native fields agreed with the independent Fourier prediction
to 6.94487 × 10⁻¹⁵ of field scale.
No face reconstruction fallback occurred.

These conservation checks apply to the unaltered coupled Drift
gas history and to the magnetic shadow's face exchanges and mean
field. The shadow has no feedback on the gas energy or momentum.
The [coupled follow-up](../rim-coupled/README.md) applies each
selected eight-component flux to both gas and induction. It
preserves the positive axial separation through both intervals
and reports the separate conservation and divergence checks.

The radius cut uses the known geometry of this tube. There are
only two matched intervals, and the published traces are clipped
at both times. [Figure 15 agreement](../../FIGURE15.md) remains
open. The earlier failed limits, production defaults and acceptance
criteria are unchanged.
