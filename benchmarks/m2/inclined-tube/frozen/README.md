# How much magnetic energy does the induction correction retain?

**With the same gas history and the same face fluxes, the correction
increased magnetic energy retention by 47.44 percentage points after
one crossing at N = 16.** Disabling it moved both observables farther
from Figure 15 at each time where both curves could be read. Neither
history agrees with the printed curves.

![Measured energy and axial ratios for the two magnetic histories and the visible fixed-grid curves](comparison.png)

## Two magnetic histories, one gas trajectory

The [earlier comparison](../transport/README.md) prescribed a uniform
velocity in one calculation and evolved the gas in the other. Here
the [test-only observer](../../../../crates/mhd-vector-pot/src/moving3/frozen_tube.rs)
uses the same gas and magnetic face inputs for both histories at each
of the two Heun stages. The gas continues to evolve. The second history
carries its own potential A and cleaning scalar forward, recomputes
their rates, and omits the induction correction at both stages.
Its field never acts back on the gas or the faces. The experiment
isolates the effect of this intervention along the reference trajectory.
It cannot predict a self-consistent fluid solution with correction disabled.

The [protocol](PROTOCOL.md) uses the original periodic 1 × 1 × 2
inclined tube on N × N × 2N fixed cubic Voronoi cells, binary64,
γ = 5/3, μ₀ = 1, the Cartesian Drift HLLD face reconstruction,
topological shared-face curl and global Δt = 1/(64N). The reference
uses the rectangular two-pass residual correction. Both histories
start from the same discrete curl. The paper values are estimates
from the [published paths](../figure-15/README.md).

## Measured effects

Energy is a percentage of the starting discrete magnetic energy.
The axial ratio is ⟨|2Bz − Bx|⟩ / √(5⟨|B₀|²⟩). Both ratios use that
same starting field B₀. Times are in box crossings.

| N | Time | Energy on | Energy off | Figure 15 | Axial on | Axial off | Figure 15 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1/16 | 99.978% | 92.869% | 96.745% | 0.000510 | 0.000176 | 0.000952 |
| 32 | 1/16 | 99.986% | 96.244% | 98.392% | 0.000518 | 0.000156 | 0.001117 |
| 16 | 1/4 | 99.928% | 78.616% | 91.080% | 0.000984 | 0.000289 | 0.003471 |
| 16 | 1/2 | 99.875% | 66.421% | 85.182% | 0.001052 | 0.000164 | 0.004493 |
| 16 | 3/4 | 99.833% | 58.297% | — | 0.001107 | 0.000105 | 0.005277 |
| 16 | 1 | 99.798% | 52.362% | — | 0.001193 | 0.000088 | 0.006114 |

At the common early time, the correction adds 7.109 percentage points
of energy retention at N = 16 and 3.742 at N = 32. The corresponding
mean vector errors relative to a whole-cell translation of the discrete
seed fall from 0.03468 to 0.00517 and from 0.03066 to 0.00410, in
units of the field scale 0.001. Magnetic forces can themselves cause
departures from that translation.

The earlier prescribed-velocity control retained 92.879% and 96.245%
at the same early time and 52.368% after one crossing at N = 16.
The present uncorrected calculation comes within 0.011 percentage
points of those three values. **Its axial signal is nonzero** whereas
the prescribed-velocity control gave zero. This shows why energy alone
is insufficient to identify the update responsible for the discrepancy.

For all ten readable fixed-grid comparisons in the table, both simulated
values fall outside the width of the corresponding published line. The
N = 16 energy path leaves the visible panel at t ≈ 0.605. The dashes
remain unmeasured. The paired N = 32 study stops at 1/16. The older
[full N = 32 calculation](../rectangular/full/README.md) supplies only
the corrected reference at later times.

## Why the sum of corrections differs from the endpoint gap

The [earlier stage budget](../faces/induction/RESULTS.md) accounted
for each accepted update along the corrected trajectory. Here we can
also subtract the two histories at the same time. The table gives
changes in percentage points of initial magnetic energy. The first
two columns of changes sum to the net change. The last column compares
different histories and is separate from that sum.

| N | Time | Sum of raw changes | Sum of corrections | Net corrected change | On minus off |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1/16 | −9.279 | +9.257 | −0.022 | +7.109 |
| 32 | 1/16 | −6.465 | +6.451 | −0.014 | +3.742 |
| 16 | 1 | −146.802 | +146.600 | −0.202 | +47.436 |

The local raw curl starts each interval from the corrected state.
Even its corrector uses a corrected predictor. Removing every increment
also changes the future potential gradients, limiter inputs and cleaning
field. Adding up corrections over the reference history therefore
overstates the energy retained relative to an independently evolving A.

## Checks and limitations

All six controls and three paired trajectories ran on REANA.
The identity control restored both increments and reproduced the
reference predictor and accepted state on three consecutive steps.
A changed face flux was rejected. The paired runs checked all eight
flux components on every face at every stage, including the first
128 stages shared between the two N = 16 runs. Those stage records
and both common frames agreed byte for byte.

The largest aggregate transfer residual was 9.01 × 10⁻¹⁴ of initial
energy. The maximum projection residual was 2.44 × 10⁻¹⁴ or less.
Reference density and pressure remained positive, the geometric
conservation defect was zero, and changes in sampled conserved totals
rounded to zero. Independent RMS divergences after one crossing are
shown below in field per code length. Smoothing can reduce these
diagnostics while degrading the translated field.

| N = 16 at t = 1 | Cell fit trace | Arithmetic faces | Limited faces | Translation error |
| --- | ---: | ---: | ---: | ---: |
| Correction on | 9.092e−5 | 9.092e−5 | 1.606e−4 | 0.01417 |
| Correction off | 1.630e−5 | 1.630e−5 | 5.801e−5 | 0.18690 |

The [cell comparison](cells.json) found small differences from the
older runs. Maximum magnetic differences divided by 0.001 at t = 1/16
were 4.36 × 10⁻¹⁵ or less at N = 16 and 1.15 × 10⁻¹⁴ or less at
N = 32. Against the older iterative N = 16 full crossing, the endpoint
energy and axial ratios differed by −4.44 × 10⁻¹⁶ and +1.27 × 10⁻¹⁴.

See the [workflow records](runs.json), [measurements](report.json)
and [replay instructions](REPLAY.md). No solver setting or acceptance
limit changed. A useful next test would vary only the projection weights
at fixed pass count on this same trajectory, measuring energy and axial
field together. The original paper's native states remain unavailable.
Its printed curves alone cannot determine the authors' internal updates.

Published curves adapted and rescaled from Springel, Mayer & Pakmor
(2026), [Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
