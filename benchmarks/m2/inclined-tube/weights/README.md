# Can projection weights reproduce the inclined tube in Figure 15?

**The weights that brought early energy retention closer to Figure 15
also moved the axial field farther away.** At N = 32 and t = 1/16,
λ = 8 put magnetic energy inside the printed stroke. Its axial ratio
was 87% below the printed estimate. No weight improved both measurements
on either grid at this time. The [first-increment comparison](passes/README.md)
also found that the effect of applying the second increment depends
strongly on the weight.

![Energy retention and axial field through one crossing at N = 16, with the early differences from the published curves on both grids](sweep.png)

## What changes in these runs

The [correction-off experiment](../frozen/README.md) found that removing
the induction correction causes large magnetic energy losses along an
otherwise identical gas trajectory. Here we retain two correction
passes and change just the diagonal weight λ. The [protocol](PROTOCOL.md)
was fixed before running the six weights. The reference uses
s = (1/(2N³))^(2/3), about 0.002461 at N = 16 and 0.0006152 at N = 32.
A larger λ more strongly penalizes the potential increment.

On the periodic 1 × 1 × 2 domain we use N × N × 2N fixed cubic Voronoi
cells, a binary64 ideal gas with γ = 5/3 and μ₀ = 1, a topological
shared-face curl, Cartesian Drift HLLD reconstruction and a global
Heun step of 1/(64N). The gas follows the reference field. At every
stage a second potential and cleaning scalar evolve with their own
rates and correction. The gas, magnetic face traces and fluxes are
those of the reference. The second field has no feedback on them.
These are conditional responses to changing the correction, with no
separate gas or conservation verdict for that field.

## Short comparison on both grids

Energy is a percentage of the starting discrete magnetic energy.
The axial ratio is ⟨|2Bz − Bx|⟩ / √(5⟨|B₀|²⟩), normalized by the initial
RMS field. Time is in box crossings. The [paper readings](../figure-15/README.md)
come from vector paths. Their stroke widths measure how precisely the
figure can be read. They provide no information about sampling errors
or the authors' internal parameters.

| Weight at t = 1/16 | Energy 16 | Axial 16 | Energy 32 | Axial 32 |
| --- | ---: | ---: | ---: | ---: |
| s/4 | 99.9783% | 0.00051064 | 99.9860% | 0.00051765 |
| s | 99.9783% | 0.00051039 | 99.9860% | 0.00051763 |
| 1/64 | 99.9777% | 0.00050600 | 99.9851% | 0.00051494 |
| 1/8 | 99.9499% | 0.00046272 | 99.9597% | 0.00049104 |
| 1 | 99.3142% | 0.00028036 | 99.6867% | 0.00035137 |
| 8 | 95.9504% | 0.00011022 | 98.3696% | 0.00014508 |
| Figure 15 | 96.7453% | 0.00095172 | 98.3916% | 0.00111697 |

The N = 32 energy interval spans 98.3231–98.4622%. At λ = 8 the
mean vector error relative to a whole-cell translation of the discrete
seed rose from 0.00410 to 0.01475 in units of the 0.001 field scale.
The nearer energy value came with a less accurate translated field.
Reducing s to s/4 slightly improved the axial ratio but increased the
energy discrepancy on both grids. The energy changes at that end are
smaller than the rounding shown in the table.

At N = 16 the [additional four pairs](passes/README.md) applied either
the first or both increments while computing both. Retaining the
second raised energy retention by 0.0073 percentage points at s and
1.302 points at λ = 1. The repeated two-pass outputs match the earlier
pairs byte for byte. Neither first-only case reached a printed interval.

## A full crossing at N = 16

The strongest screen lost energy early, then regained some of it.
At λ = 8 the [accepted steps](history.csv) reached their minimum
of 93.074% at t = 216/1024, then retained 94.019% by half a crossing.
The printed energy estimate at half a crossing is 85.182%. At λ = 1
the final magnetic energy even exceeded the initial value. The shadow
continues to receive face inputs from the reference field. These
increases describe that driven replay and cannot establish an energy
error in a self-consistent run.

| Weight | Energy at 1/2 | Axial at 1/2 | Energy at 1 | Axial at 1 | Translation error at 1 | Closer / 10 | Inside / 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| s/4 | 99.875% | 0.001053 | 99.798% | 0.001193 | 0.01417 | 6 | 0 |
| s | 99.875% | 0.001052 | 99.798% | 0.001193 | 0.01417 | 0 | 0 |
| 1/64 | 99.876% | 0.001048 | 99.797% | 0.001190 | 0.01417 | 3 | 0 |
| 1/8 | 99.891% | 0.000997 | 99.779% | 0.001165 | 0.01413 | 3 | 0 |
| 1 | 99.781% | 0.000770 | 100.342% | 0.001021 | 0.01741 | 4 | 0 |
| 8 | 94.019% | 0.000475 | 96.293% | 0.000727 | 0.07051 | 4 | 1 |
| Figure 15 | 85.182% | 0.004493 | — | 0.006114 | — | — | — |

The counts cover both grids and all ten distinct readable values.
“Closer” means a smaller absolute difference from the centre of the
printed line than the reference s, including changes below the line
width. “Inside” means within the stroke. The published N = 16 energy
curve leaves the panel near t = 0.605, so we omit that quantity at 3/4
and 1. N = 32 was measured here only at t = 1/16.

The independent RMS divergence measures at one crossing are in field
per code length. The cell operator takes the trace of the linear
least-squares fit. The face operators use arithmetic or limited fields
at the faces. In this example their decrease at λ = 8 coincides with
a fivefold increase in the vector translation error.

| Weight | Cell fit trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| s | 9.092e−5 | 9.092e−5 | 1.606e−4 |
| 1 | 8.791e−5 | 8.791e−5 | 1.576e−4 |
| 8 | 7.406e−5 | 7.406e−5 | 1.262e−4 |

## Verification and next experiment

All nine controls and seventeen paired runs in the sweep completed on
REANA. The [supplement](passes/README.md) used three controls and four
paired runs. Across the 12,544 sweep stages, the largest reported solve
residual was below 5.91 × 10⁻¹⁴. The reference magnetic energy transfer
identities held within 9.01 × 10⁻¹⁴ of initial energy. The geometric
defect was zero. Reference density and pressure stayed positive and
the saved conserved totals were unchanged at the precision of the
reduction. Each weight used the same reference fields, face hashes
and stage values. All five extended runs reproduced the short prefixes.
The [archive comparison](archive.json) found identical reference cell
data and stage records in the earlier correction-off experiment.

The [complete measurements](report.json), [workflow receipts](runs.json)
and [replay steps](REPLAY.md) preserve all weights. These results leave
the Figure 15 discrepancy open. No solver defaults or acceptance limits
changed. The [earlier stage budgets](../faces/induction/RESULTS.md)
show that changing face reconstruction can shift most of the energy
loss into the induction target. A useful next experiment would compare
the Drift and Compact induction fluxes on the same gas states, holding
the two-pass correction fixed, and measure axial field before and
after the curl correction.

Published curves and intervals adapted from Springel, Mayer & Pakmor
(2026), [Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
