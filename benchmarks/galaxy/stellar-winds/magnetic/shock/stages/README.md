# Where the central magnetic shock errors grow

Measured at `1202c2bb6` before damping was added. The [merged interface
checks](../integration/README.md) cover damping separately at one resolution.

**Heat redistribution increases the entropy and gas-pressure errors,
while the field-per-mass error also grows with heating disabled.**
The late change in total pressure occurs mainly during the joint gas
and potential update. The two magnetic kicks change the velocity and can
therefore affect that update. This test locates changes within the
algorithm. It cannot isolate the cause of the transport error.

![Time traces and late changes in the central layer at nominal resolution 192](stages-192.png)

The [protocol](PROTOCOL.md) was fixed before these runs. As in the
[earlier collision](../README.md), two streams meet at unit speed with
ρ = 1, p = 0.6, Bz = 0.8, γ = 5/3 and μ₀ = 1. N sets the spacing 6/N.
At the start of each accepted gas substep we select the central 30% of
the shocked layer using the exact shock speed. We hold those cells
and their normalized starting volumes fixed through the opening kick,
transport, closing kick and heat settlement. No extra step boundaries
are inserted. The plotted traces use the state after settlement with
these weights. Reselecting the cells and weights at the endpoint can
give slightly different means.

## Late change in central error

The table shows volume means of absolute cell errors relative to the
exact downstream state. Start and end are percentages. Intermediate
columns are signed changes in percentage points, summed over substeps
beginning at or after t = 0.45 up to t = 0.60. Positive means growth.
“Between” includes cells entering or leaving the sample, volume
changes and any outer gravity kicks. It closes the difference between
the first and last samples. The magnetic kicks do work on the gas
without directly changing these errors beyond rounding.

| N = 192, length and model | Observable | Start | Transport | Heat | Between | End |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 6, force alone | Bz/ρ | 3.377 | +3.229 | 0 | −0.895 | 5.711 |
| 6, heat | Bz/ρ | 3.134 | +3.677 | 0 | −0.861 | 5.950 |
| 9, force alone | Bz/ρ | 3.372 | +3.254 | 0 | −0.901 | 5.726 |
| 9, heat | Bz/ρ | 3.156 | +3.607 | 0 | −0.873 | 5.890 |
| 6, force alone | Total pressure | 1.242 | +1.302 | 0 | −0.257 | 2.287 |
| 6, heat | Total pressure | 1.176 | +1.629 | −0.055 | −0.193 | 2.556 |
| 9, force alone | Total pressure | 1.240 | +1.287 | 0 | −0.278 | 2.248 |
| 9, heat | Total pressure | 1.181 | +1.252 | −0.074 | −0.240 | 2.119 |
| 6, force alone | Entropy proxy | 2.922 | +1.413 | 0 | −0.646 | 3.688 |
| 6, heat | Entropy proxy | 3.896 | −0.227 | +2.208 | −0.984 | 4.893 |
| 9, force alone | Entropy proxy | 2.922 | +1.415 | 0 | −0.649 | 3.687 |
| 9, heat | Entropy proxy | 3.908 | −0.226 | +2.166 | −0.992 | 4.855 |

**Field per mass.** In both boxes the sampled Bz/ρ error reaches
its minimum near t = 0.321 with force alone and 0.327 with heat. This
precedes the [estimated arrival](../README.md#a-late-pressure-change-in-the-shoulder)
of a signal from either return field. Only transport changes the field
or density within a substep. The magnitude of the growth with force
alone shows that settlement is unnecessary for this effect.

**Gas and total pressure.** In the original heated box the late heat
updates add 2.436 points of gas-pressure error but remove 0.055 points
of total-pressure error. Total pressure includes |B|²/2. The same
thermal change can move these two quantities in opposite directions
relative to their respective targets. In the longer box the changes
are +2.400 and −0.074 points.

**Resolution.** In the [N = 96 comparison](stages-96.png) Bz/ρ error
still declines late in all four runs. Transport in the heated case adds
1.492 points of total-pressure error in the original box and only 0.210
in the longer one. At N = 192 it adds more than one point in both.
Moving the reversals farther away therefore does not remove the finer
central error.

## Magnetic work and heat

The following values sum the central volume means of specific magnetic
work on both kicks and specific heat on settlement over the late interval
at N = 192. The unit is the squared incident speed. Positive means a gain
by the gas. Absolute columns take magnitudes before cell averaging and
summation. These changing samples are not a closed energy budget.

| Box and model | Net work | Absolute work | Net heat | Absolute heat |
| --- | ---: | ---: | ---: | ---: |
| 6, force alone | +0.05020 | 0.05625 | 0 | 0 |
| 6, heat | +0.05129 | 0.05859 | −0.04526 | 0.13104 |
| 9, force alone | +0.05037 | 0.05641 | 0 | 0 |
| 9, heat | +0.05125 | 0.05860 | −0.04588 | 0.13192 |

Settlement transfers heat in both directions. No heat was deferred
in the sampled cells. In the original heated box the sum of absolute
cell changes in the entropy proxy p/ρ^γ from settlement is 8.52
points, well above the net increase in its absolute error of 2.21
points. Changes of opposite sign cancel.

**Smooth control.** The driven magnetic sheet has no collision.
The full-volume mean absolute entropy error at t = 0.2 is 0.1574%
with force alone and 0.4967% with heat at 12³. At 24³ these values
are 0.0379% and 0.3353%. Entropy error falls with resolution in
the sheet, but remains larger when heat is enabled.

## Checks and next decision

All three controls and twelve profile workflows completed on REANA.
The observer preserved the [short heated restart](rows/passive.txt)
byte for byte. All six force/heat pairs started with identical gas and
magnetic seed hashes within each pair. The [archive](rows/) contains
1,551 observed substeps and 7,755 stage records after the first quarter
of each run. All 18 available N = 96 and 192 shock endpoint means
matched the previous study exactly. The [six older discrepancies](../README.md#six-archive-comparisons-failed)
remain unresolved, and the 288 and 384 cases were not repeated.

Maximum endpoint mass and normalized momentum changes were 1.44 × 10⁻¹⁴
and 2.90 × 10⁻¹⁵. The largest relative change of total energy with heat
was 8.64 × 10⁻¹⁴. No fit failed or used the linear fallback. The largest
immediate volume-mean absolute change of any traced scalar on a magnetic
kick was 5.73 × 10⁻¹⁷. The [replay instructions](REPRODUCE.md) give
the raw totals and both divergence measurements.

Next separate the effect of the first kick on transport from errors in
carrying and refitting the potential. Use the same frozen states near
t = 0.32 and compare the transported Bz/ρ with a passive scalar
control. Measure field-line stretching separately because it can change
Bz/ρ in three dimensions. For thermal errors, compare the account deficit
before spreading with the heat actually paid to each cell. The present
evidence does not justify changing a solver default.

The [frozen-state replays](../frozen/README.md) now compare the tracer,
stretching, impulse and heat responses at two checkpoints per fixture.
