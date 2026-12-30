# Which field drives the next face update?

Giving Compact its own magnetic field at the next face reconstruction
accounts for almost all the extra energy loss in this test. Letting
the gas respond as well changes the final retained fraction by less
than 9 × 10⁻⁸. **The two Figure 15 observables still disagree.**
At N = 32 and t = 1/16, the coupled energy is inside the published
stroke, but the axial ratio is 78% above its centre.

![Magnetic energy, axial ratio and short-time differences from the fixed paths at two resolutions](faces.png)

The [protocol](PROTOCOL.md) fixes the pairings, checks, units and
sampling. All nine trajectories use a stationary periodic N × N × 2N
cubic mesh and the same two-pass correction. Drift and Coupled evolve
their own gas and vector potential using CartesianDriftHlld and
CompactCellAveragesHlld respectively. Shared and Field replay Compact
along the Drift gas history. Shared takes Drift's cell field at both
stages. Field uses its own curl, including at the predictor. Both keep
their own potential and cleaning scalar. The difference between the
two face methods includes bulk transport and pressure blending as well
as reconstruction. This experiment cannot isolate those choices.

## The common short time

Energy is a percentage of the initial magnetic energy. The axial column
is 1000 times the mean absolute component along (−1,0,2)/√5 divided by
the initial RMS field. The [fixed curves](../figure-15/README.md)
come from Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1),
adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Their stroke intervals measure graphical reading precision.

| t = 1/16 | N = 16 energy | N = 16 axial | N = 32 energy | N = 32 axial |
|---|---:|---:|---:|---:|
| Figure 15 | 96.7453 | 0.9517 | 98.3916 | 1.1170 |
| Drift | 99.9783 | 0.5104 | 99.9860 | 0.5176 |
| Shared | 97.9586 | 2.9142 | 99.4182 | 1.5957 |
| Field | 97.3571 | 2.9524 | 98.3623 | 1.9907 |
| Coupled | 97.3571 | 2.9524 | 98.3623 | 1.9907 |

Only Shared at N = 32 reduced both absolute gaps relative to Drift at
this time. Neither value entered the respective stroke. Across all ten
distinct readable values, Shared improved nine and entered zero strokes.
Field and Coupled each improved eight and entered one. No comparison
uses the clipped part of the N = 16 energy curve.

## One crossing at N = 16

The signed energy changes are in percentage points of initial energy.
The face column sums the change from the starting field to the accepted
finite-volume induction target. Recovery sums the change from that
target to the final curl. Predictors do not enter either sum.

| History | Retained (%) | Face | Recovery | Axial × 1000 | Translation error |
|---|---:|---:|---:|---:|---:|
| Drift | 99.79767 | −0.201989 | −0.000341 | 1.19276 | 0.01417 |
| Shared | 97.64501 | −2.348994 | −0.005996 | 3.08930 | 0.05161 |
| Field | 76.49703 | −23.502054 | −0.000921 | 8.93790 | 0.10178 |
| Coupled | 76.49702 | −23.502062 | −0.000921 | 8.93785 | 0.10178 |

The small net recovery change hides large opposing increments. For
Coupled the raw potential update and correction sum separately to
−80.888 and +57.385 percentage points. The face and recovery parts of
the axial change are +0.007972 and +0.000966. The absolute axial
component is nonlinear. The split describes this update order only.

Translation error is the mean norm of the vector difference from the
translated discrete seed divided by 0.001. The final RMS divergences
in field per code length use the original cell least-squares trace,
arithmetic-face flux and limited-face flux, in that order. Coupled
gives (4.655, 4.655, 11.037) × 10⁻⁵ and Drift (9.092, 9.092, 16.061)
× 10⁻⁵. Lower divergence here coexists with larger translation error.

## Checks and next test

Two early controls exposed separate mesh epoch handles. The [repair
and replay instructions](REPLAY.md) preserve both failures. The four
corrected observer checks, three reader controls and nine individual
REANA trajectories passed their engineering checks. Maximum pressure
mismatch was 4.45 × 10⁻¹⁶ or less. The maximum independent induction
target mismatch was below 2.43 × 10⁻¹⁶ of field scale and the largest
true residual below 2.59 × 10⁻¹⁴. The budget closure error was below
2 × 10⁻¹⁶. All short prefixes match. Drift reproduced the [weight
sweep](../weights/README.md), and Coupled matched the earlier iterative
Compact energy through t = 1/2 with an axial difference below 1.34 × 10⁻¹⁵.

The [results](report.json), [sampled history](history.csv) and
[run receipts](runs.json) retain the separate measurements. The next
useful comparison is to hold bulk transport and pressure blending
fixed while changing just the reconstructed magnetic field. No
production defaults or acceptance limits changed. Issue [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
remains open.
