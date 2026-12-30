# The moving-face correction survives its first live interval

**Both tracked methods reduced pressure, density and entropy errors
after seven live gas steps on quiet seed 104729.** Central pressure
MAE fell from 5.633% to 0.03295% with Area and from 5.605% to
0.00895% with Margin. Native pressure MAE was 3.225% at the same
time. This test stopped after **0.636 cell spacings** of shock travel.
The [two-spacing comparison](two/README.md) extends both methods to
all three quiet tiles. Wider meshes and the magnetic shock remain open.

![Central log entropy history and final pressure and density errors for the native and two tracked methods, with and without live feedback](feedback.png)

## First and last gas states

The [earlier replay](../README.md) predicted improvements on six
unchanged histories. Here we chose the tile where whole-step
quadrature had regressed against the frozen whole-step estimate.
We compared native gas, both [unchanged tracked fluxes](../../../../README.md)
and those same two fluxes with the split rule applied at **every**
gas step. Each run selected its own steps from the same restart.
Native took eight. All four tracked runs took seven. The two
corrected runs ended with different meshes from their controls.

All cases reached the first endpoint at t = 0.01143350 and
the last at t = 0.04573398, or 0.159 and 0.636 spacings. We
compare the same 128 central labels with the exact conservative
averages on each run's current cells. The table gives mean absolute
errors (MAE). Density and pressure are fractional. Log entropy
uses the difference of natural logs of p/ρ^γ.

| Gas flux | First density | First pressure | First log entropy | Last density | Last pressure | Last log entropy |
|---|---:|---:|---:|---:|---:|---:|
| Native | 0.765% | 2.138% | 0.010473 | 9.359% | 3.225% | 0.130983 |
| Area unchanged | 4.644% | 8.635% | 0.047716 | 4.833% | 5.633% | 0.024382 |
| Area split | 0.149% | 0.569% | 0.004407 | 0.02753% | 0.03295% | 0.000158 |
| Margin unchanged | 4.678% | 8.512% | 0.047679 | 4.802% | 5.605% | 0.024160 |
| Margin split | 0.090% | 0.504% | 0.004384 | 0.00541% | 0.00895% | 0.000060 |

The final signed pressure biases were −0.00403% for Area split
and −0.00453% for Margin split. All eight [registered comparisons](PROTOCOL.md)
passed the descriptive entropy screen. The first central reductions
were 57.9–58.1% against native and 90.8% against unchanged. The last
were at least 99.87% and 99.35%, respectively. The other 384 labels
had exactly the same first errors as the unchanged tracked controls.
At the last endpoint their log entropy MAE fell from 0.002199 to
0.000234 with Area and from 0.002200 to 0.000140 with Margin.
No measured endpoint MAE rose against either baseline.

Central entropy MAE **rose on the final gas step**,
from 0.000145 to 0.000158 for Area and
from 0.000053 to 0.000060 for Margin. The gains here cannot
establish longer stability or a convergence order.

## How the change enters the solver

The test-only [implementation](../../../../../../../../../../../crates/galaxy-sim/src/gas/planar/exchange/subcell/motion/feedback.rs)
pairs supported opening faces with the same two generators on
the closing mesh. It uses the inferred local states and the
[same moving polygon calculation](../REPRODUCE.md#moving-face-calculation)
as the observer. On each selected face let C be the flux relative
to the uniform inferred postshock state. Add the split mean of C
minus its trapezoid mean to both endpoint flux rows. The solver
gives each row half the step weight and applies opposite signs
to the adjacent cells. It retains the original sweep, donor
correction, positivity checks and mass transport for gravitational
work. The corrected gas drives the next mesh and timestep.
The update has no access to the measured labels or exact shock.

The read-only estimates on the unchanged first step predicted all
5,120 corrected mass, momentum and energy differences to within
1.54 × 10⁻¹⁵ in h³ units. Across the two live probes 8,006 of
47,699 paired supported faces met the crossing condition. They
had 8,683 predicted internal crossing times. At 44 samples a face
was absent and contributed zero. The [replay](REPRODUCE.md)
retains coverage by step and every measured increase.

## Limitations

All seven REANA controls and two live probes passed. Across the
36 gas steps every density exceeded 0.522 and pressure exceeded
0.280. There were no retries, tracer fluxes or floor additions.
Mass, momentum and energy changes stayed below 5.78 × 10⁻¹⁵,
2.54 × 10⁻¹⁵ and 1.00 × 10⁻¹⁴ in the original normalization.
The separate swept-volume residual reached 9.34 × 10⁻¹⁰ h³.

This is one short, symmetric, gas-only impact. The [reconstruction](../../../../../METHOD.md)
still uses the initial uniform streams. The [unchanged two-spacing
pressure failures](../../../README.md), [earlier failed
reconstructions](../../../../../README.md), [six archive discrepancies](../../../../../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../../../../../DAMPING.md) remain.
No default or acceptance limit changed.
