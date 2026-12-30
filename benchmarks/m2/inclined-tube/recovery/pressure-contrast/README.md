# Local pressure contrast delays the axial reversal by one tick

**The pressure rule kept the fine-grid axial ratio higher at
tick 12, then lost that ordering at tick 13.** Both changes in
signed separation were negative. The rule retained more magnetic
energy and translated the field more accurately than Local on
all faces. Every independent RMS divergence estimate increased
against that same reference on both grids at both endpoints.

![Signed separation, overlapping choices and changes to loss, translation and RMS divergence](response.png)

## Does the sign survive on both intervals?

One tick represents 1/1024 of a crossing. The axial ratio is
the mean absolute component of B along (−1,0,2)/√5 divided by
the initial RMS field on that grid. The table gives N = 32
minus N = 16 in **millionths** and the changes in that separation.
Drift has a different magnetic history at entry.

| Coupled rule | Tick 11 | Tick 12 | Tick 13 | Change 11–12 | Change 12–13 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | +1.287899 | −1.623615 | −5.064165 | −2.911514 | −3.440549 |
| Local on rim | +1.287899 | +13.306104 | +23.442746 | +12.018205 | +10.136642 |
| Pressure | +1.287899 | +0.308200 | −3.882964 | −0.979699 | −4.191165 |
| Drift | +27.038517 | +27.786245 | +28.525908 | +0.747728 | +0.739663 |

The pressure rule recovered 1.931816 millionths of separation
against Local at tick 12. Its next increment was more negative
than Local's, leaving 1.181200 millionths of that advantage.
The [geometric rule](../rim-coupled/README.md) kept both
increments positive. The experiment rules out this particular
pressure cutoff as a way to reproduce the rim result on the
two intervals without a supplied radius.

## Magnetic energy, translation and divergence

For the pressure rule, retained magnetic energy is the ratio
of mean squared field to the discrete seed value on that grid.
Translation is the mean vector error against the discrete curl
of the shifted seed divided by 0.001. The final three columns
give raw RMS divergence multiplied by 10⁶ in code units.

| Grid / tick | Retained energy | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | 99.481520% | 0.00693388 | 95.84429 | 95.84429 | 173.82818 |
| 16 / 13 | 99.460825% | 0.00728942 | 95.65270 | 95.65270 | 172.67967 |
| 32 / 12 | 99.632727% | 0.00554729 | 126.40412 | 126.40412 | 187.90792 |
| 32 / 13 | 99.616618% | 0.00574665 | 125.86740 | 125.86740 | 185.07639 |

The [three operators](../../../../../crates/mhd-vector-pot/src/operators3.rs)
are the trace of an independent linear least-squares fit, the
shared-face sum of the arithmetic midpoint field divided by
volume and that face sum with componentwise limited linear
reconstruction. The first two agree at the displayed precision
on these cubic cells. The reader keeps all three stored columns.
Each uses the full cell count, with no division by field
strength or grid spacing.

The next table subtracts each reference result from the pressure
result. All five columns are multiplied by 10⁶. Energy loss
is one minus retained energy. **Positive values indicate higher
loss, translation error or divergence.**

| Grid / tick | Reference | Energy loss | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | Local | −235.87254 | −85.08678 | +0.18515 | +0.18515 | +0.43034 |
| 16 / 12 | Local on rim | −83.94806 | +13.05394 | +0.00095 | +0.00095 | +0.05695 |
| 16 / 12 | Drift | +5140.43047 | +1128.22574 | −4.43486 | −4.43486 | −7.95988 |
| 16 / 13 | Local | −464.56194 | −166.02333 | +0.35992 | +0.35992 | +0.80440 |
| 16 / 13 | Local on rim | −161.84833 | +28.68892 | −0.00641 | −0.00641 | +0.06895 |
| 16 / 13 | Drift | +5343.77918 | +1157.91861 | −4.60905 | −4.60905 | −7.53285 |
| 32 / 12 | Local | −140.53066 | −74.34839 | +0.37338 | +0.37338 | +1.86251 |
| 32 / 12 | Local on rim | −72.77532 | −38.81826 | +0.26010 | +0.26010 | +1.42749 |
| 32 / 12 | Drift | +3641.23755 | +754.02091 | −11.50961 | −11.50961 | −27.52832 |
| 32 / 13 | Local | −272.48945 | −146.25947 | +0.72536 | +0.72536 | +3.44373 |
| 32 / 13 | Local on rim | −137.38385 | −76.70803 | +0.47769 | +0.47769 | +2.59257 |
| 32 / 13 | Drift | +3799.86068 | +776.26430 | −12.00303 | −12.00303 | −26.19519 |

* **Against Local**, loss at tick 13 fell by 7.93% at N = 16
  and 6.64% at N = 32. Translation error fell by 2.23% and
  2.48%. Linear and arithmetic RMS increased by 0.38% and
  0.58% on the two grids. Limited-face RMS increased by
  0.47% and 1.90%.
* **Against Local on the rim**, pressure selection reduced
  energy loss on both grids. Translation worsened at N = 16
  and improved at N = 32. Limited-face RMS rose in all four
  comparisons. The linear and arithmetic estimates rose in
  three and fell slightly at N = 16, tick 13.
* **Against Drift**, the pressure trajectories had greater
  energy loss and translation error and smaller divergences.
  Drift entered with a different magnetic field, so this
  comparison includes the effect of prior evolution.

## What qualifies a face?

The [coupled experiment](../rim-coupled/README.md) found that
using the Local correction on the tube rim and Drift elsewhere
improved the axial ordering over these two intervals. But that
rule needs to know where the tube lies. The [divergence
analysis](../rim-divergence/README.md) also showed that the
rim can increase one divergence estimate while decreasing another.

A change in field strength alters magnetic pressure. A rotation
at fixed strength does not. The [new rule](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/pressure.rs)
reads only the magnetic field and the owner indices for each face.
It is evaluated twice per step, once on the current cell curls
and again on the predictor curls.

1. For each cell compute P = B·B, proportional to magnetic pressure.
2. Find the minimum m and maximum M over that cell and its face neighbors.
3. Mark the cell if m < M/2 and P ≥ M/2.
4. Use Local on both traces of a face when either owner is marked.
   Use Drift otherwise.

The half-peak cutoff was an experimental choice [fixed before
evaluation](PROTOCOL.md). It was left unchanged. This test
does not identify an optimal cutoff. A large contrast in weak
fields can also trigger it.

Local adds opposite half jumps from the [field moment
projection](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/moments.rs)
to the Drift traces. The [observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
feeds both traces to one shared HLLD solve and retains its
internal HLL admissibility fallback. It uses all five gas
and three induction flux components together, with opposite
signs for the two owners. Screened correction, pressure recovery
and the Heun update follow the [previous coupled comparison](../rim-coupled/README.md).
The full Drift and Local alternatives are evaluated separately
on the same stage for auditing.

## Which faces did the rule select?

After the runs, a [separate reader](census.py) reconstructed the
opening decisions from the archived field on each native step.
It compared their face counts with the earlier geometric rule
using the original rim of 0.2375 ≤ R < 0.3625 at the beginning
of the common interval. Only this diagnostic and the old controls
needed the known rim. The two percentages divide Pressure faces
by all faces and Both by Rim faces, respectively.

| Grid / tick | Marked cells | Pressure faces | Rim faces | Both | Share of all faces | Share of rim covered |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 11 | 1392 | 6656 | 6464 | 2160 | 27.08% | 33.42% |
| 16 / 12 | 1344 | 6496 | 6496 | 2176 | 26.43% | 33.50% |
| 32 / 11 | 10880 | 53568 | 51680 | 20128 | 27.25% | 38.95% |
| 32 / 11.5 | 10912 | 54624 | 51680 | 20512 | 27.78% | 39.69% |
| 32 / 12 | 11136 | 55584 | 51840 | 20800 | 28.27% | 40.12% |
| 32 / 12.5 | 11072 | 55392 | 51840 | 20512 | 28.17% | 39.57% |

At tick 12 on the coarse grid the two rules chose exactly
6,496 faces apiece. They shared only 2,176. On the fine grid
the pressure rule covered at most 40.12% of the geometric rim.
This is a count of choices. It cannot measure how much any one
face caused the change in axial ordering.

![Cell markings on slices of the two measured fields at tick 11](locations.png)

The slices show marks around the center and in weak fields far
from the tube as well as near the rim. A descriptive check after
the runs quantified this difference across the whole volume.
At tick 11 the median B·B/(0.001)² among marked cells was **0.806
at N = 16 and 0.000485 at N = 32**. A purely relative contrast
can select very weak fields even on its locally stronger side.
These medians were computed by the [plotter](locations.py) and
played no role in the rule or the registered comparisons.

The positive-direction count uses each shared face once. There
are 24,576 faces at N = 16 and 196,608 at N = 32. The log also
records the predicted stage counts, field hashes and marking
hashes. The predicted fields are transient, so independent
reconstruction covers the accepted opening fields only.

## Initial conditions and conservation

The [stationary periodic tube](../../PROTOCOL.md) uses binary64
on N × N × 2N cubic cells in a 1 × 1 × 2 box in code units. The
seed uses unit density and pressure, velocity (1,1,2), γ = 5/3,
μ₀ = 1 and magnetic scale 0.001. The step size is 1/(64 N).

The two grids enter at 11/1024 with the respective Drift conserved
gas integrals and auxiliary positions. Local, rim and pressure
share the archived Local potential, cleaning scalar and field.
All three recover pressure from the same total energy, including
the new magnetic contribution. Drift enters with its own magnetic
state. Each rule then advances its own gas and field together.

The table reports the largest absolute normalized deviations from
the seed totals on each **pressure** trajectory across all applied
stages. Mass, momentum and energy are scaled by M, √(2ME) and E.
The exchange error is the largest mismatch after independently
summing the integrated face fluxes with opposite signs. It uses
gas densities and induction targets scaled as in the
[earlier audit](../rim-coupled/README.md#conservation-and-shared-face-checks).

| Grid | Mass | Momentum x | Momentum y | Momentum z | Total energy | Max exchange error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 5.3291 × 10⁻¹⁵ | 1.7764 × 10⁻¹⁵ | 2.1834 × 10⁻¹⁵ | 8.2897 × 10⁻¹⁵ | 1.9540 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |
| 32 | 2.9310 × 10⁻¹⁴ | 1.9244 × 10⁻¹⁴ | 9.9550 × 10⁻¹⁵ | 2.6867 × 10⁻¹⁴ | 4.8751 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |

All 1,671,168 face rows in the 12 pressure stages matched the
corresponding full alternatives bit for bit. No reconstruction
fallback or geometric conservation defect occurred. The largest
CFL fraction was 0.8201. The maximum solve residual was
2.0415 × 10⁻¹³ and the largest stage mean field was 1.1831 × 10⁻¹⁶
of field scale. Minimum density and pressure were 0.9999999491
and 0.9999999227.

The independent [state reader](../rim-coupled/states.py)
recovered pressure within 1.1103 × 10⁻¹⁵ at every saved frame.
Its compensated sums gave zero change to recorded precision
in all five global gas integrals. The gas hashes differed from
Local at both endpoints on both grids.

## Computation

Counts include the predictor and corrector of every native step.
A changed gas flux differs in at least one of five components
from Drift evaluated on the same state. Observer time includes
the full alternatives and audit. Command time includes decoding,
compression and the extra pressure census, in whole seconds
excluding transfers and queue time. Requests were for four CPUs,
four Rayon workers and 16 GiB per trajectory. The receipts
report one processor. These times include extra diagnostic
work and cannot establish a speed or scaling benefit.

| Grid and rule | Steps | Local selections | Changed gas fluxes | Observer (s) | Workflow command (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 2 | 0 | 0 | 7.75 | 8 |
| 16 Local | 2 | 98304 | 97762 | 6.09 | 6 |
| 16 Local on rim | 2 | 25920 | 25920 | 8.11 | 9 |
| 16 Pressure | 2 | 26288 | 26156 | 6.05 | 6 |
| 32 Drift | 4 | 0 | 0 | 82.14 | 87 |
| 32 Local | 4 | 1572864 | 1429763 | 86.41 | 91 |
| 32 Local on rim | 4 | 414080 | 414080 | 85.84 | 90 |
| 32 Pressure | 4 | 441856 | 388575 | 75.50 | 80 |

## Reproduction and limits

The [replay guide](REPLAY.md) covers the registered commands and
how to verify the two new archives. The [manifest](runs.json),
[eight trajectory logs](measurements.json) and [comparison](report.json)
retain the inputs, receipts, hashes and native steps.

Formatting, strict targeted Clippy and the release MUSL test
build passed. One scheduling detail differed from the written
order. The two independent Python graph controls ran during
the last 17 seconds of the build. They use no compiled code.
Every solver job followed the completed build. The interrupted
symmetry control upload resumed under its original workflow ID.

All ten small controls passed. All six earlier trajectories
matched every archived stage check, flux digest, endpoint,
decoded frame and compressed file digest before either pressure
trajectory started. Those checks include the earlier N = 8
identity against the ordinary Drift step.

The two pressure runs and final independent comparison bring
the total to 19 verified REANA workflows. Both pressure archives
matched the recorded SHA-256 digests. CPython 3.11.15 reproduced
every saved frame, all six opening masks and the comparison.
The full workspace test suite was outside this short check.

This is a test-only option in the stationary periodic observer.
A selector built from field values and face adjacency can be
evaluated without a known tube, but the Local reconstruction
and the integration here still require the stationary Cartesian
test setup. These short intervals start from an inherited magnetic
history. They give no evidence of accuracy over a full crossing,
on moving cells or for other flows. The published axial curves
are clipped at these early times. [Figure 15 agreement](../../FIGURE15.md)
and all earlier failed limits remain open. No production default,
numerical limit or acceptance criterion changed.

The [two-sided follow-up](../pressure-interface/README.md)
repeats these controls and follows four coupled trajectories
from the discrete seed on both grids through 1/16 of a crossing.
